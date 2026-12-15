"""RGB boundary test using known coverage of a straight edge. Pure post only."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

if __package__:
    from . import line_chart as chart
else:
    import line_chart as chart

# The second pair has a brightness difference of less than one level despite
# a large change in hue. The other pairs test different color directions.
KINDS = ("neutral", "isoluminant", "chromatic", "pastel")
LEFT = np.array([[37, 37, 37], [228, 40, 42], [39, 87, 224], [164, 143, 102]], dtype="f")
RIGHT = np.array([[207, 207, 207], [40, 96, 42], [224, 171, 25], [151, 186, 167]], dtype="f")


def coverage(distance, dx, dy):
    """Exact unit square area where distance + dx*x + dy*y >= 0, centered at (0,0)."""
    a, b = np.maximum(abs(dx), abs(dy)), np.minimum(abs(dx), abs(dy))
    if (a <= 0).any():
        raise ValueError("zero edge normal")
    q = abs(distance)
    # The dot product of a uniform point in the square with the normal has
    # a trapezoidal density. Its CDF is linear between two quadratic caps.
    cap = np.maximum(0.5 * (a + b) - q, 0)
    result = np.where(2 * q <= a - b, 0.5 + q / a, 1 - cap * cap / (2 * a * np.maximum(1e-16, b)))
    return np.where(distance >= 0, result, 1 - result)


def render(name, frame, height, samples):
    if height == 1080:
        if samples != 0:
            raise ValueError("the reference requires analytic coverage")
    elif height not in (540, 720) or samples not in (1, 2):
        raise ValueError("expected one or two samples per source axis")
    pitch = chart.PITCH
    m = chart.camera(name, frame).astype("f")
    scale = 1080 / height
    w = height * 16 // 9
    u = (np.arange(w, dtype="f") + 0.5) * scale - 960
    v = (np.arange(height, dtype="f")[:, None] + 0.5) * scale - 540
    x, y = chart.plane(u, v, m)
    i, j = np.floor(x / pitch).astype("i"), np.floor(y / pitch).astype("i")
    cx = (i.astype("f") + 0.5) * pitch
    cy = (j.astype("f") + 0.5) * pitch
    _, ax, ay, _, _, h = chart.panel(i, j)
    along, across = chart.coords(x - cx, y - cy, ax, ay)
    # Project ax * (y-cy) - ay * (x-cx) = 0 as a line. The denominator is
    # positive over these views. A camera turn still gives a straight edge.
    c = (ax * cy - ay * cx) / chart.FOCAL
    dx = ax * m[1, 0] - ay * m[0, 0] - c * m[2, 0]
    dy = ax * m[1, 1] - ay * m[0, 1] - c * m[2, 1]
    d = across * (m[2, 2] + (m[2, 0] * u + m[2, 1] * v) / chart.FOCAL)
    if samples == 0:
        mask = coverage(d, dx, dy)
    elif samples == 1:
        mask = (d >= 0).astype("f")
    else:
        mask = (
            sum((d + 0.25 * scale * (sx * dx + sy * dy) >= 0).astype("f") for sx in (-1, 1) for sy in (-1, 1))
            * 0.25
        )
    # Panel identity and registration texture use center samples. The
    # labeled cross sections lie inside the untextured part of a panel.
    grain = (
        13 * np.sin(x * 0.093 + y * 0.054)
        + 9 * np.cos(0.041 * x - 0.121 * y)
        + 7 * np.sin(0.32 * x - 0.27 * y)
    )
    shade = grain * np.clip(np.maximum((abs(across) - 12) / 15, (abs(along) - 41) / 10), 0, 1)
    rgb = LEFT[h] + (RIGHT[h] - LEFT[h]) * mask[..., None] + shade[..., None]
    frame = np.full((height, w, 4), 255, dtype="u1")
    frame[:, :, :3] = np.rint(rgb).clip(0, 255)
    return frame


def trace(frame, pose):
    x, y = pose[:2]
    if frame.shape != (1080, 1920, 4) or frame.dtype != np.uint8 or not (frame[..., 3] == 255).all():
        raise ValueError("expected opaque RGBA8 at 1080p")
    return frame[y.clip(0, 1079), x.clip(0, 1919), :3]


def reference(name, sections):
    return np.stack(
        [trace(render(name, t, 1080, 0), pose) for t, pose in enumerate(sections["poses"], sections["first"])]
    )


def score(sections, reference, output):
    """Report signed transition width excess separately from position error."""
    poses = sections["poses"]
    valid, mask, dist = [np.stack([row[i] for row in poses]) for i in (2, 3, 5)]
    if (
        reference.shape != (*mask.shape, 3)
        or output.shape != reference.shape
        or not np.isfinite([reference, output]).all()
    ):
        raise ValueError("mismatched or invalid RGB traces")
    h = sections["color"]
    start = LEFT[h][None, :, None, :]
    vector = (RIGHT[h] - LEFT[h])[None, :, None, :]
    power = np.sum(vector**2, axis=-1)
    delta = output.astype("f") - reference

    def project(image):
        return np.sum((image - start) * vector, axis=-1) / power

    tgt = project(reference)
    got = project(output)

    def blur(s):
        # A correctly covered subpixel edge usually has one partly filled pixel.
        z = s.clip(0, 1)
        return (4 * z * (1 - z) * mask).sum(2)

    # A one-pixel displacement changes the area by one pixel's worth of
    # coverage. Convert this to local chart units along the edge normal.
    unit = np.abs(dist[:, :, 9] - dist[:, :, 8])
    offset = ((got - tgt) * mask).sum(2) * unit
    amplitude = blur(got) - blur(tgt)

    def rms(x):
        return float(np.mean(x * x) ** 0.5) if len(x) else None

    result = {}
    for tag, selection in [("all", True)] + [(tag, h == j) for j, tag in enumerate(KINDS)]:
        subset = valid & selection
        pixels = subset[:, :, None] & mask
        adjacent = subset[1:] & subset[:-1]
        # Only compare adjacent sections from the same panel (31 per panel).
        nearby = subset[:, 1:] & subset[:, :-1] & (sections["along"][1:] > sections["along"][:-1])
        if not pixels.any():
            raise ValueError("no eligible samples for " + tag)
        result[tag] = dict(
            sections=int(subset.sum()),
            pixels=int(pixels.sum()),
            pairs=int(adjacent.sum()),
            mae=float(abs(delta[pixels]).mean()),
            over_48_pct=float(100 * (abs(delta[pixels]).max(1) > 48).mean()),
            normal_rms=rms(offset[subset]),
            jitter_rms=rms(np.diff(offset, axis=0)[adjacent]),
            wobble_rms=rms(np.diff(offset, axis=1)[nearby]),
            transition_excess=float(amplitude[subset].mean()),
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["render", "score"])
    parser.add_argument("view", choices=chart.STEPS)
    parser.add_argument("height", type=int, choices=(540, 720))
    parser.add_argument("samples", type=int, choices=(1, 2))
    parser.add_argument("folder", type=Path)
    parser.add_argument("outputs", type=Path, nargs="*")
    args = parser.parse_args()
    path = args.folder / "input.rgba"
    frames = (render(args.view, t, args.height, args.samples) for t in range(chart.COUNT))
    if args.action == "render":
        if args.outputs:
            parser.error("render does not take output streams")
        args.folder.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            for image in frames:
                image.tofile(f)
        return
    if not args.outputs or len(set(args.outputs)) != len(args.outputs):
        parser.error("score requires distinct predictions")
    digest = chart.check_input(path, frames)
    sites = chart.sections(args.view)
    target = reference(args.view, sites)
    rows = {}
    for file in args.outputs:
        clip = chart.prediction(file)
        data = np.stack([trace(clip[t], pose) for t, pose in enumerate(sites["poses"], sites["first"])])
        rows[str(file)] = dict(sha256=hashlib.sha256(clip).hexdigest(), scores=score(sites, target, data))
        del clip
    print(
        json.dumps(
            dict(
                view=args.view,
                height=args.height,
                samples=args.samples,
                input=digest,
                reference_samples=hashlib.sha256(target).hexdigest(),
                outputs=rows,
            ),
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
