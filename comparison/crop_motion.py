"""Collect crop-aligned motion from a full-frame ZeroSR replay. No targets or weights."""

import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path

import numpy as np

if __package__:
    from .zsr_streams import Refined, Trust, frame_count, size_at
else:
    from zsr_streams import Refined, Trust, frame_count, size_at


def origins_xy(points, height, extent):
    """Integer input-pixel origins. At 1.5x only even origins align with output pixels."""
    if height not in (540, 720):
        raise ValueError("motion capture requires a 540p or 720p input")
    h, w = size_at(height)
    if not isinstance(extent, int) or extent < 4 or extent % 4 or extent > h:
        raise ValueError("use a patch size divisible by four inside the source")
    p = np.asarray(points)
    if (p.ndim != 2 or p.shape[1] != 2 or not len(p) or p.dtype.kind not in "iu"
            or np.any(p < 0) or np.any(p > [w - extent, h - extent])):
        raise ValueError("expected in-bounds integer [left, top] pairs")
    if height == 720 and (p % 2).any():
        raise ValueError("odd origins at 720p put the target between pixels")
    return p.astype(np.int32)


def tiles_for(points, extent):
    """One neighboring cell per side, shifting right/down for the last two phases."""
    start = (points + 2) // 4 - 1
    offset = points - 4 * start
    return start, offset, extent // 4 + 2


def crop_cells(field, points, extent=80):
    """Return N2KK XY in input pixels, with edge replication from the original image."""
    if field.ndim != 3 or field.shape[2] != 2 or field.shape[1] * 9 != field.shape[0] * 16:
        raise ValueError("expected a full 4x4-cell XY field")
    p = origins_xy(points, field.shape[0] * 4, extent)
    start, _, k = tiles_for(p, extent)
    i = np.arange(k)
    x = (start[:, 0, None] + i).clip(0, field.shape[1] - 1)
    y = (start[:, 1, None] + i).clip(0, field.shape[0] - 1)
    return field[y[:, :, None], x[:, None, :]].transpose(0, 3, 1, 2)


def collect(source, field, trust, windows, height=540, extent=80, length=6):
    """Windows are [first frame, left, top]. Pair records start at real frame one."""
    total = frame_count(source, height)
    w = np.asarray(windows)
    if (not isinstance(length, int) or not 2 <= length <= total or w.ndim != 2
            or w.shape[1] != 3 or w.dtype.kind not in "iu" or np.any(w[:, 0] < 0)
            or np.any(w[:, 0] > total - length)):
        raise ValueError("expected integer [frame, left, top] windows inside the clip")
    xy = origins_xy(w[:, 1:], height, extent)
    first = w[:, 0].astype(np.int64)
    _, offset, k = tiles_for(xy, extent)
    # A crop always starts cold. Retain reset decisions inside the crop so
    # a caller can omit that window or split history at exactly that frame.
    flow = np.zeros((len(w), length, 2, k, k), "<f4")
    votes = np.zeros((len(w), length), "<f4")
    with ExitStack() as stack:
        motion = Refined(stack, field, height, total)
        control = Trust(stack, trust, total)
        for t in range(1, total):
            grid = motion.xy()
            value = control.score()
            slot = t - first
            active = np.flatnonzero((slot > 0) & (slot < length))
            if len(active):
                flow[active, slot[active]] = crop_cells(grid, xy[active], extent)
                votes[active, slot[active]] = value
        with Path(source).open("rb") as stream:
            rgb = hashlib.file_digest(stream, "sha256").hexdigest()
        digests = dict(source=rgb, field=motion.digest(), trust=control.digest())
    return dict(cells=flow, offset=offset, windows=w.astype(np.int64), trust=votes, height=height,
                extent=extent, frames=total, **{k + "_sha256": v for k, v in digests.items()})


def expand_cells(cells, offset, height, *, output=True):
    """Return NT2HW flow in *input* pixels. The output grid samples cells directly.

    Pass float32 NT2KK tensors and the archive's integer N2 offsets. Expand
    only the current batch. Keep the reset decisions separate from the vectors.
    """
    import torch
    from torch.nn import functional as F

    if height not in (540, 720):
        raise ValueError("motion expansion requires a 540p or 720p input")
    if (cells.ndim != 5 or cells.shape[2] != 2 or cells.shape[3] != cells.shape[4]
            or cells.shape[3] <= 2 or cells.dtype != torch.float32
            or offset.shape != (len(cells), 2) or offset.dtype not in (torch.int32, torch.int64)):
        raise ValueError("expected NT2KK float32 cells and N2 integer offsets")
    step = (8 if height == 540 else 6) if output else 4
    if torch.any((offset < 2) | (offset > 5)) or (height == 720 and torch.any(offset % 2)):
        raise ValueError("invalid subcell phase")
    origin = offset.to(device=cells.device, dtype=torch.long) * step // 4
    count, frames, _, k, _ = cells.shape
    side = (k - 2) * step
    grid = F.interpolate(cells.flatten(0, 1), scale_factor=step, mode="bilinear", align_corners=False)
    i = torch.arange(side, device=grid.device)
    x = origin[:, 0, None] + i
    y = origin[:, 1, None] + i
    address = y[:, :, None] * grid.shape[-1] + x[:, None, :]
    grid = grid.reshape(count, frames, 2, -1)
    index = address.reshape(count, 1, 1, -1).expand(-1, frames, 2, -1)
    return grid.gather(-1, index).reshape(count, frames, 2, side, side)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "field", "trust", "windows", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--height", type=int, choices=(540, 720), default=540)
    parser.add_argument("--extent", type=int, default=80)
    parser.add_argument("--length", type=int, default=6)
    args = parser.parse_args()
    windows = json.loads(args.windows.read_text(encoding="utf-8-sig"))
    if not isinstance(windows, list) or any(
        not isinstance(row, list) or any(type(i) is not int for i in row) for row in windows
    ):
        parser.error("expected a JSON array of integer triples")
    data = collect(args.source, args.field, args.trust, windows, args.height, args.extent, args.length)
    with args.output.open("xb") as dest:
        np.savez(dest, **data)
    print("windows", len(windows), "with internal resets", (data["trust"][:, 1:] == 0).any(1).sum())
    for k in ("source_sha256", "field_sha256", "trust_sha256"):
        print(k, data[k])


if __name__ == "__main__":
    main()
