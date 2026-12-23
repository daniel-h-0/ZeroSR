"""A continuous output layer for frozen Grid features. NumPy only, no images downloaded."""
from pathlib import Path
import argparse

import numpy as np

if __package__:
    from . import grid
else:
    import grid

HERE = Path(__file__).resolve().parent
HEADER = HERE / "grid_continuous.h"
TRUNKS = ("Grid15Lite.g15", "Grid15.g15")
SHAPE = (3, 3, 3, 8)  # footprint, y moment, x moment, feature channel


def features(y, trunk):
    return features_from_layers(y, *grid.read(HERE / trunk, 3))


def features_from_layers(y, weights, slopes):
    z = y.astype(np.float32)[..., None]
    for i, (w, slope) in enumerate(zip(weights, slopes)):
        taps = np.lib.stride_tricks.sliding_window_view(
            np.pad(z, ((1, 1), (1, 1), (0, 0)), mode="edge"), (3, 3), axis=(0, 1))
        if i == 0:
            taps = taps - z[..., None, None]
        z = np.einsum("hwiab,oiab->hwo", taps, w, optimize=True)
        z = np.maximum(z, 0) + slope * np.minimum(z, 0)
    return z


def axes(p, size):
    i = np.floor(p).astype(int)
    f = p - i
    indices = (i[:, None] + np.arange(-1, 3)).clip(0, size - 1)
    # The five bilinear fetches of sample_catmull5 in jitter_sr.frag.
    a = -.5 * f * (1-f)**2
    b = 1 + f*f*(1.5*f - 2.5)
    d = -.5 * f*f * (1-f)
    c = 1 - a - b - d
    basis = np.stack([np.stack(((1-f)*f**k, f*(f-1)**k), axis=1) for k in range(3)], axis=1)
    return indices, basis, np.stack((a, b, c, d), axis=1)


def samples(src, x, y):
    ix, bx, wx = axes(x, src.shape[1])
    iy, by, wy = axes(y, src.shape[0])
    taps = src[iy[:, :, None], ix[:, None, :]]
    if src.ndim == 3:
        wx, wy = wx[..., None], wy[..., None]
    def pair(z, w):
        return (z[:, 1]*w[:, 1] + z[:, 2]*w[:, 2]) / (w[:, 1] + w[:, 2])
    top = pair(taps[:, 0], wx)
    bot = pair(taps[:, 3], wx)
    left = pair(taps[:, :, 0], wy)
    right = pair(taps[:, :, 3], wy)
    center = pair(np.stack([pair(row, wx) for row in np.swapaxes(taps, 0, 1)], axis=1), wy)
    five = np.stack((top, bot, left, right, center), axis=1)
    midx = wx[:, 1]+wx[:, 2]
    midy = wy[:, 1]+wy[:, 2]
    w = np.stack((midx*wy[:, 0], midx*wy[:, 3], midy*wx[:, 0], midy*wx[:, 3], midx*midy), axis=1)
    base = ((w * five).sum(axis=1) / w.sum(axis=1)).clip(five.min(axis=1), five.max(axis=1))
    return base, (ix[:, 1:3], iy[:, 1:3], bx, by)


def design(z, coords, qx, qy):
    ix, iy, bx, by = coords
    taps = z[iy[:, :, None], ix[:, None, :]]
    # Separable local moments. The weight of a corner tends to zero when
    # it leaves the footprint. At the next pixel the shared taps coincide.
    patch = np.einsum("nyi,nxj,nijc->nyxc", by, bx, taps, optimize=True)
    scale = np.broadcast_arrays(1., 1.-qx*qx, 1.-qy*qy)
    return (np.stack(scale, axis=-1)[..., None, None, None] * patch[:, None]).reshape(len(ix), -1)


def project(model, qx, qy):
    """Fold the frame's footprint into nine coefficients per input channel."""
    sx, sy = max(.25, qx), max(.25, qy)
    return np.array([1., 1.-sx*sx, 1.-sy*sy]) @ model.reshape(3, -1)


