"""Compare Tide with its controls and export a standalone motion and recovery report."""

import argparse
import json
import sys
from pathlib import Path

import compare

TEMPLATE = Path(__file__).with_suffix(".html")


def count(rows, arm):
    misses = early = last = clean = 0
    for row in rows:
        value = row["results"][arm]
        start = 32 - len(value["ms"])
        post = sum(t >= start for t in value["wrong"])
        misses += post
        early += len(value["wrong"]) - post
        clean += post == 0
        last += 31 in value["wrong"]
    return {"before": early, "after": misses, "clean": clean, "last": last}


def collect(kit):
    root = kit.resolve() / "integration/droiddeck-dev/zerosr/temporal_bench"
    if not (root / "tide_results.py").is_file():
        raise FileNotFoundError(f"Missing Tide replay tools in {root}")
    sys.path.insert(0, str(root))
    try:
        import tide_results as trial

        if Path(trial.__file__).resolve().parent != root:
            raise ValueError("different Tide verifier already loaded")
        raw = trial.read(trial.RECORD)
        data = trial.verify(raw)
    finally:
        sys.path.pop(0)

    motion = {}
    for route in ("gpu", "worker"):
        views = {}
        models = ("full", "balanced", "flint", "tide")
        for r in trial.directions(data):
            label = "Averaged" if r["case"][1] else "Sharp"
            name = "forward" if r["step"][0] > 0 else "reverse"
            views[f"{label} · {name}"] = compare.detail(trial.audit, [r], route, models)
        for covered in (False, True):
            label = "Averaged" if covered else "Sharp"
            for group, rows in trial.audit.pans(data, covered):
                if group in ("original", "all"):
                    views[f"{label} · {len(rows)} pans"] = compare.detail(
                        trial.audit, rows, route, models
                    )
        if route == "worker":
            for r in data["diagonal"]:
                x, y = r["step"]
                views[f"Sheet {r['case'][0]} · {x:+g}, {y:+g}"] = compare.detail(
                    trial.audit, [r], route, ("balanced", "coast", "tide")
                )
        motion[route] = views

    clips = {}
    groups = {}
    for group in (*trial.EVENTS, "rapid"):
        rows = data[group]
        groups[group] = {k: count(rows, k + "_worker") for k in ("coast", "tide")}
        for i, r in enumerate(rows):
            clips[f"{group} {i}"] = {
                "group": group,
                "event": r["event"],
                "step": r["info"]["step"],
                "offset": r["offset"],
                "routes": {
                    k: {
                        field: r["results"][k + "_worker"][field]
                        for field in ("wrong", "phase", "ms")
                    }
                    for k in ("coast", "tide")
                },
            }
    return {
        "programs": raw["programs"],
        "motion": motion,
        "groups": groups,
        "clips": clips,
    }


def save(path, report):
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("@DATA@") != 1:
        raise ValueError("invalid report template")
    data = json.dumps(report, allow_nan=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    with path.open("x", encoding="utf-8") as f:
        f.write(template.replace("@DATA@", data))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--kit",
        type=Path,
        default=compare.DEFAULT,
        help="trusted local zerofg-neuron-plus checkout",
    )
    p.add_argument("--html", type=Path, help="new self-contained report")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    result = collect(args.kit)
    if args.html:
        save(args.html, result)
    if args.json:
        print(json.dumps(result, allow_nan=False))
        return
    for route, views in result["motion"].items():
        for name, view in views.items():
            print(route, name, "frontier", ", ".join(view["frontier"]))
            for key, metrics in view["values"].items():
                print(key, *(round(m, 5) for m in metrics))
    for group, values in result["groups"].items():
        print(group, values)


if __name__ == "__main__":
    main()
