"""Build a checked correction stream for the external branch of ZeroSR.

By default run the eight-bit NumPy reference. With --trace reuse a Vulkan
ZSR_TRACE file and report differences against the same graph on its actual
luma bytes. Checksums guard against stale inputs, not hostile files.
"""

import argparse
import struct
import sys
from contextlib import nullcontext
from pathlib import Path

import numpy as np

HEADER = struct.Struct("<4I")
TRACE = 0x3154535A
CORRECTION = 0x3152535A
TRACE20 = 0x3254535A
CORRECTION20 = 0x3252535A
OUTPUT = 1920 * 1080


def checksum(raw):
    value = 2166136261
    for c in raw:
        value = ((value ^ c) * 16777619) & 0xFFFFFFFF
    return value


def format_for(phases):
    if phases == 9:
        return 1280, 720, TRACE, CORRECTION
    if phases == 16:
        return 960, 540, TRACE20, CORRECTION20
    raise ValueError("unsupported correction layout")


def put(f, index, frame_sum, raw, phases=9):
    if len(raw) != OUTPUT:
        raise ValueError("wrong correction length")
    f.write(HEADER.pack(format_for(phases)[3], index, frame_sum, checksum(raw)))
    f.write(raw)


def read_trace(f, index, frame_sum, expected, phases=9):
    head = f.read(HEADER.size)
    if len(head) != HEADER.size:
        raise ValueError("short trace header")
    magic, t, frame_hash, value = HEADER.unpack(head)
    if (magic, t, frame_hash) != (format_for(phases)[2], index, frame_sum):
        raise ValueError(f"trace does not match frame {index}")
    cells = np.frombuffer(f.read(expected.size), np.uint8).reshape(expected.shape)
    raw = f.read(OUTPUT)
    if len(raw) != OUTPUT or checksum(raw) != value:
        raise ValueError(f"bad correction checksum at frame {index}")
    if np.max(np.abs(cells.astype(np.int16) - expected)) > 1:
        raise ValueError(f"unexpected packed luma at frame {index}")
    return cells, raw


def convert(src, clip, packed, output, trace=None):
    sys.path.insert(0, str(src))
    from networks import quantize as lab

    q, plan = lab.sim.Q8.read(packed / "quant.txt", packed / "plan.txt")
    if q.enc[plan[-1]["name"]] != (lab.RADIUS / 127, -128):
        raise ValueError("unexpected correction scale")
    phases = plan[-1]["cout"]
    width, height, _, _ = format_for(phases)
    pixels = width * height
    path = clip / "input.rgba"
    n, r = divmod(path.stat().st_size, pixels * 4)
    if n == 0 or r:
        raise ValueError(f"expected complete {height}p input")
    if trace and trace.stat().st_size != n * (HEADER.size + pixels + OUTPUT):
        raise ValueError("expected one trace record per input")
    with (
        path.open("rb") as f,
        trace.open("rb") if trace else nullcontext() as side,
        output.open("xb") as dst,
    ):
        for i in range(n):
            data = f.read(pixels * 4)
            frame_sum = checksum(data)
            rgb = np.frombuffer(data, np.uint8).reshape(height, width, 4)[:, :, :3].astype(np.float32)
            y = np.rint(rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32))
            cells = lab.fold(y.astype(np.uint8)[None])
            if side:
                cells, raw = read_trace(side, i, frame_sum, cells, phases)
            else:
                raw = lab.infer(cells, q, plan).tobytes()
            if side:
                predicted = lab.infer(cells, q, plan)
                err = np.abs(
                    predicted.astype(np.int16) - np.frombuffer(raw, np.uint8).reshape(predicted.shape)
                )
                print(
                    i,
                    "code MAE",
                    float(err.mean()),
                    "peak",
                    int(err.max()),
                    "above four",
                    int((err > 4).sum()),
                )
            put(dst, i, frame_sum, raw, phases)
    print("frames", n)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    convert(args.source.resolve(), args.clip, args.plan, args.out, args.trace)
