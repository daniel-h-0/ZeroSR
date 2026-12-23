"""Compile the portable subset of the desktop lab for Vulkan 1.1."""

import argparse
import concurrent.futures
import hashlib
import re
import struct
import subprocess as sp
from pathlib import Path


def part(x, start, stop):
    a = x.index(start)
    return x[a : x.index(stop, a)]


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"expected one shader declaration containing {old!r}")
    return text.replace(old, new)


def source(src):
    lab = (src / "shaders" / "lab.hlsl").read_text(encoding="utf-8")
    live = (src / "shaders" / "live.hlsl").read_text(encoding="utf-8")
    his = (src / "shaders" / "history.hlsl").read_text(encoding="utf-8")
    # Limit the compilation unit to motion, interpolation and reconstruction.
    # The optional upscalers and the test renderer have no dependencies here.
    text = "\n".join(
        [
            part(lab, "cbuffer C :", "// ---- the world"),
            part(lab, "RWTexture2D<unorm float4> out_color", "[numthreads"),
            part(lab, "// ---- motion from", "float2 turned("),
            part(lab, "Texture2D<float4> aux :", "[numthreads"),
            part(lab, "Texture2D<float4> area_tex", "RWTexture2D<unorm float4> out_aux"),
            part(live, "Texture2DArray<float4> nin", "float4 nn_snap"),
            part(live, "static const float3 K709", "// ---- any single-picture network").replace(
                "nq.z > 0", "false"
            ),
            part(live, "Texture2D<float4> showA", "#include"),
            part(his, '#include "history_weights.hlsl"', "#ifdef ART_AREA"),
            part(his, "RWTexture2D<float4> historyField", "// A second, spatial controller"),
            Path(__file__).with_name("bridge.hlsl").read_text(encoding="utf-8"),
            Path(__file__).with_name("cell.hlsl").read_text(encoding="utf-8"),
        ]
    )
    text = replace_once(
        text,
        "RWTexture2D<unorm float4> out_color",
        '[[vk::image_format("rgba8")]] RWTexture2D<float4> out_color',
    )
    text = replace_once(
        text,
        "RWTexture2DArray<float4> nout",
        "[[vk::image_format(NETFMT)]] RWTexture2DArray<float4> nout",
    )
    text = replace_once(
        text,
        "RWTexture2D<float2> out_motion",
        "[[vk::image_format(MOTIONFMT)]] RWTexture2D<float2> out_motion",
    )
    text = replace_once(
        text, "RWTexture2D<float> out_gray", "[[vk::image_format(GRAYFMT)]] RWTexture2D<float> out_gray"
    )
    text = replace_once(
        text,
        "RWTexture2D<float4> historyField",
        "[[vk::image_format(FIELDFMT)]] RWTexture2D<float4> historyField",
    )
    # Discard excess lanes on odd levels and on the 180- and 135-row refinement grids.
    # This runner does not require robust image access.
    for name in ("Gray", "Shrink", "Flow", "WideFlow", "Median", "HistoryGradient", "HistoryRefine"):
        p = text.index("{", text.index("void " + name + "(")) + 1
        dest = (
            "out_gray"
            if name in ("Gray", "Shrink")
            else "historyField"
            if name in ("HistoryGradient", "HistoryRefine")
            else "out_motion"
        )
        text = (
            text[:p]
            + f" uint w_,h_; {dest}.GetDimensions(w_,h_); if (id.x>=w_ || id.y>=h_) return; "
            + text[p:]
        )
    return text


