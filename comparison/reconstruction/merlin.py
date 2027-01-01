"""Compare the frozen Merlin renderer to matched controls, without game images."""

import argparse
import importlib
import json
import sys
from pathlib import Path

import compare

METRICS = ("Image", "Adjacent", "Four-frame", "Fine error", "Contrast", "Residual")
TRIALS = ("full", "balanced", "lark", "kestrel", "merlin")
TEMPLATE = Path(__file__).with_suffix(".html")


def views(rows, route):
    """Keep each direction and footprint, including unchanged and losing controls."""
    results = {}
    for i, v in rows.items():
        w, h = v.get("size", [1280, 720])
        if "label" in v:
            label = v["label"]
        else:
            sheet, area = v["case"]
            x, y = v["step"]
            label = f"{h}p · {'Average' if area else 'Sharp'} · ({x:+g}, {y:+g}) · sheet {sheet}"
        models = (*TRIALS, "clock", "display") if "clock_gpu" in v["values"] else TRIALS
        values = {k: v["values"][k if k == "full" else k + "_" + route] for k in models}
        cost = {
            k: [*scores[:4], abs(1 - scores[4])]
            for k, scores in values.items()
            if k in TRIALS
        }
        results[i] = {
            "label": label,
            "size": [w, h],
            "values": values,
            "frontier": compare.frontier(cost),
        }
    return results


def outcomes(scene, arm):
    """Keep the actual arrival on the two histories, including a later slip."""
    result = []
    for kind in ("triple", "triple-speed"):
        case = scene[kind]
        rec = case["results"][arm]
        t = 32 - len(rec["ms"])
        actual = [f for f in rec["wrong"] if f >= t]
        result.append(
            {
                "arrival": t,
                "misses": actual,
                "prior": [f for f in rec["wrong"] if f < t],
            }
        )
    return result


def collect(kit):
    root = (kit / "integration/droiddeck-dev/zerosr/temporal_bench").resolve()
    if not (root / "merlin_results.py").is_file():
        raise FileNotFoundError(f"Missing Merlin verifier in {root}")
    sys.path.insert(0, str(root))
    try:
        audit = importlib.import_module("merlin_results")
        if Path(audit.__file__).resolve().parent != root:
            raise ValueError("different Merlin verifier already loaded")
        short, full, detail = audit.load()
        data = audit.report(short, full, detail)
        for i, v in detail.items():
            data["detail"][str(i)] = {
                "values": data["detail"][str(i)],
                "case": v["case"],
                "step": v["step"],
                "size": v.get("size", [1280, 720]),
            }
        groups = {}
        for name, values in data["pooled"].items():
            sampling, count = name.split("-")
            groups[name] = {
                "label": f"720p · {sampling.capitalize()} · {count} pans pooled",
                "values": values,
            }
        data["views"] = {
            route: views({**data["detail"], **groups}, route) for route in audit.ROUTES
        }
        data["events"] = []
        for i, scene in enumerate(full):
            size, step, avg, onset, event = audit.pairs.parameters(i)
            data["events"].append(
                {
                    "size": size,
                    "step": step,
                    "average": avg,
                    "lead": event - onset,
                    "arms": {k: outcomes(scene, k + "_gpu") for k in audit.CANDIDATES},
                }
            )
        data["build"] = audit.manifest()
        return data
    finally:
        sys.path.remove(str(root))


def save(path, data):
    text = TEMPLATE.read_text(encoding="utf-8")
    encoded = json.dumps(data, allow_nan=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    if text.count("{{MEASUREMENTS}}") != 1:
        raise ValueError("expected one report placeholder")
    with path.open("x", encoding="utf-8") as out:
        out.write(text.replace("{{MEASUREMENTS}}", encoded))


def show(result):
    print("In order: true skip, acceleration, both on arrival, both through end")
    for name, arms in result["pairs"].items():
        print(name, *[(k, *v) for k, v in arms.items()])
    for route, rows in result["views"].items():
        for i in ("4", "22", "51"):
            print(route, rows[i]["label"], *METRICS)
            for key, values in rows[i]["values"].items():
                print(key, *(f"{value:.5f}" for value in values))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kit", type=Path, default=compare.DEFAULT)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--html", type=Path)
    args = ap.parse_args()
    record = collect(args.kit)
    if args.html:
        save(args.html, record)
    if args.json:
        print(json.dumps(record, indent=2, allow_nan=False))
    else:
        show(record)
