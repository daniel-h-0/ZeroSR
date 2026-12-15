"""Bridge a trusted local ZeroSRNet kit and weight arrays to the arena. No targets are read."""

import argparse
import hashlib
import importlib.util
import json
from contextlib import ExitStack
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

from zsr_guard import advance, anchor
from zsr_streams import Images, Refined, Trust, frame_count, named
from zsr_warp import backward, luma, rgb_tensor, trust, warp


def kit_model(kit):
    path = Path(kit) / "zsr_model.py"
    spec = importlib.util.spec_from_file_location("arena_external", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ZeroSRNet, hashlib.sha256(path.read_bytes()).hexdigest()


def load_net(cls, path, device):
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError(f"unexpected weight file size in {path}")
    with np.load(path, allow_pickle=False) as arrays:
        d, channels, kh, kw = arrays["feature_weight"].shape
        m = sum(k.startswith("mapping_") and not k.startswith("mapping_act_")
                and k.endswith("_weight") for k in arrays.files)
        if not (1 <= d <= 64 and channels in (1, 6) and kh == kw == 5 and 0 <= m <= 16):
            raise ValueError(f"unexpected network in {path}")
        net = cls(d=d, m=m, temporal=channels == 6)
        state = {}
        for k, tensor in net.state_dict().items():
            value = arrays[k.replace(".", "_")]
            if (tuple(tensor.shape) != value.shape or value.dtype != np.float32
                    or not np.isfinite(value).all()):
                raise ValueError(f"invalid array {k} in {path}")
            state[k] = torch.from_numpy(value)
        if len(arrays.files) != len(state):
            raise ValueError(f"extra weights in {path}")
        net.load_state_dict(state, strict=True)
    return net.eval().to(device), {
        "width": d, "mapping": m, "recurrent": net.temporal,
        "weights_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def catrom2(rgb):
    """Separable Catmull-Rom at 2×, clamped edge taps, as in live.hlsl."""
    def rows(x):
        p = F.pad(x, (2, 2, 0, 0), mode="replicate")
        a, b, c, d, e = p[..., :-4], p[..., 1:-3], x, p[..., 3:-1], p[..., 4:]
        left = -3 * a + 29 * b + 111 * c - 9 * d
        right = -9 * b + 111 * c + 29 * d - 3 * e
        return torch.stack((left, right), -1).flatten(-2) / 128
    return rows(rows(rgb).transpose(2, 3)).transpose(2, 3)


def rgba8(base, prediction):
    rgb = base + (prediction.clamp(0, 1) - luma(base))
    rgba = torch.cat((rgb, torch.ones_like(prediction)), 1)
    return rgba.mul(255).round().clamp(0, 255).byte()[0].permute(1, 2, 0).contiguous().cpu().numpy()


@torch.inference_mode()
def predict(source, field, kit, paths, out, device, reset="auto", ablate=False,
            feedback="stock", trust_file=None):
    """Write each spatial core or direct recurrent result. Keep history in unclipped float."""
    frames = frame_count(source, 540)
    cls, pin = kit_model(kit)
    models, details = {}, {}
    for name, path in paths.items():
        models[name], details[name] = load_net(cls, path, device)
    recurrent = [name for name, model in models.items() if model.temporal]
    if reset not in ("auto", "never", "always") or not models:
        raise ValueError("missing model or unknown reset policy")
    if recurrent and frames > 1 and field is None and reset != "always":
        raise ValueError("provide a refined field for recurrent predictions")
    if trust_file is not None and (field is None or reset != "auto" or not recurrent):
        raise ValueError("use --trust with --field, automatic resets and a recurrent model")
    if feedback not in ("stock", "hold") or (feedback == "hold" and not recurrent):
        raise ValueError("choose stock feedback or supply a recurrent model for hold")
    names = list(models) + ([k + "_cold" for k in recurrent] if ablate else [])
    if len(set(n.lower() for n in names)) != len(names):
        raise ValueError("names conflict with reset controls")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    report = {"frames": frames, "kit_sha256": pin, "models": details, "policy": reset,
              "feedback": feedback, "reset_controls": ablate, "resets": [], "trust": []}
    with ExitStack() as stack:
        images = Images(stack, source, 540, frames)
        motion = Refined(stack, field, 540, frames) if field is not None else None
        decisions = Trust(stack, trust_file, frames) if trust_file is not None else None
        streams = {k: stack.enter_context((out / (k + ".rgba")).open("xb")) for k in names}
        digests = {k: hashlib.sha256() for k in names}
        last = None
        prior = {}

        def emit(key, yhat):
            pixels = rgba8(base, yhat)
            if not torch.isfinite(yhat).all().item():
                raise ValueError(f"non-finite prediction for {key} on frame {t}")
            digests[key].update(pixels)
            if streams[key].write(pixels) != pixels.nbytes:
                raise IOError(f"short write for {key}")

        for t in range(frames):
            rgb = rgb_tensor(images.rgb(), device) / 255
            y = (luma(rgb) * 255).round() / 255
            base = catrom2(rgb)
            score = None
            if t and motion is not None:
                xy = rgb_tensor(motion.xy(), device)
                score = decisions.score() if decisions is not None else trust(rgb, last, xy).item()
            drop = t == 0 or reset == "always" or (reset == "auto" and score == 0)
            report["trust"].append(score)
            controls = None
            if recurrent:
                if drop:
                    report["resets"].append(t)
                else:
                    grid, valid = backward(xy, base.shape[-2:], 2)
                    conf = F.avg_pool2d(valid.float(), 2)
                    if feedback == "hold":
                        controls = anchor(rgb, last, xy, y)
            for k, net in models.items():
                if k in recurrent and not drop:
                    history = warp(prior[k], grid)
                    if controls is None:
                        pred = net(y, history, conf)
                    else:
                        pred = advance(net, y, history, conf, prior[k], controls)
                else:
                    pred = net(y)
                emit(k, pred)
                if k in recurrent:
                    prior[k] = pred
                    if ablate:
                        emit(k + "_cold", pred if drop else net(y))
            last = rgb
        report["input_sha256"] = images.digest()
        report["field_sha256"] = motion.digest() if motion is not None else None
        report["trust_sha256"] = decisions.digest() if decisions is not None else None
        report["outputs"] = {k: v.hexdigest() for k, v in digests.items()}
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kit", required=True, type=Path, help="trusted directory containing zsr_model.py")
    p.add_argument("--input", type=Path, required=True, help="960×540 RGBA8")
    p.add_argument("--field", type=Path, help="adjacent refined fields exported by --sr-field")
    p.add_argument("--trust", type=Path, help="exact Lines reset scores from the matching --sr-trust run")
    p.add_argument("--net", action="append", required=True, metavar="NAME=weights.npz")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--reset", choices=("auto", "always", "never"), default="auto")
    p.add_argument("--feedback", choices=("stock", "hold"), default="stock",
                   help="optional low-motion guard and exact local repeat hold for recurrent models")
    p.add_argument("--ablate", action="store_true", help="also reset each recurrent model every frame")
    p.add_argument("--device", default="cpu")
    args = p.parse_args()
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cuda.matmul.allow_tf32 = False
    info = predict(args.input, args.field, args.kit, named(args.net), args.out,
                   args.device, args.reset, args.ablate, args.feedback, args.trust)
    with (args.out / "predictions.json").open("x", encoding="utf-8") as f:
        json.dump(info, f, indent=2, allow_nan=False)
    print(f"Wrote {len(info['outputs'])} streams of {info['frames']} frames")


if __name__ == "__main__":
    main()