def decode(z, coords, projection):
    """Sparse inference. The training design matrix is only needed when fitting."""
    ix, iy, bx, by = coords
    taps = z[iy[:, :, None], ix[:, None, :]]
    moments = taps @ projection.reshape(9, 8).T
    return np.einsum("nyi,nxj,nijyx->n", by, bx, moments.reshape(len(ix), 2, 2, 3, 3))


def residual(delta):
    """Round the signed luma correction as in the R8 Vulkan surface."""
    return np.rint(delta*127/.46).clip(-128, 127)*(.46/127)


def field(rng):
    # Continuous functions, with both sharp transitions and textured interiors.
    waves = rng.uniform(-1, 1, (8, 4))
    waves[:, :2] *= np.geomspace(.09, 3.8, len(waves))[:, None]
    a, b = rng.uniform(0, 6.28, 2)
    freq = rng.uniform(.15, 1.1)
    width = rng.choice([.04, .2, .5, 1.])
    def signal(x, y):
        light = sum((.05 + .08*abs(v)) * np.sin(u*x + w*y + 6*phi) for u, w, phi, v in waves)
        edge = np.sin(freq*(np.cos(a)*x+np.sin(a)*y)) + .6*np.cos(.27*x+.18*y+b)
        return (.5 + .18*np.tanh(edge/width) + light).clip(0, 1)
    return signal


def integrate(fn, x, y, qx, qy, amount):
    # Pixel centers in source units. Match the sampling regime at both resolutions.
    if amount == 0:
        return fn(x, y)
    offsets = (-amount/3, 0, amount/3)
    return sum(fn(x + u*qx, y + v*qy) for u in offsets for v in offsets) / 9


def fit(count=128):
    rng = np.random.default_rng(984221)
    k = int(np.prod(SHAPE))
    stats = np.zeros((len(TRUNKS), k+1, k+1))
    y, x = np.mgrid[:64, :64]
    for i in range(count):
        scene = field(rng)
        amount = [0., 1., 1., .6][i % 4]
        src = np.round(integrate(scene, x, y, 1., 1., amount)*255) / 255
        xx, yy = rng.uniform(6, 57, (2, 4096))
        qx = rng.uniform(.25, 1., len(xx))
        qy = np.where(rng.random(len(xx)) < .6, qx, rng.uniform(.25, 1., len(xx)))
        target = integrate(scene, xx, yy, qx, qy, amount)
        base, coords = samples(src, xx, yy)
        for n, trunk in enumerate(TRUNKS):
            mat = design(features(src, trunk), coords, qx, qy)
            mat[:, :8] = 0  # Identity at unity scale and integer phase.
            joint = np.column_stack((mat, target-base))
            stats[n] += joint.T @ joint
    # Ridge regression of the last layer only. Keep double precision until export.
    reg = .00000002 * count * 4096
    # Calibrated blend for high-contrast moving strokes, independent of resolution.
    gain = .75
    return gain * np.stack([np.linalg.solve(z[:-1, :-1] + reg*np.eye(k), z[:-1, -1]).reshape(SHAPE)
                     for z in stats]).astype(np.float32)


def header(models):
    if models.shape != (2, *SHAPE) or not np.isfinite(models).all():
        raise ValueError("invalid weights")
    rows = ["/* Generated by neural_upscale/direct15/continuous.py. Lite, then Full. */",
            "#pragma once", "static const float kGridContinuous[2][216] = {"]
    for model in models:
        rows.append("    {")
        for row in model.reshape(-1, 8):
            rows.append("        " + ", ".join(f"{v:.8e}f" for v in row) + ",")
        rows.append("    },")
    return "\n".join([*rows, "};", ""])


def load(path):
    import re
    data = np.array(re.findall(r"(-?\d\.\d+e[+-]\d+)f", Path(path).read_text()), dtype=np.float32)
    return data.reshape(2, *SHAPE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    models = fit()
    args.output.write_text(header(models), encoding="ascii")
    np.testing.assert_array_equal(load(args.output), models)
    print("continuous head", models.shape, "max weight", abs(models).max())
