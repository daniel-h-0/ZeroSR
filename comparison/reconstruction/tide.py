"""Compare reconstruction trials with matched controls and export an offline report."""

import argparse
import importlib
import json
import math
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


def texture_residual(rows, key):
    """RMS of the fine output perpendicular to the target, after one fitted gain."""
    metrics = [row["results"][key]["metrics"] for row in rows]
    error, cross, energy = (
        math.fsum(x for m in metrics for x in m[i]) for i in (3, 4, 5)
    )
    frames = sum(len(m[3]) for m in metrics)
    if not frames or energy <= 0:
        raise ValueError("need a textured reference")
    # Squared error splits into contrast loss and the orthogonal residual.
    remaining = error - (energy - cross) ** 2 / energy
    if remaining < -1e-6 * max(error, energy):
        raise ValueError("inconsistent fine error and target projection")
    return math.sqrt(max(0.0, remaining) / frames)


def by_arrival(metrics):
    """Align each difference with the later of the two arrivals it scores."""
    if list(map(len, metrics)) != [12, 11, 8, 12, 12, 12]:
        raise ValueError("expected one complete scored motion window")
    image, adjacent, cycle, fine, cross, energy = metrics
    return [
        [
            math.sqrt(image[i]),
            math.sqrt(adjacent[i - 1]) if i else None,
            math.sqrt(cycle[i - 4]) if i >= 4 else None,
            math.sqrt(fine[i]),
            cross[i] / energy[i] if energy[i] else None,
        ]
        for i in range(12)
    ]


def discrimination(rows, pair, *, changes=False):
    """Count correct decisions on both movies when their expected phases differ."""
    scores = {k: 0 for k in pair}
    first = {k: 0 for k in pair}
    samples = accepted = 0
    changed = {"gain": [], "loss": [], "miss": []}
    for n, (skip, fast) in enumerate(zip(rows[::2], rows[1::2], strict=True)):
        start = 32 - len(skip["results"][pair[0] + "_worker"]["ms"])
        errors = {
            k: set(skip["results"][k + "_worker"]["wrong"])
            | set(fast["results"][k + "_worker"]["wrong"])
            for k in pair
        }
        if any(t < start for misses in errors.values() for t in misses):
            continue
        if (skip["offset"][start] - fast["offset"][start]) % 4 == 0:
            raise ValueError("paired schedules must differ at onset")
        accepted += 1
        # First-arrival changes use the primary pair. The optional third
        # arm has the same phase decisions as Wren, verified by the kit.
        before, after = (start in errors[k] for k in pair[:2])
        if before != after:
            # Keep the index of the skipped clip. Its partner follows it.
            changed["gain" if before else "loss"].append(2 * n)
        elif after:
            changed["miss"].append(2 * n)
        for i in range(start, 32):
            if (skip["offset"][i] - fast["offset"][i]) % 4 == 0:
                continue
            samples += 1
            for k in pair:
                scores[k] += i not in errors[k]
                first[k] += i == start and i not in errors[k]
    result = {"pairs": accepted, "arrivals": samples, "first": first, "correct": scores}
    if changes:
        result["first_cases"] = changed
    return result


