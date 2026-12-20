"""Verify that the Android packager refuses mismatched shader sets before creating a ZIP."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def check(build, shaders):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        stage = root / "shaders"
        stage.mkdir()
        for source in [shaders / "shaders.txt", shaders / "shaders.sha256", *shaders.glob("*.spv")]:
            shutil.copyfile(source, stage / source.name)

        def run(label, error=None):
            out = root / (label + ".zip")
            result = subprocess.run([sys.executable, "-I", Path(__file__).with_name("package.py"),
                                     "android", build, stage, out], capture_output=True, text=True)
            if error:
                if not result.returncode or error not in result.stderr or out.exists():
                    raise AssertionError((label, result.stderr))
            elif result.returncode or not out.is_file():
                raise AssertionError(result.stderr)
            return out

        first = run("reference")
        if first.read_bytes() != run("repeat").read_bytes():
            raise AssertionError("non-reproducible ZIP")
        manifest = stage / "shaders.txt"
        text = manifest.read_text("ascii")
        manifest.write_text(text.replace("Pack8 Pack8", "Pack8 Wrong", 1), encoding="ascii")
        run("stale", "shader manifest differs")
        manifest.write_text(text, encoding="ascii")
        # These outputs have identical entry points and descriptor bindings.
        shutil.copyfile(stage / "FoldY32.spv", stage / "FoldY16.spv")
        run("substitution", "shader bytes changed")
        shutil.copyfile(shaders / "FoldY16.spv", stage / "FoldY16.spv")
        shutil.copyfile(stage / "Line4HistoryResolve.spv", stage / "Line4HistoryResolve16.spv")
        run("precision", "unexpected Float16 capability")
        shutil.copyfile(shaders / "Line4HistoryResolve16.spv", stage / "Line4HistoryResolve16.spv")
        shutil.copyfile(stage / "Gray.spv", stage / "Pack8.spv")
        run("mixed", "expected one compute entry point")
        (stage / "Pack8.spv").write_bytes(bytes.fromhex("03022307"))
        run("short", "truncated SPIR-V")
        print("Reproducible ZIP and shader refusal checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("shaders", type=Path)
    check(**vars(parser.parse_args()))
