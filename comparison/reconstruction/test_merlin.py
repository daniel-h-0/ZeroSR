"""Protect comparisons when a different camera, direction or replay is selected."""

import json
import os
import tempfile
import unittest
from pathlib import Path

import compare
import merlin


class Geometry(unittest.TestCase):
    def test_frontier_excludes_the_ablations_and_does_not_reward_overshoot(self):
        scores = {
            "full": [1] * 6,
            **{k + "_gpu": [1] * 6 for k in (*merlin.TRIALS[1:], "clock", "display")},
        }
        scores["balanced_gpu"][4] = 1.2
        scores["merlin_gpu"][4] = 0.95
        scores["display_gpu"] = [0, 0, 0, 0, 1, 0]
        v = merlin.views(
            {"4": {"case": [3, True], "values": scores, "step": [-1, 0.5]}}, "gpu"
        )["4"]
        self.assertIn("Average", v["label"])
        self.assertIn("(-1, +0.5)", v["label"])
        self.assertEqual(v["frontier"], ["full", "lark", "kestrel"])
        self.assertIn("display", v["values"])

    def test_slip_is_separate_from_the_first_guess(self):
        case = {"results": {"arm": {"ms": [0] * 6, "wrong": [12, 27]}}}
        a, b = merlin.outcomes({"triple": case, "triple-speed": case}, "arm")
        self.assertEqual(a, b)
        self.assertEqual(a, {"prior": [12], "arrival": 26, "misses": [27]})

    def test_portable_file(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "report.html"
            x = {"field": "</script><script>42"}
            merlin.save(f, x)
            with self.assertRaises(FileExistsError):
                merlin.save(f, x)
            s = f.read_text(encoding="utf-8")
            block = s.split('id="observations">', 1)[1].split("</script>", 1)[0]
            self.assertEqual(json.loads(block), x)
            for forbidden in ("fetch(", "http://", "https://", "{{MEASUREMENTS}}"):
                self.assertNotIn(forbidden, s)


KIT = Path(os.environ.get("ZEROFG_KIT", compare.DEFAULT))


@unittest.skipUnless(
    (
        KIT / "integration/droiddeck-dev/zerosr/temporal_bench/merlin_results.py"
    ).exists(),
    "need the corresponding Neuron+ checkout",
)
class Paired(unittest.TestCase):
    def test_every_disruption_has_the_right_denominator(self):
        data = merlin.collect(KIT)
        self.assertEqual(len(data["events"]), 48)
        for name, (skips, acceleration, both, kept) in data["pairs"]["full"].items():
            cases = [r["arms"][name] for r in data["events"]]
            correct = [
                [arm["arrival"] not in arm["misses"] for arm in two] for two in cases
            ]
            self.assertEqual(
                [skips, acceleration], list(map(sum, zip(*correct, strict=True)))
            )
            self.assertEqual(both, sum(map(all, correct)))
            self.assertEqual(kept, sum(all(not a["misses"] for a in r) for r in cases))
        for route in ("gpu", "worker"):
            views = data["views"][route]
            self.assertEqual(len(views), 32)
            self.assertEqual(sum(k.isdigit() for k in views), 28)
            six = views["sharp-6"]["values"]
            self.assertLess(six["merlin"][4], six["balanced"][4])
            self.assertGreater(six["merlin"][4], six["kestrel"][4])
            for i in ("4", "22", "51"):
                values = views[i]["values"]
                self.assertGreater(values["merlin"][4], values["balanced"][4])
                self.assertLess(values["merlin"][3], values["lark"][3])
            self.assertEqual(views["51"]["size"], [1248, 702])