def collect(
    kit,
    *,
    swell=False,
    surf=False,
    wake=False,
    reef=False,
    cove=False,
    finch=False,
    wren=False,
    lark=False,
    kestrel=False,
):
    if sum((swell, surf, wake, reef, cove, finch, wren, lark, kestrel)) > 1:
        raise ValueError("choose one comparison")
    if kestrel:
        import kestrel_report

        return kestrel_report.collect(kit, by_arrival)
    name = (
        "lark"
        if lark
        else "wren"
        if wren
        else "finch"
        if finch
        else "cove"
        if cove
        else "reef"
        if reef
        else "wake"
        if wake
        else "surf"
        if surf
        else "swell"
        if swell
        else "tide"
    )
    has_wren = wren or lark
    has_finch = finch or has_wren
    has_cove = cove or has_finch
    extended = has_cove or reef or wake or surf or swell
    extra = (
        ("swell", "surf", "wake", "brake", "reef", "cove")
        + (("finch",) if has_finch else ())
        + (("wren", "smooth") if has_wren else ())
        + (("lark",) if lark else ())
        if has_cove
        else ("swell", "surf", "wake", "brake", "reef")
        if reef
        else ("swell", "surf", "wake")
        if wake
        else ("swell", "surf")
        if surf
        else ("swell",)
    )
    root = kit.resolve() / "integration/droiddeck-dev/zerosr/temporal_bench"
    if not (root / f"{name}_results.py").is_file():
        raise FileNotFoundError(f"Missing {name.title()} replay tools in {root}")
    sys.path.insert(0, str(root))
    try:
        trial = importlib.import_module(name + "_results")

        if Path(trial.__file__).resolve().parent != root:
            raise ValueError("different reconstruction verifier already loaded")
        raw = trial.read(trial.RECORD)
        data = trial.verify(raw)
    finally:
        sys.path.pop(0)

    def view(rows, route, models):
        if (
            (reef or has_cove)
            and len(rows) == 1
            and f"taper_{route}" in rows[0]["results"]
        ):
            models = (*models, "taper")
        if has_cove and len(rows) == 1 and f"cubic_{route}" in rows[0]["results"]:
            models = (*models, "cubic")
        result = compare.detail(trial.audit, rows, route, models)
        if extended:
            # Diagnostic only. Preserve the five-axis frontier for comparison.
            result["residual"] = {
                model: texture_residual(
                    rows, model if model == "full" else model + "_" + route
                )
                for model in models
            }
        if lark and len(rows) == 1:
            result["arrivals"] = {
                k: by_arrival(rows[0]["results"][k + "_" + route]["metrics"])
                for k in ("wren", "smooth", "lark", "balanced")
            }
        return result

    motion = {}
    for route in ("gpu", "worker"):
        views = {}
        models = ("full", "balanced", "flint", "tide")
        if extended:
            models += extra
        for r in trial.directions(data):
            label = "Averaged" if r["case"][1] else "Sharp"
            name = "forward" if r["step"][0] > 0 else "reverse"
            views[f"{label} · {name}"] = view([r], route, models)
        for covered in (False, True):
            label = "Averaged" if covered else "Sharp"
            for group, rows in trial.audit.pans(data, covered):
                if group in ("original", "all"):
                    views[f"{label} · {len(rows)} pans"] = view(rows, route, models)
        if has_finch:
            # Keep individual horizontal and vertical costs visible beside the pools.
            for r in data["wide"]:
                sheet, covered = r["case"]
                label = "Averaged" if covered else "Sharp"
                x, y = r["step"]
                views[f"{label} · sheet {sheet} · {x:+g}, {y:+g}"] = view(
                    [r], route, models
                )
        if route == "worker" or extended:
            controls = (
                ("balanced", "coast", "tide")
                if route == "worker"
                else ("balanced", "tide")
            )
            if extended:
                controls += extra
            for r in data["diagonal"]:
                x, y = r["step"]
                views[f"Sheet {r['case'][0]} · {x:+g}, {y:+g}"] = view(
                    [r], route, controls
                )
        if wake or reef or has_cove:
            neighbors = (
                data["sizes"]
                if reef or has_cove
                else data["brake"][: len(data["sizes"])]
            )
            for r in neighbors:
                width, height = r["size"]
                way = "forward" if r["step"][0] > 0 else "reverse"
                views[f"{width} × {height} · {way}"] = view(
                    [r],
                    route,
                    ("balanced", "surf", "wake", "brake")
                    + (
                        ("reef", "cove", "finch", "wren", "smooth")
                        + (("lark",) if lark else ())
                        if has_wren
                        else ("reef", "cove", "finch")
                        if finch
                        else ("reef", "cove")
                        if cove
                        else ("reef",)
                        if reef
                        else ()
                    ),
                )
        motion[route] = views

    clips = {}
    groups = {}
    pair = (
        ("wren", "lark", "smooth")
        if lark
        else ("finch", "wren")
        if wren
        else ("cove", "finch")
        if finch
        else ("reef", "cove")
        if cove
        else ("wake", "reef")
        if reef
        else ("surf", "wake")
        if wake
        else ("swell", "surf")
        if surf
        else ("tide", "swell")
        if swell
        else ("coast", "tide")
    )
    pairs = trial.BANKS if extended else ()
    sets = (*trial.EVENTS, trial.NEW, *pairs) if extended else (*trial.EVENTS, "rapid")
    for group in sets:
        rows = data[group]
        if group in pairs:
            for label, part in (("skipped", rows[::2]), ("accelerated", rows[1::2])):
                groups[group + "-" + label] = {
                    k: count(part, k + "_worker") for k in pair
                }
        else:
            groups[group] = {k: count(rows, k + "_worker") for k in pair}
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
                    for k in pair
                },
            }
    if lark:
        for group, i, _, counts in raw["work"]:
            clips[f"{group} {i}"]["samples"] = {
                k.removesuffix("_worker"): [
                    points + 192 * matches for _, points, matches in rows
                ]
                for k, rows in counts.items()
            }
    if has_cove:
        triples = [
            r
            for g in pairs
            for r in data[g]
            if r["event"] in ("triple", "triple-speed")
        ]
    return {
        **({"triples": discrimination(triples, pair)} if has_cove else {}),
        **(
            {
                "discrimination": {
                    g: discrimination(data[g], pair, changes=wake or reef or has_cove)
                    for g in pairs
                }
            }
            if surf or wake or reef or has_cove
            else {}
        ),
        **(
            {"grain": raw["grain"]}
            if lark
            else {"grain": raw["smooth"]["grain"]}
            if wren
            else {}
        ),
        "programs": raw["programs"],
        "motion": motion,
        "groups": groups,
        "clips": clips,
    }


