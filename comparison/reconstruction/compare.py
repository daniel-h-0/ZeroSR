"""Compare reconstruction candidates on paired, verified replay observations."""

import argparse
import json
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[3] / "zerofg-neuron-plus"
MODELS = ("balanced", "glide", "crest", "focal", "lift", "prism", "arc")


def frontier(costs):
    """Return all non-dominated routes, retaining exact ties. Lower is better."""

    def beats(a, b):
        return all(x <= y for x, y in zip(a, b, strict=True)) and a != b

    return [
        name
        for name, values in costs.items()
        if not any(beats(other, values) for other in costs.values())
    ]


def detail(audit, rows, route, models=("full", *MODELS)):
    values = {}
    for name in models:
        key = name if name == "full" else f"{name}_{route}"
        rms = audit.glide.pool(rows, key, "wide").tolist()
        aligned = float(audit.crest.contrast(rows, key))
        values[name] = [*rms, aligned]
    costs = {k: [*v[:4], abs(1 - v[4])] for k, v in values.items()}
    return {"values": values, "frontier": frontier(costs)}


RECOVERY = (
    "full",
    "crest_worker",
    "focal_worker",
    "phase_worker",
    "lift_worker",
    "revised_worker",
    "prism_worker",
    "surge_worker",
    "arc_worker",
)


def recovery(audit, rows):
    values = {}
    for k in RECOVERY:
        if not all(k in row["results"] for row in rows):
            continue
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


def sweep(audit, rows, route, reference="prism"):
    def scores(key):
        return audit.glide.pool(rows, f"{key}_{route}", "fraction")

    old, new = f"{reference}_{route}", f"arc_{route}"
    identical = {
        k: sum(r["results"][old][k] == r["results"][new][k] for r in rows)
        for k in (("picture",) if reference == "balanced" else ("picture", "history"))
    }
    return {
        "change": (100 * (scores("arc") / scores(reference) - 1)).tolist(),
        "clips": len(rows),
        **identical,
    }


def timeline(row):
    """Record the delivered pictures and the scores for each surviving frame."""
    results = row["results"]
    return {
        "event": row["event"],
        "step": row["info"]["step"],
        "offset": row["offset"],
        "routes": {
            k.removesuffix("_worker"): {
                field: results[k][field] for field in ("phase", "wrong", "ms")
            }
            for k in RECOVERY
            if k in results
        },
    }


def save_html(path, result, data):
    clips = {
        f"{name} {i}": timeline(row)
        for name in (
            "fresh",
            "pilot",
            "more",
            "reentry",
            "skip",
            "extra",
            "stop",
            "pulse",
            "surge",
            "transfer",
        )
        for i, row in enumerate(data[name])
    }
    payload = json.dumps(
        {**result, "clips": clips}, allow_nan=False, separators=(",", ":")
    ).replace("<", "\\u003c")
    page = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    if page.count("@DATA@") != 1:
        raise ValueError("missing report placeholder")
    with path.open("x", encoding="utf-8") as f:
        f.write(page.replace("@DATA@", payload))


def compare(repo, routes, sheets, html=None):
    # Import the matching auditor only from a trusted local kit.
    root = repo.resolve() / "integration/droiddeck-dev/zerosr/temporal_bench"
    if not (root / "arc_results.py").is_file():
        raise FileNotFoundError(f"Missing Arc replay tools in {root}")
    sys.path.insert(0, str(root))
    try:
        import arc_results as audit

        if Path(audit.__file__).resolve().parent != root:
            raise ValueError("different replay auditor already loaded")
        obj = json.loads(audit.RECORD.read_bytes())
        data = audit.verify(obj)
    finally:
        sys.path.pop(0)

    result = {"program": obj["program"], "detail": {}, "recovery": {}}
    result["control"] = obj["control"]["program"]
    result["scales"] = {}
    for route in routes:
        scales = result["scales"][route] = {}
        for w in sorted({r["info"]["size"][0] for r in data["ratios"]}):
            rows = [r for r in data["ratios"] if r["info"]["size"][0] == w]
            # Leave the CLI's previous-to-current fields at the top level.
            scales[str(w)] = {
                **sweep(audit, rows, route),
                "against": {
                    name: sweep(audit, rows, route, name)
                    for name in ("balanced", "focal", "lift")
                },
            }
        for foot, label in enumerate(("sharp", "averaged")):
            checks = [r for r in data["reverse"] if r["info"]["covered"] == foot]
            result.setdefault("reverse", {})[f"{route} {label}"] = detail(
                audit, checks, route, ("focal", "lift", "prism", "arc")
            )
            rows = [r for r in data["wide"] if r["case"][1] == foot]
            groups = {"all": rows, "original": [r for r in rows if r["case"][0] < 6]}
            for r in rows:
                if sheets or html is not None or r["case"][0] == 8:
                    groups[f"sheet {r['case'][0]} {tuple(r['step'])}"] = [r]
            for group, subset in groups.items():
                result["detail"][f"{route} {label} {group}"] = detail(
                    audit, subset, route
                )
    for label, rows in (
        ("bursts", data["pilot"] + data["more"]),
        ("fresh", data["fresh"]),
        ("reentry", data["reentry"]),
        ("pulse", data["pulse"]),
        ("surge", data["surge"]),
        ("transfer", data["transfer"]),
    ):
        result["recovery"][label] = recovery(audit, rows)
        for event in sorted({r["event"] for r in rows}):
            selected = [r for r in rows if r["event"] == event]
            result["recovery"][f"{label} {event}"] = recovery(audit, selected)
    for name in audit.crest.SINGLE:
        result["recovery"][name] = recovery(audit, data[name])
    result["recovery"]["combined"] = recovery(
        audit, [row for name in audit.EVENTS for row in data[name]]
    )
    if html is not None:
        save_html(html, result, data)
    return result


def display(result):
    for part, header in (
        ("reverse", "reverse pans · image   adjacent    cycle     fine contrast"),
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
    for route, group in result["scales"].items():
        print(f"\n{route} · small pans · Arc vs Prism, % error change")
        print("width       image adjacent    cycle  same pictures histories")
        for width, row in group.items():
            values = " ".join(f"{v:8.3f}" for v in row["change"])
            print(
                f"{width:>5}    {values} {row['picture']:12}/{row['clips']} {row['history']:5}/{row['clips']}"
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
    p.add_argument("--html", type=Path, help="create a standalone report in a new file")
    a = p.parse_args()
    result = compare(
        a.kit, [a.route] if a.route else ["gpu", "worker"], a.sheets, a.html
    )
    if a.json:
        print(json.dumps(result, allow_nan=False, indent=2))
    else:
        display(result)
