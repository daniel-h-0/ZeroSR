"""Verify the published 12-frame crops and embed them in a single offline viewer."""
import argparse
import base64
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent


def frames(record):
    path = ROOT / record["file"]
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != record["sha256"]:
        raise ValueError(f"Unexpected sheet checksum for {path.name}")
    with Image.open(path) as image:
        if image.mode != "RGB" or image.size != (1024, 336):
            raise ValueError(f"Expected a 4 by 3 RGB sheet for {path.name}")
        pixels = np.asarray(image).reshape(3, 112, 4, 256, 3)
    record["src"] = "data:image/png;base64," + base64.b64encode(raw).decode("ascii")
    return pixels.transpose(0, 2, 1, 3, 4).reshape(12, 112, 256, 3).astype(np.int16)


def pack():
    data = json.loads((ROOT / "measurements.json").read_text(encoding="utf-8"))
    expected = {f"{scene}-{h}" for scene in ("hud", "strider", "dive", "squall") for h in (540, 720)}
    if set(data["cases"]) != expected:
        raise ValueError("Missing or unexpected comparison")
    for name, case in data["cases"].items():
        images = {key: frames(info) for key, info in case["sheets"].items()}
        for ref in ("native", "truth"):
            for key in ("stock", "grid", "lite"):
                error = np.abs(images[key] - images[ref]).sum(axis=(1, 2, 3)).tolist()
                if error != case["crop_absolute"][ref][key]:
                    raise ValueError(f"Unexpected {name} crop error for {key} against {ref}")
    template = (ROOT / "viewer.html").read_text(encoding="utf-8")
    before, after = template.split("/*DATA*/{}")
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    return before + payload + after


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new HTML file")
    args = parser.parse_args()
    html = pack()
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(html)
