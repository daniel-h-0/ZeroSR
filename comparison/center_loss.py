"""Central-window supervision and diagnostics for an existing 2× sequence trainer.

The loss uses full predictions as history. A current center pixel may refer
to any in-bounds previous sample from the context present in that run.
"""

import torch
import torch.nn.functional as F


def center(tensor, size):
    h, w = tensor.shape[-2:]
    if min(h, w) < size or size < 1 or (h - size) % 2 or (w - size) % 2:
        raise ValueError("center does not align with the input patch")
    y, x = (h - size) // 2, (w - size) // 2
    return tensor[..., y:y + size, x:x + size]


def block_average(flow, pitch):
    """Optional motion degradation. Keep the original footprint of partial edge cells."""
    if pitch <= 1:
        return flow
    h, w = flow.shape[-2:]
    pooled = F.avg_pool2d(flow.flatten(0, 1), pitch, ceil_mode=True)
    up = pooled.repeat_interleave(pitch, -2).repeat_interleave(pitch, -1)
    return up[..., :h, :w].reshape_as(flow)


def temporal(error, flow, size=96, start=1):
    """Return the sum, surviving samples and total samples for the scored transitions."""
    n, count, channels, h, w = error.shape
    if (channels != 1 or h % 2 or w % 2 or not 1 <= start < count
            or tuple(flow.shape) != (n, count, 2, h // 2, w // 2)):
        raise ValueError("expected NT1HW errors, NT2hw backward flow and a valid start")
    vec = F.interpolate(flow[:, start:].flatten(0, 1), size=(h, w),
                        mode="bilinear", align_corners=False) * 2
    x = torch.arange(w, device=error.device, dtype=error.dtype)[None, None] + vec[:, 0]
    y = torch.arange(h, device=error.device, dtype=error.dtype)[None, :, None] + vec[:, 1]
    x, y = center(x, size), center(y, size)
    valid = ((x >= 0) & (y >= 0) & (x <= w - 1) & (y <= h - 1))[:, None]
    grid = torch.stack((x * (2 / (w - 1)) - 1, y * (2 / (h - 1)) - 1), -1)
    prev = F.grid_sample(error[:, start-1:-1].flatten(0, 1), grid, mode="bilinear",
                         padding_mode="border", align_corners=True)
    delta = (center(error[:, start:], size).flatten(0, 1) - prev).abs()
    return (delta * valid).sum(), valid.sum(dtype=error.dtype), delta.numel()


def loss(output, target, flow, weight=.5, size=96):
    """Use all frames for reconstruction and all available transitions for consistency."""
    spatial = F.l1_loss(center(output, size), center(target, size))
    if weight == 0:
        return spatial
    total, valid, _ = temporal(output - target, flow, size)
    return spatial + weight * (total / valid.clamp_min(1))


@torch.no_grad()
def validation_sums(output, target, flow, start=2, size=88):
    """Pool split batches by summing each field before dividing."""
    err = output.clamp(0, 1) - target
    square = center(err[:, start:], size)
    diff, n, all_pixels = temporal(err, flow, size, start)
    return dict(squared=square.square().sum().item(), pixels=square.numel(),
                change=diff.item(), valid=int(n), eligible=all_pixels)
