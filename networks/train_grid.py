"""Train a source-grid luma upscaler using the verified Sintel split."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from networks import grid, sintel_fit as train, train_sintel as data


def cubic2():
    # Two phases at +/- one quarter of a pixel. The 2D kernels are separable.
    left = torch.tensor([-3, 29, 111, -9, 0], dtype=torch.float32) / 128
    taps = torch.stack((left, left.flip(0)))
    return (taps[None, :, None, :] * taps[:, None, :, None]).reshape(4, 1, 5, 5)


class Model(nn.Module):
    def __init__(self, side, depth):
        super().__init__()
        self.side = side
        self.phases = 3 if side == 3 else 2
        self.layers = nn.ModuleList()
        for i in range(depth):
            out, inputs, span, _ = grid.shape(side, depth, i)
            self.layers.append(nn.Conv2d(inputs, out, span, bias=False))
        self.slope = nn.Parameter(torch.full((depth - 1, 8, 1, 1), 0.15))
        self.register_buffer("basis", train.keys(3) if side == 3 else cubic2())

    def __getitem__(self, i):
        return self.layers[i]  # Update counter in the shared optimizer.

    def kernels(self):
        first = self.layers[0].weight
        return [first - first.mean((1, 2, 3), keepdim=True)] + [m.weight for m in self.layers[1:]]

    def render(self, x, borders=False):
        # Training discards the perimeter. Evaluation repeats each layer's
        # own boundary features, just as the GPU does.
        def conv(z, weight, stride=1):
            if borders:
                z = F.pad(z, (1,) * 4, "replicate")
            return F.conv2d(z, weight, padding=0 if borders else 1, stride=stride)

        z = x
        for i, w in enumerate(self.kernels()):
            if i:
                z = F.relu(z) - self.slope[i-1] * F.relu(-z)
            stride = 2 if self.side == 3 and i == len(self.layers)-1 else 1
            z = conv(z, w, stride)
        if self.side == 4:
            y = F.pad(x, (2,) * 4, "replicate") if borders else x
            base = F.conv2d(y, self.basis, padding=0 if borders else 2)
        else:
            y = F.pad(x, (2,) * 4, "replicate") if borders else x
            base = F.conv2d(F.pixel_unshuffle(y, 2), self.basis, padding=0 if borders else 1)
        return F.pixel_shuffle(z + base, self.phases)

    def single(self, x):
        return self.render(x, borders=True).clamp(0, 1)


def fit(bank, side, depth, steps):
    torch.manual_seed(data.SEED)
    net = Model(side, depth).to(device="cuda", memory_format=torch.channels_last)
    nn.init.zeros_(net.layers[-1].weight)
    pattern = torch.tensor(list(map(int, data.LAYOUT[side])), device="cuda")

    def objective():
        lo, hi = data.transform(*data.subset(bank, data.CELLS, side, pattern, data.BATCH))
        return (net.render(lo) - hi)[..., 6:-6, 6:-6].abs().mean()

    train.optimize(net, objective, steps, 0.0018, 0.015)
    return net


@torch.inference_mode()
def save(folder, net, scores, steps):
    side, depth = net.side, len(net.layers)
    folder.mkdir(parents=True)
    path = folder / ("Grid15.g15" if side == 3 else "Grid20.g20")
    weights = [w.cpu().numpy() for w in net.kernels()]
    slopes = net.slope.flatten(1).cpu().numpy()
    path.write_text(grid.serialize(side, weights, slopes), encoding="ascii", newline="\n")
    stored, alpha = grid.read(path, side)
    for want, got in zip([*weights, *slopes], [*stored, *alpha], strict=True):
        np.testing.assert_array_equal(got, want)
    # Verify the exported inference convention, including all four edges.
    y = np.random.default_rng(483).random((24, 30), dtype=np.float32)
    actual = grid.reference(np.repeat(y[..., None], 3, axis=2), side, stored, alpha)
    expected = net.single(torch.from_numpy(y).to(net.slope.device)[None, None])
    np.testing.assert_allclose(actual[..., 0], expected.cpu().numpy()[0, 0], atol=2e-5, rtol=0)
    here = Path(__file__).resolve().parent
    sources = [
        Path(__file__), here / "grid.py", here / "check.py", here / "sintel.py",
        here / "train_sintel.py", here / "sintel_fit.py",
    ]
    report = dict(
        credit=data.sintel.CREDIT, url=data.sintel.URL, patches={k: v[3] for k, v in data.sintel.SPLITS.items()},
        seed=data.SEED, batch=data.BATCH, layout=data.LAYOUT[side], steps=steps, side=side,
        width=8, depth=depth, params=sum(w.size for w in weights) + slopes.size,
        torch=str(torch.__version__), cudnn_deterministic=torch.backends.cudnn.deterministic,
        scripts={p.name: data.sha(p) for p in sources}, files={path.name: data.sha(path)}, scores=scores,
    )
    with (folder / "report.json").open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    print(path, data.sha(path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--side", type=int, choices=(3, 4), required=True)
    parser.add_argument("--depth", type=int, choices=range(2, 9))
    parser.add_argument("--steps", type=int, default=24576)
    args = parser.parse_args()
    if args.output.exists() or args.steps < 6:
        parser.error("use a new output and at least six steps")
    if not torch.cuda.is_available():
        parser.error("training requires CUDA")
    torch.set_num_threads(2)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cuda.matmul.allow_tf32 = False
    val = data.bank(args.data, "val", args.side)
    train_set = data.bank(args.data, "train", args.side)
    depth = args.depth or (6 if args.side == 3 else 5)
    net = fit(train_set, args.side, depth, args.steps)
    save(args.output, net, data.evaluate(net, val), args.steps)


if __name__ == "__main__":
    main()
