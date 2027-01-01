"""Convert the five verified Kestrel ledgers to a self-contained numeric report.

Keep the sharp and area-sampled inputs separate. Only the target-aligned
contrast contributes to the five-dimensional frontier. The remaining
texture energy, grain and periodicity checks are additional diagnostics.
"""

import importlib
import sys
from pathlib import Path

import compare

PAIR = ("lark", "kestrel")
REFERENCES = ("full", "balanced", *PAIR)
CONTROLS = ("no-network", "no-retention")
ROUTES = ("gpu", "worker")


def arm(name, route):
    return (
        name if name in ("full", "full_matched", "exact_full") else name + "_" + route
    )


def probe(trial, rows, route, models):
    values = {name: trial.pooled(rows, arm(name, route)).tolist() for name in models}
    costs = {k: [*v[:4], abs(1 - v[4])] for k, v in values.items()}
    return {
        "values": {k: v[:5] for k, v in values.items()},
        "frontier": compare.frontier(costs),
        "residual": {k: v[5] for k, v in values.items()},
    }


def name_of(row):
    w, h = row.get("size", (1280, 720))
    footprint = "Averaged" if row["case"][1] else "Sharp"
    direction = "forward" if row["step"][0] > 0 else "reverse"
    return f"{footprint} · {direction} · {w} × {h}"


def motion(trial, raw, data, route, by_arrival):
    views = {}
    for index, r in enumerate(trial.detail_cases(data)):
        name = name_of(r)
        if r in data["diagonal"]:
            x, y = r["step"]
            name += f" · sheet {r['case'][0]} · ({x:+g}, {y:+g})"
        if name in views:
            raise ValueError("motion label collision")
        v = probe(trial, [r], route, (*REFERENCES, *CONTROLS))
        v["arrivals"] = {
            k: by_arrival(r["results"][arm(k, route)]["metrics"]) for k in v["values"]
        }
        if index < 4:
            v["grain"] = {
                k: [raw["grain"][index]["rms"][key], *raw["grain"][index]["grid"][key]]
                for k in REFERENCES
                if (key := arm(k, route)) in raw["grain"][index]["grid"]
            }
        views[name] = v
    for covered in (False, True):
        footprint = "Averaged" if covered else "Sharp"
        for group, rows in trial.audit.pans(data, covered):
            if group in ("original", "all"):
                views[f"{footprint} · {len(rows)} pans"] = probe(
                    trial, rows, route, REFERENCES
                )
        for row in data["wide"]:
            if bool(row["case"][1]) != covered:
                continue
            x, y = row["step"]
            key = f"{footprint} · sheet {row['case'][0]} · ({x:+g}, {y:+g})"
            views[key] = probe(trial, [row], route, REFERENCES)
    return views


def leave_one_out(trial, rows, route):
    """Recompute from samples so a high-energy sheet cannot drive the verdict."""
    keys = {r["sheet"] for r in rows}
    if len(rows) != 9 or keys != set(range(9)):
        raise ValueError("expected one row from each sheet")
    tests = {}
    for omit in sorted(keys):
        kept = [r for r in rows if r["sheet"] != omit]
        current = trial.pooled(kept, arm("kestrel", route)).tolist()
        tests[str(omit)] = {
            name: differences(current, trial.pooled(kept, arm(name, route)))["delta"]
            for name in ("lark", "balanced")
        }
    return tests


def scales(trial, raw, route):
    points = []
    for row in raw["sweep"]:
        i = row["index"]
        size, step, covered = trial.sweep.plan(i)
        point = {
            "size": size,
            "reverse": step[0] < 0,
            "averaged": covered,
            "main": probe(trial, [row], route, ("balanced", *PAIR)),
        }
        same = [s for s in raw["fields"] if s["index"] == i]
        if same:
            point["pooled"] = probe(trial, same, route, REFERENCES)
            point["omissions"] = leave_one_out(trial, same, route)
            point["sheets"] = {
                str(s["sheet"]): probe(trial, [s], route, REFERENCES) for s in same
            }
        points.append(point)
    return points


