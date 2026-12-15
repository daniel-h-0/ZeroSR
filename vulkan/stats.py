"""Compile ZeroSR kernels without submitting work. Save device-specific statistics."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def parse(text, names):
    """Preserve raw statistic names. Their units and meaning depend on the driver."""
    lines = text.splitlines()
    if not lines or not lines[0].startswith("device "):
        raise ValueError("missing Vulkan adapter line")
    kernels = {name: [] for name in names}
    report = {"adapter": lines[0], "kernels": kernels}
    if len(lines) > 1 and lines[1].startswith("verified driver "):
        report["verified_driver"] = lines.pop(1)[len("verified driver "):]
    for line in lines[1:]:
        fields = line.split("\t", 5)
        if len(fields) < 5 or fields[1] not in kernels:
            raise ValueError("malformed or unexpected statistic")
        kind, name, index = fields[:3]
        target = kernels[name]
        i = int(index)
        if kind == "executable" and i == len(target) and len(fields) == 5:
            target.append({"subgroup_size": int(fields[3]), "name": fields[4], "statistics": {}})
        elif kind == "stat" and 0 <= i < len(target) and len(fields) == 6:
            key, raw, description = fields[3:]
            stats = target[i]["statistics"]
            if key in stats or not key:
                raise ValueError("duplicate or empty statistic name")
            stats[key] = {"value": int(raw) if raw.lstrip("-").isdigit() else float(raw),
                          "description": description}
        else:
            raise ValueError("unexpected executable or statistic index")
    if not kernels or any(not rows or any(not row["statistics"] for row in rows)
                          for rows in kernels.values()):
        raise ValueError("incomplete statistics")
    return report


def digest(path):
    with path.open("rb") as source:
        sha = hashlib.sha256()
        for chunk in iter(lambda: source.read(1 << 20), b""):
            sha.update(chunk)
        return sha.hexdigest()


def probe(exe, shaders, names, driver=None):
    available = [s.split()[0] for s in (shaders / "shaders.txt").read_text().splitlines() if s.strip()]
    names = names or available
    if len(set(names)) != len(names) or any(not k.isidentifier() or k not in available for k in names):
        raise ValueError("expected unique kernel names from shaders.txt")
    cmd = [exe, "--shader-stats", shaders]
    if driver:
        cmd.extend(["--driver", driver])
    raw = subprocess.run(cmd + names, stdout=subprocess.PIPE, encoding="utf-8", check=True)
    report = parse(raw.stdout, names)
    report["runner"] = digest(exe)
    report["manifest"] = digest(shaders / "shaders.txt")
    report["shaders"] = {k: digest(shaders / (k + ".spv")) for k in names}
    if driver:
        if not report.get("verified_driver"):
            raise ValueError("custom driver was not identified")
        report["driver"] = digest(driver)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    parser.add_argument("shaders", type=Path)
    parser.add_argument("keys", nargs="*", help="default to every kernel in shaders.txt")
    parser.add_argument("--driver", type=Path, help="optional Android driver with adrenotools")
    args = parser.parse_args()
    result = probe(args.runner.resolve(strict=True), args.shaders.resolve(strict=True), args.keys,
                   args.driver.resolve(strict=True) if args.driver else None)
    print(json.dumps(result, allow_nan=False, indent=2))
