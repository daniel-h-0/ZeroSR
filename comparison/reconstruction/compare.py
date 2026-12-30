"""Compare reconstruction candidates on paired, verified replay observations."""

import argparse
import json
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[3] / "zerofg-neuron-plus"
MODELS = ("balanced", "glide", "crest", "focal")


def frontier(costs):
    """Return all non-dominated routes, retaining exact ties. Lower is better."""

    def beats(a, b):
        return all(x <= y for x, y in zip(a, b, strict=True)) and a != b

    return [
        name
        for name, values in costs.items()
        if not any(beats(other, values) for other in costs.values())
    ]


def detail(audit, rows, route):
    values = {}
    for name in ("full", *MODELS):
        key = name if name == "full" else f"{name}_{route}"
        rms = audit.glide.pool(rows, key, "wide").tolist()
        aligned = float(audit.crest.contrast(rows, key))
        values[name] = [*rms, aligned]
    costs = {k: [*v[:4], abs(1 - v[4])] for k, v in values.items()}
    return {"values": values, "frontier": frontier(costs)}


def recovery(audit, rows):
    values = {}
    for k in audit.RECOVERY:
        pre, post, clean, first, rms, end = audit.recovery(rows, k)
        values[k.removesuffix("_worker")] = [
            pre,
            post,
            len(rows) - clean,
            float(first),
            float(rms),
            end,
        ]
    return {"values": values, "frontier": frontier(values)}


def compare(repo, routes, sheets):
    # Import the matching auditor only from a trusted local kit.
    root = repo.resolve() / "integration/droiddeck-dev/zerosr/temporal_bench"
    if not (root / "focal_results.py").is_file():
        raise FileNotFoundError(f"Missing Focal replay tools in {root}")
    sys.path.insert(0, str(root))
    try:
        import focal_results as audit

        if Path(audit.__file__).resolve().parent != root:
            raise ValueError("different replay auditor already loaded")
        obj = json.loads(audit.RECORD.read_bytes())
        data = audit.verify(obj)
    finally:
        sys.path.pop(0)

    result = {"program": obj["program"], "detail": {}, "recovery": {}}
    for route in routes:
        for foot, label in enumerate(("sharp", "averaged")):
            rows = [r for r in data["wide"] if r["case"][1] == foot]
            groups = {"all": rows, "original": [r for r in rows if r["case"][0] < 6]}
            for r in rows:
                if sheets or r["case"][0] == 8:
                    groups[f"sheet {r['case'][0]} {tuple(r['step'])}"] = [r]
            for group, subset in groups.items():
                result["detail"][f"{route} {label} {group}"] = detail(
                    audit, subset, route
                )
    for label, rows in (
        ("bursts", data["pilot"] + data["more"]),
        ("fresh", data["fresh"]),
    ):
        result["recovery"][label] = recovery(audit, rows)
        for event in sorted({r["event"] for r in rows}):
            selected = [r for r in rows if r["event"] == event]
            result["recovery"][f"{label} {event}"] = recovery(audit, selected)
    for name in audit.crest.SINGLE:
        result["recovery"][name] = recovery(audit, data[name])
    return result


def display(result):
    for part, header in (
        ("detail", "route        image   adjacent    cycle     fine contrast"),
        (
            "recovery",
            "integer        pre     post   affected    first      RMS    final",
        ),
    ):
        for label, group in result[part].items():
            print(f"\n{label}\n{header}")
            for name, values in group["values"].items():
                mark = "*" if name in group["frontier"] else " "
                print(
                    f"{mark} {name:<9}",
                    " ".join(
                        f"{v:8.4f}" if isinstance(v, float) else f"{v:8}"
                        for v in values
                    ),
                )
    print("\n* Non-dominated on the listed quality measures within that group.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--kit", type=Path, default=DEFAULT, help="trusted zerofg-neuron-plus root"
    )
    p.add_argument(
        "--route", choices=("gpu", "worker"), help="restrict detail tables to one route"
    )
    p.add_argument("--sheets", action="store_true", help="include every individual pan")
    p.add_argument(
        "--json", action="store_true", help="emit unrounded values and frontiers"
    )
    a = p.parse_args()
    result = compare(a.kit, [a.route] if a.route else ["gpu", "worker"], a.sheets)
    if a.json:
        print(json.dumps(result, allow_nan=False, indent=2))
    else:
        display(result)
