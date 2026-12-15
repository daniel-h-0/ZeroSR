"""Compare two replays of the same background, with and without a synthetic overlay.

Preparation sees only the input. Scoring uses independent 1080p background
renders and both output streams. All frame indices start at zero.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

START = 4
COUNT = 24
LAYERS = {
    "center": (900, 486, 120, 108),
    "reading": (1308, 48, 552, 90),
    "caption": (594, 888, 732, 114),
    "marker": (132, 288, 336, 192),
}
ALPHABET = {
    "0": "699996",
    "1": "262227",
    "2": "69124f",
    "3": "e1611e",
    "4": "99f111",
    "5": "f8e11e",
    "6": "688e96",
    "7": "f12244",
    "8": "696996",
    "9": "69971e",
    "A": "699f99",
    "B": "e99e9e",
    "C": "788887",
    "D": "e9999e",
    "E": "f8e88f",
    "F": "f8e888",
    "H": "999f99",
    "I": "722227",
    "K": "9acaa9",
    "L": "88888f",
    "N": "9ddbb9",
    "O": "699996",
    "P": "e99e88",
    "R": "e99ea9",
    "S": "78861e",
    "T": "722222",
    "U": "999996",
    "V": "999966",
    "W": "999bb6",
    "Y": "996222",
    " ": "000000",
}


def glyphs(word, scale):
    text = np.array([[int(ALPHABET[c][r], 16) for c in word] for r in range(6)], np.uint8)
    bits = ((text[..., None] >> np.arange(3, -1, -1)) & 1).astype(bool)
    pixels = np.pad(bits, ((0, 0), (0, 0), (0, 1))).reshape(6, -1)
    return np.repeat(np.repeat(pixels, scale, 0), scale, 1)


def grow(m, radius):
    if radius < 1:
        return m
    a = np.pad(m, ((radius, radius), (radius, radius)))
    c = np.lib.stride_tricks.sliding_window_view(a, 2 * radius + 1, axis=1).any(-1)
    return np.lib.stride_tricks.sliding_window_view(c, 2 * radius + 1, axis=0).any(-1)


def tile(tag, t):
    _, _, w, h = LAYERS[tag]
    rgba = np.zeros((h, w, 4), "u1")
    y, x = np.ogrid[:h, :w]
    dx = x - w // 2
    dy = y - h // 2
    if t in (8, 9, 10, 11) or t >= 20:
        return rgba
    light = t < 12
    front = (245, 240, 212, 242) if light else (27, 34, 42, 245)
    outline = (8, 17, 28, 174) if light else (217, 230, 236, 155)
    if tag == "center":
        r2 = dx**2 + dy**2
        top = ((abs(dx) < 2) | (abs(dy) < 2)) & (r2 >= 36) & (r2 < 529)
        top |= (r2 < 8) | ((r2 >= 961) & (r2 < 1089) & (abs(dx) > 6) & (abs(dy) > 6))
    if tag == "reading":
        edge = (abs(dy) < 33) & (abs(dx) < 265)
        rgba[edge] = (12, 23, 44, 136) if light else (223, 212, 193, 151)
        top = np.zeros_like(edge)
        reading = glyphs("NORTH " + str(230 + t).zfill(3), 4)
        top[27:51, 34 : 34 + reading.shape[1]] = reading
        top[58:61, 36 : 92 + (t * 17) % 302] = True
        top[27:47, 364:466:10] = True
        top[38:54, 462 - 3 * t : 470 - 3 * t] = True
    if tag == "caption":
        top = np.zeros((h, w), bool)
        if 4 <= t <= 7 or 16 <= t <= 19:
            word = "WAIT HERE"
        elif light:
            word = "ROAD TO THE WEST"
        else:
            word = "FERRY AT DUSK"
        m = glyphs(word, 5)
        col = (w - m.shape[1]) // 2
        top[41:71, col : col + m.shape[1]] = m
    if tag == "marker":
        angle = 0.075 * (t - 9.0)
        u = dx * np.cos(angle) + dy * np.sin(angle)
        v = dy * np.cos(angle) - dx * np.sin(angle)
        top = ((abs(u) < 100) & (abs(v) < 3)) | ((abs(u - 86) + abs(v) < 30) & (abs(v) > 1))
        top |= (abs(v) < 11) & (abs(u + 77) < 2)
        top |= (abs(v) < 7) & (abs(np.mod(u, 11.0) - 5.0) < 1) & (abs(u) < 52)
    rgba[grow(top, 2)] = outline
    rgba[top] = front
    return rgba


def layer(tag, t, h):
    x, y, w, height = LAYERS[tag]
    fg = tile(tag, t).astype("f")
    fg[:, :, 3] *= 1.0 / 255.0
    fg[:, :, :3] *= fg[:, :, 3:]
    if h == 540:
        # Integrate premultiplied colors over each input pixel.
        fg = fg.reshape(height // 2, 2, w // 2, 2, 4).mean((1, 3))
    elif h == 720:
        # Each three output samples cover two input pixels along this axis.
        for k in (0, 1):
            a = fg.swapaxes(0, k)
            out = (2 * a[::3] + a[1::3]) / 3.0, (a[1::3] + 2 * a[2::3]) / 3.0
            fg = np.stack(out, axis=1).reshape(-1, *a.shape[1:]).swapaxes(0, k)
    elif h != 1080:
        raise ValueError(h)
    return y * h // 1080, x * h // 1080, fg


def paint(frame, t):
    height = frame.shape[0]
    out = frame.copy()
    for name in LAYERS:
        row, col, fg = layer(name, t, height)
        view = out[row : row + fg.shape[0], col : col + fg.shape[1], :3]
        view[:] = np.rint(np.clip(fg[:, :, :3] + view * (1.0 - fg[:, :, 3:]), 0.0, 255.0)).astype("u1")
    return out


def alpha(t):
    result = np.zeros((1080, 1920), "u1")
    for name, (x, y, w, h) in LAYERS.items():
        result[y : y + h, x : x + w] = tile(name, t)[:, :, 3]
    return result


def frames(path, height, exact):
    shape = (height, height * 16 // 9, 4)
    size = shape[0] * shape[1] * 4
    count, left = divmod(path.stat().st_size, size)
    if left or count < COUNT or (exact and count != COUNT):
        raise ValueError(f"unexpected stream length for {height}p in {path}")
    with path.open("rb") as f:
        for t in range(COUNT):
            pixels = f.read(size)
            if len(pixels) != size:
                raise ValueError(f"short read at frame {t}")
            yield np.frombuffer(pixels, "u1").reshape(shape)
        if exact and f.read(1):
            raise ValueError("unexpected extra output")


def prepare(source, folder, height):
    if height not in (540, 720):
        raise ValueError("expected 540p or 720p input")
    signals = frames(source, height, False)
    paths = [folder / key / "input.rgba" for key in ("clean", "overlay")]
    folder.mkdir(parents=True, exist_ok=False)
    for p in paths:
        p.parent.mkdir()
    a, b = hashlib.sha256(), hashlib.sha256()
    with paths[0].open("xb") as first, paths[1].open("xb") as second:
        for t, sample in enumerate(signals):
            if np.any(sample[..., 3] != 255):
                raise ValueError("expected opaque input")
            marked = paint(sample, t)
            a.update(sample)
            b.update(marked)
            first.write(sample)
            second.write(marked)
    proof = dict(version=1, frames=COUNT, height=height, clean=a.hexdigest(), overlay=b.hexdigest())
    # Do not publish a manifest until the pair has passed readback.
    check(folder, proof)
    with (folder / "pair.json").open("x", encoding="ascii") as f:
        json.dump(proof, f, indent=2)
    return proof


def check(folder, proof):
    if proof.get("version") != 1 or proof.get("frames") != COUNT or proof.get("height") not in (540, 720):
        raise ValueError("unsupported pair")
    a, b = hashlib.sha256(), hashlib.sha256()

    def stream(name):
        return frames(folder / name / "input.rgba", proof["height"], True)

    for t, (clean, overlay) in enumerate(zip(stream("clean"), stream("overlay"), strict=True)):
        if np.any(clean[..., 3] != 255) or not np.array_equal(paint(clean, t), overlay):
            raise ValueError(f"mismatched pair at frame {t}")
        a.update(clean)
        b.update(overlay)
    if proof["clean"] != a.hexdigest() or proof["overlay"] != b.hexdigest():
        raise ValueError("pair hashes changed")


def compare(a, b, target, current, seen, outside):
    """Distinguish visible ink, uncovered screen positions and distant changes."""
    change = np.abs(b[..., :3].astype("i2") - a[..., :3])
    peak = np.maximum(np.maximum(change[:, :, 0], change[:, :, 1]), change[:, :, 2])
    # Both outputs have the same reference where the overlay is absent.
    err = np.abs(b[..., :3].astype("i2") - target[..., :3])
    before = np.abs(a[..., :3].astype("i2") - target[..., :3])
    strong = peak > 20
    uncover = seen & (current == 0)
    severe = (peak > 48) & outside
    blank = not bool(current.any())

    def count(mask):
        return int(np.count_nonzero(mask))

    # Restrict the signed error comparison to positions with the same target.
    def effect(mask):
        n = count(mask)
        signed = int(err[mask].sum()) - int(before[mask].sum())
        return dict(pixels=n, delta_mae=signed / (3 * n) if n else None)

    return dict(
        hidden=blank,
        cleared=effect(strong & blank),
        uncovered=effect(strong & uncover),
        distant=effect(strong & outside),
        severe=effect(severe),
        peak=int(peak.max()),
        rgb_sse=int(np.square(err, dtype=np.int32).sum(dtype=np.int64)),
    ), err


def measure(clean, overlay, reference):
    # Union over the entire trajectory, with an eight-pixel margin for spatial support.
    footprint = np.zeros((1080, 1920), bool)
    for t in range(COUNT):
        footprint |= alpha(t) > 0
    outside = ~grow(footprint, 8)
    seen = np.zeros_like(footprint)
    source, target, left, right = [hashlib.sha256() for _ in range(4)]
    rows = []
    visible = {key: [] for key in [*LAYERS, "all"]}
    for t, (a, b, g) in enumerate(zip(clean, overlay, reference, strict=True)):
        if any(v.shape != (1080, 1920, 4) or v.dtype != np.uint8 for v in (a, b, g)):
            raise ValueError("expected 1080p RGBA8")
        if np.any(a[..., 3] != 255) or np.any(b[..., 3] != 255):
            raise ValueError("expected opaque predictions")
        current = alpha(t)
        seen |= current > 0
        gt = paint(g, t)
        left.update(a)
        right.update(b)
        source.update(g)
        target.update(gt)
        if t < START:
            continue
        frame, err = compare(a, b, gt, current, seen, outside)
        rows.append(dict(frame=t, **frame))
        ink = current >= 222
        if ink.any():
            visible["all"].append(float(err[ink].mean()))
        for name, (x, y, w, h) in LAYERS.items():
            region = np.s_[y : y + h, x : x + w]
            mask = ink[region]
            if mask.any():
                visible[name].append(float(err[region][mask].mean()))
    if len(rows) != COUNT - START:
        raise ValueError("wrong number of frames")

    def pooled(key):
        n = sum(r[key]["pixels"] for r in rows)
        change = sum((r[key]["delta_mae"] or 0) * r[key]["pixels"] for r in rows)
        return dict(pixels=n, delta_mae=change / n if n else None)

    return dict(
        hashes=dict(
            clean=left.hexdigest(),
            overlay=right.hexdigest(),
            reference=source.hexdigest(),
            composite=target.hexdigest(),
        ),
        ink={k: float(np.mean(v)) for k, v in visible.items()},
        cleared=pooled("cleared"),
        rgb_rmse=(sum(r["rgb_sse"] for r in rows) / (len(rows) * 1080 * 1920 * 3)) ** 0.5,
        uncovered=pooled("uncovered"),
        distant=pooled("distant"),
        severe=pooled("severe"),
        frames=rows,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    make = actions.add_parser("prepare")
    make.add_argument("height", type=int, choices=(540, 720))
    make.add_argument("input", type=Path)
    make.add_argument("folder", type=Path)
    score = actions.add_parser("score")
    for name in ("folder", "reference", "clean", "overlay"):
        score.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        result = prepare(args.input, args.folder, args.height)
    else:
        if args.clean.samefile(args.overlay):
            raise ValueError("provide two independent outputs")
        proof = json.loads((args.folder / "pair.json").read_text(encoding="ascii"))
        check(args.folder, proof)
        result = dict(
            pair=proof,
            **measure(
                frames(args.clean, 1080, True),
                frames(args.overlay, 1080, True),
                frames(args.reference, 1080, False),
            ),
        )
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
