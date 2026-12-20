"""Assemble a clean ZeroSR Windows or Android kit. No recursive directory copies."""
import argparse
import hashlib
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MODELS = ("ZeroSR15.z15", "ZeroSR20.z20", "Sintel15.z15", "Sintel20.z20",
          "Grid15.g15", "Grid20.g20", "Grid15Lite.g15", "Grid20Lite.g20", "NOTICE.txt")
SHADERS = ("live lab crossing sweep grid history lines turn recurrent_camera recurrent "
           "recurrent_weights stroke_weights area_weights art_area_weights line_weights "
           "matched_weights history_weights phase_weights resolve_weights").split()


def bundle(platform, build, shaders, output):
    files = {"README.md": ROOT / "distribution" / (platform + ".md")}
    for name in MODELS:
        files[name] = ROOT / "direct15" / name
    if platform == "windows":
        arena = ROOT / "build" / "arena"
        files["Arena.md"] = arena / "README.md"
        files["zsr.exe"] = build / "zsr.exe"
        for name in ("live.exe", "Capture.cmd", "Benchmark.cmd", *(x+".hlsl" for x in SHADERS)):
            files[name] = arena / name
    else:
        for name in ("zsr", "zsr-turnip", "loader/libmain_hook.so", "loader/libhook_impl.so",
                     "loader/LICENSE-adrenotools", "loader/LICENSE-linkernsbypass"):
            files[name] = build / name

    manifest = shaders / "shaders.txt"
    files["shaders/shaders.txt"] = manifest
    names = [line.split()[0] for line in manifest.read_text("ascii").splitlines() if line.strip()]
    if len(names) != 73 or len(set(names)) != len(names):
        raise ValueError("expected all 73 distinct RC1 shader modules")
    for name in names:
        if not re.fullmatch("[A-Za-z0-9_]+", name):
            raise ValueError("invalid shader name")
        files["shaders/"+name+".spv"] = shaders / (name+".spv")

    data = {key: path.read_bytes() for key, path in sorted(files.items())}
    for name, payload in data.items():
        if not payload or (name.endswith(".spv") and payload[:4] != bytes.fromhex("03022307")):
            raise ValueError("bad payload " + name)
    data["SHA256SUMS.txt"] = "".join(
        hashlib.sha256(value).hexdigest()+"  "+name+"\n" for name, value in data.items()
    ).encode("ascii")
    with zipfile.ZipFile(output, "x") as archive:
        for name, value in data.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = (0o100755 if name in ("zsr", "zsr-turnip") else 0o100644) << 16
            archive.writestr(info, value, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() or any(archive.read(name) != value for name, value in data.items()):
            raise ValueError("invalid archive")
    print(hashlib.sha256(output.read_bytes()).hexdigest(), output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("windows", "android"))
    parser.add_argument("build", type=Path, help="directory with Vulkan executable(s)")
    parser.add_argument("shaders", type=Path)
    parser.add_argument("output", type=Path)
    bundle(**vars(parser.parse_args()))