def half_controller(src, text):
    """Only narrow vector math in generated MLPs, including the activations."""
    text = replace_once(text, '#include "lines.hlsl"', (src / "shaders" / "lines.hlsl").read_text(encoding="utf-8"))
    for name in ("phase", "matched", "line"):
        header = name + "_weights.hlsl"
        block = (src / "shaders" / header).read_text(encoding="utf-8")
        block = re.sub(r"\bfloat([234])\b", r"half\1", block)
        block = block.replace("max(0, ", "max(half(0), ")
        if "half4 " not in block or "max(half(0), " not in block or re.search(r"\bfloat\w*\b", block):
            raise ValueError(f"unexpected controller types or activation in {header}")
        text = replace_once(text, f'#include "{header}"', block)
    # The generated projection can narrow independently of the sampling
    # code. The packed build selects additional conversions in HLSL.
    text = replace_once(text, '#include "recurrent.hlsl"', (src / "shaders" / "recurrent.hlsl").read_text(encoding="utf-8"))
    block = (src / "shaders" / "recurrent_weights.hlsl").read_text(encoding="utf-8")
    block = re.sub(r"\bfloat4\b", "half4", block)
    block = block.replace("0.2 * ", "half(0.2) * ").replace("+ 0.5)", "+ half(0.5))")
    if (block.count("void project") != 21 or "saturate(half(0.2) * " not in block
            or "half4 finishProjection(" not in block or re.search(r"\bfloat\w*\b", block)):
        raise ValueError("unexpected recurrent controller layout")
    return replace_once(text, '#include "recurrent_weights.hlsl"', block)


def bindings(raw, *, name, entry, require_half):
    # Reflect OpDecorate Binding operands after dead resource removal.
    # The runner has a single descriptor set. -fvk-*-shift maps the D3D
    # namespaces to disjoint ranges within it.
    if len(raw) < 20 or len(raw) % 4:
        raise ValueError("truncated SPIR-V")
    words = struct.unpack(f"<{len(raw) // 4}I", raw)
    if words[0] != 0x07230203:
        raise ValueError("not SPIR-V")
    i = 5
    b = []
    float16 = False
    kernels = []
    while i < len(words):
        n, opcode = words[i] >> 16, words[i] & 65535
        if not n or i + n > len(words):
            raise ValueError("bad SPIR-V")
        if opcode == 15:  # OpEntryPoint: model, id, NUL-terminated name, optional interfaces
            if n < 4:
                raise ValueError("truncated OpEntryPoint")
            label, nul, _ = raw[(i+3)*4:(i+n)*4].partition(b"\0")
            if not nul:
                raise ValueError("unterminated OpEntryPoint name")
            kernels.append((words[i+1], label))
        if opcode == 17 and n == 2 and words[i + 1] == 9:  # OpCapability Float16
            float16 = True
        if opcode == 71:
            if n < 3:
                raise ValueError("truncated OpDecorate")
            kind = words[i + 2]
            if kind in (33, 34):
                if n != 4:
                    raise ValueError("invalid set or binding")
                if kind == 34 and words[i + 3]:
                    raise ValueError("expected set zero")
                if kind == 33:
                    b.append(words[i + 3])
        i += n
    if kernels != [(5, entry.encode("ascii"))]:
        raise ValueError(f"{name}: expected one compute entry point named {entry}")
    if float16 != require_half:
        raise ValueError(f"unexpected Float16 capability in {name}")
    if not b or len(b) != len(set(b)):
        raise ValueError((name, b))
    return " ".join(map(str, sorted(b)))


