"""Compare camera and object motion on both sides of a moving silhouette."""

import argparse
from pathlib import Path
import subprocess
import tempfile

import numpy as np


# The first six were held out for the search. Each tuple gives pitch in radians
# per frame, horizontal and vertical displacement in 720p pixels per frame,
# the oval's height/width ratio, and whether the foreground is striped.
COLOR_SCENES = {
    "diagonal": (-.008, -12.5, 22.3, 1.4, True),
    "thin": (.009, -21.7, -2.5, 5., False),
    "fast": (-.015, 42., 3.5, 1., True),
    "slow": (.004, -3., 2.3, 1.6, False),
    "up": (-.012, 0., -25., 1.2, True),
    "fixed-camera": (0., 13.8, 0., 1.25, True),
    # Additional directions and speeds held out for the diagonal fit.
    "wide-striped": (.010, 11., 11., .6, True),
    "up-left": (-.005, -13., -7., .9, False),
    "slow-striped": (-.003, -4.6, 2.6, 2., True),
    "fast-left": (.015, -30., 4.2, 1.3, False),
}


# Camera roll (radians/frame), camera pan and object displacement
# (source pixels/frame), silhouette and object spin (radians/frame).
STRESS_SCENES = {
    "patch":          (.0024,  1.9,  .5,  -4.5,   3.5, "patch", 0.),
    "triangle":       (-.0042, 1.,  -1.,   5.3,  -2.,  "triangle", 0.),
    "panel":          (0.,     0.,   0., -13.6,   2.3, "panel", 0.),
    "fast-triangle":  (.001,  -2.,   2.,  35.,    7.,  "triangle", 0.),
    "rising-patch":   (.01,    0.,   .1,   5.,  -34.,  "patch", 0.),
    "fast-panel":     (-.015, -2.,  -.5, -20.,    6.,  "panel", 0.),
    "slow-triangle":  (-.002,  0.,   0.,   1.,    .25, "triangle", 0.),
    "turning-panel":  (.0003,  2.,   .6,  -1.2,   3.5, "panel", .026),
}


# Stress clips with the same geometry but different color or input sampling.
VARIANTS = {
    "gray-patch":           ("patch", "gray"),
    "gray-rising-patch":    ("rising-patch", "gray"),
    "green-patch":          ("patch", "green"),
    "green-fast-panel":     ("fast-panel", "green"),
    "rotate-slow-triangle": ("slow-triangle", "rotate"),
    "rotate-turning-panel": ("turning-panel", "rotate"),
    "soft-fast-triangle":   ("fast-triangle", "soft"),
    "soft-triangle":        ("triangle", "soft"),
}


# Extra geometry and sampling checks. Reuse ten motions and add eight
# combinations of camera roll, pan, object velocity and spin.
GRAY_TRANSFER = {
    "gray-turning-panel": STRESS_SCENES["turning-panel"],
    "gray-fast-panel":    STRESS_SCENES["fast-panel"],
    "gray-triangle":      STRESS_SCENES["triangle"],
    "gray-fast-triangle": STRESS_SCENES["fast-triangle"],
    "gray-slow-triangle": STRESS_SCENES["slow-triangle"],
    "gray-panel":         STRESS_SCENES["panel"],
    "gray-spin-patch":    (.006,  -3.2, 3.1, -1.85,  -.7, "patch",    -.011),
    "gray-roll-patch":    (-.001, -3.2, 1.3,   3.8, 10.,  "patch",     .019),
    "gray-spin-panel":    (-.012,  2.,  1.,   12.,   3.8, "panel",    -.03),
    "gray-spin-triangle": (.0017, -1.3,  .8,  -7.,  20.,  "triangle",  .013),
}

