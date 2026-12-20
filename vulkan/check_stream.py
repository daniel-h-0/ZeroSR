"""Check binary streaming against file replay and exercise short reads."""
import argparse
from pathlib import Path
import subprocess
import tempfile


def check(exe, shaders, source):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for height, code in ((540, "20"), (720, "15")):
            w = height * 16 // 9
            # Nonuniform, moving inputs with a clean restart at each invocation.
            row = bytes((i * 53 + i // 7) % 256 for i in range(w * 4 + 128))
            raw = b"".join(row[i:i+w*4] * height for i in (0, 8, 20))
            (root / "input.rgba").write_bytes(raw)
            for name in (f"Grid{code}.g{code}", f"Grid{code}Lite.g{code}", f"ZeroSR{code}.z{code}"):
                model = source / "direct15" / name
                for mode in ("spatial", "lines4", "lines4+"):
                    dest = root / "out.rgba"
                    subprocess.run([exe, shaders, model, root, mode, "compact", dest, "1"],
                                   check=True, stdout=subprocess.DEVNULL, timeout=90)
                    out = subprocess.run([exe, "--stream", shaders, model, mode], input=raw,
                                         check=True, capture_output=True, timeout=90).stdout
                    if len(out) != 3*1920*1080*4 or dest.read_bytes() != out:
                        raise AssertionError((name, mode, "stream differs from file replay"))
                    dest.unlink()
                print(name, "spatial, Lines 4 and Detail passed", flush=True)
            for data in (b"", raw[:-1]):
                p = subprocess.run([exe, "--stream", shaders, model], input=data,
                                   capture_output=True, timeout=90)
                if not p.returncode or len(p.stdout) % (1920*1080*4):
                    raise AssertionError("empty or truncated input")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("shaders", type=Path)
    args = parser.parse_args()
    check(args.exe.resolve(), args.shaders.resolve(), Path(__file__).resolve().parents[1])
