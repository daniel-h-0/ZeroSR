"""Calibrate either direct residual core for the workspace's 8-bit QNN plan.

The generated stripes and edges are the only calibration input. The
CPU reference rounds to nearest after each convolution. Device arithmetic
and clipping are measured separately.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import cnn_npu as sim
from networks.check import read

RADIUS = 0.46
# Chosen from high-contrast and softened synthetic patterns for each network.
POWER = {9: 0.75, 16: 0.86}


def charts():
    """Synthetic ramps, step edges, thin lines, grids and broadband detail."""
    y, x = np.mgrid[:96, :96]
    rng = np.random.default_rng(1)
    fields = [np.full_like(x, a) for a in (37, 73, 172, 255)]
    fields += [(((x + y) % p) < p // 2) * 255 for p in (2, 3, 4, 6, 8)]
    fields += [
        (y > 48) * 255,
        ((x // 8 + y // 8) % 2 * 255),
        (x > 48) * 255,
        (x > 48 + y * 0.25) * 255,
        (x == 48) * 255,
        (x + y == 65) * 255,
        (x % 5 == 0) * 255,
    ]
    fields += [np.clip(rng.normal(127.5, s, size=x.shape), 0, 255) for s in (14, 32, 64, 96, 128)]
    yield np.array(fields, np.uint8)
    y, x = np.mgrid[:48, :48]
    angles = [(1, 0), (0, 1), (2, -1), (1, 1), (1, -1), (-1, 2), (1, 3), (2, 3)]
    steps = [(1, 2, 49), (2, 1, 46), (2, -1, 29), (1, -2, -20), (0, 1, 24), (1, 0, 23)]
    fields = [
        ((a * x + b * y) % p * 2 < p) * 255 for a, b in angles for p in (2, 3, 4, 5, 6, 7, 8, 10, 12, 16)
    ]
    fields += [(a * x + b * y > c) * 255 for a, b, c in steps]
    fields += [((x // k + y // k) % 2) * 255 for k in (2, 3, 4, 5, 7, 8, 12, 16)]
    fields += [np.random.default_rng(i).integers(0, 2, x.shape) * 255 for i in range(410, 422)]
    yield np.array(fields, np.uint8)


def kernels(path):
    side = {".z15": 3, ".z20": 4}.get(path.suffix)
    if side is None:
        raise ValueError("expected a .z15 or .z20 model")
    return [w.transpose(2, 3, 1, 0).copy() for w in read(path, side)]


def fold(y):
    """NHW luma to four channels per 2x2 cell, upper left first."""
    if y.ndim != 3 or min(y.shape) < 1 or y.shape[1] % 2 or y.shape[2] % 2 or y.dtype != np.uint8:
        raise ValueError("expected a batch of even-sized 8-bit luma images")
    n, h, w = y.shape
    return y.reshape(n, h // 2, 2, w // 2, 2).transpose(0, 1, 3, 2, 4).reshape(n, h // 2, w // 2, 4)


def unfold(y):
    if y.ndim != 4 or y.shape[-1] not in (9, 16):
        raise ValueError("expected nine or sixteen correction phases")
    n, h, w, c = y.shape
    side = 3 if c == 9 else 4
    cells = y.reshape(n, h, w, side, side).transpose(0, 1, 3, 2, 4)
    return cells.reshape(n, h * side, w * side)


def convolution(x, k, padding="edge"):
    n, h, w, c = x.shape
    t = np.pad(x, ((0, 0), (1, 1), (1, 1), (0, 0)), mode=padding)
    y = np.zeros((n, h, w, k.shape[-1]), np.float32)
    for j, i in np.ndindex(3, 3):
        y += (t[:, j : j + h, i : i + w].reshape(-1, c) @ k[j, i]).reshape(y.shape)
    return y


def floating(low, layers, peaks=None):
    x = fold(low).astype(np.float32) * (1.0 / 255)
    for i, k in enumerate(layers):
        x = convolution(x, k)
        if i + 1 < len(layers):
            np.maximum(x, 0, out=x)
        if peaks is not None:
            maxima = np.max(np.abs(x), axis=(0, 1, 2))
            np.maximum(maxima, peaks[i], out=peaks[i])
    return unfold(x)


def zero_sum(kernel, v, scale):
    """Project all 36 taps together for each first-layer output.

    A uniform field illuminates all four input phases equally. Rounding
    their sums independently would allow a flat patch to turn into a grid.
    Adjust the taps with the smallest squared rounding cost first.
    """
    z = v.reshape(-1, v.shape[-1]).copy()
    err = z - kernel.reshape(z.shape) / scale
    for c, d in enumerate(z.sum(axis=0)):
        if d == 0:
            continue
        sign = np.sign(d)
        order = np.argsort(-sign * err[:, c], kind="stable")
        order = order[sign * z[order, c] > -127]
        if abs(d) > len(order):
            raise ValueError("DC projection failed")
        z[order[: abs(d)], c] -= sign
    if z.sum(axis=0).any() or np.max(np.abs(z)) > 127:
        raise ValueError("invalid projected filter")
    return z.reshape(v.shape)


def calibrate(layers):
    power = POWER[layers[-1].shape[-1]]
    peaks = [np.zeros(k.shape[-1], np.float64) for k in layers]
    for batch in charts():
        floating(batch, layers, peaks)
    q = sim.Q8()
    nodes = []
    previous = 1.0
    last = sim.IN
    for i, (k, top) in enumerate(zip(layers, peaks, strict=True)):
        final = i + 1 == len(layers)
        name = f"y{i + 1}"
        width = k.shape[-1]
        if not np.isfinite(top).all() or top.max() <= 0:
            raise ValueError("missing signal in calibration")
        if final:
            scale = np.ones(width)
            q.enc[name] = (RADIUS / 127, -128)
        else:
            # Divide this channel by a positive constant and multiply
            # the next layer's weights by it. ReLU commutes with this.
            scale = np.maximum(0.001, top / top.max()) ** power
            q.enc[name] = (float(top.max() / 255), 0)
        kernel = (k * previous / scale).astype(np.float32)
        step = np.max(np.abs(kernel), axis=(0, 1, 2)) / 127
        if not np.isfinite(step).all() or step.min() <= 0:
            raise ValueError("degenerate channel")
        v = np.rint(kernel / step).astype(np.int32)
        q.v[name] = zero_sum(kernel, v, step) if i == 0 else v
        q.ws[name] = step
        q.bias[name] = np.zeros(width, np.int64)
        q.cin[name] = kernel.shape[2]
        q.k[name] = 3
        nodes.append({"kind": "conv", "name": name, "src": last, "cout": width, "k": 3})
        last = name
        previous = scale[None, None, :, None]
    return q, nodes


def infer(cells, q, nodes, padding="edge"):
    """Reference for the generated, bias-free plan. NHWC bytes in and out."""
    if cells.ndim != 4 or cells.shape[-1] != 4 or cells.dtype != np.uint8:
        raise ValueError("expected four input channels per cell")
    x = cells.astype(np.float32)
    for op in nodes:
        name = op["name"]
        si, oi = q.enc[op["src"]]
        so, oo = q.enc[name]
        # At width 16 each accumulator is bounded by 144*255*127,
        # so FP32 represents every intermediate integer exactly.
        if q.bias[name].any() or op["kind"] != "conv" or q.cin[name] > 32:
            raise ValueError("expected a bias-free direct plan")
        x = convolution(x + oi, q.v[name].astype(np.float32), padding)
        x = (np.rint(x * (q.ws[name] * (si / so))) - oo).clip(0, 255)
    return x.astype(np.uint8)


def residual(raw, q, nodes):
    return unfold(q.real(nodes[-1]["name"], raw))


def convert(model, dest):
    layers = kernels(model)
    q, nodes = calibrate(layers)
    last = nodes[-1]["name"]
    lines = sim.plan_lines(nodes)
    dest.mkdir(parents=True, exist_ok=False)
    for file, outputs in [("plan.txt", [last]), ("plan_all.txt", [n["name"] for n in nodes])]:
        text = "\n".join(lines + [f"out {name}" for name in outputs]) + "\n"
        (dest / file).write_text(text, encoding="ascii", newline="\n")
    text = q.text(model.stem, nodes, last).splitlines()
    phases = layers[-1].shape[-1]
    side = 3 if phases == 9 else 4
    text[0] = f"# ZeroSR{side * 5} residuals generated by networks/quantize.py"
    quant = dest / "quant.txt"
    quant.write_text("\n".join(text) + "\n", encoding="ascii", newline="\n")
    packed, parsed = sim.Q8.read(quant, dest / "plan.txt")
    if parsed != nodes or packed.enc != q.enc:
        raise ValueError("plan did not round-trip")
    for name, kernel in q.v.items():
        if not np.array_equal(kernel, packed.v[name]) or not np.array_equal(q.ws[name], packed.ws[name]):
            raise ValueError(f"filter {name} did not round-trip")
    meta = {
        "model_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
        "quant_sha256": hashlib.sha256(quant.read_bytes()).hexdigest(),
        "input": [1, 1080 // side, 1920 // side, 4],
        "output": [1, 1080 // side, 1920 // side, phases],
        "name": last,
        "border": "edge",
        "output_scale": q.enc[last][0],
        "output_offset": q.enc[last][1],
    }
    (dest / "model.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="ascii", newline="\n")
    (dest / "NOTICE.txt").write_bytes((HERE / "NOTICE.txt").read_bytes())
    return meta


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--height", type=int, default=720, choices=(540, 720), help="source height")
    args = cli.parse_args()
    model = "ZeroSR15.z15" if args.height == 720 else "ZeroSR20.z20"
    print(json.dumps(convert(HERE / model, args.out), indent=2))