def spatial(trial, raw, route):
    """Match the zero-offset controls to the same primary sheet and target."""
    points = []
    for row in raw["singles"]:
        i = row["index"]
        size, step, covered = trial.sweep.plan(i)
        temporal = next(
            s
            for s in raw["fields"]
            if s["index"] == i and s["sheet"] == trial.sweep.SHEET
        )
        if row["truth"] != temporal["truth"]:
            raise ValueError("single and four-phase target mismatch")
        control = next(r for r in raw["known"]["rows"] if r["index"] == i)
        combined = dict(
            temporal,
            results={
                **temporal["results"],
                "exact_full": control["results"]["exact_full"],
            },
        )
        points.append(
            {
                "size": size,
                "reverse": step[0] < 0,
                "averaged": covered,
                "single": probe(
                    trial, [row], route, ("full", "full_matched", "balanced", *PAIR)
                ),
                "jitter": probe(trial, [combined], route, (*REFERENCES, "exact_full")),
                "clock_changes": [
                    j
                    for j, phase in enumerate(control["results"]["full"]["phase"], 7)
                    if phase != "0"
                ],
            }
        )
    return points


def intermediate(trial, raw, route):
    # An eighth-pixel velocity repeats at lag eight instead of lag four.
    # Keep this error out of the original four-arrival table.
    items = []
    for i, r in enumerate(raw["eighths"]):
        items.append(
            {
                "case": i,
                "new": i in trial.motion.CHALLENGE,
                "step": r["step"],
                "size": r["size"],
                "averaged": r["covered"],
                **probe(trial, [r], route, REFERENCES),
            }
        )
    return items


def trace(row):
    """Store the expected phase and each observed vote, including the prefix."""
    target = "".join(str((v - t) % 4) for t, v in enumerate(row["offset"]) if t >= 7)
    results = {k: row["results"][arm(k, "worker")] for k in PAIR}
    t = 32 - len(results["lark"]["ms"])
    if not 7 <= t < 32:
        raise ValueError("invalid first affected arrival")
    item = {"event": row["event"], "frame": t, "expected": target}
    for name, obs in results.items():
        actual = obs["phase"]
        bad = [
            j for j, (a, b) in enumerate(zip(target, actual, strict=True), 7) if a != b
        ]
        if obs["wrong"] != bad or len(obs["ms"]) != 32 - t:
            raise ValueError("event and votes disagree")
        item[name] = actual
    return item


def aggregate(items):
    total = {}
    for name in PAIR:
        first = later = misses = before = clear = end = 0
        for row in items:
            pos = row["frame"] - 7
            flags = [a != b for a, b in zip(row[name], row["expected"], strict=True)]
            before += sum(flags[:pos])
            first += not flags[pos]
            later += pos + 1 < len(flags) and not flags[pos + 1]
            misses += sum(flags[pos:])
            clear += not any(flags[pos:])
            end += flags[-1]
        total[name] = {
            "count": len(items),
            "before": before,
            "first": first,
            "next": later,
            "after": misses,
            "clean": clear,
            "last": end,
        }
    return total


def changes(items):
    """Pair every vote, even in clips with compensating improvements."""
    out = {when: {"fixed": 0, "new": 0} for when in ("before", "onset", "later")}
    for row in items:
        for i, (a, b, want) in enumerate(
            zip(row["lark"], row["kestrel"], row["expected"], strict=True), 7
        ):
            when = (
                "before"
                if i < row["frame"]
                else "onset"
                if i == row["frame"]
                else "later"
            )
            out[when]["fixed"] += int(a != want and b == want)
            out[when]["new"] += int(a == want and b != want)
    return out


