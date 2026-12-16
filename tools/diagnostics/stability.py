"""Stress the final Lines 4 filter with paired, nearly identical 5 x 5 patches."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

HEIGHT, WIDTH = 1080, 1920
CASES = ("edge", "wire", "parallel", "cross", "broken", "texture", "weak", "color")
PER_CASE = WIDTH * HEIGHT // (50 * len(CASES))
LEVELS = (1, 3, 7, 15, 31, 47)


def patterns(seed):
    """Generate one sheet of synthetic patches, without using the model or references."""
    rng = np.random.default_rng(seed)
    n = PER_CASE
    y, x = np.mgrid[-2:3, -2:3]
    blocks = []

    def uniform(a, b):
        return rng.uniform(a, b, (n, 1, 1))

    for name in CASES:
        # Exact and near symmetry matter. In particular, the structure tensor
        # can be ambiguous for a perfectly clear horizontal or diagonal stroke.
        angle = rng.integers(0, 4, (n, 1, 1)) * (np.pi / 4)
        angle[n // 3 :] += uniform(-0.035, 0.035)[n // 3 :]
        angle[2 * n // 3 :] = uniform(0, np.pi)[2 * n // 3 :]
        c, s = np.cos(angle), np.sin(angle)
        along = c * x + s * y
        across = c * y - s * x - uniform(-0.9, 0.9)
        width = uniform(0.2, 1.2)
        spread = uniform(0.35, 1.35)

        def ink(distance):
            return np.clip(0.5 + (width - abs(distance)) / spread, 0, 1)

        if name == "edge":
            a = np.clip(0.5 + across / spread, 0, 1)
        elif name == "parallel":
            a = ink(abs(across) - uniform(0.65, 1.7))
        elif name == "cross":
            a = np.maximum(ink(across), ink(along - uniform(-0.6, 0.6)))
        elif name == "broken":
            a = ink(across) * np.clip(abs(along) - uniform(-0.3, 0.8), 0, 1)
        elif name == "texture":
            a = rng.uniform(0, 1, (n, 5, 5))
        else:
            a = ink(across)
        if name == "weak":
            # Low axial contrast can conceal strong diagonal support.
            a[:, 2, 2] = 0.05
            a[:, [1, 2, 2, 3], [2, 1, 3, 2]] = rng.uniform(0.034, 0.066, (n, 4))
        a = a[..., None]
        if name == "color":
            colors = rng.integers(12, 244, (n, 3, 1, 1, 3)).astype(float)
            rgb = (1 - a) * colors[:, 0] + a * colors[:, 1]
            rgb += ink(along)[..., None] * (colors[:, 2] - rgb) * 0.67
        else:
            low, high = uniform(8, 92), uniform(154, 248)
            a = np.where(uniform(0, 1)[..., None] > 0.5, a, 1 - a)
            rgb = low[..., None] + a * (high - low)[..., None]
        block = np.empty((n, 5, 5, 4), dtype=np.uint8)
        block[..., :3] = np.rint(rgb)
        block[..., 3] = 16 * rng.integers(8, 15, (n, 1, 1)) + rng.integers(0, 16, (n, 1, 1))
        blocks.append(block)
    return np.concatenate(blocks)


def pack(pairs):
    """Tile horizontally adjacent pairs. No filter footprint can see another tile at its center."""
    if pairs.shape != (PER_CASE * len(CASES), 2, 5, 5, 4) or pairs.dtype != np.uint8:
        raise ValueError("expected a complete sheet of RGBA8 patch pairs")
    grid = pairs.reshape(HEIGHT // 5, WIDTH // 5, 5, 5, 4)
    return grid.transpose(0, 2, 1, 3, 4).reshape(HEIGHT, WIDTH, 4).copy()


def sheet(seed, change):
    original = patterns(seed)
    other = original.copy()
    rng = np.random.default_rng(seed + 1)
    idx = np.arange(len(other))
    # Keep center RGB, alpha, and all but one of the 24 neighbors identical.
    tap = rng.integers(0, 24, len(other))
    tap += tap >= 12
    j, i = divmod(tap, 5)
    sign = 2 * rng.integers(0, 2, len(other)) - 1
    if change == "rgb":
        other[idx, j, i, :3] = other[idx, j, i, :3] + sign[:, None]
    elif change == "green":
        other[idx, j, i, 1] = other[idx, j, i, 1] + sign
    else:
        raise ValueError("expected rgb or green")
    return pack(np.stack((original, other), axis=1))


def corners(seed):
    """Put two equal-length RGB steps next to one center and reduce one by a single code."""
    n = PER_CASE * len(CASES)
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[-2:3, -2:3]
    base = rng.integers(78, 178, (n, 1, 1, 3))
    south = rng.integers(-75, 76, (n, 1, 1, 3))
    south[(south == 0).all(axis=-1), 0] = 1
    east = south[..., [1, 2, 0]] * rng.choice([-1, 1], (n, 1, 1, 3))
    below = (y >= 1) & ((np.arange(n)[:, None, None] < n // 2) | (x < 1))
    right = (x >= 1) & ~below
    original = np.empty((n, 5, 5, 4), dtype=np.uint8)
    original[..., :3] = base + np.where(below[..., None], south, np.where(right[..., None], east, 0))
    # Full confidence with stroke and Detail corrections off isolates color coverage.
    original[..., 3] = 15
    other = original.copy()
    i = np.arange(n)
    channel = abs(south[:, 0, 0]).argmax(axis=1)
    sign = np.sign(south[i, 0, 0, channel])
    other[i, 3, 2, channel] = original[i, 3, 2, channel] - sign
    return pack(np.stack((original, other), axis=1))


def symmetry(seed, transform):
    """Compare the same patch under an exact grid transform or contrast reversal."""
    original = patterns(seed)
    if transform == "invert":
        other = original.copy()
        other[..., :3] = 255 - other[..., :3]
    elif transform == "transpose":
        other = original.transpose(0, 2, 1, 3)
    elif transform == "mirror":
        other = original[:, :, ::-1]
    elif transform == "half-turn":
        other = original[:, ::-1, ::-1]
    else:
        raise ValueError("unknown symmetry")
    return pack(np.stack((original, other), axis=1))


def centers(rgba):
    if rgba.shape != (HEIGHT, WIDTH, 4) or rgba.dtype != np.uint8:
        raise ValueError("expected a full RGBA8 plate")
    return rgba[2::5, 2::5].reshape(-1, 2, 4)


def measure(inputs, output, labels=CASES, *, invert=False):
    a, b = centers(inputs), centers(output)
    if invert:
        # Compare in the first patch's polarity. Keep digests over the
        # original images including alpha, which is never complemented.
        a, b = a.copy(), b.copy()
        for samples in (a, b):
            samples[:, 1, :3] = 255 - samples[:, 1, :3]
    if not np.array_equal(a[:, 0], a[:, 1]):
        raise ValueError("input centers differ")
    if not (output[..., 3] == 255).all():
        raise ValueError("expected opaque output")
    d = np.abs(np.subtract(b[:, 0, :3], b[:, 1, :3], dtype=np.int16)).max(axis=1)
    result = {}
    if not labels or len(d) % len(labels):
        raise ValueError("expected equally sized groups")
    size = len(d) // len(labels)
    for j, name in enumerate((*labels, "all")):
        start = 0 if name == "all" else j * size
        values = d if name == "all" else d[start : start + size]
        index = start + int(values.argmax())
        result[name] = {
            "count": len(values),
            "mean": float(values.mean()),
            "above": {str(k): int((values > k).sum()) for k in LEVELS},
            "peak": int(values.max()),
            "pair": index,
            "input": a[index, 0].tolist(),
            "output": b[index, :, :3].tolist(),
        }
    return result


def render(exe, shaders, inputs, mode, repair):
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / "input.rgba", Path(tmp) / "output.rgba"
        inputs.tofile(src)
        subprocess.run([str(exe.resolve()), str(shaders.resolve()), mode, str(repair), str(src), str(dst)], check=True)
        if dst.stat().st_size != inputs.nbytes:
            raise ValueError("wrong contour output size")
        return np.fromfile(dst, np.uint8).reshape(inputs.shape)


def evaluate(exe, shaders, seed, *, check_symmetry=False):
    def digest(data):
        return hashlib.sha256(data).hexdigest()

    result = {
        "seed": seed,
        "shader": digest((shaders / "Line4HistoryContour.spv").read_bytes()),
        "executable": digest(exe.read_bytes()),
        "tests": {},
    }
    for change in ("green", "rgb"):
        src = sheet(seed, change)
        for mode in ("normal", "detail"):
            for repair in (0, 1):
                out = render(exe, shaders, src, mode, repair)
                row = measure(src, out)
                key = f"{change}-{mode}-{repair}"
                result["tests"][key] = {"src": digest(src), "out": digest(out), "scores": row}
                print(key, row["all"]["peak"], row["all"]["above"], flush=True)
    src = corners(seed)
    out = render(exe, shaders, src, "normal", 0)
    row = measure(src, out, ("south", "east"))
    result["tests"]["corners"] = {"src": digest(src), "out": digest(out), "scores": row}
    print("corners", row["all"]["peak"], row["all"]["above"], flush=True)
    if check_symmetry:
        for kind in ("invert", "transpose", "mirror", "half-turn"):
            src = symmetry(seed, kind)
            out = render(exe, shaders, src, "normal", 1)
            row = measure(src, out, invert=(kind == "invert"))
            result["tests"][kind] = {"src": digest(src), "out": digest(out), "scores": row}
            print(kind, row["all"]["peak"], row["all"]["above"], flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("shaders", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=8431)
    parser.add_argument("--symmetry", action="store_true", help="also check polarity and grid transforms")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("use a fresh output")
    result = evaluate(args.exe, args.shaders, args.seed, check_symmetry=args.symmetry)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
