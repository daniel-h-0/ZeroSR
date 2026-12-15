"""Paired 80x80 patches with independent camera and surface translations. No images or fonts."""
import argparse
import hashlib
import math
import time
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F


@torch.no_grad()
def clips(batch=8, n=80, frames=6, device="cuda"):
    """Analytic samples of translating layers with a small camera acceleration."""
    def rand(count=1):
        return torch.rand(batch, count, 1, 1, device=device)

    def array(size, scale=1):
        return scale * torch.randn(batch, 1, size, size, device=device)

    # One coordinate unit is an input pixel. Both frames look at a new
    # point on the same two continuous surfaces. Per-patch orientation
    # varies, motion in a patch is piecewise translation.
    g = (torch.arange(4 * n, device=device) + .5) / 4 - n / 2
    center = torch.cat([g, torch.arange(n, device=device) + .5 - n / 2])
    x = center[None, None, None, :]
    y = x.transpose(2, 3)
    fine = 4 * n
    radius = n * 1.75

    def sample(field, u, v, mode="bilinear"):
        uv = torch.stack(torch.broadcast_tensors(u, v), -1).squeeze(1) / radius
        return F.grid_sample(field, uv, mode=mode, padding_mode='reflection', align_corners=False)

    def material(foreground):
        angle = (rand() - .5) * math.pi
        sine, cosine = angle.sin(), angle.cos()
        pitch = 2.3 + 19 * rand() ** 1.4
        width = .3 + 4.1 * rand() ** 2
        high = .66 + .33 * rand()
        dark = .03 + .37 * rand()
        factor = .13 + .85 * rand()
        blur = .03 + 1.5 * rand() ** 2
        macro, mid, micro, grain = (array(i) for i in [13, 41, 117, 342])
        palette = rand()
        glow = rand() * .36
        lift = rand() * .1
        freq = rand() * .22 + .04
        bent = (rand() - .5) * .48
        shift = (rand() - .5) * 2 * pitch
        width2 = pitch * (.27 + rand() * .59)
        kind = rand()
        phase = (rand() - .5) * 2 * pitch
        ax = .4 + 1.7 * rand()
        sharp = rand()

        def shade(xx, yy):
            a = cosine * xx + sine * yy
            b = cosine * yy - sine * xx
            d = sample(macro, xx, yy, "bicubic")
            e = sample(mid, xx, yy, "bicubic")
            f = sample(micro, xx, yy)
            z = sample(grain, xx, yy)
            # Varied natural and hard surface transitions.
            ca = a + phase + (b * freq).sin() * (bent * pitch)
            cb = b * ax + shift
            l = ca.remainder(pitch) - .5 * pitch
            r = cb.remainder(pitch) - .5 * pitch
            s = torch.maximum(l.abs() - .43 * pitch, r.abs() - .45 * width2)
            o = ((l * l + r * r).sqrt() - .26 * pitch).abs() - .5 * width
            natural = d * .6 + e * .49 + f * .34
            stratum = a + d * 3 + e * .6 - shift
            flake = d + .71 * e + .34 * f + .16 * z
            edge = torch.where(kind < .15, s,
                    torch.where(kind < .27, o,
                    torch.where(kind < .49, stratum,
                    torch.where(kind < .64, stratum.abs() - width, 2.5 * flake))))
            coverage = (.5 - edge / blur).clamp(0, 1)
            base = torch.lerp(dark, high, coverage)
            mod = (.105 * d + .092 * e + .061 * f + .036 * z) * (.11 + .9 * sharp)
            tone = palette + mod
            tone = torch.where(kind > .82, tone + natural * .16, tone)
            col = torch.lerp(tone, base + .42 * mod, factor) + glow * (f - .86).relu() + lift - .045
            if not foreground:
                return col.clamp(0, 1)
            surface = a - shift + 2.1 * d + .7 * e
            surface = torch.where(kind > .53, surface.abs() - width2 * 1.43, surface)
            return col.clamp(0, 1), (.5 - surface / blur).clamp(0, 1)

        return shade

    back = material(False)
    front = material(True)
    choice = rand()
    amplitude = torch.where(choice < .12, 0., torch.where(choice < .35, 2., 4. + 13 * rand()))
    stay = rand()
    base = amplitude * (rand(2) * 2 - 1)
    drift = torch.where(choice > .43, .08 * (rand(2) - .5), 0.)
    motion = torch.where(stay < .49, -base + 2 * (rand(2) - .5), (rand(2) - .5) * 12)
    obj = (rand() > .42).float()
    aa = rand()
    gamma = .81 + .41 * rand()
    values = []
    for k in range(frames):
        j = k - (frames - 1) / 2
        speed = base + (j - .5) * drift
        offset = j * (base + drift * j * .5)
        first = back(x + offset[:, :1], y + offset[:, 1:])
        end = offset + motion * j
        second, layer = front(x + end[:, :1], y + end[:, 1:])
        mask = layer * obj
        z = torch.lerp(first, second, mask).pow(gamma)
        full = z[:, :, :fine, :fine]
        center_sample = z[:, :, fine:, fine:]
        high = F.avg_pool2d(full, 2)
        area = F.avg_pool2d(high, 2)
        msaa = (full[:, :, 0::4, 2::4] + full[:, :, 1::4, 0::4] +
                full[:, :, 2::4, 3::4] + full[:, :, 3::4, 1::4]) * .25
        low = torch.where(aa < .51, center_sample, torch.where(aa < .8, msaa, area))
        flow = speed + motion * mask[:, :, fine:, fine:].round()
        if not k:
            flow = torch.zeros_like(flow)

        def q(x):
            return (x[:, 0].clamp(0, 1) * 255).round().byte()

        values.append((q(low), q(high), flow.half()))
    return tuple(torch.stack(x, 1) for x in zip(*values))


