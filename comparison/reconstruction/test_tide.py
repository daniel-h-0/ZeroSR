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
