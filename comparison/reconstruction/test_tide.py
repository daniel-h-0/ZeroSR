"""Verify the offline report using a sibling integration checkout."""

import os
import tempfile
import unittest
from pathlib import Path

import tide


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kit = Path(os.environ.get("ZEROFG_KIT", tide.compare.DEFAULT))
        if not (
            kit / "integration/droiddeck-dev/zerosr/temporal_bench/tide_results.py"
        ).exists():
            raise unittest.SkipTest("requires matching ZeroFG checkout")
        cls.result = tide.collect(kit)

    def test_motion(self):
        for route in self.result["motion"].values():
            for key in ("Sharp · forward", "Sharp · reverse"):
                self.assertEqual(set(route[key]["frontier"]), {"balanced", "tide"})
            for key in ("Averaged · forward", "Averaged · reverse"):
                v = route[key]["values"]
                self.assertEqual(v["tide"], v["flint"])
        last = self.result["motion"]["worker"]["Sheet 5 · -1, +0.75"]["values"]
        self.assertGreater(last["tide"][2], last["coast"][2])

    def test_timelines(self):
        clips = self.result["clips"]
        self.assertEqual(len(clips), 584)
        for name, arm in (("coast", 379), ("tide", 364)):
            self.assertEqual(
                sum(
                    g[name]["after"]
                    for k, g in self.result["groups"].items()
                    if k != "rapid"
                ),
                arm,
            )
            self.assertEqual(self.result["groups"]["rapid"][name]["after"], 56)
            for row in clips.values():
                t = row["routes"][name]
                self.assertEqual(
                    t["wrong"],
                    [
                        i
                        for i, v in enumerate(t["phase"], 7)
                        if int(v) != (row["offset"][i] - i) % 4
                    ],
                )
                self.assertGreaterEqual(32 - len(t["ms"]), 20)

    def test_export(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "report.html"
            tide.save(p, self.result)
            html = p.read_text(encoding="utf-8")
            self.assertNotIn("@DATA@", html)
            self.assertNotIn("https://", html)
            self.assertIn("resume 7", html)
            with self.assertRaises(FileExistsError):
                tide.save(p, self.result)


class SwellReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kit = Path(os.environ.get("ZEROFG_KIT", tide.compare.DEFAULT))
        if not (
            kit / "integration/droiddeck-dev/zerosr/temporal_bench/swell_results.py"
        ).is_file():
            raise unittest.SkipTest("requires Swell integration checkout")
        cls.result = tide.collect(kit, swell=True)

    def test_both_directions_and_steep_pan(self):
        for views in self.result["motion"].values():
            for name in ("Sharp · forward", "Sharp · reverse"):
                view = views[name]
                self.assertEqual(set(view["frontier"]), {"balanced", "swell"})
                self.assertLess(view["values"]["tide"][4], view["values"]["swell"][4])
            for name in ("Averaged · forward", "Averaged · reverse"):
                values = views[name]["values"]
                self.assertEqual(values["swell"], values["tide"])
            steep = views["Sheet 5 · -1, +0.75"]["values"]
            self.assertLess(steep["swell"][2], steep["tide"][2])
            self.assertGreater(steep["swell"][4], steep["tide"][4])

    def test_residual_is_a_separate_diagnostic(self):
        for views in self.result["motion"].values():
            for name, sign in (("Sharp · forward", 1), ("Sharp · reverse", -1)):
                view = views[name]
                self.assertEqual(view["values"].keys(), view["residual"].keys())
                amounts = view["residual"]
                self.assertGreater(sign * (amounts["swell"] - amounts["tide"]), 0)
                self.assertLess(
                    amounts["swell"], min(amounts["full"], amounts["balanced"])
                )
                self.assertEqual(len(view["values"]["swell"]), 5)

    def test_separate_paired_replays(self):
        clips, groups = self.result["clips"], self.result["groups"]
        self.assertEqual(len(clips), 1576)
        self.assertEqual(
            [groups["rapid"][k]["after"] for k in ("tide", "swell")], [56, 50]
        )
        for event, after in (("skipped", 125), ("accelerated", 248)):
            totals = groups["challenge-" + event]
            self.assertEqual(totals["tide"], totals["swell"])
            self.assertEqual(totals["tide"]["after"], after)
        for group in ("paired", "held", "confirm", "final", "challenge"):
            for i in range(0, 192, 2):
                skip, fast = (clips[f"{group} {i + j}"] for j in (0, 1))
                self.assertEqual(fast["step"], skip["step"])
                self.assertEqual(fast["event"], skip["event"] + "-speed")
                self.assertEqual(fast["offset"], list(range(32)))
                self.assertNotEqual(fast["offset"], skip["offset"])
            for start, label in enumerate(("skipped", "accelerated")):
                rows = [clips[f"{group} {i}"] for i in range(start, 192, 2)]
                for arm in ("tide", "swell"):
                    total = sum(
                        t >= 32 - len(row["routes"][arm]["ms"])
                        for row in rows
                        for t in row["routes"][arm]["wrong"]
                    )
                    self.assertEqual(groups[group + "-" + label][arm]["after"], total)


class TextureResidual(unittest.TestCase):
    def test_projection(self):
        def score(error, cross, power):
            return tide.texture_residual(
                [
                    {
                        "results": {
                            "a": {"metrics": [[], [], [], [error], [cross], [power]]}
                        }
                    }
                ],
                "a",
            )

        self.assertEqual(score(1, 2, 4), 0)
        self.assertEqual(score(5, 2, 4), 2)
        with self.assertRaises(ValueError):
            score(0, 2, 4)
        with self.assertRaises(ValueError):
            score(0, 0, 0)


class JointDecision(unittest.TestCase):
    def test_count_only_different_phases_after_a_clean_start(self):
        def row(offset, old, new):
            return {
                "offset": list(range(29)) + offset,
                "results": {
                    arm + "_worker": {"wrong": errors, "ms": [0] * 3}
                    for arm, errors in (("swell", old), ("surf", new))
                },
            }

        # Last arrival has the same phase again. The other two pairs
        # have an earlier mistake on just one method or trajectory.
        skip = row([30, 32, 35], [29], [30])
        fast = row([29, 30, 31], [30], [])
        rows = [
            skip,
            fast,
            row([30, 32, 35], [28], []),
            fast,
            skip,
            row([29, 30, 31], [], [26]),
        ]
        pair = ("swell", "surf")
        self.assertEqual(
            tide.discrimination(rows, pair),
            {
                "pairs": 1,
                "arrivals": 2,
                "first": {"swell": 0, "surf": 1},
                "correct": {"swell": 0, "surf": 1},
            },
        )
        for malformed in ([skip], [fast, fast]):
            with self.assertRaises(ValueError):
                tide.discrimination(malformed, pair)
        with self.assertRaises(ValueError):
            tide.collect(None, swell=True, surf=True)


class SurfReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kit = Path(os.environ.get("ZEROFG_KIT", tide.compare.DEFAULT))
        if not (
            kit / "integration/droiddeck-dev/zerosr/temporal_bench/surf_results.py"
        ).is_file():
            raise unittest.SkipTest("requires Surf integration checkout")
        cls.result = tide.collect(kit, surf=True)

    def test_primary_pans(self):
        for views in self.result["motion"].values():
            for direction, sign in (("forward", 1), ("reverse", -1)):
                sharp = views["Sharp · " + direction]
                self.assertEqual(set(sharp["frontier"]), {"surf", "balanced"})
                self.assertGreater(
                    sign * (sharp["residual"]["surf"] - sharp["residual"]["swell"]), 0
                )
                self.assertLess(
                    sharp["residual"]["surf"], sharp["residual"]["balanced"]
                )
                mean = views["Averaged · " + direction]["values"]
                self.assertEqual(mean["swell"], mean["surf"])

    def test_two_trajectories(self):
        clips = self.result["clips"]
        self.assertEqual(len(clips), 1864)
        for group, expected in {
            "drift": {
                "pairs": 42,
                "arrivals": 299,
                "first": {"swell": 27, "surf": 27},
                "correct": {"swell": 167, "surf": 187},
            },
            "repeat": {
                "pairs": 42,
                "arrivals": 299,
                "first": {"swell": 28, "surf": 28},
                "correct": {"swell": 159, "surf": 173},
            },
            "cross": {
                "pairs": 46,
                "arrivals": 342,
                "first": {"swell": 24, "surf": 24},
                "correct": {"swell": 180, "surf": 202},
            },
        }.items():
            self.assertEqual(self.result["discrimination"][group], expected)
        for group, stats in self.result["discrimination"].items():
            total = 48 if group in ("drift", "repeat", "cross") else 96
            for i in range(0, 2 * total, 2):
                a, b = [clips[f"{group} {j}"] for j in (i, i + 1)]
                self.assertEqual(a["event"] + "-speed", b["event"])
                self.assertEqual(a["step"], b["step"])
                self.assertEqual(b["offset"], list(range(32)))
            self.assertLessEqual(stats["pairs"], total)
            for arm in ("swell", "surf"):
                self.assertLessEqual(stats["first"][arm], stats["pairs"])
                self.assertLessEqual(stats["correct"][arm], stats["arrivals"])


class WakeReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kit = Path(os.environ.get("ZEROFG_KIT", tide.compare.DEFAULT))
        if not (
            kit / "integration/droiddeck-dev/zerosr/temporal_bench/wake_results.py"
        ).is_file():
            raise unittest.SkipTest("requires Wake integration checkout")
        cls.result = tide.collect(kit, wake=True)

    def test_matched_trajectories(self):
        for views in self.result["motion"].values():
            for direction in ("forward", "reverse"):
                sharp = views["Sharp · " + direction]
                self.assertEqual(set(sharp["frontier"]), {"wake", "balanced"})
                v = sharp["values"]
                for old in ("surf", "full", "balanced"):
                    for value, control in zip(v["wake"][:4], v[old][:4], strict=True):
                        self.assertLess(value, control)
                self.assertLess(v["surf"][4], v["wake"][4])
                self.assertLess(v["wake"][4], v["balanced"][4])
                averaged = views["Averaged · " + direction]["values"]
                self.assertEqual(averaged["wake"], averaged["surf"])
                below = views["1248 × 702 · " + direction]["values"]
                self.assertEqual(below["wake"], below["surf"])
            above = views["1312 × 738 · forward"]["values"]
            self.assertGreater(above["wake"][2], above["surf"][2])
            self.assertLess(above["wake"][2], above["balanced"][2])
            self.assertLess(above["brake"][2], above["surf"][2])
            self.assertLess(above["brake"][1], above["surf"][1])

    def test_first_decision_in_both_clips(self):
        clips = self.result["clips"]
        self.assertEqual(len(clips), 2056)
        for group, m in self.result["discrimination"].items():
            with self.subTest(group=group):
                changes = {"gain": [], "loss": [], "miss": []}
                scores = {"surf": 0, "wake": 0}
                kept = 0
                n = sum(x["group"] == group for x in clips.values())
                for i in range(0, n, 2):
                    a, b = [clips[f"{group} {j}"] for j in (i, i + 1)]
                    self.assertEqual(a["event"] + "-speed", b["event"])
                    j = next(k for k in range(32) if a["offset"][k] != b["offset"][k])

                    # Use phase strings, independent of the stored lists of errors.
                    def correct(method, t, rows=(a, b)):
                        return all(
                            int(row["routes"][method]["phase"][t - 7])
                            == (row["offset"][t] - t) % 4
                            for row in rows
                        )

                    if not all(
                        correct(method, k) for k in range(7, j) for method in scores
                    ):
                        continue
                    kept += 1
                    for method in scores:
                        scores[method] += correct(method, j)
                    if correct("surf", j) != correct("wake", j):
                        changes["gain" if correct("wake", j) else "loss"].append(i)
                    elif not correct("wake", j):
                        changes["miss"].append(i)
                self.assertEqual(m["pairs"], kept)
                self.assertEqual(m["first"], scores)
                self.assertEqual(m["first_cases"], changes)
        with self.assertRaises(ValueError):
            tide.collect(None, surf=True, wake=True)


class ReefReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kit = Path(os.environ.get("ZEROFG_KIT", tide.compare.DEFAULT))
        if not (
            kit / "integration/droiddeck-dev/zerosr/temporal_bench/reef_results.py"
        ).is_file():
            raise unittest.SkipTest("requires Reef integration checkout")
        cls.result = tide.collect(kit, reef=True)

    def test_sharp_both_ways(self):
        for views in self.result["motion"].values():
            for way in ("forward", "reverse"):
                v = views["Sharp · " + way]["values"]
                self.assertEqual(v["wake"], v["brake"])
                self.assertIn("taper", v)
                for name in ("wake", "balanced", "full"):
                    for value, control in zip(v["reef"][:4], v[name][:4], strict=True):
                        self.assertLess(value, control)
                self.assertLess(v["wake"][4], v["reef"][4])
                self.assertLess(v["reef"][4], v["balanced"][4])
                a = views["Averaged · " + way]["values"]
                self.assertEqual(a["wake"], a["reef"])
            self.assertIn("brake", views["1312 × 738 · forward"]["values"])

    def test_repeated_bursts(self):
        clips = self.result["clips"]
        self.assertEqual(len(clips), 2164)
        for group in ("cross", "rotate"):
            a = clips[group + " 43"]["routes"]
            self.assertEqual(a["wake"]["wrong"], [25, 26, 27, 29, 30])
            self.assertEqual(a["reef"]["wrong"], [])
            b = clips[group + " 42"]["routes"]
            self.assertEqual(b["wake"], b["reef"])
        turns = [v for v in clips.values() if v["group"] == "turn"]
        self.assertEqual(sum(x["event"] == "triple" for x in turns), 18)
        self.assertEqual(sum(x["event"] == "triple-speed" for x in turns), 18)
        with self.assertRaises(ValueError):
            tide.collect(None, wake=True, reef=True)


class CoveReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kit = Path(os.environ.get("ZEROFG_KIT", tide.compare.DEFAULT))
        if not (
            kit / "integration/droiddeck-dev/zerosr/temporal_bench/cove_results.py"
        ).is_file():
            raise unittest.SkipTest("requires Cove integration checkout")
        cls.result = tide.collect(kit, cove=True)

    def test_sharp_both_ways(self):
        for views in self.result["motion"].values():
            for way in ("forward", "reverse"):
                v = views["Sharp · " + way]["values"]
                self.assertIn("taper", v)
                for name in ("reef", "balanced", "full"):
                    for value, control in zip(v["cove"][:4], v[name][:4], strict=True):
                        self.assertLess(value, control)
                self.assertLess(v["reef"][4], v["cove"][4])
                self.assertLess(v["cove"][4], v["balanced"][4])
                a = views["Averaged · " + way]["values"]
                self.assertEqual(a["reef"], a["cove"])
            self.assertIn("brake", views["1312 × 738 · forward"]["values"])

    def test_triple_loss(self):
        clips = self.result["clips"]
        self.assertEqual(len(clips), 2420)
        self.assertEqual(self.result["triples"]["first"], {"reef": 14, "cove": 32})
        self.assertEqual(self.result["triples"]["correct"], {"reef": 698, "cove": 747})
        for views in self.result["motion"].values():
            for way in ("forward", "reverse"):
                v = views["Sharp · " + way]["values"]
                self.assertGreater(v["cubic"][4], v["cove"][4])
                self.assertGreater(
                    views["Sharp · " + way]["residual"]["cubic"],
                    views["Sharp · " + way]["residual"]["cove"],
                )
        self.assertEqual(clips["channel 55"]["routes"]["cove"]["wrong"], [25, 26])
        for g in ("cross", "rotate"):
            for method in ("reef", "cove"):
                self.assertEqual(clips[g + " 43"]["routes"][method]["wrong"], [])
        for group in ("passage", "channel"):
            for i in range(0, 128, 2):
                lost = clips[f"{group} {i}"]
                fast = clips[f"{group} {i + 1}"]
                self.assertEqual(lost["event"], "triple")
                self.assertEqual(fast["event"], "triple-speed")
                self.assertEqual(lost["step"], fast["step"])
                self.assertEqual(lost["offset"][-1] - fast["offset"][-1], 3)
        with self.assertRaises(ValueError):
            tide.collect(None, reef=True, cove=True)


class FinchReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kit = Path(os.environ.get("ZEROFG_KIT", tide.compare.DEFAULT))
        if not (
            kit / "integration/droiddeck-dev/zerosr/temporal_bench/finch_results.py"
        ).is_file():
            raise unittest.SkipTest("requires Finch integration checkout")
        cls.result = tide.collect(kit, finch=True)

    def test_motion(self):
        for views in self.result["motion"].values():
            for way in ("forward", "reverse"):
                for footprint in ("Sharp", "Averaged"):
                    v = views[f"{footprint} · {way}"]["values"]
                    for x, y in zip(v["finch"][:4], v["cove"][:4], strict=True):
                        self.assertLess(x, y)
                    if footprint == "Sharp":
                        self.assertLess(v["cove"][4], v["finch"][4])
                        self.assertLess(v["finch"][4], v["balanced"][4])
            self.assertEqual(sum(" · sheet " in k for k in views), 18)
            h = views["Sharp · sheet 2 · +1.25, +0"]["values"]
            self.assertGreater(h["finch"][2], h["cove"][2])

    def test_review(self):
        clips = self.result["clips"]
        self.assertEqual(len(clips), 2548)
        for k, a, b in (("held 30", 6, 2), ("advance 59", 6, 4), ("channel 55", 2, 0)):
            routes = clips[k]["routes"]
            self.assertEqual(len(routes["cove"]["wrong"]), a)
            self.assertEqual(len(routes["finch"]["wrong"]), b)
        for group in ("sound", "shoal"):
            self.assertIn(group, self.result["discrimination"])
            for i in range(0, 64, 2):
                slow, fast = (clips[f"{group} {j}"] for j in (i, i + 1))
                self.assertEqual(slow["step"], fast["step"])
                self.assertEqual(slow["offset"][-1] - fast["offset"][-1], 3)
        with self.assertRaises(ValueError):
            tide.collect(None, cove=True, finch=True)


class WrenReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kit = Path(os.environ.get("ZEROFG_KIT", tide.compare.DEFAULT))
        if not (
            kit / "integration/droiddeck-dev/zerosr/temporal_bench/wren_results.py"
        ).is_file():
            raise unittest.SkipTest("requires Wren integration checkout")
        cls.result = tide.collect(kit, wren=True)

    def test_both_directions(self):
        for route, views in self.result["motion"].items():
            for i, key in enumerate(
                (
                    "Sharp · forward",
                    "Sharp · reverse",
                    "Averaged · forward",
                    "Averaged · reverse",
                )
            ):
                scores = views[key]
                v = scores["values"]
                grain = self.result["grain"][i]["rms"]
                for arm in ("wren", "smooth"):
                    for x, y in zip(v[arm][:4], v["finch"][:4], strict=True):
                        self.assertLess(x, y)
                    self.assertLess(
                        scores["residual"][arm], scores["residual"]["finch"]
                    )
                    if i < 2:
                        self.assertLess(v["finch"][4], v[arm][4])
                        self.assertLess(v[arm][4], v["balanced"][4])
                self.assertLess(grain["smooth_" + route], grain["finch_" + route])
            h = views["Sharp · sheet 2 · +1.25, +0"]["values"]
            self.assertEqual(h["wren"], h["cove"])
            self.assertLess(h["wren"][2], h["finch"][2])

    def test_recovery_boundaries(self):
        clips = self.result["clips"]
        self.assertEqual(len(clips), 2676)
        for k, missed in (
            ("held 30", [23]),
            ("advance 59", [20, 21]),
            ("channel 55", []),
            ("drift 18", [22, 23, 24]),
        ):
            routes = clips[k]["routes"]
            self.assertEqual(set(routes), {"finch", "wren"})
            self.assertEqual(routes["wren"]["wrong"], missed)
        for g in ("three", "two"):
            self.assertEqual(len([r for r in clips.values() if r["group"] == g]), 64)
            self.assertIn(g, self.result["discrimination"])
        with self.assertRaises(ValueError):
            tide.collect(None, finch=True, wren=True)


class LarkReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kit = Path(os.environ.get("ZEROFG_KIT", tide.compare.DEFAULT))
        if not (
            kit / "integration/droiddeck-dev/zerosr/temporal_bench/lark_results.py"
        ).is_file():
            raise unittest.SkipTest("requires Lark integration checkout")
        cls.result = tide.collect(kit, lark=True)

    def test_motion_and_grain(self):
        for route, views in self.result["motion"].items():
            for i, title in enumerate(
                (
                    "Sharp · forward",
                    "Sharp · reverse",
                    "Averaged · forward",
                    "Averaged · reverse",
                )
            ):
                values = views[title]["values"]
                for a, b in zip(values["lark"][:4], values["wren"][:4], strict=True):
                    self.assertLess(a, b)
                if i < 2:
                    self.assertLess(values["wren"][4], values["lark"][4])
                    self.assertLess(values["lark"][4], values["balanced"][4])
                rms = self.result["grain"][i]["rms"]
                self.assertLess(rms["lark_" + route], rms["smooth_" + route])

    def test_single_pan_frames(self):
        for views in self.result["motion"].values():
            for title, view in views.items():
                if title.endswith(" pans"):
                    self.assertNotIn("arrivals", view)
                    continue
                for arm, frames in view["arrivals"].items():
                    self.assertEqual(len(frames), 12)
                    for j, gap in enumerate([0, 1, 4, 0]):
                        col = [row[j] for row in frames]
                        self.assertEqual(col[:gap], [None] * gap)
                        score = (sum(x * x for x in col[gap:]) / (12 - gap)) ** 0.5
                        self.assertAlmostEqual(score, view["values"][arm][j], places=6)
            for title, count in [("Sharp · forward", 11), ("Sharp · reverse", 6)]:
                values = views[title]["arrivals"]
                self.assertEqual(
                    sum(
                        a[4] > b[4]
                        for a, b in zip(values["lark"], values["wren"], strict=True)
                    ),
                    count,
                )
        with self.assertRaises(ValueError):
            tide.by_arrival([[1.0] * 12] * 6)

    def test_phase_sample_counts(self):
        traces = [c["samples"] for c in self.result["clips"].values() if "samples" in c]
        self.assertEqual(len(traces), 160)
        for name, total in (("wren", 187200), ("lark", 116792)):
            self.assertTrue(all(len(row[name]) == 25 for row in traces))
            self.assertEqual(sum(sum(row[name]) for row in traces), total)

    def test_both_clocks(self):
        clips = self.result["clips"]
        self.assertEqual(len(clips), 2804)
        for item in clips.values():
            routes = item["routes"]
            self.assertEqual(set(routes), {"wren", "smooth", "lark"})
            self.assertEqual(routes["wren"]["phase"], routes["smooth"]["phase"])
        for group in ("two", "three"):
            for i in (42, 43):
                self.assertEqual(clips[f"{group} {i}"]["routes"]["lark"]["wrong"], [])
        for group in ("doublet", "triplet"):
            self.assertIn(group, self.result["discrimination"])
            for i in range(0, 64, 2):
                a, b = (clips[f"{group} {j}"] for j in (i, i + 1))
                self.assertEqual(a["step"], b["step"])
                self.assertEqual(
                    a["offset"][-1] - b["offset"][-1], 2 if group == "doublet" else 3
                )
        with self.assertRaises(ValueError):
            tide.collect(None, wren=True, lark=True)
