"""Pack the local comparison and its original PNGs into one offline file."""

import argparse
import base64
import json
import re
from pathlib import Path


def inline(root, html):
    """Put the shared style and script into the page. The script continues the one before it."""
    html = re.sub(r'<link rel="stylesheet" href="([^"]+)">',
                  lambda m: "<style>\n" + (root / m[1]).read_text(encoding="utf-8") + "</style>", html)
    html = re.sub(r'</script>\n<script src="([^"]+)">',
                  lambda m: (root / m[1]).read_text(encoding="utf-8"), html)
    # Write the two column names of a text comparison out, as its published file has them.
    if names := re.search(r"<script>const names=(.*)</script>\n", html):
        html = html.replace(names[0], "")
        for i, name in enumerate(json.loads(names[1])):
            html = html.replace(f"'+names[{i}]+'", name)
    return html


def pack(root):
    html = inline(root, (root / "index.html").read_text(encoding="utf-8"))
    measurements = json.loads((root / "measurements.json").read_text(encoding="utf-8"))
    # A page opened from disk cannot fetch JSON, so some pages hold a copy of the crops.
    copy = re.search(r"const crops=(.*?);\n", html, re.S)
    if copy and json.loads(copy[1]) != measurements["crops"]:
        raise ValueError(f"{root.name}: the crops in index.html differ from measurements.json")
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
    group = parser.add_mutually_exclusive_group()
    for name, text in (
        ("history", "pack the 0.7.0 vs 0.8.0 short history comparison"),
        ("camera", "pack the 0.6.0 vs 0.7.0 turn comparison"),
        ("color", "pack the 0.8.0 vs 0.9.0 color comparison"),
        ("steering", "pack 0.9.0 versus 0.10.0 line repair"),
        ("lettering", "pack moving text and background controls"),
        ("compass", "pack the Lines 4 sliding text comparison"),
    ):
        group.add_argument("--" + name, action="store_const", dest="gallery", const=name, default="", help=text)
    args = parser.parse_args()
    result = pack(Path(__file__).resolve().parent / args.gallery)
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        output.write(result)
