"""Check ZeroSR15 and ZeroSR20 against independent CPU convolution and interpolation.

Run with the path to the built live.exe. Optionally supply a .z15 or .z20
to compare its output too. Temporary input and predictions stay local.
No images or training frameworks are needed.
"""

import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np


def read(path, side=3):
    with path.open(encoding="ascii") as fp:
        magic, depth, width = fp.readline().split()
        if side not in (3, 4) or magic != ("ZSR15v1" if side == 3 else "ZSR20v1"):
            raise ValueError("wrong model version")
        n, w = int(depth), int(width)
        if not 2 <= n <= 8 or not 4 <= w <= 32 or w % 4:
            raise ValueError("bad dimensions")
        params = np.array(fp.read().split(), dtype="f")
    if not np.isfinite(params).all() or np.abs(params).max() > 16:
        raise ValueError("invalid coefficients")
    layers = []
    for i in range(n):
        shape = (3, 3, w if i else 4, side**2 if i == n - 1 else w)
        count = int(np.prod(shape))
        layers.append(params[:count].reshape(shape).transpose(3, 2, 0, 1))
        params = params[count:]
    if params.size:
        raise ValueError("extra coefficients")
    if np.abs(layers[0].sum(axis=(1, 2, 3), dtype=np.float64)).max() > 1e-5:
        raise ValueError("bad DC response")
    return layers


def kernel(x):
    x = np.abs(x)
    return np.where(
        x < 1, (1.5 * x - 2.5) * x * x + 1, np.where(x < 2, ((-0.5 * x + 2.5) * x - 4) * x + 2, 0.0)
    )


def cubic(rgb, side=3):
    h, w = rgb.shape[:2]

    def axis(n):
        y = (np.arange(n * side // 2) + 0.5) * 2.0 / side - 0.5
        idx = np.arange(n)
        a = kernel(y[:, None] - idx)
        for i, j in [(-1, 0), (-2, 0), (n, n - 1), (n + 1, n - 1)]:
            a[:, j] += kernel(y - i)
        assert abs(a.sum(1) - 1).max() < 1e-5
        return a.astype("f")

    return np.einsum("ij,jkc,mk->imc", axis(h), rgb, axis(w), optimize=True)


def reference(rgb, ws, *, interpolate=cubic):
    h, w = rgb.shape[:2]
    luma = np.round(rgb @ np.array([0.2126, 0.7152, 0.0722], "f") * 255) / 255
    s = luma.reshape(h // 2, 2, w // 2, 2).transpose(0, 2, 1, 3).reshape(h // 2, w // 2, 4)
    for i, k in enumerate(ws):
        u = np.pad(s, [(1, 1), (1, 1), (0, 0)], mode="edge")
        p = np.lib.stride_tricks.sliding_window_view(u, (3, 3), axis=(0, 1))
        s = np.einsum("hwiab,oiab->hwo", p, k, optimize=True)
        if i + 1 < len(ws):
            s = s.clip(0)
    side = {9: 3, 16: 4}[s.shape[-1]]
    r = s.reshape(h // 2, w // 2, side, side).transpose(0, 2, 1, 3).reshape(h * side // 2, w * side // 2)
    return (interpolate(rgb, side) + r[:, :, None]).clip(0, 1)


def patterns(side=3):
    h, w = {3: (720, 1280), 4: (540, 960)}[side]
    rng = np.random.default_rng(10)
    y, x = np.mgrid[:h, :w]
    frames = np.zeros((8, h, w, 4), "u1")
    frames[:4, :, :, :3] = np.array([[0, 0, 0], [255] * 3, [53, 142, 217], [72] * 3])[:, None, None, :]
    frames[4, :, :, :3] = rng.integers(0, 256, (h, w, 3))
    frames[5, :, :, :3] = rng.integers(0, 256, (h, w, 1))
    frames[6, :, :, :3] = ((x + y) % 2 * 255)[:, :, None]
    frames[7, :, :, :3] = np.stack((y % 256, x % 256, ((x - 2 * y) % 39 > 18) * 255), -1)
    frames[:, :, :, 3] = 255
    return frames


def zero_correction(side, *, width=4):
    """Two zero layers expose only the runtime's RGB interpolation."""
    if side not in (3, 4):
        raise ValueError("bad cell side")
    magic = "ZSR15v1" if side == 3 else "ZSR20v1"
    count = 9 * width * (4 + side**2)
    return f"{magic} 2 {width}\n" + "0 " * (count - 1) + "0\n"


def test(exe, path, side=3, candidate=None):
    frames = patterns(side)
    frames.tofile(path / "input.rgba")
    model = "ZeroSR15.z15" if side == 3 else "ZeroSR20.z20"
    trial = path / "cores" / ("filter" + Path(model).suffix)
    trial.parent.mkdir()
    trial.write_text(zero_correction(side), encoding="ascii")
    files = [exe.with_name(model), trial]
    if candidate is not None:
        read(candidate, side)
        extra = trial.with_name("candidate" + trial.suffix)
        extra.write_bytes(candidate.read_bytes())
        files.append(extra)
    subprocess.run([exe, "--sr-lab", path, str(frames.shape[1]), "spatial", *(f.name for f in files)], check=True)
    for file in files:
        print(file.name)
        target = path / "spatial" / file.with_suffix(".rgba").name
        yy = np.fromfile(target, dtype="u1").reshape(8, 1080, 1920, 4)
        verify(frames, yy, read(file, side))


def verify(xx, yy, weights, *, interpolate=cubic):
    side = {9: 3, 16: 4}[weights[-1].shape[0]]
    verify_crops(xx, yy, side, len(weights), lambda crop: reference(crop, weights, interpolate=interpolate))


def verify_crops(xx, yy, side, depth, predict):
    if np.any(yy[..., 3] != 255) or not np.all(yy[:4, :, :, :3] == xx[:4, :1, :1, :3]):
        raise AssertionError("flat color or alpha mismatch")
    margin = side * (depth + 1)
    end_y, end_x = xx.shape[1] - 96, xx.shape[2] - 96
    for i in (4, 5, 6, 7):
        sums = []
        for y, x in [(0, 0), (0, end_x), (end_y, 0), (end_y, end_x), (120, 440)]:
            p = predict(xx[i, y : y + 96, x : x + 96, :3].astype("f") / 255)
            ys, xs = y * side // 2, x * side // 2
            u = yy[i, ys : ys + 48 * side, xs : xs + 48 * side, :3]
            valid = (
                slice(0 if y == 0 else margin, None if y == end_y else -margin),
                slice(0 if x == 0 else margin, None if x == end_x else -margin),
            )
            err = abs(np.round(p * 255) - u)[valid]
            sums.append((err.mean(), np.quantile(err, 0.999), err.max()))
        mean, p999, worst = np.max(sums, axis=0)
        print(i, "worst crop mean, p99.9, max", mean, p999, worst)
        # Small rounding differences are expected from hardware texture interpolation.
        if mean > 0.55 or p999 > 2 or worst > 4:
            raise AssertionError("direct reconstruction mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--model", type=Path, help="also verify a local spatial fit at its declared scale")
    args = parser.parse_args()
    if args.model is not None and args.model.suffix not in (".z15", ".z20"):
        parser.error("expected a .z15 or .z20 model")
    for side, extension in ((3, ".z15"), (4, ".z20")):
        candidate = args.model if args.model is not None and args.model.suffix == extension else None
        with tempfile.TemporaryDirectory() as tmp:
            test(args.executable.resolve(), Path(tmp), side, candidate)
