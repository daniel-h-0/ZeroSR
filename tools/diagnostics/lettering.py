"""Score engine-drawn lettering against an independent render with the same camera.

See LETTERING.md for the paired input format. The upscaler sees only
input.rgba, separately on each run. Masks never depend on a prediction.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np

COUNT = 24
LABELS = ("glide", "reverse", "glide-pair", "reverse-pair")


def hash_raw(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def video(path):
    shape = (COUNT, 1080, 1920, 4)
    if path.stat().st_size != np.prod(shape):
        raise ValueError(f"need 24 full 1080p RGBA8 frames at {path}")
    return np.memmap(path, mode="r", dtype="u1", shape=shape)


def luma(s):
    return 0.2126 * s[..., 0] + 0.7152 * s[..., 1] + 0.0722 * s[..., 2]


# x, y, width, height in logical GUI units. Include a border for halo error.
BOX = {
    "small": (42, 138, 204, 30), "dark": (24, 42, 306, 24),
    "tally": (654, 78, 240, 30), "north": (285, 15, 390, 27),
    "faint": (636, 336, 282, 30), "caption": (354, 444, 366, 42),
}


# The same compass, at the same x, with translucent strokes over scenery.
STREET = (285, 291, 390, 27)


def check_pair(on, off):
    if on.get("labels") not in LABELS or off.get("labels") != "none":
        raise ValueError("expected labelled capture first and clean capture second")
    if on.get("frames") != COUNT or not isinstance(on.get("route"), str) or not on["route"]:
        raise ValueError("missing capture identity")
    if not isinstance(on.get("poses_sha256"), str) or not re.fullmatch(
            r"[a-f0-9]{64}", on.get("poses_sha256", "")):
        raise ValueError("missing capture identity")
    if on.get("msaa", 1) not in (1, 4):
        raise ValueError("unsupported msaa")
    for key in ("route", "frames", "poses_sha256", "msaa"):
        if on.get(key) != off.get(key):
            raise ValueError(f"mismatched {key}")


def expand(mask):
    """Chebyshev radius two, without temporal dilation or wrapping."""
    t, h, w = mask.shape
    z = np.pad(mask, ((0, 0), (2, 2), (2, 2)))
    mid = np.logical_or.reduce([z[:, i:i+h] for i in range(5)])
    return np.logical_or.reduce([mid[:, :, i:i+w] for i in range(5)])


def companion(painted, clean, pattern):
    """Validate the lower glyph locations from the aligned upper reference alone."""
    # The clouds on Squall can hide part of an ivory letter. Use other
    # views of the same stroke, in reference space only. labels.lua moves
    # by integral GUI units. Both scoring targets have two pixels per unit.
    f = np.arange(COUNT)
    if pattern == "glide-pair":
        shift = -3*f
    elif pattern == "reverse-pair":
        shift = (6*(f-3).clip(0, 5) + 9*(f-8).clip(0, 4)
                 - 3*(f-14).clip(0, 3) - 9*(f-17).clip(0, 6))
    else:
        raise ValueError("expected a paired compass pattern")
    mask = np.abs(painted.astype(np.int16) - clean).max(axis=-1) > 2
    offsets = 2*(shift.max() - shift)
    width = mask.shape[2]
    # Pad instead of wrapping edges. A single tick of incidental drift
    # in the upper image cannot create an extra stroke in the lower one.
    votes = np.zeros((mask.shape[1], width + offsets.max()), dtype=np.uint8)
    for start, ink in zip(offsets, mask, strict=True):
        votes[:, start:start+width] += ink
    return np.stack([votes[:, start:start+width] >= 3 for start in offsets])


def masks(label, painted, clean, *, upper=None):
    difference = np.abs(painted.astype(np.int16) - clean).max(axis=-1)
    visible = np.ones(COUNT, dtype=bool)
    if label == "caption":
        visible[8:12] = visible[20:] = False
    ink = difference > 9
    if label == "street":
        # A swinging lamp on Strider can change between the two runs.
        # The capture places the glyphs on exactly the same pixel lattice.
        if upper is None or upper.shape != ink.shape or upper.dtype != np.bool_:
            raise ValueError("expected the matching upper compass mask")
        ink &= upper
    elif upper is not None:
        raise ValueError("only the lower compass uses a companion mask")
    if label in ("dark", "small", "faint"):
        # These three strings never move. A swinging sign in Rush can
        # disagree across captures for a tick even with identical poses.
        # Require persistent support and still check every frame below.
        ink &= ink.sum(axis=0) > COUNT//2
    count = ink.sum(axis=(1, 2))
    if np.any(count[visible] < 30) or np.any(count[~visible]):
        raise ValueError(f"{label} missing or capture drift during a blank interval")
    if np.any(count > ink.shape[1]*ink.shape[2]//2):
        raise ValueError(f"too many changed pixels around {label}")
    if any(edge.any() for edge in (ink[:, :2], ink[:, -2:], ink[:, :, :2], ink[:, :, -2:])):
        raise ValueError(f"clipped ink or unexpected drift on the border of {label}")
    region = expand(ink)
    # A newly uncovered site must have been under real ink one tick ago,
    # and be at least three pixels from every currently visible stroke.
    lost = np.zeros_like(region)
    lost[1:] = ink[:-1] & ~region[1:]
    region[:4] = lost[:4] = False
    return region, lost


def window(label, painted, clean, output, control=None, *, upper=None):
    region, lost = masks(label, painted, clean, upper=upper)
    error = luma(output) - luma(painted)
    jump = np.abs(np.diff(error, axis=0))
    # Only links with two warm endpoints. The support follows the current
    # lettering, so an arriving edge counts even after a complete translation.
    def mae(values, support):
        return float(np.abs(values[support]).mean()) if np.any(support) else None

    row = dict(pixels=int(region.sum()), mae=mae(error, region),
               links=int(region[5:].sum()), jump=mae(jump[4:], region[5:]),
               vacated=int(lost.sum()), vacated_mae=mae(error, lost),
               frame_mae=[mae(e, m) for e, m in zip(error, region, strict=True)])
    if upper is not None:
        raw = np.abs(painted.astype(np.int16) - clean).max(axis=-1) > 9
        row["excluded"] = int((raw & ~upper).sum())
    if control is not None:
        # Differences can include changed camera decisions and incidental
        # capture drift. Compare them with the reference error above.
        delta = np.abs(output.astype(np.int16) - control).max(axis=-1)
        row["vacated_delta"] = mae(delta, lost)
        row["vacated_over20"] = int((delta[lost] > 20).sum())
    return row


def measure(painted, clean, output, control=None, *, pattern=None):
    def crop(box):
        x, y, w, h = box
        return np.s_[:, 2*y:2*(y+h), 2*x:2*(x+w), :3]

    rows = {}
    boxes = {**BOX, "street": STREET} if pattern is not None else BOX
    for tag, box in boxes.items():
        key = crop(box)
        upper = None
        if tag == "street":
            top = crop(BOX["north"])
            upper = companion(painted[top], clean[top], pattern)
        rows[tag] = window(tag, painted[key], clean[key], output[key],
                           None if control is None else control[key], upper=upper)
    # Equal weight per kind of lettering, irrespective of its width.
    means = {field: float(np.mean([row[field] for row in rows.values()]))
             for field in ("mae", "jump")}
    return {"mean": means, "labels": rows}


def input_height(on_bytes, off_bytes):
    sizes = {on_bytes, off_bytes}
    for height in (540, 720):
        if sizes == {COUNT * height * (height*16//9) * 4}:
            return height
    raise ValueError("expected two complete input streams of the same size")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("labelled", type=Path)
    parser.add_argument("clean", type=Path)
    parser.add_argument("output", type=Path, help="labelled 1080p RGBA8 prediction")
    parser.add_argument("--control", type=Path, help="same backend on the clean input")
    parser.add_argument("--reference", choices=("native", "truth"), default="native")
    args = parser.parse_args()
    on, off = [json.loads((d / "capture.json").read_text(encoding="ascii"))
               for d in (args.labelled, args.clean)]
    check_pair(on, off)
    height = input_height(*[(d / "input.rgba").stat().st_size for d in (args.labelled, args.clean)])
    name = args.reference + ".rgba"
    sources = dict(painted=args.labelled / name, clean=args.clean / name, output=args.output)
    if args.control:
        sources["control"] = args.control
    for pred in (args.output, args.control):
        if pred is not None and any(pred.samefile(sources[side]) for side in ("painted", "clean")):
            raise ValueError("prediction must be separate from the reference")
    result = measure(**{k: video(p) for k, p in sources.items()},
                     pattern=on["labels"] if on["labels"].endswith("-pair") else None)
    print(json.dumps(dict(route=on["route"], height=height, pattern=on["labels"], reference=args.reference,
                          sha256={k: hash_raw(p) for k, p in sources.items()}, **result),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
