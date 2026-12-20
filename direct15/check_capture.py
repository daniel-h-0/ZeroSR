"""Compare spatial ZeroSR game dumps to the matching model on the same input.

Run on individual frame pairs from dump_frames=1, with temporal filtering
disabled and grid_strength=1. This measures implementation error. It does
not assume a second exposure of an animated game is ground truth.
"""
import argparse
import re
from pathlib import Path

import numpy as np

if __package__:
    from . import check_continuous as check, continuous_int8 as q8
else:
    import check_continuous as check
    import continuous_int8 as q8

c = check.c


def compare(folder, route, samples=100_000):
    lines = (folder / "meta.txt").read_text().splitlines()
    if len(lines) != 1 or not lines[0].startswith("idx=00 mode=1 locked=0 gside=5 "):
        raise ValueError("expected one spatial continuous Grid dump")
    sizes = re.search(r"in=(\d+)x(\d+) out=(\d+)x(\d+)$", lines[0])
    if not sizes:
        raise ValueError("missing geometry")
    w, h, ow, oh = map(int, sizes.groups())
    src = np.fromfile(folder / "in_00.rgba", np.uint8).reshape(h, w, 4)
    out = np.fromfile(folder / "out_00.rgba", np.uint8).reshape(oh, ow, 4)
    rng = np.random.default_rng(73)
    x, y = rng.integers(0, ow, samples), rng.integers(0, oh, samples)
    xx, yy = (x+.5)*w/ow-.5, (y+.5)*h/oh-.5
    rgb = src[..., :3].astype(np.float32)/255
    base, coords = zip(*(c.samples(rgb[..., i], xx, yy) for i in range(3)))
    base = np.stack(base, axis=1)
    gray = rgb @ np.float32([.2126, .7152, .0722])
    index = {"lite": 0, "full": 1, "npu": 0}[route]
    if route == "npu":
        pack, nodes = q8.calibrate(c.TRUNKS[index])
        raw = q8.encode(np.rint(gray*255).astype(np.uint8), pack, nodes)
        features = pack.real(nodes[-1]["name"], raw)
    else:
        features = c.features(gray, c.TRUNKS[index])
    model = c.load(check.HEADER)[index]
    delta = c.design(features, coords[0], max(.25, w/ow), max(.25, h/oh)) @ model.ravel()
    delta = np.rint(delta*127/.46).clip(-128, 127)*(.46/127)
    expected = np.rint((base + delta[:, None]).clip(0, 1)*255)
    error = abs(out[y, x, :3] - expected)
    return error.mean(), np.percentile(error, 99), error.max()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route", choices=("lite", "full", "npu"))
    parser.add_argument("folders", type=Path, nargs="+")
    args = parser.parse_args()
    for folder in args.folders:
        mean, p99, peak = compare(folder, args.route)
        print(f"{folder.name}: RGB MAE {mean:.3f}, p99 {p99:.0f}, peak {peak:.0f}")