def datasets(low, high, flow):
    """Crop, never re-render. The spatial trainer sees the same central pixels."""
    n = len(low)
    if (low.shape != (n, 6, 80, 80) or high.shape != (n, 6, 160, 160)
            or flow.shape != (n, 6, 2, 80, 80)):
        raise ValueError("expected six frames per clip with a 2× target")
    if not np.isfinite(flow).all() or flow[:, 0].any():
        raise ValueError("invalid motion or first frame")
    lo = low[:, :, 16:64, 16:64]
    hi = high[:, :, 32:128, 32:128]
    yield "80", dict(lo=low, hi=high, flow=flow)
    yield "48", dict(lo=lo, hi=hi, flow=flow[:, :, :, 16:64, 16:64])
    yield "s", dict(lo=lo.reshape(-1, 48, 48), hi=hi.reshape(-1, 96, 96))


def build(root, name, count, seed, device):
    start = time.monotonic()
    torch.manual_seed(seed)
    batch = 8
    if count < batch or count % batch:
        raise ValueError("clip count must be a positive multiple of eight")
    chunks = []
    for offset in range(0, count, batch):
        chunks.append(tuple(x.cpu().numpy() for x in clips(batch=batch, device=device)))
        if offset % 256 == 0:
            print(name, offset, round(time.monotonic() - start, 1), flush=True)
    arrays = (np.concatenate(cols) for cols in zip(*chunks))
    low, high, flow = arrays
    del chunks
    for suffix, contents in datasets(low, high, flow):
        path = root / f"{name}-{suffix}.npz"
        with path.open("xb") as f:
            np.savez(f, **contents)
        checksum = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(2 ** 20), b""):
                checksum.update(block)
        print(path, checksum.hexdigest(), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--train", type=int, default=3072)
    ap.add_argument("--val", type=int, default=128)
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32 = False
    args.out.mkdir(parents=True, exist_ok=False)
    build(args.out, "val", args.val, 885244, args.device)
    build(args.out, "train", args.train, 851177, args.device)
