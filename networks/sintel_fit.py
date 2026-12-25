"""Spatial residual network and optimizer for the optional Sintel fits."""

from itertools import pairwise
import math
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as f

device = "cuda"


def keys(side=3):
    def weight(x):
        x = abs(x)
        if x < 1:
            return (1.5 * x - 2.5) * x * x + 1
        if x < 2:
            return ((-0.5 * x + 2.5) * x - 4) * x + 2
        return 0.0

    def at(p, t):
        return weight((p + 0.5) * 2 / side - 0.5 - t)

    k = np.empty((side**2, 4, 3, 3), np.float32)
    for j, i, y, x in np.ndindex(k.shape):
        k[j, i, y, x] = at(j % side, 2 * (x - 1) + i % 2) * at(j // side, 2 * (y - 1) + i // 2)
    assert np.max(abs(k.sum(axis=(1, 2, 3)) - 1)) < 1.0e-6
    return torch.from_numpy(k)


class Direct(nn.Module):
    def __init__(self, width=16, depth=6, side=3):
        super().__init__()
        self.side = side
        dims = [4] + [width] * (depth - 1) + [side**2]
        self.layers = nn.ModuleList(
            [nn.Conv2d(a, b, 3, bias=False, padding=1) for a, b in pairwise(dims)]
        )
        self.register_buffer("basis", keys(side))

    def kernels(self):
        w = self.layers[0].weight
        w = w - w.mean((1, 2, 3), keepdim=True)
        return [w] + [m.weight for m in self.layers[1:]]

    def forward(self, x):
        y = x
        for i, w in enumerate(self.kernels()):
            if i:
                y = f.relu(y)
            y = f.conv2d(y, w, padding=1)
        return y

    def single(self, x):
        # Evaluate held-out synthetic poses. Reflect the deployment's cell padding.
        flat = f.pixel_unshuffle(x, 2)
        y = flat
        for i, w in enumerate(self.kernels()):
            if i:
                y = f.relu(y)
            y = f.conv2d(f.pad(y, (1,) * 4, "replicate"), w)
        # The RGB base clamps individual pixels at the image border.
        padded = f.pixel_unshuffle(f.pad(x, (2,) * 4, "replicate"), 2)
        return f.pixel_shuffle(y + f.conv2d(padded, self.basis), self.side).clamp(0, 1)


def save(net, dest):
    np.savez(dest, **{f"w{i}": w.detach().cpu().numpy() for i, w in enumerate(net.kernels())})


def optimize(net, objective, steps, lr0, tail):
    """Capture a complete optimizer step. Include the five warm-ups in the count."""
    lr = torch.tensor(lr0, device=device)
    opt = torch.optim.AdamW(
        net.parameters(), lr=lr, capturable=True, fused=True, weight_decay=0.001
    )

    def one():
        opt.zero_grad(set_to_none=True)
        loss = objective()
        loss.backward()
        opt.step()
        return loss

    tick = time.monotonic()
    s = torch.cuda.Stream()
    s.wait_stream(torch.cuda.current_stream())
    with torch.cuda.stream(s):
        for _ in range(5):
            one()
    torch.cuda.current_stream().wait_stream(s)
    graph = torch.cuda.CUDAGraph()
    opt.zero_grad(set_to_none=True)
    with torch.cuda.graph(graph):
        loss = one()
    for k in range(5, steps):
        if k % 32 == 0:
            lr.fill_(lr0 * (tail + (1 - tail) * math.cos(0.5 * math.pi * k / steps) ** 2))
        graph.replay()
        if (k + 1) % 2048 == 0 or k + 1 == steps:
            if not math.isfinite(loss.item()):
                raise ArithmeticError("non-finite loss")
            print(k + 1, round(loss.item(), 7), round(time.monotonic() - tick, 1), flush=True)
    if int(opt.state[net.layers[0].weight]["step"].item()) != steps:
        raise RuntimeError("unexpected optimizer step count")
    opt.zero_grad(set_to_none=True)
