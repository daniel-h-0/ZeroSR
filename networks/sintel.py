"""Collect the fixed public Sintel subset used by the independent spatial fit.

The command never downloads data. It expects raw RGB8 PNGs from Xiph and
keeps patches, receipts and weights in separate local output directories.
"""

import argparse
import errno
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np

CREDIT = "Sintel © copyright Blender Foundation | www.sintel.org | CC BY 3.0"
URL = "https://media.xiph.org/sintel/sintel-4k-png/"
SIZE = 192
# Patch RNG seed, accepted patch count, digest of the ordered binary PNG
# digests, and digest of the concatenated uint8 luma patches.
SPLITS = {
    "train": (
        152982,
        9354,
        "3b4c68bac232977750903233b0de87b8afe27ff777369be893177d88f4bc8d00",
        "893c2bbbd1b2373daa043bc9a3fa7eb5db05f6776a8fa702a93cbead8dc65702",
    ),
    "val": (
        7,
        1728,
        "d741e01e8c6fb0050df7735333a6cda882f741d4c3dfba1381761fd2589cad6e",
        "b45a0445bb5957b18c83a88fadc036d2726aefb921f684dd203f2ac6b916e05f",
    ),
}


def frames(split):
    if split not in SPLITS:
        raise ValueError("unknown split")
    for start in range(1500, 18001, 280):
        if (start < 15500) == (split == "train"):
            for i in range(start, start + 6):
                yield Path(split, f"w{start}", f"{i:08d}.png")


def patches(rgb, rng):
    """A uniform crop proposal, up to 32 accepted patches per frame."""
    h, w, channels = rgb.shape
    if channels != 3 or min(h, w) < SIZE or rgb.dtype != np.uint8:
        raise ValueError("expected RGB8 samples")
    used = 0
    for _ in range(96):
        y = int(rng.integers(0, h + 1 - SIZE))
        x = int(rng.integers(0, w + 1 - SIZE))
        z = rgb[y : y + SIZE, x : x + SIZE].astype(np.float32)
        light = z[:, :, 0] * 0.2126 + z[:, :, 1] * 0.7152 + z[:, :, 2] * 0.0722
        if light.std() < 3.0:
            continue
        yield y, x, light.round().astype(np.uint8)
        used += 1
        if used == 32:
            return


def collect(root, destination, split):
    from PIL import Image

    seed, count, source_hash, patch_hash = SPLITS[split]
    rng = np.random.default_rng(seed)
    png, bank = sha256(), sha256()
    records = {}
    path = destination / (split + ".y")
    with path.open("xb") as stream:
        for relative in frames(split):
            file = root / relative
            if not file.is_file():
                file = root / relative.name
            blob = file.read_bytes()
            sig = sha256(blob)
            png.update(sig.digest())
            with Image.open(BytesIO(blob)) as frame:
                if frame.format != "PNG" or frame.size != (4096, 1744) or frame.mode != "RGB":
                    raise ValueError(f"expected a 4K RGB PNG at {file}")
                pixels = np.asarray(frame)
            xy = []
            for y, x, sample in patches(pixels, rng):
                stream.write(sample)
                bank.update(sample)
                xy.append((y, x))
            records[relative.as_posix()] = [sig.hexdigest(), xy]
    if png.hexdigest() != source_hash:
        raise ValueError(f"{split} source sequence differs from the tested Xiph release")
    if bank.hexdigest() != patch_hash or path.stat().st_size != SIZE * SIZE * count:
        raise ValueError(f"{split} patch sampler did not reproduce the training set")
    receipt = dict(sources=records, sha256=patch_hash, credit=CREDIT, url=URL, seed=seed)
    with path.with_suffix(".json").open("x", encoding="utf-8") as f:
        json.dump(receipt, f, indent=1)
    print(split, count, patch_hash)


def read_luma(stream, view, split):
    # On a busy mounted volume even a 1 MiB request can raise ENOMEM.
    # Retry from the last confirmed byte with 64 KiB, then 4 KiB reads.
    offset, step = 0, 1 << 20
    while offset < len(view):
        try:
            size = stream.readinto(view[offset : offset + step])
        except OSError as error:
            if error.errno != errno.ENOMEM or step == 4096:
                raise
            stream.seek(offset)
            step //= 16
            continue
        if not size:
            raise ValueError(f"short {split} luma data")
        offset += size
    if stream.read(1):
        raise ValueError(f"extra {split} luma data")


def load(folder, split):
    """Verify the actual samples as well as the release and split recorded next to them."""
    _, count, source_hash, patch_hash = SPLITS[split]
    path = folder / (split + ".y")
    receipt = json.loads(path.with_suffix(".json").read_bytes())
    records = receipt["sources"]
    names = [p.as_posix() for p in frames(split)]
    if list(records) != names or sum(len(xy) for _, xy in records.values()) != count:
        raise ValueError(f"{split} source list or crop count changed")
    if sha256(b"".join(bytes.fromhex(records[name][0]) for name in names)).hexdigest() != source_hash:
        raise ValueError(f"{split} release digest changed")
    data = np.empty((count, 1, SIZE, SIZE), np.uint8)
    view = memoryview(data).cast("B")
    with path.open("rb") as stream:
        read_luma(stream, view, split)
    if sha256(view).hexdigest() != patch_hash or receipt["sha256"] != patch_hash:
        raise ValueError(f"{split} luma data changed")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("list", help="print the URLs for the exact subset")
    prepare = commands.add_parser("prepare", help="read local PNG files and write verified patches")
    prepare.add_argument("images", type=Path)
    prepare.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.mode == "list":
        for split in SPLITS:
            for path in frames(split):
                print(URL + path.name)
        return
    args.output.mkdir(parents=True)
    for split in SPLITS:
        collect(args.images, args.output, split)
        load(args.output, split)


if __name__ == "__main__":
    main()
