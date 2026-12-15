"""Full-frame post-only projection shared by prediction and measurement (NCHW)."""

import torch
import torch.nn.functional as F


def rgb_tensor(array, device):
    return torch.from_numpy(array).to(device=device, dtype=torch.float32).permute(2, 0, 1)[None]


def luma(rgb):
    return .2126 * rgb[:, 0:1] + .7152 * rgb[:, 1:2] + .0722 * rgb[:, 2:3]


def backward(field, size, scale, margin=0):
    """Return an HR sampler and a binary in-bounds mask. Field values use LR pixels."""
    h, w = size
    if h < 2 or w < 2 or margin < 0 or 2 * margin >= min(size) or scale <= 0:
        raise ValueError("invalid output geometry")
    vec = F.interpolate(field, size=size, mode="bilinear", align_corners=False) * scale
    x = torch.arange(w, device=field.device, dtype=field.dtype)[None, None] + vec[:, 0]
    y = torch.arange(h, device=field.device, dtype=field.dtype)[None, :, None] + vec[:, 1]
    valid = ((x >= margin) & (y >= margin) & (x <= w - 1 - margin) & (y <= h - 1 - margin))
    grid = torch.stack((x / (w - 1) * 2 - 1, y / (h - 1) * 2 - 1), -1)
    return grid, valid[:, None]


def warp(image, grid):
    return F.grid_sample(image, grid, mode="bilinear", padding_mode="border", align_corners=True)


def trust(current, previous, field):
    """Original 16×16 photometric and mean-colour test (RGB 0..1), without Lines' new veto."""
    def reduce(image):
        return F.interpolate(image, size=(16, 16), mode="bilinear", align_corners=False)

    h, w = current.shape[-2:]
    uv = (torch.arange(16, device=current.device, dtype=current.dtype) + .5) / 16
    y, x = torch.meshgrid(uv, uv, indexing="ij")
    flow = reduce(field)
    prev_uv = torch.stack((x + flow[:, 0] / w, y + flow[:, 1] / h), -1)
    old = F.grid_sample(previous, 2 * prev_uv - 1, mode="bilinear",
                        padding_mode="border", align_corners=False)
    now = reduce(current)
    changed = ((now - old).abs().amax(1).sub(.035).mul(8).clamp(0, 1)).mean((-1, -2))
    jump = (now - reduce(previous)).mean((-1, -2)).abs().amax(1)
    return ((.5 - changed) * 6).clamp(0, 1) * ((.12 - jump) * 20).clamp(0, 1)