def distinction(seq, name):
    """Keep the full onset denominator and account separately for ties."""
    score = {
        "count": len(seq),
        "at_onset": 0,
        "shared": 0,
        "undetermined": 0,
        "right_after_split": 0,
        "at_first_distinct": 0,
        "clean_from_distinct": 0,
    }
    for row in seq:
        d = row["delay"]
        if d not in (0, 1, None) or row["shared"] != (d != 0):
            raise ValueError("inconsistent arrival classification")
        t = row["frame"] - 7
        target, actual = row["expected"], row[name]
        score["at_onset"] += target[t] == actual[t]
        score["shared"] += row["shared"]
        if d is None:
            score["undetermined"] += 1
            continue
        tick = t + d
        ok = actual[tick] == target[tick]
        score["right_after_split"] += d == 1 and ok
        score["at_first_distinct"] += ok
        score["clean_from_distinct"] += actual[tick:] == target[tick:]
    return score


def recover(trial, raw, data):
    patches = {}
    groups = {}
    edits = {}
    paired = {}
    for population, fresh, banks in (
        ("original", False, trial.LEGACY),
        ("fresh", True, trial.fresh.BANKS),
    ):
        rows = []
        for name in banks:
            for index, row in enumerate(data[name]):
                item = dict(trace(row), cohort=population, group=name, index=index)
                patches[f"{name} {index}"] = item
                rows.append(item)
        groups[population] = aggregate(rows)
        edits[population] = changes(rows)
        tested = trial.pairs.collect(data, trial.WORKERS, fresh=fresh)
        for count in (2, 3):
            pairs = [p for p in tested if p.gap == count]
            key = f"{population}-{count}"
            paired[key] = {}
            for group, chosen in (
                ("all", pairs),
                ("clean", [p for p in pairs if trial.pairs.clean(p)]),
            ):
                paired[key][group] = {
                    name: dict(
                        trial.pairs.counts(chosen, arm(name, "worker"))._asdict()
                    )
                    for name in PAIR
                }
            for pair in pairs:
                for side in (0, 1):
                    v = patches[f"{pair.group} {pair.index + side}"]
                    v["partner"] = f"{pair.group} {pair.index + 1 - side}"
                    v["clean"] = trial.pairs.clean(pair)
    starts = {}
    for group, section, cut in (
        ("pan", "arrivals", len(trial.motion.DEVELOPMENT)),
        ("startup", "early", 8),
    ):
        for i, cases in enumerate(raw[section]):
            for key, r in cases.items():
                opposition, later = trial.arrivals.conflicts(cases, key)
                starts[f"{group} {i} {key}"] = dict(
                    trace(r),
                    group=group,
                    index=i,
                    new=i >= cut,
                    shared=bool(opposition),
                    matches=opposition,
                    delay=0 if not opposition else (None if later else 1),
                )
    for group in ("pan", "startup"):
        for cohort, new in (("development", False), ("challenge", True)):
            events = trial.arrivals.EVENTS if group == "pan" else trial.arrivals.EARLY
            for kind in events:
                seq = [
                    r
                    for r in starts.values()
                    if r["group"] == group and r["event"] == kind and r["new"] == new
                ]
                report = aggregate(seq)
                for name in PAIR:
                    report[name]["distinction"] = distinction(seq, name)
                groups[f"{group} {cohort} {kind}"] = report
                edits[f"{group} {cohort} {kind}"] = changes(seq)
    return {
        "changes": edits,
        "groups": groups,
        "paired": paired,
        "starts": starts,
        "patches": patches,
    }


