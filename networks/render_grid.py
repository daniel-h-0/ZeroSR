"""Render a spatial continuous Grid comparison from an RGB image, on CPU."""
import argparse
from pathlib import Path

import numpy as np

if __package__:
    from . import continuous as c
else:
    import continuous as c


def render(rgb, width, height, mode="lite", tile=128):
    """Use global pixel centers and bounded tiles with real convolution context."""
    if rgb.ndim != 3 or rgb.shape[-1] != 3 or rgb.dtype != np.uint8:
        raise ValueError("expected RGB8")
    ih, iw, _ = rgb.shape
    if min(iw, ih, tile) < 1 or width < iw or height < ih:
        raise ValueError("expected a nonempty input, a positive tile and no downscaling")
    if mode not in ("base", "lite", "full"):
        raise ValueError("unknown Grid mode")
    if (width, height) == (iw, ih):
        return rgb.copy()
    qx, qy = iw/width, ih/height
    # The base uses [-1, 2]. The head needs [0, 1] and an extra pixel
    # on each side per feature convolution. Clip only at the true image edge.
    radius = 1
    if mode != "base":
        n = 0 if mode == "lite" else 1
        weights, slopes = c.grid.read(c.HERE / c.TRUNKS[n], 3)
        radius = len(slopes)
        projection = c.project(c.load(c.HEADER)[n], qx, qy)

    def bands(size, src_size, q):
        for start in range(0, size, tile):
            dest = slice(start, min(start+tile, size))
            p = (np.arange(dest.start, dest.stop)+.5)*q-.5
            left = max(int(np.floor(p[0]))-radius, 0)
            right = min(int(np.floor(p[-1]))+radius+2, src_size)
            yield dest, slice(left, right), p-left

    out = np.empty((height, width, 3), np.uint8)
    for oy, iy, yy in bands(height, ih, qy):
        for ox, ix, xx in bands(width, iw, qx):
            patch = rgb[iy, ix].astype(np.float32)/255
            base, coords = c.samples(patch, np.tile(xx, len(yy)), np.repeat(yy, len(xx)))
            if mode != "base":
                gray = patch @ np.float32([.2126, .7152, .0722])
                z = c.features_from_layers(gray, weights, slopes)
                base += c.residual(c.decode(z, coords, projection))[:, None]
            out[oy, ox] = np.rint(base.clip(0, 1)*255).reshape(len(yy), len(xx), 3)
    return out


if __name__ == "__main__":
    from PIL import Image

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("width", type=int)
    p.add_argument("height", type=int)
    p.add_argument("--mode", choices=("base", "lite", "full"), default="lite")
    args = p.parse_args()
    with Image.open(args.source) as image:
        if image.mode != "RGB":
            p.error("provide an opaque RGB image")
        result = render(np.asarray(image), args.width, args.height, args.mode)
    with args.output.open("xb") as output:
        Image.fromarray(result).save(output, format="PNG")
