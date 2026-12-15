"""Optional feedback control for the external 2× recurrent predictor."""

import torch
import torch.nn.functional as F


def anchor(current, previous, field, y):
    """Construct history inputs once per pair from the two observed RGB frames.

    Displacements are current to previous, in input pixels. Repeated samples
    are only a local observation. Camera motion can still uncover a new patch.
    """
    xy = F.interpolate(field, size=y.shape[-2:], mode="bilinear", align_corners=False)
    strength = ((xy.abs().amax(1, keepdim=True) - .029) / (.31 - .029)).clamp(0., 1.)
    strength = strength.square() * (3 - 2 * strength)
    change = (current - previous).abs().amax(1, keepdim=True)
    stable = F.max_pool2d(change, 3, 1, 1) == 0
    # This is the predictor's own initialization. Attenuating confidence
    # while leaving a strong old image in the other channels can amplify it.
    start = F.interpolate(y, scale_factor=2, mode="bicubic", align_corners=False)

    def expand(x):
        return F.interpolate(x, scale_factor=2, mode="nearest")

    return start, strength, expand(strength), expand(stable.float()).bool()


def advance(net, y, warped, confidence, old, controls):
    """Use only between real frames in the same shot, never on a reset."""
    start, strength, expanded, stable = controls
    history = torch.lerp(start, warped, expanded)
    prediction = net(y, history, confidence * strength)
    return torch.where(stable, old, prediction)