def reliability(trial, data, raw, camera, resize, supporting):
    games, controls, replies = supporting
    playback = []
    for r, (_, entry, _) in zip(games["cases"], camera.parents(), strict=True):
        item = {"game": entry["game"], "clip": r["clip"], "results": {}}
        for name in camera.ARMS:
            value = r["results"][name]
            item["results"][name] = {
                "next": value["next"]["lanczos"],
                "inspection": value["inspection"],
                "inside": value["inside"],
            }
        playback.append(item)
    switches = []
    for i, (end, sign) in enumerate(resize.CASES):
        point = {"height": resize.SIZES[end][1], "reverse": sign < 0}
        for j, role in enumerate(("gpu", "worker")):
            point[role] = {
                name: resize.stats(row).tolist()
                for name, row in controls["cases"][2 * i + j].items()
            }
        cases = replies["cases"][i]
        for policy in ("ready", "mixed"):
            point[policy] = {
                name: resize.stats(row["records"][policy]).tolist()
                for name, row in cases.items()
            }
        point["used"] = {
            name: {k: x["responses"][-1][-1] for k, x in row["records"].items()}
            for name, row in cases.items()
        }
        switches.append(point)
    misses = {}
    for case, line in zip(trial.packet_cases(data), raw["packets"], strict=True):
        misses[name_of(case)] = {
            rule: {
                n: trial.sweep.metrics({"results": answers}, rule).tolist()
                for n in PAIR
                for answers in (line[arm(n, "worker")],)
            }
            for rule in trial.replies.MISSES
        }
    return {"games": playback, "switches": switches, "misses": misses}


def hardware(trial, raw, data):
    # Count the duplicated phase solve separately from work shared in the tally.
    baseline = trial.read(trial.prior.RECORD)
    work = trial.cost(raw, data, baseline)
    programs = {}
    for name, ledger in (("lark", baseline), ("kestrel", raw)):
        programs[name] = {
            k: {counter: v[counter] for counter in trial.COUNTERS}
            for k, v in {**ledger["compiler"], "tally": raw["tally"][name]}.items()
        }
    return {"counts": work, "stages": programs}


def differences(current, reference):
    """Compare full precision values before display rounding.

    Each entry is a signed percentage of the reference. Contrast uses
    the distance to unit gain. Every positive value means more error.
    A zero denominator is reported separately, never as an infinite gain.
    """
    if len(current) != 6 or len(reference) != 6:
        raise ValueError("expected six motion measurements")

    def cost(row):
        return [*row[:4], abs(1 - row[4]), row[5]]

    newer, older = cost(current), cost(reference)
    return {
        "delta": [
            100 * (a / b - 1) if b else (0 if not a else None)
            for a, b in zip(newer, older, strict=True)
        ],
        "lost": [i for i, (a, b) in enumerate(zip(newer, older, strict=True)) if a > b],
    }


def exception_rows(trial, raw, data, route):
    """Keep repeated controls within their own panels, never a global total."""

    def case(name, row, models=REFERENCES):
        scores = {m: trial.pooled([row], arm(m, route)).tolist() for m in models}
        return {
            "name": name,
            "values": scores,
            "against": {
                m: differences(scores["kestrel"], v)
                for m, v in scores.items()
                if m != "kestrel"
            },
        }

    def title(size, step, area):
        w, h = size
        x, y = step
        return f"{w} × {h} · {x:+g}, {y:+g} · " + ("averaged" if area else "sharp")

    views = {"pans": [], "sweep": [], "sheets": [], "development": [], "challenge": []}
    seen = set()
    for row in [*trial.detail_cases(data), *data["wide"]]:
        sheet, area = row["case"]
        label = f"Sheet {sheet} · " + title(
            row.get("size", [1280, 720]), row["step"], area
        )
        if label not in seen:
            views["pans"].append(case(label, row))
            seen.add(label)
    for row in raw["sweep"]:
        views["sweep"].append(
            case(title(*trial.sweep.plan(row["index"])), row, ("balanced", *PAIR))
        )
    for row in raw["fields"]:
        label = f"Sheet {row['sheet']} · " + title(*trial.sweep.plan(row["index"]))
        views["sheets"].append(case(label, row))
    for i, row in enumerate(raw["eighths"]):
        group = "challenge" if i in trial.motion.CHALLENGE else "development"
        label = f"Case {i} · " + title(row["size"], row["step"], row["covered"])
        views[group].append(case(label, row))
    return views