def check_history_layout(manifest):
    reflected = dict(m.split(" ", 1) for m in manifest)
    for upgraded, original in (("Line2HistoryCamera", "P2HistoryCamera"),
                               ("Line2HistoryConsensus", "LineHistoryConsensus"),
                               ("Line2HistoryResolve", "LineHistoryResolve"),
                               ("Line3HistoryConsensus", "LineHistoryConsensus"),
                               ("Line3HistoryResolve", "LineHistoryResolve"),
                               ("Line3PackedHistoryResolve16", "Line3HistoryResolve16"),
                               ("Line4HistoryCamera", "Line3HistoryCamera"),
                               ("Line4HistoryConsensus", "LineHistoryConsensus"),
                               ("Line4HistoryResolve", "LineHistoryResolve"),
                               ("Line4PackedHistoryResolve16", "Line4HistoryResolve16"),
                               ("Line4HistoryContour", "LineHistoryContour")):
        if reflected[upgraded] != reflected[original]:
            raise ValueError(f"{upgraded} must keep the {original} bindings")
    base = set(reflected["Line2HistoryCamera"].split()[1:])
    if set(reflected["Line3HistoryCamera"].split()[1:]) != base | {"6", "7", "48"}:
        raise ValueError("Lines 3 camera needs both input gradients at t6 and t7 and a linear sampler")
    for name in ("R2HistoryResolve", "LineHistoryResolve", "Line2HistoryResolve",
                 "Line3HistoryResolve", "Line4HistoryResolve"):
        if reflected[name] != reflected[name + "16"]:
            raise ValueError(f"controller precision changed {name} resource bindings")
    if reflected["LineHistoryConsensus"] != reflected["P2HistoryConsensus"]:
        raise ValueError("Lines must reuse the Pivot 2 consensus inputs and outputs")
    if reflected["LineHistoryRefine"] != reflected["HistoryRefine"]:
        raise ValueError("Lines bridge must keep the same final refinement bindings")
    if set(reflected["LineHistoryBridge"].split()[1:]) != {"6", "7", "10", "33", "48"}:
        raise ValueError("Lines bridge requires both gradients, endpoint hints, sampler and motion output")
    base = set(reflected["HistoryGradient"].split()[1:])
    cut = set(reflected["LineHistoryGradient"].split()[1:])
    if "4" in base or cut != base | {"4"}:
        raise ValueError("Lines gradient requires the previous pair's trust at t4")
    # Compared with Resolve 2, Lines also reads the original local search
    # and the projected camera. They must remain separate from final flow.
    matched = set(reflected["R2HistoryResolve"].split()[1:])
    lines = set(reflected["LineHistoryResolve"].split()[1:])
    if matched & {"3", "15"} or lines != matched | {"3", "15"}:
        raise ValueError("Lines requires local motion at t3 and the fitted camera at t15")


def shader_jobs():
    jobs = []
    for p in [
        "Pack8",
        "Direct8",
        "Gray",
        "Shrink",
        "Flow",
        "WideSeeds",
        "WideFlow",
        "Median",
        "HistoryGradient",
        "HistoryRefine",
        "HistoryCamera",
        "HistoryConsensus",
        "HistoryCut",
        "HistoryResolve",
        "HistoryFinish",
        "HistoryContour",
        "DirectY",
        "DirectY20",
        "NnLast",
    ]:
        jobs.append((p, p, 1, 1, 32))
    for p in ["HistoryGradient", "HistoryBridge", "HistoryRefine"]:
        jobs.append(("Line" + p, p, 1, 1, 32))
    for prefix in ("Line2", "Line3", "Line4"):
        for p in ("HistoryCamera", "HistoryConsensus", "HistoryResolve"):
            jobs.append((prefix + p, p, 1, 1, 32))
        jobs.append((prefix + "HistoryResolve16", "HistoryResolve", 1, 1, 32))
    jobs.append(("Line4HistoryContour", "HistoryContour", 1, 1, 32))
    for prefix in ("Line3", "Line4"):
        jobs.append((prefix + "PackedHistoryResolve16", "HistoryResolve", 1, 1, 32))
    for prefix in ("R2", "Line"):
        for p in ["HistoryConsensus", "HistoryCut", "HistoryResolve", "HistoryContour"]:
            jobs.append((prefix + p, p, 1, 1, 32))
        jobs.append((prefix + "HistoryResolve16", "HistoryResolve", 1, 1, 32))
    for p in ["HistoryCamera", "HistoryConsensus"]:
        jobs.append(("Pvt" + p, p, 1, 1, 32))
        jobs.append(("P2" + p, p, 1, 1, 32))
    for precision in [16, 32]:
        for p in ["FoldY", "LumaY"]:
            jobs.append((p + str(precision), p, 1, 1, precision))
        for a, b in [(1, 4), (4, 4), (4, 3), (4, 1)]:
            jobs.append((f"Cell{a}{b}_{precision}", "Cell", a, b, precision))
    for b in (4, 3, 1):
        for backend in ("fast", "compact"):
            jobs.append((f"Cell4{b}_{backend}", "Cell", 4, b, 16))

    # Grid jobs specialize by first-layer flag and square output phase count.
    for tag, first, phases in [("First", 1, 0), ("Hidden", 0, 0), ("15", 0, 3), ("20", 0, 2)]:
        jobs.append((f"Grid{tag}_compact", "Grid", first, phases, 16))

    return jobs


def precision_flags(name):
    compact = name.endswith("_compact")
    return compact, compact or name.endswith("_fast"), name.endswith("HistoryResolve16")