# Each of the four adjacent samples has the specified weight. Clamp at
# the image boundary to test a different prefilter from the periodic one.
SOFT_TRANSFER = {
    "soft-rising-patch":  (.13, STRESS_SCENES["rising-patch"]),
    "soft-turning-panel": (.07, STRESS_SCENES["turning-panel"]),
    "soft-slow-triangle": (.13, STRESS_SCENES["slow-triangle"]),
    "soft-fast-panel":    (.07, STRESS_SCENES["fast-panel"]),
    "soft-spin-triangle": (.09, (.0025,   .5, -1.,   -3.1,   9.5, "triangle",  .02)),
    "soft-spin-panel":    (.11, (.0002,  1.7,  2.9,  18.,   -3.,  "panel",    -.04)),
    "soft-spin-patch":    (.08, (-.001,  1.,   1.,   -4.5,  -3.3, "patch",     .005)),
    "soft-roll-triangle": (.11, (-.0041,-4.,   3.1,  -1.85,  -.7, "triangle", -.011)),
}


# A departing foreground can pollute the previous frame even when the
# newly visible pixel is accurate. Mix slow motion, turns and flat edges.
TRANSITIONS = ("slow", "slow-striped", "green-fast-panel", "turning-panel",
               "soft-turning-panel", "gray-slow-triangle", "gray-spin-triangle")


# Reducing contrast preserves the step shape. Apply it on both grids.
CONTRAST = {
    f"contrast-{percent}-{shape}": (percent/100, STRESS_SCENES[shape])
    for shape in ("triangle", "fast-panel") for percent in (55, 80)
}


# Same finely textured pan with two ways of attenuating strong edges.
# Only the filtered input should need extra Detail.
DENSE = {"dense-soft-triangle": ("soft", .085), "dense-contrast-triangle": ("contrast", .8)}


def transform(frame, kind, weight=None):
    """Transform one quantized RGB frame, preserving the silhouette and alpha."""
    rgb = frame[..., :3].astype("f")
    if kind == "rotate":
        rgb = rgb[..., [1, 2, 0]]
    elif kind == "contrast":
        rgb = 128 + weight*(rgb-128)
    elif kind == "soft":
        if weight is None:
            # Original periodic five-tap filter.
            neighbors = sum(np.roll(rgb, k, axis=a) for k in (-1, 1) for a in (0, 1))
            weight = .1
        else:
            padded = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
            neighbors = padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        rgb = (1-4*weight)*rgb + weight*neighbors
    elif kind in ("gray", "green"):
        y = (rgb*np.array([.2126, .7152, .0722], dtype="f")).sum(-1, keepdims=True)
        if kind == "green":
            # Move red-blue contrast onto a green-magenta axis at fixed luma.
            y = y + (rgb[..., 0:1]-rgb[..., 2:3])*np.array([-.7152, .2848, -.7152], dtype="f")
        rgb = y
    else:
        raise ValueError(kind)
    frame[..., :3] = np.clip(np.rint(rgb), 0, 255)


def stress_frame(x, y, t, motion, dense=False):
    """A finely textured background behind a separately moving object."""
    roll, px, py, dx, dy, kind, spin = motion
    sn, cs = np.float32(np.sin(t*roll)), np.float32(np.cos(t*roll))
    u, v = x*cs-y*sn-t*px, x*sn+y*cs-t*py
    grid = 10*np.tanh(3*np.sin(.042*u+.065*v)*np.cos(.125*v))
    light = 111+29*np.sin(.31*u+.13*v)+25*np.cos(.035*u+.021*v)+grid
    a, b = (27, 21) if dense else (23, 18)
    light += a*np.sin(.32*u+1.83*v)+b*np.cos(1.45*u+.23*v)
    if dense:
        light += 16*np.cos(.29*v+.73*u)+14*np.sin(.67*v-.34*u)
    background = np.stack([light+21*np.sin(v*.052), light, light-30*np.cos(u*.012)], -1)

    angle = (-.135 if kind == "panel" else .18) + spin*t
    a, b = x-dx*t-74.2, y-dy*t+17.9
    u, v = np.cos(angle)*a-np.sin(angle)*b, np.sin(angle)*a+np.cos(angle)*b
    if kind == "patch":
        mask = np.maximum(abs(u)-102, 0)**2 + np.maximum(abs(v)-82, 0)**2 < 29**2
        tone = 11*np.sin(.091*u-.062*v)+8*np.cos(.14*v)
        foreground = [102+tone, 192+tone, 192-tone]
    elif kind == "triangle":
        mask = (v>-124) & (v<127) & (abs(u)<(v+124)*.6)
        tone = 51*np.sign(np.cos(.25*u+.05*v)+.15*np.sin(.1*v))+18*np.sin(.055*v)
        foreground = [179+tone, 109+tone, 94+tone]
    else:
        mask = (abs(u)<169) & (abs(v)<81)
        tone = 49*np.sign(np.sin(-.22*u+.08*v)+.4*np.cos(.19*v))+12*np.cos(.016*u+.017*v)
        foreground = [144+tone, 161+tone, 178+tone]
    rgb = np.where(mask[..., None], np.stack(foreground, -1), background)
    return rgba(rgb), mask