def save(path, report):
    path_in = TEMPLATE
    if report.get("format") == "kestrel-v1":
        path_in = TEMPLATE.with_name("kestrel.html")
    template = path_in.read_text(encoding="utf-8")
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
    choices = p.add_mutually_exclusive_group()
    choices.add_argument(
        "--kestrel",
        action="store_true",
        help="compare Kestrel with Lark, Balanced and Full on moving detail and recovery",
    )
    choices.add_argument(
        "--lark",
        action="store_true",
        help="compare Wren, Smooth and Lark on matched motion and recovery",
    )
    choices.add_argument(
        "--wren",
        action="store_true",
        help="compare Finch and Wren with smooth-region controls",
    )
    choices.add_argument(
        "--finch",
        action="store_true",
        help="compare Finch and Cove on learned detail and recovery",
    )
    choices.add_argument(
        "--cove",
        action="store_true",
        help="compare Cove and Reef on sharp detail and triple skips",
    )
    choices.add_argument(
        "--reef",
        action="store_true",
        help="compare Reef to Wake with the Brake control",
    )
    choices.add_argument(
        "--wake",
        action="store_true",
        help="compare Wake against Surf on motion and first arrivals, including two new sets",
    )
    choices.add_argument(
        "--surf",
        action="store_true",
        help="compare Surf against Swell on matched motion, rapid skips and acceleration",
    )
    choices.add_argument(
        "--swell",
        action="store_true",
        help="compare Tide and Swell, including paired acceleration controls",
    )
    args = p.parse_args()
    result = collect(
        args.kit,
        swell=args.swell,
        surf=args.surf,
        wake=args.wake,
        reef=args.reef,
        cove=args.cove,
        finch=args.finch,
        wren=args.wren,
        lark=args.lark,
        kestrel=args.kestrel,
    )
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
            if "residual" in view:
                print(
                    "texture residual",
                    {k: round(v, 5) for k, v in view["residual"].items()},
                )
    if args.kestrel:
        import kestrel_report

        kestrel_report.report(result)
    for group, values in result["groups"].items():
        print(group, values)
    for group, values in result.get("discrimination", {}).items():
        print(group, "paired decisions", values)


if __name__ == "__main__":
    main()
