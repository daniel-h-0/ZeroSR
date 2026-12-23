"""Fit an independent 16-channel ZeroSR spatial core on verified Sintel patches.

Use sintel.py to prepare the samples. No teacher, motion, game footage or other
weights participate in the fit. See SINTEL.md for sampling and replay details.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from networks import export, sintel, sintel_fit as train

LAYOUT = {3: "000112222333", 4: "000000122233"}
SEED = 248173
BATCH = 64
CELLS = 24
WIDTH = 16


class Model(train.Direct):
    def __getitem__(self, i):
        # The shared optimizer checks the update count of the first layer.
        return self.layers[i]

    def render(self, lo):
        x = F.pixel_unshuffle(lo, 2).contiguous(memory_format=torch.channels_last)
        return F.pixel_shuffle(self(x) + F.conv2d(x, self.basis, padding=1), self.side)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bank(folder, split, side):
    host = sintel.load(folder, split)
    data = torch.from_numpy(host).cuda()
    for i in range(0, len(host), 128):
        if not np.array_equal(host[i : i + 128], data[i : i + 128].cpu().numpy()):
            raise RuntimeError("input data changed on transfer")
    return prepare(data, side)


def prepare(a, side):
    """Make the source and reference directly from each 192x192 high-res patch."""

    def scaled(t):
        y = t.float()
        area = F.avg_pool2d(y, side)
        # Central one (3x3) or central four (4x4) high-resolution samples.
        center = y[:, :, 1::3, 1::3] if side == 3 else F.avg_pool2d(y[:, :, 1:-1, 1:-1], 2, 4)
        hi = F.avg_pool2d(y, 2)
        bic = F.interpolate(hi, scale_factor=2 / side, mode="bicubic", align_corners=False, antialias=True)
        lo = torch.cat((center, 0.5 * (center + area), area, bic), 1)
        return lo.round().clamp(0, 255).byte(), hi.round().byte()

    x, y = zip(*(scaled(t) for t in a.split(128)))
    return torch.cat(x), torch.cat(y)


def subset(data, n, side, layout, count):
    """Choose cells on the common 2x2 input and 3x3 or 4x4 output lattice."""
    x, y = data
    dev = x.device
    ids = torch.randint(len(x), (count, 1, 1), device=dev)
    scale = layout[torch.randint(len(layout), (count, 1, 1), device=dev)]

    def rng():
        return torch.randint(y.shape[-1] // side + 1 - n, (count, 1, 1), device=dev)

    i, j = rng(), rng()

    def coord(t):
        p = torch.arange(t * n, device=dev)
        return i * t + p[:, None], j * t + p[None]

    small = x[ids, scale, *coord(2)]
    ref = y[ids, 0, *coord(side)]
    return small[:, None].float() / 255, ref[:, None].float() / 255


def transform(a, b):
    for k in range(3):
        v = torch.rand(a.shape[0], 1, 1, 1, device=a.device) < 0.5

        def move(x):
            return torch.where(v, x.transpose(2, 3) if k == 0 else x.flip(k + 1), x)

        a, b = move(a), move(b)
    return a, b


@torch.inference_mode()
def evaluate(net, data):
    """Report PSNR, absolute luma error and absolute error near sharp luminance changes."""
    x, y = data
    scores = {}
    for ix, name in enumerate(["point", "smooth", "box", "bic"]):
        total = None
        for i in range(0, len(y), 128):
            a = x[i : i + 128, ix : ix + 1].float() / 255
            b = y[i : i + 128].float() / 255
            pred = net.single(a)
            base = F.interpolate(a, size=b.shape[-2:], mode="bicubic", align_corners=False)
            edges = (b - F.avg_pool2d(b, 3, 1, 1)).abs() > 0.05
            diffs = torch.cat([base.clamp(0, 1) - b, pred - b], 1)[..., 6:-6, 6:-6]
            mask = edges[..., 6:-6, 6:-6].float()
            vals = torch.stack(
                [
                    diffs.square().sum((0, 2, 3)),
                    diffs.abs().sum((0, 2, 3)),
                    (diffs.abs() * mask).sum((0, 2, 3)),
                    mask.sum().expand(2),
                ]
            )
            total = vals if total is None else total + vals
        n = len(y) * (y.shape[-1] - 12) ** 2
        res = total.cpu().numpy().astype("d")
        stats = np.stack([-10 * np.log10(res[0] / n), 255 * res[1] / n, 255 * res[2] / res[3]], 1)
        scores[name] = dict(bicubic=stats[0].tolist(), model=stats[1].tolist())
    return scores


def fit(train_set, side, depth, steps):
    torch.manual_seed(SEED)
    # Seeding alone left some cuDNN convolution gradients free to vary.
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    layout = torch.tensor([int(x) for x in LAYOUT[side]], device="cuda")
    net = Model(WIDTH, depth, side).to(device="cuda", memory_format=torch.channels_last)
    torch.nn.init.zeros_(net.layers[-1].weight)

    def objective():
        low, ref = transform(*subset(train_set, CELLS, side, layout, BATCH))
        return (net.render(low) - ref)[..., 4:-4, 4:-4].abs().mean()

    train.optimize(net, objective, steps, 0.0018, 0.015)
    return net


def save(folder, net, scores, steps):
    folder.mkdir(parents=True)
    side = net.side
    weights = [w.detach().cpu().numpy() for w in net.kernels()]
    shader = export.serialize(weights, side)
    path = folder / ("Sintel20.z20" if side == 4 else "Sintel15.z15")
    path.write_text(shader, encoding="ascii", newline="\n")
    bundle = folder / "weights.npz"
    train.save(net, bundle)
    with np.load(bundle, allow_pickle=False) as f:
        again = export.serialize([f[f"w{i}"] for i in range(len(weights))], side)
        if again.encode("ascii") != path.read_bytes():
            raise ValueError("inconsistent checkpoint export")
    here = Path(__file__).resolve().parent
    scripts = [
        Path(__file__),
        here / "sintel_fit.py",
        here / "export.py",
        here / "sintel.py",
    ]
    report = dict(
        credit=sintel.CREDIT,
        url=sintel.URL,
        patches={k: v[3] for k, v in sintel.SPLITS.items()},
        seed=SEED,
        batch=BATCH,
        layout=LAYOUT[side],
        steps=steps,
        side=side,
        width=WIDTH,
        depth=len(weights),
        params=sum(t.size for t in weights),
        torch=torch.__version__,
        cudnn_deterministic=torch.backends.cudnn.deterministic,
        scripts={p.name: sha(p) for p in scripts},
        files={p.name: sha(p) for p in (path, bundle)},
        scores=scores,
    )
    with (folder / "report.json").open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
    print(path, sha(path))
    print(scores)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--side", type=int, choices=(3, 4), required=True)
    parser.add_argument("--depth", type=int, choices=range(2, 9), default=6)
    parser.add_argument("--steps", type=int, default=28672)
    args = parser.parse_args()
    if args.output.exists() or args.steps < 6:
        parser.error("use a new destination and at least six steps")
    if not torch.cuda.is_available():
        parser.error("training requires CUDA")
    torch.set_num_threads(3)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    validation = bank(args.data, "val", args.side)
    training = bank(args.data, "train", args.side)
    net = fit(training, args.side, args.depth, args.steps)
    scores = evaluate(net, validation)
    save(args.output, net, scores, args.steps)


if __name__ == "__main__":
    main()
