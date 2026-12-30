"""Run with both repositories checked out alongside each other."""

import importlib.util
import os
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "compare_replays", Path(__file__).with_name("compare.py")
)
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)
KIT = Path(os.environ.get("ZEROFG_KIT", compare.DEFAULT))


class Comparison(unittest.TestCase):
    def test_dominance_and_ties(self):
        self.assertEqual(
            compare.frontier({"a": [1, 2], "b": [1, 2], "c": [1, 3], "d": [2, 1]}),
            ["a", "b", "d"],
        )
        self.assertEqual(compare.frontier({}), [])

    def test_missing_kit(self):
        with self.assertRaises(FileNotFoundError):
            compare.compare(Path(__file__), ["gpu"], False)

    @unittest.skipUnless(
        (
            KIT / "integration/droiddeck-dev/zerosr/temporal_bench/focal_results.py"
        ).is_file(),
        "needs matching Neuron+ checkout",
    )
    def test_full_observations(self):
        report = compare.compare(KIT, ("gpu", "worker"), True)
        self.assertEqual(len(report["detail"]), 44)
        for route in ("gpu", "worker"):
            for footprint in ("sharp", "averaged"):
                all_pans = report["detail"][f"{route} {footprint} all"]
                self.assertIn("focal", all_pans["frontier"])
                self.assertNotIn("crest", all_pans["frontier"])
            self.assertIn(
                "crest", report["detail"][f"{route} sharp original"]["frontier"]
            )
        self.assertEqual(report["recovery"]["bursts rapid"]["values"]["focal"][1], 17)
        self.assertEqual(report["recovery"]["fresh split"]["values"]["focal"][1], 40)
        self.assertIn("crest", report["recovery"]["bursts"]["frontier"])
        self.assertIn("focal", report["recovery"]["bursts"]["frontier"])
