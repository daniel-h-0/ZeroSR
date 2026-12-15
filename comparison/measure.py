"""Score RGBA predictions against the same reference, cuts, border and refined motion."""

import argparse
import json
import math
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path

import torch

from zsr_streams import Images, Refined, frame_count, named, phases
from zsr_warp import backward, luma, rgb_tensor, warp


def contents(x, border):
    return x[..., border:-border, border:-border] if border else x


def sums(err, prev, sampling, border):
    """Inputs in byte levels. Include a transition only when its current frame is scored."""
    y = luma(err)
    rgb, cur = contents(err, border), contents(y, border)
    items = [rgb.square().sum(), rgb.abs().sum(), cur.square().sum(), cur.abs().sum()]
    pixels = cur.numel()
    has_motion = prev is not None and sampling is not None
    if prev is not None:
        items.append((cur - contents(prev, border)).abs().sum())
    if has_motion:
        grid, mask = sampling
        aligned = contents(warp(prev, grid), border)
        valid = contents(mask, border)
        items.extend([((cur - aligned).abs() * valid).sum(), valid.sum()])
    values = torch.stack(items).tolist()
    return {
        "pixels": pixels, "rgb_sq": values[0], "rgb_abs": values[1],
        "y_sq": values[2], "y_abs": values[3], "screen_n": pixels if prev is not None else 0,
        "screen_abs": values[4] if prev is not None else 0, "flow_n": pixels if has_motion else 0,
        "flow_abs": values[5] if has_motion else 0, "valid": int(values[6]) if has_motion else 0,
    }, y


def summarize(rows):
    def total(key):
        return sum(row[key] for row in rows)

    def mean(key, n):
        return total(key) / n if n else None

    def psnr(mse):
        # A perfect match has no finite dB value. Keep MSE=0 in JSON.
        return 10 * math.log10(255 ** 2 / mse) if mse else None

    n, valid = total("pixels"), total("valid")
    rgb_mse, y_mse = mean("rgb_sq", 3 * n), mean("y_sq", n)
    return {
        "frames": len(rows), "pixels": n, "rgb_mse": rgb_mse, "rgb_psnr": psnr(rgb_mse),
        "rgb_mae": mean("rgb_abs", 3 * n), "y_mse": y_mse, "y_psnr": psnr(y_mse),
        "y_mae": mean("y_abs", n), "screen_n": total("screen_n"),
        "screen_delta_mae": mean("screen_abs", total("screen_n")),
        "valid": valid, "eligible": total("flow_n"),
        "coverage": mean("valid", total("flow_n")), "warp_delta_mae": mean("flow_abs", valid),
    }


@torch.inference_mode()
def measure(truth, candidates, field=None, height=540, border=4, warmup=4, cuts=(), device="cpu"):
    if not candidates or not 0 <= border < 540:
        raise ValueError("invalid candidates or border")
    frames = frame_count(truth, 1080)
    schedule = list(phases(frames, cuts, warmup))
    results = {k: [] for k in candidates}
    report = {"frames": frames, "field_height": height if field else None, "cuts": list(cuts),
              "warmup": warmup, "border": border, "scores": {}, "per_frame": results}
    with ExitStack() as stack:
        reference = Images(stack, truth, 1080, frames)
        streams = {k: Images(stack, f, 1080, frames) for k, f in candidates.items()}
        motion = Refined(stack, field, height, frames) if field is not None else None
        last = {}
        for t, (phase, age) in enumerate(schedule):
            ref = rgb_tensor(reference.rgb(), device)
            sampling = None
            if t and motion is not None:
                xy = rgb_tensor(motion.xy(), device)
                if age:
                    sampling = backward(xy, ref.shape[-2:], 1080 / height, margin=border)
            for k, stream in streams.items():
                err = rgb_tensor(stream.rgb(), device) - ref
                prev = last[k] if age else None
                totals, last[k] = sums(err, prev, sampling, border)
                results[k].append({"t": t, "phase": phase, "age": age, **totals})
        report["truth_sha256"] = reference.digest()
        report["field_sha256"] = motion.digest() if motion is not None else None
        report["outputs"] = {k: v.digest() for k, v in streams.items()}
    for k, rows in results.items():
        groups = defaultdict(list)
        for row in rows:
            groups[row["phase"]].append(row)
        report["scores"][k] = {phase: summarize(group) for phase, group in groups.items()}
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--truth", type=Path, required=True)
    p.add_argument("--field", type=Path, help="refined motion, never the coarse motion.bin")
    p.add_argument("--height", type=int, choices=(540, 720), default=540)
    p.add_argument("--candidate", action="append", required=True, metavar="NAME=FILE.rgba")
    p.add_argument("--warmup", type=int, default=4)
    p.add_argument("--border", type=int, default=4)
    p.add_argument("--cut", type=int, action="append", default=[], help="index of first new frame")
    p.add_argument("--device", default="cpu")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    result = measure(a.truth, named(a.candidate), a.field, a.height, a.border, a.warmup, a.cut, a.device)
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, allow_nan=False)
    for name, scores in result["scores"].items():
        print(name, json.dumps(scores.get("warm", {}), allow_nan=False))


if __name__ == "__main__":
    main()
