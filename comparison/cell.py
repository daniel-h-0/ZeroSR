"""Verify an external .z20 or .z15 without replacing any installed upscaler."""

import argparse
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np


def local_module(path):
    spec = importlib.util.spec_from_file_location("cell_check_" + path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cpu = local_module(Path(__file__).resolve().parents[1] / "direct15" / "check.py")


def side_for(model):
    if model.suffix not in (".z15", ".z20"):
        raise ValueError("expected a .z15 or .z20 model")
    return 4 if model.suffix == ".z20" else 3


def arrays_for(model, weights):
    """Load unfurled training parameters if available, otherwise test the folded file."""
    if weights is None:
        return model
    with np.load(weights, allow_pickle=False) as z:
        names = [f"convs_{k}_weight" for k in range(len(model))]
        if sorted(z.files) != sorted(names):
            raise ValueError("expected the ZeroSRCell convolution arrays")
        arrays = [z[k] for k in names]
    for a, b in zip(arrays, model):
        if a.shape != b.shape or a.dtype != np.float32 or not np.isfinite(a).all():
            raise ValueError("invalid weight shape, type or value")
    return arrays


def kit_check(kit, model, weights):
    import torch

    kit_file = kit / "zsr_model.py"
    cls = local_module(kit_file).ZeroSRCell
    torch.set_num_threads(1)
    net = cls(depth=len(model), width=model[0].shape[0]).eval()
    params = arrays_for(model, weights)
    with torch.inference_mode(), tempfile.TemporaryDirectory() as folder:
        for layer, w in zip(net.convs, params, strict=True):
            layer.weight.copy_(torch.from_numpy(w))
        exported = Path(folder) / "trial.z20"
        net.write_z20(str(exported))
        other = cpu.read(exported, 4)
        for actual, expected in zip(other, model, strict=True):
            np.testing.assert_allclose(actual, expected, atol=2.e-7, rtol=3.e-6)
        rng = np.random.default_rng(94)
        y = rng.integers(0, 256, size=(5, 1, 36, 48), dtype=np.uint8).astype("f") / 255
        y[0] = .0
        y[1] = 1.
        y[2] = .0
        y[2, 0, 0, 0] = 1.
        y[2, 0, -2, -1] = 1.
        y[3] = np.indices((36, 48)).sum(axis=0) % 2
        predicted = net(torch.from_numpy(y)).clamp(0, 1).numpy()[:, 0]
        reference = np.stack([cpu.reference(np.repeat(x[..., None], 3, axis=-1), model)[..., 0]
                              for x in y[:, 0]])
        np.testing.assert_allclose(predicted, reference, atol=3.e-5, rtol=1.e-5)
        print("kit SHA-256", hashlib.sha256(kit_file.read_bytes()).hexdigest())
        print("kit vs CPU peak in byte levels", np.max(np.abs(predicted - reference)) * 255)


def replay(model, weights, d3d=None, vulkan=None, shaders=None, modes=("32",)):
    side = side_for(model)
    inputs = cpu.patterns(side)
    results = {}
    with tempfile.TemporaryDirectory() as scratch:
        clip = Path(scratch)
        inputs.tofile(clip / "input.rgba")
        (clip / "cores").mkdir()
        # A built-in name is resolved beside live.exe. Use a distinct name even
        # when the candidate happens to be called ZeroSR20.z20.
        copied = clip / "cores" / ("candidate" + model.suffix)
        shutil.copyfile(model, copied)
        if copied.read_bytes() != model.read_bytes():
            raise ValueError("candidate copy changed")

        def verify(label, file):
            raw = np.fromfile(file, np.uint8).reshape(len(inputs), 1080, 1920, 4)
            print(label, "output SHA-256", hashlib.sha256(raw).hexdigest())
            cpu.verify(inputs, raw, weights)
            if results:
                name, first = next(iter(results.items()))
                delta = np.abs(first.astype(np.int16) - raw)[..., :3]
                print(label, "vs", name, "RGB MAE", float(delta.mean()), "peak", int(delta.max()))
            else:
                results[label] = raw

        if d3d:
            subprocess.run([d3d, "--sr-lab", clip, str(inputs.shape[1]), "spatial", copied.name],
                           check=True)
            verify("D3D", clip / "spatial" / "candidate.rgba")
        if vulkan:
            env = os.environ.copy()
            env.pop("ZSR_TRACE", None)
            for mode in modes:
                file = clip / ("result-" + mode + ".rgba")
                r = subprocess.run([vulkan, shaders, copied, clip, "spatial", mode, file, "1"],
                                   env=env, stdout=subprocess.PIPE, text=True, check=True)
                if f"completed 1 passes, {len(inputs)} frames per pass" not in r.stdout:
                    raise ValueError("missing Vulkan completion")
                verify("Vulkan " + mode, file)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("model", type=Path)
    p.add_argument("--kit", type=Path, help="trusted directory with ZeroSRCell, 2× only")
    p.add_argument("--weights", type=Path, help="the accompanying training weights.npz")
    p.add_argument("--d3d", type=Path, help="path to Windows live.exe")
    p.add_argument("--vulkan", type=Path, help="path to Vulkan replay executable")
    p.add_argument("--shaders", type=Path)
    p.add_argument("--backend", action="append", choices=("32", "16", "compact", "fast"))
    a = p.parse_args()
    if not (a.d3d or a.vulkan or a.kit):
        p.error("supply a trusted kit or one or more GPU runners")
    if bool(a.vulkan) != bool(a.shaders) or (a.backend and not a.vulkan):
        p.error("supply --vulkan and --shaders together")
    if a.weights and not a.kit:
        p.error("--weights requires --kit")
    if a.backend and len(a.backend) != len(set(a.backend)):
        p.error("choose each backend once")
    side = side_for(a.model)
    if a.kit and side != 4:
        p.error("ZeroSRCell writes a 2× model")
    print("model SHA-256", hashlib.sha256(a.model.read_bytes()).hexdigest())
    weights = cpu.read(a.model, side)
    if a.kit:
        kit_check(a.kit, weights, a.weights)
    if a.d3d or a.vulkan:
        replay(a.model, weights, a.d3d, a.vulkan, a.shaders, a.backend or ["32"])


if __name__ == "__main__":
    main()
