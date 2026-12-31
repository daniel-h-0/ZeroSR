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
