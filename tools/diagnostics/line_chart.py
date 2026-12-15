"""Pure post line diagnostic. No geometry or target data is sent to the runner."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

if __package__:
    from .stack_check import step_matrix
else:
    from stack_check import step_matrix

COUNT = 12
FOCAL = 1050.0
PITCH = 112
KINDS = ("wire", "pair", "break", "dash")
WIDTHS = np.array([0.72, 1.12, 1.65, 2.35], dtype=np.float32)
SEPARATION = np.array([1.10, 1.80, 2.80, 4.80], dtype=np.float32)
STEPS = {"pan": (16.7, -24.0, 0.0), "bank": (33.3, 19.0, 2.12), "quick": (75.6, -13.0, -0.7)}
PAPER = np.array([[206, 219, 237], [29, 34, 46], [198, 156, 121], [61, 57, 66]], dtype="f")
INK = np.array([[39, 34, 33], [237, 217, 172], [32, 41, 50], [160, 195, 223]], dtype="f")
LUMA = np.array([0.2126, 0.7152, 0.0722], dtype="f")


def camera(name, frame):
    if not 0 <= frame < COUNT:
        raise ValueError("frame outside the chart")
    dx, angle, roll = STEPS[name]
    turn = step_matrix(math.atan(dx / FOCAL), angle, roll)
    return np.linalg.matrix_power(turn, frame - COUNT // 2)


def plane(x, y, m):
    a, b, c, d, e, f, g, h, i = m.ravel()
    z = (g * x + h * y) / FOCAL + i
    return ((a * x + b * y + c * FOCAL) / z, (d * x + e * y + f * FOCAL) / z)


def panel(i, j):
    # All four classes occur in each 2x2 group. Different formulas vary
    # direction, spacing, width and contrast. Angles include near-axis cases.
    kind = (i + 2 * j) % 4
    angle = np.deg2rad((37 * i + 31 * j + 13 * i * j + 7) % 180).astype("f")
    width = WIDTHS[(i // 4 + 3 * j + j // 4) % 4]
    gap = SEPARATION[(i // 2 + j // 2 + 2 * i) % 4]
    color = (i // 2 - j + 3 * (j // 2) + i * j) % 4
    return kind, np.cos(angle), np.sin(angle), width, gap, color


def coords(x, y, ax, ay):
    return x * ax + y * ay, y * ax - x * ay


def stroke(u, v, kind, width, gap):
    d = np.where(kind == 1, abs(abs(v) - 0.5 * (gap + width)), abs(v))
    hole = ((kind == 2) & (abs(u) < gap)) | ((kind == 3) & (abs(u % 10.0 - 5.0) < gap * 0.7))
    return (abs(u) < 36.0) & (d < 0.5 * width) & ~hole


def render(name, frame, height, samples):
    """Direct views of a chart under perspective rotation.

    samples is per axis. Integrate the line color independently at the
    destination footprint. The smooth paper and light pattern use center
    samples and stay constant underneath each mark and its measured border.
    """
    if height not in (540, 720, 1080) or samples not in ((1, 2, 4, 8) if height == 1080 else (1, 2)):
        raise ValueError("invalid render settings")
    scale = 1080 / height
    width = height * 16 // 9
    m = camera(name, frame).astype("f")
    dx = (np.arange(width, dtype="f") + 0.5) * scale - 960
    dy = (np.arange(height, dtype="f")[:, None] + 0.5) * scale - 540
    x, y = plane(dx, dy, m)
    i = np.floor(x / PITCH).astype("i")
    j = np.floor(y / PITCH).astype("i")
    cx, cy = (i + 0.5).astype("f") * PITCH, (j + 0.5).astype("f") * PITCH
    k, ax, ay, w, g, h = panel(i, j)
    u, v = coords(x - cx, y - cy, ax, ay)
    # Add registration detail away from the measured line. All dimensions
    # are in the central 1080p view.
    grain = (
        18 * np.sin(0.154 * x + 0.079 * y)
        + 12 * np.cos(0.054 * x - 0.22 * y)
        + 15 * np.sin(0.34 * x - 0.314 * y)
    )
    bg = np.clip(np.maximum((abs(v) - 12) / 15.0, (abs(u) - 42) / 10.0), 0.0, 1.0) * grain
    color = PAPER[h] + bg[..., None]
    if samples == 1:
        use = stroke(u, v, k, w, g)
        color[use] = INK[h[use]]
    else:
        # Restrict supersampling to a conservative box. For the camera
        # paths here, even the nearest corner moves < 6 chart pixels.
        r, c = np.nonzero((abs(u) < 43.0) & (abs(v) < 12.0))
        p = r, c
        count = np.zeros(len(r), "u1")
        action = tuple(a[p] for a in (cx, cy, ax, ay, k, w, g))
        xx, yy, bx, by, kind, ww, gg = action
        tx, ty = dx[c], dy[r, 0]
        offsets = ((np.arange(samples, dtype="f") + 0.5) / samples - 0.5) * scale
        for offy in offsets:
            for offx in offsets:
                a, b = plane(tx + offx, ty + offy, m)
                q, t = coords(a - xx, b - yy, bx, by)
                count += stroke(q, t, kind, ww, gg)
        color[p] += (count[:, None].astype("f") / samples**2) * (INK[h[p]] - PAPER[h[p]])
    rgb = np.full((height, width, 4), 255, "u1")
    rgb[:, :, :3] = np.clip(np.rint(color), 0, 255)
    return rgb


def sections(name, first=4):
    """Return labeled cross sections in chart coordinates.

    Sample along the screen axis closest to the line normal. Round the
    center once and sample integer sites to avoid extra filtering. The
    same panel and longitudinal offset identify a section in every frame.
    """
    if not 0 <= first < COUNT - 1:
        raise ValueError("need at least two scored frames")
    ii, jj = np.meshgrid(np.arange(-9, 9), np.arange(-5, 5))
    i, j = np.repeat(ii.ravel(), 31), np.repeat(jj.ravel(), 31)
    s = np.tile(np.arange(-30, 31, 2), ii.size)
    cx, cy = (i + 0.5) * PITCH, (j + 0.5) * PITCH
    k, ax, ay, w, g, h = panel(i, j)
    axis = np.arange(-8, 9)
    paper = np.sum(PAPER[h] * LUMA, axis=1)
    change = np.sum((INK[h] - PAPER[h]) * LUMA, axis=1)
    poses = []
    for frame in range(first, COUNT):
        m = camera(name, frame)
        tx, ty = plane(cx + s * ax, cy + s * ay, m.T)
        ux, uy = plane(cx + (s + 1) * ax, cy + (s + 1) * ay, m.T)
        vertical = abs(ux - tx) < abs(uy - ty)
        x = np.floor(tx[:, None] + 960).astype("i") + axis * vertical[:, None]
        y = np.floor(ty[:, None] + 540).astype("i") + axis * ~vertical[:, None]
        a, b = plane(x - 959.5, y - 539.5, m)
        u, v = coords(a - cx[:, None], b - cy[:, None], ax[:, None], ay[:, None])
        good = ((x >= 4) & (x < 1916) & (y >= 4) & (y < 1076)).all(1) & (abs(v).min(1) < 1.0)
        # Keep the whole 5-pixel envelope in the same panel. The center
        # sample may be offset from the desired position along the stroke.
        good &= (v.min(1) < -4.5) & (v.max(1) > 4.5) & (np.abs(u) < 42).all(1)
        mask = abs(v) <= 5.0
        normal = np.abs(v[:, 1] - v[:, 0])
        poses.append((x, y, good, mask, v / normal[:, None], v))
    return dict(
        kind=k, width=w, gap=g, color=h, along=s, poses=poses, paper=paper, change=change, first=first
    )


def trace(clip, chart):
    if clip.shape != (COUNT, 1080, 1920, 4) or clip.dtype != np.uint8 or not np.all(clip[..., 3] == 255):
        raise ValueError("expected 12 complete opaque RGBA8 frames at 1080p")
    z = []
    for t, (x, y, _, _, _, _) in enumerate(chart["poses"], chart["first"]):
        taps = clip[t, y.clip(0, 1079), x.clip(0, 1919), :3]
        luma = np.sum(taps * LUMA, -1)
        ink = (luma - chart["paper"][:, None]) / chart["change"][:, None]
        z.append(ink)
    return np.array(z)


def score(chart, ref, pred):
    valid, mask, pos, v = [np.stack([r[i] for r in chart["poses"]]) for i in (2, 3, 4, 5)]
    if pred.shape != pos.shape or ref.shape != pos.shape or not np.isfinite([pred, ref]).all():
        raise ValueError("expected finite labeled traces")

    def cross(a):
        shade = np.maximum(a - 0.02, 0) * mask
        mass = shade.sum(2)
        location = np.sum(shade * pos, 2) / np.maximum(0.05, mass)
        return (a * mask).max(2), mass, location

    target, tm, tc = cross(ref)
    peak, pm, pc = cross(pred)
    err = pc - tc
    level = pm / np.maximum(tm, 0.15)
    x = chart["width"]
    d = chart["kind"]
    result = {}

    def rms(a):
        return float(np.sqrt(np.mean(a * a))) if a.size else None

    for label, region in [
        ("all", True),
        ("fine", x < 1.5),
        ("bold", x > 1.5),
        ("dark", chart["change"] < 0),
        ("light", chart["change"] > 0),
    ]:
        solid = (d == 0) & valid & region & (target > 0.36)
        cut = ((d == 2) | (d == 3)) & valid & region & (target < 0.05)
        # A real opening must be visible in the reference. At a paired
        # line, test the valley over a two-unit band around the center.
        near = abs(v) < 1.0
        gap = np.min(np.where(near, ref, 2.0), 2)
        pair = (d == 1) & valid & region & (gap < 0.16) & (target > 0.52)
        valley = np.min(np.where(near, pred, 2.0), 2)
        # Missing material has no meaningful centroid. Keep the misses
        # in the contrast, area and flicker counts and give center coverage.
        present = solid & (pm >= 0.10 * tm)
        visible = solid[1:] & solid[:-1]
        both = present[1:] & present[:-1]
        if not solid.any() or not pair.any() or not cut.any():
            raise ValueError(label)
        subset = (valid & region)[..., None] & mask
        result[label] = dict(
            samples=int(solid.sum()),
            pairs=int(pair.sum()),
            breaks=int(cut.sum()),
            valid=int(visible.sum()),
            mae=float(abs(ref - pred)[subset].mean()),
            wire=float(abs(ref - pred)[subset & (d == 0)[None, :, None]].mean()),
            weak=float(np.mean(peak[solid] < 0.5 * target[solid]) * 100),
            strength=float(np.mean(peak[solid] / target[solid])),
            center_count=int(present.sum()),
            motion_count=int(both.sum()),
            centroid=rms(err[present]),
            motion=rms(np.diff(err, axis=0)[both]),
            area=float(level[solid].mean()),
            flicker=rms(np.diff(level, axis=0)[visible]),
            filled=float(np.mean(peak[cut] - target[cut] > 0.33) * 100),
            spill=float(np.mean(np.maximum(0.0, peak[cut] - target[cut]))),
            joined=float(np.mean(valley[pair] - gap[pair] > 0.33) * 100),
            valley=float(np.mean(np.maximum(0.0, valley[pair] - gap[pair]))),
        )
    return result


def source(name, height, samples):
    if height not in (540, 720) or samples not in (1, 2):
        raise ValueError("use 540p or 720p and 1 or 2 samples per axis")
    for t in range(COUNT):
        yield render(name, t, height, samples)


def check_input(path, frames):
    """Require the same frames, order and sampling for all replays."""
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for i, image in enumerate(frames):
            buf = handle.read(image.nbytes)
            if buf != image.tobytes():
                raise ValueError(f"chart mismatch on frame {i}")
            h.update(buf)
        if handle.read(1):
            raise ValueError("extra input bytes")
    return h.hexdigest()


def prediction(path):
    shape = (COUNT, 1080, 1920, 4)
    if path.stat().st_size != np.prod(shape):
        raise ValueError(f"expected {COUNT} 1080p RGBA8 frames at {path}")
    arr = np.fromfile(path, dtype=np.uint8).reshape(shape)
    return arr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["render", "score"])
    parser.add_argument("view", choices=STEPS)
    parser.add_argument("height", type=int, choices=[540, 720])
    parser.add_argument("samples", type=int, choices=[1, 2], help="samples per axis in the source")
    parser.add_argument("folder", type=Path, help="replay folder containing input.rgba")
    parser.add_argument("outputs", type=Path, nargs="*", help="prediction streams to score")
    parser.add_argument(
        "--reference", type=int, choices=[4, 8], default=4, help="samples per axis in the target"
    )
    args = parser.parse_args()
    path = args.folder / "input.rgba"
    inputs = source(args.view, args.height, args.samples)
    if args.action == "render":
        if args.outputs:
            parser.error("render does not accept predictions")
        args.folder.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            for img in inputs:
                img.tofile(output)
        return
    if not args.outputs:
        parser.error("score requires predictions")
    if len(set(args.outputs)) != len(args.outputs):
        parser.error("duplicate predictions")
    digest = check_input(path, inputs)
    chart = sections(args.view)
    reference = np.stack([render(args.view, t, 1080, args.reference) for t in range(COUNT)])
    target = trace(reference, chart)
    results = {}
    for path in args.outputs:
        stream = prediction(path)
        results[str(path)] = {
            "sha256": hashlib.sha256(stream).hexdigest(),
            **score(chart, target, trace(stream, chart)),
        }
        del stream
    print(
        json.dumps(
            dict(
                view=args.view,
                input_height=args.height,
                frames=COUNT,
                samples_per_axis=args.samples,
                reference_per_axis=args.reference,
                input_sha256=digest,
                reference_sha256=hashlib.sha256(reference).hexdigest(),
                first=chart["first"],
                scores=results,
            ),
            allow_nan=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