def rgba(rgb):
    frame = np.empty((*rgb.shape[:2], 4), dtype="u1")
    frame[..., :3] = np.clip(np.rint(rgb), 0, 255)
    frame[..., 3] = 255
    return frame


def saturated_grille(x, y, t):
    """Pan colored bands behind a moving grille with a different hue."""
    # Reuse the scene parameters across frames and both grids.
    rng = np.random.Generator(np.random.PCG64(80731))
    phase = rng.uniform(-np.pi, np.pi, 16).astype("f")
    px, py = map(float, rng.uniform(-5., 5., 2))
    angle = phase[1] + t*float(rng.uniform(-.018, .018))
    u, v = x-t*px, y-t*py
    # The stripes mostly change brightness. Losing history on all of
    # them costs more than the improvement near the moving foreground.
    light = 123 + 18*np.cos(.20*u+.017*v+phase[3]) + 14*np.cos(.013*u-.041*v+phase[6])
    light += 43*np.sign(np.cos(.13*u-.047*v+phase[4]) + .35*np.sin(.26*v-.024*u+phase[0]))
    background = np.stack([light+hue+9*np.cos(.025*u+.019*v+phase[7+i])
                           for i, hue in enumerate((-29, 58, -31))], -1)

    a, b = x-.44*t-47, y-.14*t+21.2
    cs, sn = np.float32(np.cos(angle)), np.float32(np.sin(angle))
    u, v = cs*a-sn*b, sn*a+cs*b
    mask = (abs(v)<106) & (abs(u)<143) & ((abs(v)>42) | (np.cos(.071*u+phase[13])>0))
    tone = 130 + 53*np.sign(np.cos(.20*u+.05*v) + .28*np.sin(.14*v)) + 9*np.cos(.115*v)
    foreground = np.stack([tone+58, tone-31, tone-29], -1)
    return rgba(np.where(mask[..., None], foreground, background)), mask


# The three families repeat these sixteen source-pixel displacements.
# Each seed fixes one clip's texture, camera, object rotation and contrast.
VELOCITIES = (
    (1.1, .35), (-2.2, 3.4), (5.2, -3.3), (-8.4, -9.6),
    (10.5, .55), (19.2, 5.3), (-2.6, -19.7), (28.7, -14.4),
    (-4.2, 3.6), (.53, -2.45), (3.45, -.8), (-8.2, -7.7),
    (-12.45, 6.5), (22.6, -1.6), (-4, -25.7), (25.7, 16.9),
)
HARD = {f"{kind}-{i:02}": (kind, i)
        for kind in ("novel", "wall", "field") for i in range(len(VELOCITIES))}


