"""Recompute the offline viewer's native-reference scores from the shipped pixels."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

if __package__:
    from . import lettering
else:
    import lettering


def unpack(pixels, width, height):
    """Each lossless sheet holds 24 frames in six rows of four."""
    if pixels.shape != (6 * height, 4 * width, 3):
        raise ValueError("sheet dimensions do not match the text region")
    grid = pixels.reshape(6, height, 4, width, 3)
    return grid.transpose(0, 2, 1, 3, 4).reshape(24, height, width, 3)


def check(folder, compass=False):
    results = json.loads((folder / "measurements.json").read_text(encoding="utf-8"))
    checked = set()
    for sample in results["crops"]:
        route, label = sample["route"], sample["label"]
        x, y, width, height = (2 * v for v in lettering.BOX[label])
        if sample["region"] != [x, y, width, height]:
            raise ValueError("wrong crop coordinates")
        arrays = []
        if compass:
            height_key = str(sample["height"])
            if height_key not in ("540", "720") or label != "north":
                raise ValueError("invalid compass sample")
            variants = ("before", "after")
            names = [f"{route}-{height_key}-{v}-{i}.png" for v in variants for i in range(2)]
            names.extend([f"{route}-native.png", f"{route}-clean.png"])
        else:
            variants = ("dx540", "dx720")
            order = ["on540", "off540", "on720", "off720", "native", "clean"]
            names = [f"{route}-{label}-{k}.png" for k in order]
        if sample["files"] != names:
            raise ValueError("wrong sheet order")
        for name in sample["files"]:
            path = folder / name
            if path.name != name or name in checked or lettering.hash_raw(path) != results["png_sha256"][name]:
                raise ValueError(f"unexpected sheet or hash mismatch for {name}")
            checked.add(name)
            with Image.open(path) as image:
                if image.mode != "RGB":
                    raise ValueError(f"expected RGB in {name}")
                arrays.append(unpack(np.asarray(image), width, height))
        for idx, key in enumerate(variants):
            actual = lettering.window(label, *arrays[4:], *arrays[2*idx:2*idx+2])
            if compass:
                expected = results["runs"][route][height_key][key]["native"][label]
            else:
                expected = results["runs"][route][key]["native"]["labels"][label]
            if actual.keys() != expected.keys():
                raise ValueError("incomplete result")
            for field, value in actual.items():
                # Floating-point summation order may differ across NumPy builds.
                a = np.asarray(value, dtype=float)
                b = np.asarray(expected[field], dtype=float)
                if a.shape != b.shape or not np.allclose(a, b, rtol=0, atol=1e-8, equal_nan=True):
                    raise ValueError(f"mismatch in {route} {key} {label} {field}")
    if not checked or checked != set(results["png_sha256"]):
        raise ValueError("missing or extra sheets")
    return len(checked), len(results["crops"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compass", action="store_true", help="check the Lines 4 sliding text comparison")
    args = parser.parse_args()
    group = "compass" if args.compass else "lettering"
    root = Path(__file__).resolve().parents[2] / "docs/progress" / group
    sheets, cases = check(root, args.compass)
    print(f"Verified {sheets} sheets and {cases} paired text regions in {group}.")
