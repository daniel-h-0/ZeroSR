"""Measure refined motion in the procedural FitSweep scenes, without RGB matching.

Use only on --sr-field exports of the corresponding 38-frame track replay.
A translucent translating screen and the wall behind it can both contribute.
Where both are possible we score distance to the nearer of two analytic flows,
a lower bound on motion error. The disc interior and rigid region have
single-surface targets. Never use these data in SR.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

SWEEPS = ("wings", "gantry", "spokes", "skein", "wicket", "banks", "signs", "orchard")


def read(path, height, frames):
    """One camera header and a four-float texel per 4x4 source tile."""
    if height not in (540, 720) or frames < 2:
        raise ValueError("expected 540p or 720p and at least one pair")
    cells = height // 4 * (height * 4 // 9)
    shape = (frames-1, 16+4*cells)
    if path.stat().st_size != 4*np.prod(shape):
        raise ValueError("wrong field length, frame count or source size")
    data = np.fromfile(path, "<f4").reshape(shape)
    if not np.isfinite(data).all():
        raise ValueError("nonfinite camera or motion field")
    field = data[:, 16:].reshape(frames-1, cells, 4)
    # HistoryConsensus stores squared displacement in the last component.
    squared = np.square(field[..., :2].astype(np.float64)).sum(axis=-1)
    if not np.allclose(field[..., 3], squared, rtol=2e-5, atol=1e-4):
        raise ValueError("inconsistent squared motion")
    return field[..., :2]

def rotation(angle):
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, -s], [s, c]])


def orientation(t, shot):
    """sweepRay in turns.hlsl. World rays are columns, samples below are rows."""
    yaw, pitch, roll, focal = (
        (0.0091 * t, 0.0015 * t, 0.002 * np.cos(0.22 * t), 926.0),
        (-0.022 * t, 0.0036 * t, 0.0024 * t, 771.0),
        (0.0072 * t - 0.00066 * t * t, -0.005 * t, 0.0031 * t, 850.0),
        (0.081 * np.sin(0.057 * t), 0.005 * t, -0.0009 * t, 1152.0),
        (-0.00032 * t, 0.00017 * t, 0.0, 965.0),
        (0.019 * t, 0.003 * t, -0.0021 * t, 705.0),
        (0.0, 0.0, 0.0, 804.0),
        (0.012 * t + 0.00026 * t * t, -0.004 * t, 0.004 * t, 749.0),
    )[shot]
    a, b, c = np.eye(3), np.eye(3), np.eye(3)
    a[:2, :2] = rotation(roll)
    b[1:, 1:] = rotation(pitch)
    c[::2, ::2] = rotation(-yaw)
    return c @ b @ a, focal


def disc(t):
    return np.array([35 * t, 82 + 195 * np.sin(0.083 * t)])


def grid(height):
    if height not in (540, 720):
        raise ValueError("expected 540p or 720p source")
    width = height * 16 // 9
    y, x = np.indices((height // 4, width // 4))
    centers = 4 * np.column_stack((x.ravel(), y.ravel())) + 2.0
    return (centers - np.array([width, height]) * 0.5) * (1080 / height)


def targets(scene, t, p, height):
    """Return target displacements in source pixels and masks in tile order."""
    shot = SWEEPS.index(scene)
    current, f = orientation(t, shot)
    last, _ = orientation(t - 1, shot)
    v = np.column_stack((p, np.full(len(p), f))) @ current.T
    v *= f / np.maximum(8.0, v[:, 2:3])
    scale = height / 1080

    def project(rays):
        z = rays @ last
        return z[:, :2] * (f / np.maximum(8.0, z[:, 2:3]))

    def visible(points):
        x, y = points.T
        ok = (np.abs(x) < 950) & (np.abs(y) < 530)
        if shot in (1, 3, 5, 6, 7):
            # Exclude both panels with twelve output pixels of clearance.
            ok &= ((abs(x + 194) > 644) | (abs(y - 406) > 61)) & ((abs(x - 645) > 223) | (abs(y + 378) > 76))
        return ok

    def length(a):
        return np.linalg.norm(a, axis=1)

    old = project(v)
    result = {}
    keep = visible(p) & visible(old)
    if shot not in (0, 4):
        pos = p - disc(t)
        distance = length(pos)
        keep &= (distance > 125) & (length(old - disc(t - 1)) > 125)
        previous = pos @ rotation(-0.031).T + disc(t - 1)
        inner = (distance < 103) & visible(p) & visible(previous)
        result["disc"] = (inner, ((previous - p) * scale,))

    # The wire layer is in a rotating coordinate basis, *after* projection.
    # Carry its world offset back one frame before projecting to the old view.
    drift = {4: (2.43, 2.01), 5: (-3.36, 0.771), 6: (6.07, -1.059)}
    if shot in drift:
        v[:, :2] += rotation(-0.43 - 0.283 * shot) @ drift[shot]
        mesh = project(v)
        keep &= visible(mesh)
        if shot != 4:
            keep &= length(mesh - disc(t - 1)) > 125
        result["wall_or_mesh"] = (keep, ((old - p) * scale, (mesh - p) * scale))
    else:
        result["rigid"] = (keep, ((old - p) * scale,))
    return result


def score(scene, height, fields):
    points = grid(height)
    if not fields or any(
        x.shape != (37, len(points), 2) or not np.isfinite(x).all() for x in fields.values()
    ):
        raise ValueError("expected finite backward flows from a 38-frame track")
    rows = {}
    for frame in range(4, 38):
        # sweep.h sets time to frame+30+64*shot. FitSweep subtracts 48+64*shot.
        masks = targets(scene, frame - 18, points, height)
        for key, (mask, variants) in masks.items():
            if not mask.any():
                continue
            table = rows.setdefault(key, {})
            for label, flow in fields.items():
                measured = flow[frame - 1, mask]
                err = np.minimum.reduce([np.linalg.norm(measured - v[mask], axis=1) for v in variants])
                table.setdefault(label, []).append(err)

    def summary(series):
        d = np.concatenate(series)
        return dict(
            samples=len(d),
            coverage=len(d) / (34 * len(points)),
            mean_px=float(d.mean()),
            median_px=float(np.median(d)),
            at_least_2=int((d >= 2).sum()),
            at_least_10=int((d >= 10).sum()),
        )

    return {key: {label: summary(series) for label, series in table.items()} for key, table in rows.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=SWEEPS)
    parser.add_argument("height", choices=(540, 720), type=int)
    parser.add_argument("fields", type=Path, nargs="+")
    args = parser.parse_args()
    fields = {str(p): read(p, args.height, 38) for p in args.fields}
    hashes = {}
    for p in args.fields:
        with p.open("rb") as f:
            hashes[str(p)] = hashlib.file_digest(f, "sha256").hexdigest()
    print(
        json.dumps(
            dict(
                scene=args.scene,
                height=args.height,
                sha256=hashes,
                scores=score(args.scene, args.height, fields),
            ),
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
