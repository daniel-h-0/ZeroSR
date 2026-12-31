"""Compare reconstruction candidates on paired, verified replay observations."""

import argparse
import json
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[3] / "zerofg-neuron-plus"
MODELS = (
    "balanced",
    "glide",
    "crest",
    "focal",
    "lift",
    "prism",
    "arc",
    "beam",
    "flint",
    "coast",
)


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
    "beam_worker",
    "flint_worker",
    "margin_worker",
    "coast_worker",
)


def paired_recovery(rows):
    """Count clips with lower, identical or higher error, independently by metric."""
    tally = {name: [0, 0, 0] for name in ("misses", "image")}

    def scores(result):
        start = 32 - len(result["ms"])
        return sum(i >= start for i in result["wrong"]), sum(result["ms"])

    for row in rows:
        old, new = (row["results"][k] for k in ("flint_worker", "coast_worker"))
        # Both methods see the same surviving frames. The sum of squared
        # errors gives the same ordering as RMS within each matched pair.
        if len(old["ms"]) != len(new["ms"]):
            raise ValueError("different recovery intervals")
        for key, a, b in zip(tally, scores(old), scores(new), strict=True):
            tally[key][1 + int(b > a) - int(b < a)] += 1
    return tally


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
    return {
        "values": values,
        "frontier": frontier(values),
        "paired": paired_recovery(rows),
    }


def sweep(audit, rows, route, reference="flint"):
    def scores(key):
        return audit.glide.pool(rows, f"{key}_{route}", "fraction")

    old, new = f"{reference}_{route}", f"coast_{route}"
    identical = {
        k: sum(r["results"][old][k] == r["results"][new][k] for r in rows)
        for k in (("picture",) if reference == "balanced" else ("picture", "history"))
    }
    return {
        "change": (100 * (scores("coast") / scores(reference) - 1)).tolist(),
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
            "signal",
            "resume",
            "exchange",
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
    if not (root / "coast_results.py").is_file():
        raise FileNotFoundError(f"Missing Coast replay tools in {root}")
    sys.path.insert(0, str(root))
    try:
        import coast_control as control
        import coast_results as audit

        if Path(audit.__file__).resolve().parent != root:
            raise ValueError("different replay auditor already loaded")
        obj = json.loads(audit.RECORD.read_bytes())
        data = audit.verify(obj)
        if Path(control.__file__).resolve().parent != root:
            raise ValueError("different directional test already loaded")
        extra = json.loads(control.RECORD.read_bytes())
        directions = control.directions(data, extra)
    finally:
        sys.path.pop(0)

    result = {"program": obj["program"], "detail": {}, "recovery": {}}
    result["baseline"] = obj["baseline"]
    result["recovery_only"] = extra["recovery"]
    parent = json.loads(audit.prior.RECORD.read_bytes())
    result["compiler"] = {**parent["compiler"], **obj["compiler"]}
    result["margin"] = parent["margin"]["program"]
    result["scales"] = {}
    for route in routes:
        result.setdefault("spacing", {})[route] = [
            {
                **{k: row["info"][k] for k in ("size", "step", "covered")},
                **detail(audit, [row], route, ("flint", "coast")),
            }
            for row in (*data["spacing"], *directions)
        ]
        scales = result["scales"][route] = {}
        for w in sorted({r["info"]["size"][0] for r in data["ratios"]}):
            rows = [r for r in data["ratios"] if r["info"]["size"][0] == w]
            # Leave the CLI's previous-to-current fields at the top level.
            scales[str(w)] = {
                **sweep(audit, rows, route),
                "against": {
                    name: sweep(audit, rows, route, name)
                    for name in ("balanced", "focal", "lift", "prism", "arc", "beam")
                },
            }
        for foot, label in enumerate(("sharp", "averaged")):
            checks = [r for r in data["reverse"] if r["info"]["covered"] == foot]
            result.setdefault("reverse", {})[f"{route} {label}"] = detail(
                audit,
                checks,
                route,
                ("focal", "lift", "prism", "arc", "beam", "flint", "coast"),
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
        ("signal", data["signal"]),
        ("resume", data["resume"]),
        ("exchange", data["exchange"]),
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
    result["releases"] = {}
    for event in ("queued", "caught", "mixed"):
        rows = [r for r in data["resume"] if r["event"] == event]
        result["releases"][event] = {
            key.removesuffix("_worker"): audit.releases(rows, key)
            for key in audit.RELEASE_ARMS
        }
    result["exchange"] = {}
    for event in audit.exchange.EVENTS:
        rows = [r for r in data["exchange"] if r["event"] == event]
        result["exchange"][event] = {
            key.removesuffix("_worker"): audit.releases(rows, key)
            for key in audit.WORKERS
        }
    if html is not None:
        save_html(html, result, data)
    return result


def display(result):
    for route, rows in result["spacing"].items():
        print(
            f"\n{route} · oblique motion · Coast vs Flint, % change in image, adjacent, cycle, fine, contrast"
        )
        for row in rows:
            a, b = (row["values"][n] for n in ("flint", "coast"))
            print(
                row["size"],
                row["step"],
                "averaged" if row["covered"] else "sharp",
                *(f"{100 * (y / x - 1):+.3f}" for x, y in zip(a, b, strict=True)),
            )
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
    print("\nStatic Adreno 740 estimates · registers, waves per core, instructions")
    for name, rows in result["compiler"].items():
        for stage, counters in rows.items():
            print(
                name,
                stage,
                counters["Registers used"],
                counters["Max Waves Per Core"],
                counters["Instruction Count"],
            )
    for route, group in result["scales"].items():
        print(f"\n{route} · small pans · Coast vs Flint, % error change")
        print("width       image adjacent    cycle  same pictures histories")
        for width, row in group.items():
            values = " ".join(f"{v:8.3f}" for v in row["change"])
            print(
                f"{width:>5}    {values} {row['picture']:12}/{row['clips']} {row['history']:5}/{row['clips']}"
            )
    print("\nWrong phases on each release and through the following arrivals")
    for group in ("releases", "exchange"):
        print(f"{group} · event       replay    first  through   second  through")
        for event, releases in result[group].items():
            for name, counts in releases.items():
                print(f"{event:12}{name:9}", " ".join(f"{v:7}" for v in counts))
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