def shader_manifest(jobs, read):
    """Reflect the same ordered set of modules during compilation and packaging."""
    manifest, checksums = [], []
    for name, entry, *_ in jobs:
        _, half, controller = precision_flags(name)
        raw = read(name)
        layout = bindings(raw, name=name, entry=entry, require_half=half or controller)
        checksums.append(f"{hashlib.sha256(raw).hexdigest()}  {name}.spv")
        manifest.append(f"{name} {entry} {layout}")
    check_history_layout(manifest)
    return manifest, checksums


def build(src, out, dxc, validator):
    out.mkdir(parents=True, exist_ok=True)
    file = out / "portable.hlsl"
    half_file = out / "portable-controller16.hlsl"
    text = source(src)
    file.write_text(text, encoding="utf-8")
    half_file.write_text(half_controller(src, text), encoding="utf-8")
    jobs = shader_jobs()

    def compile_one(job):
        name, entry, a, b, prec = job
        compact, half, controller = precision_flags(name)
        spec = {
            "ZSR_HALF": int(half),
            "ZSR_COMPACT": int(compact),
            "ZSR_RESOLVE": 1,
            "INS": a,
            "OUTS": b,
            "NETFMT": f'"rgba{prec}f"',
            "MOTIONFMT": '"rg32f"' if entry in ("HistoryConsensus", "HistoryBridge") else '"rg16f"',
            "GRAYFMT": '"r32f"' if entry == "HistoryCut" else '"r16f"',
            "FIELDFMT": '"rgba16f"' if entry == "HistoryGradient" else '"rgba32f"',
        }
        if name.startswith("Line4"):
            spec.update(ZSR_LINES4=1)
        if name.startswith(("Line3", "Line4")):
            spec.update(ZSR_LINES3=1)
        if name.endswith("PackedHistoryResolve16"):
            spec.update(ZSR_PACKED=1)
        if name.startswith(("Line2", "Line3", "Line4")):
            spec.update(ZSR_LINES2=1)
            if entry == "HistoryCamera":
                spec.update(ZSR_TURN_BATCHES=1)
        if name.startswith("Line"):
            spec.update(ZSR_LINES=1)
        if name.startswith(("R2", "Pvt", "P2", "Line")):
            spec.update(ZSR_MATCH=1, ZSR_SUPPORT=1)
        if name.startswith(("Pvt", "P2", "Line")):
            spec.update(ZSR_PIVOT=1)
        if name.startswith(("P2", "Line")):
            spec.update(ZSR_PIVOT2=1)
        dest = out / (name + ".spv")
        common = [
            str(dxc),
            "-T",
            "cs_6_2" if half or controller else "cs_6_0",
            "-E",
            entry,
            "-spirv",
            "-fspv-target-env=vulkan1.1",
            "-HV",
            "2018",
            "-O3",
            "-Wno-for-redefinition",
            "-I",
            str(src / "shaders"),
        ]
        if half or controller:
            common.append("-enable-16bit-types")
        for prefix, start in [("t", 0), ("b", 24), ("u", 32), ("s", 48)]:
            common += [f"-fvk-{prefix}-shift", str(start), "0"]
        shader = half_file if controller else file
        if entry == "Grid":
            shader = Path(__file__).with_name("grid.hlsl")
            spec = {"GRID_FIRST": a, "GRID_PHASES": b}
        cmd = common + [f"-D{k}={v}" for k, v in spec.items()] + ["-Fo", str(dest), str(shader)]
        p = sp.run(cmd, check=False, capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError(name + " " + (p.stderr + p.stdout)[:1200])
        sp.run([validator, "--target-env", "vulkan1.1", dest], check=True)

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(compile_one, jobs))
    manifest, checksums = shader_manifest(jobs, lambda name: (out / (name + ".spv")).read_bytes())
    (out / "shaders.sha256").write_text("\n".join(checksums) + "\n", encoding="ascii")
    (out / "shaders.txt").write_text("\n".join(manifest) + "\n", encoding="ascii")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--dxc", default="dxc")
    p.add_argument("--validator", default="spirv-val")
    a = p.parse_args()
    build(a.source.resolve(), a.out.resolve(), a.dxc, a.validator)
