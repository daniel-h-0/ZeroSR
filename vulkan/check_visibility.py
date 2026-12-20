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


def scene(height, shape):
    """Sample at pixel centers on each grid. Coordinates use source pixels."""
    y, x = np.ogrid[:height, :height*16//9]
    x = (x.astype("f")+.5)*720/height - 640
    y = (y.astype("f")+.5)*720/height - 360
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
    revealed = mask[:-1] & ~mask[1:]
    covered = ~mask[:-1] & mask[1:]
    model = Path(__file__).resolve().parents[1] / "direct15/Grid15Lite.g15"
    scores = {}
    for name in ("spatial", "lines4", "lines4-bridge", "lines-checked"):
        out = root / (name + ".rgba")
        subprocess.run([args.zsr, args.shaders, model, root, name, "compact", out, "1"],
                       check=True, stdout=subprocess.DEVNULL)
        image = np.fromfile(out, dtype="u1").reshape(truth.shape)
        if name == "spatial":
            cold = image[0].copy()
        if not np.array_equal(cold, image[0]) or not np.all(image[..., 3] == 255):
            raise AssertionError((shape, name, "invalid startup or alpha"))
        error = np.mean((image[1:, ..., :3].astype("f")-truth[1:, ..., :3])**2, axis=-1)
        scores[name] = (error[revealed].mean(), error[covered].mean(), error.mean())
        print(shape, name, *np.round(scores[name], 4), flush=True)
        out.unlink()
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("publisher", type=Path, help="mode 70 host publisher from the Neuron+ bench")
    parser.add_argument("zsr", type=Path)
    parser.add_argument("shaders", type=Path)
    parser.add_argument("--check", action="store_true", help="check both sides against controls")
    parser.add_argument("--color", action="store_true", help="include additional color scenes")
    args = parser.parse_args()
    failures = []
    print("shape profile exposed_MSE covered_MSE moving_MSE")
    shapes = ["left", "right", "down", "smooth", "striped"]
    if args.color:
        shapes.extend(COLOR_SCENES)
    for shape in shapes:
        with tempfile.TemporaryDirectory() as tmp:
            scores = measure(args, Path(tmp), shape)
        for profile in ("lines4-bridge", "lines-checked"):
            if scores[profile][0] > scores["lines4"][0]:
                failures.append((shape, profile, "exposed vs independent Lines 4"))
            if scores[profile][1] >= scores["spatial"][1]:
                failures.append((shape, profile, "covered vs spatial"))
        # On the five development scenes, Bridge also needs to win on
        # newly covered pixels and across all moving frames. Report these
        # comparisons for the wider color sweep without assuming a win.
        if shape not in COLOR_SCENES:
            for column, region in ((1, "covered"), (2, "moving frames")):
                if scores["lines4-bridge"][column] >= scores["lines4"][column]:
                    failures.append((shape, "lines4-bridge", region + " vs independent Lines 4"))
    if args.check and failures:
        raise AssertionError(failures)


if __name__ == "__main__":
    main()
