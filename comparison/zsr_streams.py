"""Read the Windows arena's byte streams without loading a clip into memory."""

import hashlib
import re
from pathlib import Path

import numpy as np


def size_at(height):
    if height not in (540, 720, 1080):
        raise ValueError("expected a 540p/720p source or 1080p output")
    return height, height * 16 // 9


def frame_count(path, height):
    h, w = size_at(height)
    frames, extra = divmod(Path(path).stat().st_size, 4 * w * h)
    if extra or frames == 0:
        raise ValueError(f"empty or partial RGBA frames in {path}")
    return frames


def named(values):
    result = {}
    for entry in values:
        key, sep, path = entry.partition("=")
        if (not sep or not path or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_+-]*", key)
                or key.lower() in {s.lower() for s in result}):
            raise ValueError("expected unique simple names in NAME=PATH")
        result[key] = Path(path)
    if not result:
        raise ValueError("no inputs")
    return result


class Records:
    """Use with ExitStack. Reading every record obtains a digest in the same pass."""

    def __init__(self, stack, path, length, count):
        self.handle = stack.enter_context(Path(path).open("rb"))
        self.length = length
        self.remaining = count
        if count < 0 or self.handle.seek(0, 2) != length * count:
            raise ValueError(f"{path}: expected {count} records of {length} bytes")
        self.handle.seek(0)
        self.hasher = hashlib.sha256()

    def read(self):
        if not self.remaining:
            raise EOFError("no records left")
        raw = bytearray(self.length)
        if self.handle.readinto(raw) != self.length:
            raise EOFError("short record")
        self.hasher.update(raw)
        self.remaining -= 1
        return raw

    def digest(self):
        if self.remaining or self.handle.read(1):
            raise ValueError("incomplete stream or length changed during replay")
        return self.hasher.hexdigest()


class Images(Records):
    def __init__(self, stack, path, height, frames):
        self.h, self.w = size_at(height)
        super().__init__(stack, path, self.w * self.h * 4, frames)

    def rgb(self):
        return np.frombuffer(self.read(), np.uint8).reshape(self.h, self.w, 4)[..., :3]


class Trust(Records):
    """HistoryCut decisions from --sr-trust, one six-float Lines record from t=1."""

    def __init__(self, stack, path, frames):
        if frames < 2:
            raise ValueError("trust needs at least one pair")
        super().__init__(stack, path, 6 * 4, frames - 1)

    def score(self):
        row = np.frombuffer(self.read(), "<f4")
        if (not np.isfinite(row).all() or np.any(row[:3] < 0) or np.any(row[:3] > 1)
                or abs(row[3]) > 2 or row[4] not in (0, 1) or not 0 <= row[5] <= 1):
            raise ValueError("invalid Lines trust record")
        return float(row[0])


class Refined(Records):
    """One camera record and one XY/error/length² cell per 4×4 source pixels, from t=1."""

    def __init__(self, stack, path, height, frames):
        if height not in (540, 720) or frames < 1:
            raise ValueError("expected 540p or 720p motion for a non-empty clip")
        self.h, self.w = (n // 4 for n in size_at(height))
        super().__init__(stack, path, (16 + self.w * self.h * 4) * 4, frames - 1)

    def xy(self):
        data = np.frombuffer(self.read(), "<f4")
        cell = data[16:].reshape(self.h, self.w, 4)
        if not np.isfinite(data).all() or np.max(np.abs(cell[..., :2])) > 16384:
            raise ValueError("invalid refined field")
        if not np.allclose(cell[..., 3], cell[..., 0] ** 2 + cell[..., 1] ** 2,
                           rtol=3e-6, atol=1e-6):
            raise ValueError("bad refined field stride or squared length")
        return cell[..., :2]


def phases(frames, cuts, warmup):
    """Scoring annotations only. Indices point to the first frame of the new shot."""
    cuts = list(cuts)
    if (frames < 1 or warmup < 1 or cuts != sorted(set(cuts))
            or any(t <= 0 or t >= frames for t in cuts)):
        raise ValueError("invalid clip length, warmup or cut indices")
    origin = 0
    for t in range(frames):
        if t in cuts:
            origin = t
        age = t - origin
        if age >= warmup:
            phase = "warm"
        elif not origin:
            phase = "startup"
        else:
            phase = "cut" if age == 0 else "recovery"
        yield phase, age