def hard_frame(x, y, t, kind, i):
    """Move a textured cutout independently of a panning or rotating pattern."""
    seed = {"novel": 1219+13*i, "wall": 5703+701*i, "field": 2039+19*i}[kind]
    rng = np.random.Generator(np.random.PCG64(seed))
    phase = rng.uniform(-np.pi, np.pi, 16).astype("f")
    wall = kind == "wall"
    px, py = rng.uniform(-3.1 if wall else -4.8, 3.2 if wall else 5.2, 2).astype("f")
    rate = .006 if wall else .014
    roll = t*float(rng.uniform(-rate, rate)) if i % 5 else 0.
    spin = float(rng.uniform(-.028, .035)) if i % 3 else 0.
    angle = float(rng.uniform(-1., 1.)) + spin*t
    if not i % 5:
        px = py = 0.
    sn, cs = np.float32(np.sin(roll)), np.float32(np.cos(roll))
    u, v = x*cs-y*sn-t*px, y*cs+x*sn-t*py
    if wall:
        light = 115 + 26*np.cos(.31*u+.14*v+phase[0]) + 23*np.sin(.043*v-.023*u+phase[1])
        light += 8*np.tanh(4*np.cos(.081*v-.042*u+phase[2])*np.cos(.13*v+phase[3]))
        light += 18*np.cos(1.65*v+.29*u+phase[4]) + 22*np.sin(1.62*u-.23*v+phase[5])
        background = [light+24*np.sin(.021*u+.035*v+phase[6]), light, light+28*np.cos(.022*v+phase[7])]
    else:
        base = 115 if kind == "field" else 127
        light = base + 33*np.cos(.14*u+.047*v+phase[0]) + 20*np.sin(.088*v+phase[1])
        light += 17*np.cos(.28*v-.61*u+phase[2]) + 14*np.sin(.39*u+.71*v+phase[3])
        if kind == "field":
            light += 26*np.cos(1.84*v+.27*u+phase[4]) + 21*np.sin(1.59*u-.52*v+phase[5])
        elif i % 4 in (1, 2):
            light += 13*np.cos(1.41*v+phase[4]) + 9*np.sin(1.61*u-.65*v+phase[5])
        background = [light+29*np.sin(.02*u+.012*v+phase[6]), light, light+21*np.cos(.21*v+phase[7])]

    dx, dy = VELOCITIES[i]
    a, b = x-dx*t-16.4, y-dy*t+24.85
    sn, cs = np.float32(np.sin(angle)), np.float32(np.cos(angle))
    u, v = cs*a-sn*b, sn*a+cs*b
    if i % 4 == 0:
        mask = (abs(u)<147) & (abs(v)<104+19*np.sin(.045*u+phase[8]))
    elif i % 4 == 1:
        mask = (abs(u)*.7+abs(v)<127) & ((u-28)**2+(v+7)**2>1225)
    elif i % 4 == 2:
        mask = (abs(u)<151) & (abs(v)<97) & ((abs(v)>38) | (np.cos(u*.137)>.05))
    else:
        mask = (u*u/120**2+v*v/89**2<1) | ((abs(u)<19) & (abs(v)<147))
    sign = -1 if i % 3 else 1
    if kind == "novel":
        tone = 127 + sign*float(rng.uniform(42, 66)) + 12*np.sin(.028*v+phase[10]) + 8*np.sin(.05*u+phase[11])
    else:
        tone = 127 + sign*float(rng.uniform(18, 50)) + 5*np.sin(.022*v+phase[10]) + 8*np.sin(.036*u+phase[11])
    if i % 5 not in (2, 4):
        tone += (34 if kind == "novel" else 48)*np.sign(np.sin(.17*v-.04*u)+.6*np.cos(.23*u))
    foreground = [tone+gain*np.cos(phase[12+j]) for j, gain in enumerate((31, 15, 29))]
    return rgba(np.where(mask[..., None], np.stack(foreground, -1), np.stack(background, -1))), mask


def hard_scene(x, y, height, kind, i):
    frames, masks = zip(*(hard_frame(x, y, j-2.5, kind, i) for j in range(6)))
    wall = kind == "wall"
    gray = i % 5 in ((1, 4) if wall else (0, 3))
    green = i % 7 == (2 if wall else 0)
    soften = i % 6 in (1, 4) if wall else i % 7 in (1, 5)
    for frame in frames:
        if gray or green:
            transform(frame, "gray" if gray else "green")
        if height == 720 and soften:
            transform(frame, "soft", .11 if wall else .085)
    return np.stack(frames), np.stack(masks)


