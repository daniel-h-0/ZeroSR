"""Pack the local comparison and its original PNGs into one offline file."""

import argparse
import base64
import json
from pathlib import Path


def pack(root):
    html = (root / "index.html").read_text(encoding="utf-8")
    measurements = json.loads((root / "measurements.json").read_text(encoding="utf-8"))
    for entry in measurements["crops"]:
        for name in entry["files"]:
            if Path(name).name != name or not name.endswith(".png"):
                raise ValueError(f"Expected a local PNG, got {name}")
            token = json.dumps(name)
            if html.count(token) != 1:
                raise ValueError(f"Expected one occurrence of {name}")
            payload = base64.b64encode((root / name).read_bytes()).decode("ascii")
            html = html.replace(token, json.dumps("data:image/png;base64," + payload))
    return html


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New .html file to create")
    gallery = parser.add_mutually_exclusive_group()
    gallery.add_argument("--history", action="store_true", help="pack the 0.7.0 vs 0.8.0 short history comparison")
    gallery.add_argument("--camera", action="store_true", help="pack the 0.6.0 vs 0.7.0 turn comparison")
    gallery.add_argument("--color", action="store_true", help="pack the 0.8.0 vs 0.9.0 color comparison")
    gallery.add_argument("--steering", action="store_true", help="pack 0.9.0 versus 0.10.0 line repair")
    gallery.add_argument("--lettering", action="store_true", help="pack moving text and background controls")
    gallery.add_argument("--compass", action="store_true", help="pack the Lines 4 sliding text comparison")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    if args.compass:
        root = root / "compass"
    elif args.lettering:
        root = root / "lettering"
    elif args.steering:
        root = root / "steering"
    elif args.color:
        root = root / "color"
    elif args.history:
        root = root / "history"
    elif args.camera:
        root = root / "camera"
    result = pack(root)
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        output.write(result)
