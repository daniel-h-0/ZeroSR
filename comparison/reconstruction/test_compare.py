"""Run with both repositories checked out alongside each other."""

import importlib.util
import json
import os
import tempfile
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
            KIT / "integration/droiddeck-dev/zerosr/temporal_bench/arc_results.py"
        ).is_file(),
        "needs matching Neuron+ checkout",
    )
    def test_full_observations(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "arc.html"
            report = compare.compare(KIT, ("gpu", "worker"), False, path)
            page = path.read_text(encoding="utf-8")
            self.assertNotIn("@DATA@", page)
            self.assertNotIn("fetch(", page)
            data = json.loads(
                page.split('type="application/json">', 1)[1].split("</script>", 1)[0]
            )
            self.assertEqual(data["detail"], report["detail"])
            self.assertEqual(len(data["clips"]), 360)
            self.assertEqual(data["clips"]["skip 4"]["routes"]["phase"]["wrong"], [22])
            self.assertEqual(data["clips"]["skip 4"]["routes"]["revised"]["wrong"], [])
            self.assertEqual(data["clips"]["pulse 21"]["event"], "acceleration")
            self.assertEqual(data["reverse"], report["reverse"])
            self.assertEqual(
                data["clips"]["pilot 2"]["routes"]["focal"]["wrong"], [28, 29, 30, 31]
            )
            self.assertEqual(data["clips"]["pilot 2"]["routes"]["phase"]["wrong"], [])
            with self.assertRaises(FileExistsError):
                compare.compare(KIT, ("worker",), False, path)
        self.assertEqual(len(report["detail"]), 44)
        for route in ("gpu", "worker"):
            detail = report["detail"]
            for group in ("original", "all", "sheet 8 (0, 0.5)"):
                row = detail[f"{route} sharp {group}"]
                self.assertIn("arc", row["frontier"])
                self.assertIn("balanced", row["frontier"])
                values = row["values"]
                for a, b in zip(values["arc"][:4], values["prism"][:4], strict=True):
                    self.assertLess(a, b)
                self.assertGreater(values["arc"][4], values["prism"][4])
            averaged = detail[f"{route} averaged all"]["values"]
            self.assertLess(averaged["arc"][2], averaged["lift"][2])
            self.assertIn("arc", report["reverse"][f"{route} sharp"]["values"])
            sweep = report["scales"][route]
            self.assertEqual(len(sweep), 9)
            self.assertEqual(sweep["192"]["history"], 12)
            self.assertLess(sweep["256"]["change"][2], 0)
            self.assertNotIn("history", sweep["256"]["against"]["balanced"])
            self.assertLess(sweep["256"]["against"]["focal"]["change"][2], 0)
            self.assertLess(sweep["260"]["against"]["focal"]["change"][2], 0)
            self.assertEqual(sweep["192"]["against"]["focal"]["history"], 12)
        recovery = report["recovery"]
        self.assertEqual(recovery["fresh split"]["values"]["focal"][1], 40)
        self.assertEqual(recovery["fresh split"]["values"]["phase"][1], 32)
        self.assertEqual(recovery["bursts stalled"]["values"]["phase"][-1], 2)
        self.assertNotIn("crest", recovery["combined"]["values"])
        for key in ("arc", "prism", "surge", "revised"):
            self.assertEqual(recovery["combined"]["values"][key][1], 255)
        self.assertEqual(recovery["pulse isolated"]["values"]["revised"][1], 11)
        self.assertEqual(recovery["pulse isolated"]["values"]["arc"][1], 1)
        self.assertEqual(recovery["pulse acceleration"]["values"]["arc"][1], 4)
        for i in range(0, 48, 2):
            a = data["clips"][f"surge {i}"]
            b = data["clips"][f"surge {i + 1}"]
            self.assertEqual(a["step"], b["step"])
            self.assertNotEqual(a["offset"], b["offset"])
            self.assertEqual(set(a["routes"]), {"revised", "surge", "prism", "arc"})
        self.assertEqual(data["clips"]["surge 45"]["routes"]["arc"]["wrong"], [])
        self.assertEqual(set(data["clips"]["transfer 1"]["routes"]), {"arc", "prism"})
        self.assertEqual(data["clips"]["transfer 1"]["event"], "acceleration")
