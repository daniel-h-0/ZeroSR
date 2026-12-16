"""Independent reference and model reader for the eight-channel ZeroSR Grid cores.

Kernels are OIHW in memory and HWIO on disk. Each nonterminal kernel is
followed by eight learned slopes for its negative outputs. The model never
sees a game label, a previous picture or the requested subpixel phase.
"""

from pathlib import Path

import numpy as np

if __package__:
    from .check import cubic
else:
    from check import cubic


def shape(side, depth, index):
    if side not in (3, 4) or not 2 <= depth <= 8 or not 0 <= index < depth:
        raise ValueError("invalid Grid scale or depth")
    last = index == depth - 1
    # Side is the output size of a 2x2 source cell. Only the 3:2 head
    # consumes a whole cell. The 2:1 head emits four phases per pixel.
    span = 4 if last and side == 3 else 3
    outputs = (9 if side == 3 else 4) if last else 8
    return outputs, 8 if index else 1, span, span


def validate(side, layers, slopes):
    depth = len(layers)
    shape(side, depth, 0)
    if len(slopes) != depth - 1:
        raise ValueError("expected one slope vector per hidden layer")
    for i, w in enumerate(layers):
        if w.shape != shape(side, depth, i):
            raise ValueError(f"invalid Grid filter {i}")
    if any(a.shape != (8,) for a in slopes):
        raise ValueError("invalid Grid slope")
    for v in (*layers, *slopes):
        if not np.isfinite(v).all() or np.abs(v).max() > 16:
            raise ValueError("invalid Grid coefficient")
    if np.abs(layers[0].sum(axis=(1, 2, 3), dtype=np.float64)).max() > 1e-5:
        raise ValueError("first Grid filter must reject uniform luma")


def serialize(side, layers, slopes):
    layers = [np.asarray(w, dtype=np.float32) for w in layers]
    slopes = [np.asarray(v, dtype=np.float32) for v in slopes]
    validate(side, layers, slopes)
    version = "ZSG15v1" if side == 3 else "ZSG20v1"
    rows = [f"{version} {len(layers)} 8"]

    def add(vec):
        rows.append(" ".join(format(float(v), ".9g") for v in vec))

    for i, w in enumerate(layers):
        for vec in w.transpose(2, 3, 1, 0).reshape(-1, len(w)):
            add(vec)
        if i < len(slopes):
            add(slopes[i])
    return "\n".join(rows) + "\n"


def read(path, side):
    with Path(path).open(encoding="ascii") as fp:
        version, depth, width = fp.readline().split()
        if version != ("ZSG15v1" if side == 3 else "ZSG20v1") or width != "8":
            raise ValueError("wrong Grid model version, scale or width")
        n = int(depth)
        shape(side, n, 0)
        params = np.array(fp.read().split(), dtype=np.float32)
    layers, slopes = [], []
    for i in range(n):
        outputs, inputs, k, _ = shape(side, n, i)
        size = outputs * inputs * k * k
        w = params[:size].reshape(k, k, inputs, outputs)
        layers.append(w.transpose(3, 2, 0, 1))
        params = params[size:]
        if i < n - 1:
            slopes.append(params[:8])
            params = params[8:]
    if params.size:
        raise ValueError("trailing Grid coefficients")
    validate(side, layers, slopes)
    return layers, slopes


def reference(rgb, side, layers, slopes):
    """Float32 reference on small normalized RGB crops with replicated borders."""
    validate(side, layers, slopes)
    if rgb.ndim != 3 or rgb.shape[-1] != 3 or min(rgb.shape[:2]) < 2:
        raise ValueError("expected a nonempty RGB crop at least two pixels wide and high")
    if side == 3 and (rgb.shape[0] % 2 or rgb.shape[1] % 2):
        raise ValueError("3:2 requires a whole number of source cells")
    src = np.asarray(rgb, dtype=np.float32)
    z = src @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    z = z[..., None]
    for i, w in enumerate(layers):
        stride = 2 if side == 3 and i == len(slopes) else 1
        # Both a 3x3 with stride one and a 4x4 with stride two use a one-pixel halo.
        z = np.pad(z, ((1, 1), (1, 1), (0, 0)), mode="edge")
        taps = np.lib.stride_tricks.sliding_window_view(z, w.shape[-2:], axis=(0, 1))
        z = np.einsum("hwiab,oiab->hwo", taps[::stride, ::stride], w, optimize=True)
        if i < len(slopes):
            z = np.maximum(z, 0) + slopes[i] * np.minimum(z, 0)
    h, w = z.shape[:2]
    phases = 3 if side == 3 else 2
    y = z.reshape(h, w, phases, phases).transpose(0, 2, 1, 3).reshape(h * phases, w * phases, 1)
    return np.clip(cubic(src, side) + y, 0, 1)
