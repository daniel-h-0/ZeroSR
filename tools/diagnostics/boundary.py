"""Measure Lines 4 sensitivity to a small offset of the newest historical footprint."""

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

SITE = b"phaseTaps(aux,old,size,flip,prevPos,"
HEIGHT, WIDTH = 1080, 1920
LIMITS = (1, 5, 15, 30)


def shifted(source, axis, sign):
    """Change only the lookup of the four old input samples in a private shader copy."""
    if source.count(SITE) != 1 or axis not in ("x", "y") or sign not in (-1, 1):
        raise ValueError("expected a single historical footprint, axis x/y and sign -1/+1")
    delta = b".002" if sign == 1 else b"-.002"
    coords = delta + b",0." if axis == "x" else b"0.," + delta
    return source.replace(SITE, SITE.replace(b",old,", b",old+float2(" + coords + b")/size,"))


def compare(left, right, frames):
    """Stream two RGBA8 outputs, counting positions once even when all channels change."""
    size = WIDTH * HEIGHT * 4
    if frames < 2 or left.stat().st_size != frames*size or right.stat().st_size != frames*size:
        raise ValueError("expected complete matching RGBA streams")
    counts = np.zeros(len(LIMITS), "i8")
    peak = total = 0
    where = None
    hashes = [hashlib.sha256(), hashlib.sha256()]
    with left.open("rb") as minus, right.open("rb") as plus:
        for i in range(frames):
            a, b = minus.read(size), plus.read(size)
            hashes[0].update(a)
            hashes[1].update(b)
            if not i and a != b:
                raise ValueError("the initial frame should have no history")
            if a == b:
                continue
            x, y = (np.frombuffer(v, "u1").reshape(HEIGHT, WIDTH, 4) for v in (a, b))
            error = abs(np.subtract(x[..., :3], y[..., :3], dtype="i2")).max(axis=2)
            for j, limit in enumerate(LIMITS):
                counts[j] += np.count_nonzero(error > limit)
            total += int(error.sum(dtype="i8"))
            maximum = int(error.max())
            if maximum > peak:
                peak = maximum
                row, col = divmod(int(error.argmax()), WIDTH)
                where = dict(frame=i, x=col, y=row, minus=x[row, col, :3].tolist(), plus=y[row, col, :3].tolist())
    return dict(peak=peak, at=where, max_channel_sum=total, positions=(frames-1)*HEIGHT*WIDTH,
                over=dict(zip(LIMITS, counts.tolist())), minus=hashes[0].hexdigest(), plus=hashes[1].hexdigest())


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check(live, clip, height, axes, *, detail=False, bridge=False):
    """Keep the original installation, its cache and clip directory untouched."""
    if height not in (540, 720) or (bridge and height != 720):
        raise ValueError("use 540 or 720, with a bridge only at 720")
    frames, extra = divmod((clip/"input.rgba").stat().st_size, height * (height*16//9) * 4)
    if frames < 2 or extra:
        raise ValueError("expected at least two complete real inputs")
    profile = "lines4" + ("-bridge" if bridge else "") + ("+" if detail else "")
    model = "ZeroSR20.z20" if height == 540 else "ZeroSR15.z15"
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        exe = folder / "live.exe"
        shutil.copyfile(live, exe)
        for shader in live.parent.glob("*.hlsl"):
            shutil.copyfile(shader, folder/shader.name)
        shutil.copyfile(live.parent/model, folder/model)
        src = (folder/"history.hlsl").read_bytes()
        data = folder / "frames"
        data.mkdir()
        hashes = {p.name: digest(p) for p in sorted(folder.iterdir()) if p.is_file()}
        for name in (("input.rgba", "motion.bin") if bridge else ("input.rgba",)):
            shutil.copyfile(clip/name, data/name)
            hashes[name] = digest(data/name)
            if hashes[name] != digest(clip/name):
                raise ValueError("input changed during staging")

        for axis in axes:
            with tempfile.TemporaryDirectory(dir=folder) as scratch:
                outputs = []
                for sign in (-1, 1):
                    (folder/"history.hlsl").write_bytes(shifted(src, axis, sign))
                    run = subprocess.run([exe, "--sr-lab", data, str(height), profile, model],
                                         cwd=folder, capture_output=True, text=True)
                    if run.returncode:
                        raise RuntimeError(run.stdout[-400:] + run.stderr[-400:])
                    path = Path(scratch) / f"{sign}.rgba"
                    (data/profile/Path(model).with_suffix(".rgba")).rename(path)
                    outputs.append(path)
                results[axis] = compare(*outputs, frames)
    return dict(height=height, profile=profile, frames=frames, inputs=hashes, offset=.002, axes=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("live", type=Path, help="D3D11 lab executable")
    parser.add_argument("clip", type=Path, help="directory with real input.rgba and optional motion.bin")
    parser.add_argument("height", type=int, choices=(540, 720))
    parser.add_argument("--axis", choices=("x", "y", "xy"), default="xy")
    parser.add_argument("--detail", action="store_true")
    parser.add_argument("--bridge", action="store_true")
    args = parser.parse_args()
    report = check(args.live.resolve(), args.clip, args.height, args.axis, detail=args.detail, bridge=args.bridge)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