def badge(x, y, t):
    """Pan fine texture under a slow, flat badge with axis-aligned edges."""
    # Fix the horizontal frequency, vertical frequency and amplitude of
    # each component so the same small slopes fall under the badge.
    waves = np.array([
        (-.012616857, .012674801, 20.341866),
        (-.0026833722, .042059027, 33.187283),
        (-.0065707495, -.2465706, 25.648067),
        (-.7418815, .95983046, 21.210976),
        (1.940404, .7827487, 23.73083),
        (.09564417, 2.8488584, 12.676992),
    ], dtype="f")
    rng = np.random.Generator(np.random.PCG64(922373))
    phase = rng.uniform(-np.pi, np.pi, len(waves)).astype("f")
    sn, cs = np.float32(np.sin(.0016*t)), np.float32(np.cos(.0016*t))
    u, v = cs*x-sn*y-.70*t, sn*x+cs*y+2.60*t
    light = 127 + sum(a*np.sin(u*p+v*q+o) for (p, q, a), o in zip(waves, phase))
    background = np.stack((light-9, light, light+11), -1)

    a, b = x+6.2*t+84, y-3.15*t-19
    mask = ((abs(a)<121) & (abs(b)<89)) | ((abs(a-119)<21) & (abs(b+50)<18))
    tone = 112 + 6*np.sin(.017*a-.02*b)
    foreground = np.stack((tone+15, tone-6, tone), -1)
    return rgba(np.where(mask[..., None], foreground, background)), mask


