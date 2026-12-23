"""Export folded, bias-free 3:2 or 2:1 residual kernels."""

import argparse
from pathlib import Path

import numpy as np


def serialize(layers, side=3):
    if side not in (3, 4):
        raise ValueError("invalid output cell")
    if not 2 <= len(layers) <= 8 or layers[0].ndim != 4:
        raise ValueError("invalid depth or kernel rank")
    width = layers[0].shape[0]
    if not 4 <= width <= 32 or width % 4:
        raise ValueError("invalid width")
    magic = "ZSR15v1" if side == 3 else "ZSR20v1"
    rows = [f"{magic} {len(layers)} {width}"]
    for i, kernel in enumerate(layers):
        out = side**2 if i == len(layers) - 1 else width
        inputs = width if i else 4
        if kernel.shape != (out, inputs, 3, 3):
            raise ValueError(f"bad shape at layer {i}")
        w = np.asarray(kernel, dtype=np.float32)
        if not np.isfinite(w).all() or np.abs(w).max() > 16:
            raise ValueError(f"invalid weight at layer {i}")
        if i == 0 and np.abs(w.sum(axis=(1, 2, 3), dtype=np.float64)).max() > 1e-5:
            raise ValueError("first layer must reject uniform luma")
        # PyTorch stores OIHW. Put adjacent output channels on one line.
        for vector in w.transpose(2, 3, 1, 0).reshape(-1, out):
            rows.append(" ".join(format(float(x), ".9g") for x in vector))
    return "\n".join(rows) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    with np.load(args.checkpoint, allow_pickle=False) as bundle:
        side = 4 if args.model.suffix == ".z20" else 3
        text = serialize([bundle[f"w{i}"] for i in range(len(bundle.files))], side)
    with args.model.open("x", encoding="ascii", newline="\n") as stream:
        stream.write(text)