def build(trial, raw, data, camera, resize, supporting, by_arrival):
    return {
        "format": "kestrel-v1",
        "programs": raw["programs"],
        "cases": {r: exception_rows(trial, raw, data, r) for r in ROUTES},
        "motion": {r: motion(trial, raw, data, r, by_arrival) for r in ROUTES},
        "scales": {r: scales(trial, raw, r) for r in ROUTES},
        "spatial": {r: spatial(trial, raw, r) for r in ROUTES},
        "eighths": {r: intermediate(trial, raw, r) for r in ROUTES},
        **recover(trial, raw, data),
        **reliability(trial, data, raw, camera, resize, supporting),
        **hardware(trial, raw, data),
    }


def cross_driver(trial, verifier, raw, data, other):
    """Keep each matched driver comparison separate from the primary scores."""
    verifier.verify(other, raw, data)
    indices = [4, 22, 51, *[i for i in verifier.PAN if i not in (4, 22, 51)]]
    original = verifier.pans(data)
    panels = {}
    for index in indices:
        j = verifier.PAN.index(index)
        first, second = original[j], other["pan"][j]
        key = f"{index} · {name_of(first)} · step " + ", ".join(map(str, first["step"]))
        panels[key] = {
            route: {
                "base": probe(trial, [first], route, REFERENCES),
                "other": probe(trial, [second], route, REFERENCES),
                "phase": [
                    row["results"][arm("kestrel", route)]["phase"]
                    for row in (first, second)
                ],
            }
            for route in ROUTES
        }
    events = {}
    for group, header in (("arrivals", "Established pan"), ("early", "Startup")):
        for event, title in zip(
            verifier.EVENTS, ("triple skip", "speed change"), strict=True
        ):
            events[header + " · " + title] = {
                tag: [trace(row[event]) for row in doc[group]]
                for tag, doc in (("base", raw), ("other", other))
            }
    return {"device": other["driver"], "pans": panels, "events": events}


def collect(kit, by_arrival):
    root = kit.resolve() / "integration/droiddeck-dev/zerosr/temporal_bench"
    if not (root / "kestrel_results.py").is_file():
        raise FileNotFoundError(f"Missing Kestrel replay tools in {root}")
    sys.path.insert(0, str(root))
    try:
        modules = []
        for key in ("results", "camera", "resize", "stream", "vulkan"):
            m = importlib.import_module("kestrel_" + key)
            if Path(m.__file__).resolve().parent != root:
                raise ValueError("different Kestrel verifier already loaded")
            modules.append(m)
        trial, camera, resize, _, second = modules
        raw = trial.read(trial.RECORD)
        data = trial.verify(raw)
        supporting = trial.supplementary(raw)
        report = build(trial, raw, data, camera, resize, supporting, by_arrival)
        report["driver"] = cross_driver(
            trial, second, raw, data, trial.read(second.RECORD)
        )
        return report
    finally:
        sys.path.pop(0)


def report(result):
    for name, tables in result["paired"].items():
        print(name, "matched first arrivals", tables)
    for name, table in result["groups"].items():
        if name.endswith(" triple"):
            for model, values in table.items():
                print(name, model, "first distinction", values["distinction"])
    for route, points in result["scales"].items():
        for point in points:
            if "pooled" in point:
                print(
                    route,
                    point["size"],
                    "reverse" if point["reverse"] else "forward",
                    "averaged" if point["averaged"] else "sharp",
                    "nine sheets",
                    point["pooled"]["values"],
                )
    for route, points in result["spatial"].items():
        for p in points:
            print(
                route,
                p["size"],
                "reverse" if p["reverse"] else "forward",
                "averaged" if p["averaged"] else "sharp",
                "single",
                p["single"]["values"],
                "four-phase",
                p["jitter"]["values"],
            )
    for group in ("original", "fresh"):
        print(group, "clock changes", result["changes"][group])
    print("compiler", result["stages"])