def scene(height, shape):
    """Sample at pixel centers on each grid. Coordinates use source pixels."""
    y, x = np.ogrid[:height, :height*16//9]
    x = (x.astype("f")+.5)*720/height - 640
    y = (y.astype("f")+.5)*720/height - 360
    if shape == "soft-emblem":
        shape = "wall-07"
    if shape in HARD:
        return hard_scene(x, y, height, *HARD[shape])
    if shape in ("saturated-grille", "soft-badge"):
        render = badge if shape == "soft-badge" else saturated_grille
        frames, masks = zip(*(render(x, y, i-2.5) for i in range(6)))
        if shape == "soft-badge" and height == 720:
            for frame in frames:
                transform(frame, "soft", .11)
        return np.stack(frames), np.stack(masks)
    shape, variant = VARIANTS.get(shape, (shape, None))
    motion, weight = STRESS_SCENES.get(shape), None
    if shape in DENSE:
        motion = STRESS_SCENES["triangle"]
        variant, weight = DENSE[shape]
    elif shape in GRAY_TRANSFER:
        motion, variant = GRAY_TRANSFER[shape], "gray"
    elif shape in SOFT_TRANSFER:
        weight, motion = SOFT_TRANSFER[shape]
        variant = "soft"
    elif shape in CONTRAST:
        weight, motion = CONTRAST[shape]
        variant = "contrast"
    if motion is not None:
        frames, masks = zip(*(stress_frame(x, y, i-2.5, motion, shape in DENSE) for i in range(6)))
        if variant and (variant != "soft" or height == 720):
            for frame in frames:
                transform(frame, variant, weight)
        return np.stack(frames), np.stack(masks)
    pitch, dx, dy, aspect, stripes = COLOR_SCENES.get(
        shape, (.0125, 20.25, -12., .91, shape == "striped"))
    frames, masks = [], []
    for i in range(6):
        angle = (i-2.5)*pitch
        sn, cs = np.sin(angle), np.cos(angle)
        depth = 755*cs - y*sn
        u, v = x*755/depth, (y*cs + 755*sn)*755/depth
        background = 121 + 34*np.sin(.034*u+.065*v) + 25*np.cos(.22*u-.10*v)
        background += 13*np.sin(.56*u+.29*v) + 14*np.cos(1.79*u-.77*v)
        if shape in ("left", "right", "down"):
            if shape == "down":
                a, b = y-(i-2.5)*23.6, x
            else:
                a, b = x-(i-2.5)*(-15.25 if shape == "left" else 19.3), y
            mask = (abs(a)<112.7) & (abs(b)<127.6)
            foreground = 132 + 74*np.sign(np.cos(a*.224)+.45*np.sin(b*.073))
        else:
            a, b = x-(i-2)*dx, y-(i-2.5)*dy
            mask = (a*aspect)**2 + b**2 < 142**2
            foreground = 161 + 25*np.cos(a*.019) + 18*np.sin(b*.023)
            if stripes:
                foreground += 36*np.sign(np.cos(.11*a-.13*b))
        light = np.where(mask, foreground, background)
        frame = np.empty((height, height*16//9, 4), dtype="u1")
        if shape in COLOR_SCENES:
            chroma = np.where(mask, 29*np.cos(.02*a), 19*np.sin(.05*v+.07*u))
            for c in range(3):
                frame[..., c] = np.clip(np.rint(light + (c-1)*chroma), 0, 255)
        else:
            frame[..., :3] = np.clip(np.rint(light), 0, 255)[..., None]
        frame[..., 3] = 255
        frames.append(frame)
        masks.append(mask)
    return np.stack(frames), np.stack(masks)


def squared_rgb(residual):
    # A signed change can reach ±510. Square in int32 and sum in int64
    # before the only division so that close comparisons keep every level.
    return np.einsum("...c,...c->...", residual, residual, dtype="i4")


def error_scores(image, truth, mask, temporal=False):
    """RGB reconstruction error on warm frames, optionally its first difference."""
    revealed = mask[:-1] & ~mask[1:]
    covered = ~mask[:-1] & mask[1:]

    def mse(residual, exposed, hidden):
        sse = squared_rgb(residual)
        return tuple(a.sum(dtype="i8") / (3 * a.size) for a in (sse[exposed], sse[hidden], sse))

    residual = np.subtract(image[1:, ..., :3], truth[1:, ..., :3], dtype="i2")
    scores = mse(residual, revealed, covered)
    if temporal:
        # Both endpoints must be warm. Use the later frame's region.
        scores += mse(np.diff(residual, axis=0), revealed[1:], covered[1:])
    return scores


def warm_sse(image, truth):
    """Raw RGB sum for the separate hard-clip tally."""
    return sum(squared_rgb(np.subtract(a[..., :3], b[..., :3], dtype="i2")).sum(dtype="i8")
               for a, b in zip(image[1:], truth[1:]))


def measure(args, root, shape):
    path = root / "input.rgba"
    scene(720, shape)[0].tofile(path)
    motion = root / "motion.bin"
    # Use the mode 70 worker's ordinary pairs. Only the scorer sees the
    # reference, and the mask does not participate in motion estimation.
    subprocess.run([args.publisher, path, "70", "1", "timed", "32", "0", "export", motion],
                   check=True, stdout=subprocess.DEVNULL)
    if motion.stat().st_size != 5*7392:
        raise RuntimeError("incomplete publication")
    truth, mask = scene(1080, shape)
    model = Path(__file__).resolve().parents[1] / "networks/Grid15Lite.g15"
    scores = {}
    cache = ["--pipeline-cache", args.pipeline_cache] if args.pipeline_cache is not None else []
    for profile in ("spatial", "lines4", "lines4-bridge", "lines-checked"):
        name = profile + "+" if args.detail and profile != "spatial" else profile
        out = root / (name + ".rgba")
        subprocess.run([args.zsr, *cache, args.shaders, model, root, name, "compact", out, "1"],
                       check=True, stdout=subprocess.DEVNULL)
        image = np.fromfile(out, dtype="u1").reshape(truth.shape)
        # The spatial baseline has no Detail pass. With Detail enabled
        # compare the shared startup frames to independent Lines 4+.
        if name in ("spatial", "lines4+"):
            cold = image[0].copy()
        if not np.array_equal(cold, image[0]) or not np.all(image[..., 3] == 255):
            raise AssertionError((shape, name, "invalid startup or alpha"))
        scores[profile] = error_scores(image, truth, mask, args.temporal)
        if args.hard and profile != "spatial" and (shape in HARD or shape == "soft-emblem"):
            scores.setdefault("warm_sse", {})[profile] = warm_sse(image, truth)
        print(shape, name, *np.round(scores[profile], 4), flush=True)
        out.unlink()
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("publisher", type=Path, help="mode 70 host publisher from the Neuron+ bench")
    parser.add_argument("zsr", type=Path)
    parser.add_argument("shaders", type=Path)
    parser.add_argument("--pipeline-cache", metavar="DIR",
                        help="pass a private local cache directory to each compatible zsr replay")
    parser.add_argument("--check", action="store_true", help="check both shared profiles against Lines 4 and spatial")
    parser.add_argument("--hard", action="store_true", help="add 48 textured clips with known shared-motion losses")
    parser.add_argument("--emblem", action="store_true", help="add two filtered pans with smooth moving silhouettes")
    parser.add_argument("--saturation", action="store_true", help="add a moving grille on saturated stripes")
    parser.add_argument("--dense", action="store_true", help="add a dense pan with soft and low-contrast inputs")
    parser.add_argument("--color", action="store_true", help="include additional color scenes")
    parser.add_argument("--stress", action="store_true", help="include eight finely textured backgrounds")
    parser.add_argument("--variants", action="store_true", help="include eight recolored or softened stress clips")
    parser.add_argument("--transfer", action="store_true", help="include 18 additional grayscale and prefiltered clips")
    parser.add_argument("--sampling", action="store_true", help="include ten softened and four low-contrast clips")
    parser.add_argument("--transitions", action="store_true",
                        help="add seven clips and check mean exposed temporal MSE with --check")
    parser.add_argument("--temporal", action="store_true", help="also report changes in error between warm frames")
    parser.add_argument("--detail", action="store_true", help="enable Detail (+) on the three temporal profiles")
    args = parser.parse_args()
    args.temporal = args.temporal or args.transitions
    failures = []
    transitions = []
    hard = []
    header = "shape profile exposed_MSE covered_MSE moving_MSE"
    if args.temporal:
        header += " delta_exposed_MSE delta_covered_MSE delta_moving_MSE"
    print(header)
    shapes = ["left", "right", "down", "smooth", "striped"]
    if args.emblem:
        shapes.extend(("soft-emblem", "soft-badge"))
    if args.hard:
        shapes.extend(key for key in HARD if not args.emblem or key != "wall-07")
    if args.saturation:
        shapes.append("saturated-grille")
    if args.dense:
        shapes.extend(DENSE)
    if args.color:
        shapes.extend(COLOR_SCENES)
    if args.stress:
        shapes.extend(STRESS_SCENES)
    if args.variants:
        shapes.extend(VARIANTS)
    if args.transfer:
        shapes.extend(GRAY_TRANSFER)
        shapes.extend(SOFT_TRANSFER)
    if args.sampling:
        shapes.extend(key for key, (_, kind) in VARIANTS.items() if kind == "soft")
        shapes.extend(SOFT_TRANSFER)
        shapes.extend(CONTRAST)
    if args.transitions:
        shapes.extend(TRANSITIONS)
    for shape in dict.fromkeys(shapes):
        with tempfile.TemporaryDirectory() as tmp:
            scores = measure(args, Path(tmp), shape)
        if "warm_sse" in scores:
            hard.append(scores["warm_sse"])
        if args.transitions and shape in TRANSITIONS:
            transitions.append(scores)
        for profile in ("lines4-bridge", "lines-checked"):
            name = profile + "+" if args.detail else profile
            for column, region in enumerate(("exposed", "covered", "moving frames")):
                if scores[profile][column] >= scores["lines4"][column]:
                    failures.append((shape, name, region + " vs independent Lines 4"))
            if scores[profile][1] >= scores["spatial"][1]:
                failures.append((shape, name, "covered vs spatial"))
    if hard:
        for profile in ("lines4-bridge", "lines-checked"):
            name = profile + "+" if args.detail else profile
            difference = np.array([row[profile]-row["lines4"] for row in hard])
            print("hard-whole", name, "wins", (difference<0).sum(),
                  "ties", (difference==0).sum(), "losses", (difference>0).sum())
    if transitions:
        # Give each motion equal weight. The fourth score is the squared
        # change in RGB error on revealed pixels between warm frames.
        for profile in ("lines4", "lines4-bridge", "lines-checked"):
            name = profile + "+" if args.detail else profile
            mean = np.mean([scores[profile] for scores in transitions], axis=0)
            print("transition-mean", name, *np.round(mean, 4))
            if profile == "lines4":
                independent = mean[3]
            elif mean[3] >= independent:
                failures.append(("transition-mean", name, "temporal exposed vs independent Lines 4"))
    if args.check and failures:
        raise AssertionError(failures)


if __name__ == "__main__":
    main()
