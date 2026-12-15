"""Score independent foreground motion and exposure in a reproducible 720p turn."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

if __package__:
    from . import stack_check as turns
else:
    import stack_check as turns


# See stack_check.geometry. The last two entries give heading and roll in degrees.
CASES = (
    (36, 205, 37, 0), (74, 122, 69, 0), (112, 155, -38, 0), (185, 35, 0, 0),
    (0, 895, 0, 7), (57, 86, 20, 4), (90, 120, 0, 0), (290, 45, 0, 0),
)
# All distances below refer to the 720p camera. Edges land on both raster grids.
BARRIERS = (
    # origin, shape, velocity, eight-bit color
    (154, 66, 112, 160, -28, 26, (12, 23, 35)),
    (720, 400, 216, 114, 44, -14, (245, 239, 167)),
    (446, 270, 70, 64, -18, 22, (176, 45, 122)),
    (290, 286, 10, 400, 6, -4, (15, 12, 7)),
    (350, 286, 4, 400, 6, -4, (15, 12, 7)),
    (1188, 122, 12, 196, -34, 6, (236, 234, 229)),
    (1216, 122, 4, 196, -34, 6, (236, 234, 229)),
    (900, 84, 120, 18, -42, -12, (13, 13, 9)),
)
REGIONS = ("foreground", "first", "second", "third", "rim")


def boxes(frame, scale=1):
    """Five moving frames, then two without the foreground."""
    if 0 <= frame < 5:
        for x, y, w, h, u, v, color in BARRIERS:
            a, b = x + frame*u, y + frame*v
            yield int(a*scale), int(b*scale), int((a+w)*scale), int((b+h)*scale), color


def composite(background, scale):
    """Draw the same opaque rectangles independently on either pixel grid."""
    result = background.copy()
    for frame, image in enumerate(result):
        for left, top, right, bottom, color in boxes(frame, scale):
            image[top:bottom, left:right, :3] = color
    return result


def history_maps(case):
    """Trace output pixel centers along the known background motion, for scoring only."""
    focal, yaw = turns.geometry(*case[:2])
    rotation = turns.step_matrix(yaw, *case[2:])
    y, x = np.ogrid[:1080, :1920]
    x = (x.astype("f")+.5)/1.5 - 640
    y = (y.astype("f")+.5)/1.5 - 360
    for age in (1, 2, 3):
        matrix = np.linalg.matrix_power(rotation, age).astype("f")
        u, v, z = (a*x + b*y + c*focal for a, b, c in matrix)
        ratio = focal / np.maximum(z, .01)
        tx, ty = u*ratio + 640, v*ratio + 360
        inside = (z > 0) & (tx >= .5) & (tx <= 1279.5) & (ty >= .5) & (ty <= 719.5)
        # Clipping keeps the array index valid even for rays we exclude.
        yield np.clip(tx, 0, 1279).astype("i2"), np.clip(ty, 0, 719).astype("i2"), inside


def labels(case):
    """Age of the most recent occlusion, excluding interrupted visibility at the border."""
    result = np.zeros((turns.COUNT, 1080, 1920), "u1")
    old = np.zeros((720, 1280), "u1")
    visible = np.ones((1080, 1920), bool)
    for age, (x, y, inside) in enumerate(history_maps(case), 1):
        visible &= inside
        for t in range(age, turns.COUNT):
            old.fill(0)
            for left, top, right, bottom, _ in boxes(t-age):
                old[top:bottom, left:right] = age+1
            np.copyto(result[t], old[y, x], where=visible & (result[t] == 0))

    # Never score a foreground center as exposed background. Reserve a
    # three-pixel band on each side of its edge, including the thin poles.
    for t, mask in enumerate(result):
        for x, y, right, bottom, _ in boxes(t, 1.5):
            mask[y-3:bottom+3, x-3:right+3] = 5
        for x, y, right, bottom, _ in boxes(t, 1.5):
            mask[y+3:bottom-3, x+3:right-3] = 1
    return result


def score_frame(output, target, mask, clean):
    """Keep exact sums and denominators so startup, warm and empty sets can be separated."""
    result = {}
    for i, key in enumerate(REGIONS, 1):
        select = mask == i
        pred = output[select, :3].astype("i4")
        error = pred - target[select, :3]
        row = dict(pixels=len(pred), rgb_sse=int(np.sum(error*error, dtype="i8")),
                   over16=int(np.count_nonzero(np.any(abs(error) > 16, axis=1))))
        if 2 <= i <= 4:
            # Both renders have the same current background at these sites.
            # Their histories and estimated motion can legitimately differ.
            diff = np.max(abs(pred - clean[select, :3]), axis=1)
            row.update(clean_max_channel_sum=int(diff.sum(dtype="i8")),
                       clean_over16=int(np.count_nonzero(diff > 16)))
        result[key] = row
    return result


def digest(array):
    return hashlib.sha256(array).hexdigest()


def predict(live, source, detail, producer, mode):
    raw = source.tobytes()
    motion = turns.export_motion(producer, raw, mode) if producer else None
    profile = "lines4" + ("-bridge" if producer else "") + ("+" if detail else "")
    rgb = turns.replay(live, raw, motion, profile)
    meta = dict(profile=profile, input_sha256=digest(raw), output_sha256=digest(rgb))
    if motion is not None:
        meta.update(mode=mode, motion_sha256=digest(motion), flags=list(motion[16::turns.RECORD]))
    return rgb, meta


def compare(live, index, *, sharp=True, detail=False, producer=None, mode=None):
    if bool(producer) != (mode is not None):
        raise ValueError("select both producer and mode for shared motion")
    case = CASES[index]
    turn, heading, roll = case[:2], case[2], case[3]
    source = turns.render(turn, sharp, degrees=heading, roll=roll)
    clean, base = predict(live, source, detail, producer, mode)
    output, overlay = predict(live, composite(source, 1), detail, producer, mode)

    # Make the scoring data only after both independent histories have finished.
    gray = turns.render(turn, sharp, reference=True, degrees=heading, roll=roll)
    target = composite(np.broadcast_to(gray, (*gray.shape[:-1], 3)), 1.5)
    mask = labels(case)
    frames = [score_frame(output[i], target[i], mask[i], clean[i]) for i in range(turns.COUNT)]
    return dict(case=index, camera=case, sharp=sharp, clean=base, overlay=overlay,
                target_sha256=digest(target), labels_sha256=digest(mask), frames=frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("live", type=Path)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--case", type=int, choices=range(len(CASES)), default=0)
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--detail", action="store_true")
    parser.add_argument("--smooth", action="store_true")
    parser.add_argument("--producer", help="optional real-pair adapter")
    parser.add_argument("--mode", type=int, choices=turns.MODES)
    parser.add_argument("--wsl", action="store_true", help="run the producer in WSL")
    args = parser.parse_args()
    if bool(args.producer) != (args.mode is not None) or (args.wsl and not args.producer):
        parser.error("select --producer and --mode together, optionally with --wsl")
    command = None
    if args.producer:
        command = ["wsl.exe", "--exec", args.producer] if args.wsl else [args.producer]
    for i in range(len(CASES)) if args.all else (args.case,):
        result = compare(args.live.resolve(), i, sharp=not args.smooth, detail=args.detail,
                         producer=command, mode=args.mode)
        print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
