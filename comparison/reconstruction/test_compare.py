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

    def test_paired_counts(self):
        def pair(a, b):
            return {"results": {"beam_worker": a, "flint_worker": b}}

        a = {"wrong": [22, 30, 31], "ms": [1, 2]}
        b = {"wrong": [29], "ms": [2, 1]}
        c = {"wrong": [], "ms": [1, 4]}
        self.assertEqual(
            compare.paired_recovery([pair(a, b), pair(b, c), pair(a, b)]),
            {"misses": [2, 1, 0], "image": [0, 2, 1]},
        )
        with self.assertRaises(ValueError):
            compare.paired_recovery([pair(a, {**a, "ms": [1]})])

    def test_missing_kit(self):
        with self.assertRaises(FileNotFoundError):
            compare.compare(Path(__file__), ["gpu"], False)

    @unittest.skipUnless(
        (
            KIT / "integration/droiddeck-dev/zerosr/temporal_bench/flint_results.py"
        ).is_file(),
        "needs matching Neuron+ checkout",
    )
    def test_full_observations(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "flint.html"
            report = compare.compare(KIT, ("gpu", "worker"), False, path)
            page = path.read_text(encoding="utf-8")
            self.assertNotIn("@DATA@", page)
            self.assertNotIn("fetch(", page)
            data = json.loads(
                page.split('type="application/json">', 1)[1].split("</script>", 1)[0]
            )
            self.assertEqual(data["detail"], report["detail"])
            self.assertEqual(len(data["clips"]), 520)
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
                if group != "sheet 8 (0, 0.5)":
                    self.assertIn("flint", row["frontier"])
                    if group == "original":
                        a, b = (row["values"][k] for k in ("beam", "flint"))
                        self.assertGreater(b[4], a[4])
                        self.assertTrue(
                            all(y < x for x, y in zip(a[:4], b[:4], strict=True))
                        )
                    values = row["values"]
                    self.assertGreater(values["beam"][4], values["arc"][4])
                    for a, b in zip(values["beam"][:4], values["arc"][:4], strict=True):
                        self.assertLess(a, b)
                self.assertIn("balanced", row["frontier"])
                values = row["values"]
                for a, b in zip(values["arc"][:4], values["prism"][:4], strict=True):
                    self.assertLess(a, b)
                self.assertGreater(values["arc"][4], values["prism"][4])
            averaged = detail[f"{route} averaged all"]["values"]
            self.assertLess(averaged["beam"][2], averaged["arc"][2])
            self.assertLess(averaged["arc"][2], averaged["lift"][2])
            self.assertIn("arc", report["reverse"][f"{route} sharp"]["values"])
            sweep = report["scales"][route]
            self.assertEqual(len(sweep), 9)
            self.assertEqual(sweep["192"]["history"], 12)
            self.assertIn("arc", sweep["256"]["against"])
            self.assertIn("flint", report["reverse"][f"{route} sharp"]["values"])
            self.assertNotIn("history", sweep["256"]["against"]["balanced"])
            self.assertLess(sweep["256"]["against"]["focal"]["change"][2], 0)
            self.assertLess(sweep["260"]["against"]["focal"]["change"][2], 0)
            self.assertEqual(sweep["192"]["against"]["focal"]["history"], 12)
            self.assertEqual(
                detail[f"{route} sharp original"]["frontier"], ["balanced", "flint"]
            )
            self.assertEqual(
                detail[f"{route} sharp all"]["frontier"], ["balanced", "beam", "flint"]
            )
            self.assertEqual(
                detail[f"{route} averaged all"]["frontier"], ["beam", "flint"]
            )
        recovery = report["recovery"]
        self.assertEqual(recovery["resume"]["frontier"], ["margin"])
        self.assertEqual(recovery["resume"]["paired"]["misses"], [0, 53, 11])
        self.assertEqual(recovery["resume rapid"]["frontier"], ["beam"])
        self.assertEqual(report["margin"], data["margin"])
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
            self.assertEqual(
                set(a["routes"]), {"revised", "surge", "prism", "arc", "beam", "flint"}
            )
        self.assertEqual(data["clips"]["surge 45"]["routes"]["arc"]["wrong"], [])
        self.assertEqual(
            set(data["clips"]["transfer 1"]["routes"]),
            {"arc", "prism", "beam", "flint"},
        )
        self.assertEqual(data["clips"]["transfer 1"]["event"], "acceleration")

        self.assertEqual(report["compiler"]["beam"]["any"]["Registers used"], 24)
        self.assertEqual(report["compiler"]["beam"]["phase"]["Registers used"], 48)
        self.assertEqual(data["compiler"], report["compiler"])
        self.assertEqual(set(recovery["signal"]["values"]), {"arc", "beam", "flint"})
        self.assertEqual(report["compiler"]["flint"]["phase"]["Registers used"], 24)
        self.assertEqual(data["releases"], report["releases"])
        for name, outcomes in report["releases"].items():
            selected = [
                c
                for k, c in data["clips"].items()
                if k.startswith("resume ") and c["event"] == name
            ]
            self.assertEqual(len(selected), 16)
            self.assertEqual(set(outcomes), {"beam", "flint", "margin"})
            for arm, counters in outcomes.items():
                expected = [0] * 4
                for c in selected:
                    r = c["routes"][arm]
                    start = 32 - len(r["ms"])
                    for i, frame in enumerate((start + 2, start + 6)):
                        self.assertGreater(c["offset"][frame], c["offset"][frame - 1])
                        expected[2 * i] += frame in r["wrong"]
                        expected[2 * i + 1] += sum(
                            frame <= t < (start + 4 if i == 0 else 32)
                            for t in r["wrong"]
                        )
                self.assertEqual(counters, expected)
        for group, n in (("signal", 96), ("resume", 64), ("combined", 224)):
            for metric in ("misses", "image"):
                self.assertEqual(sum(recovery[group]["paired"][metric]), n)
        for i in range(0, 64, 4):
            sample = [data["clips"][f"resume {i + j}"] for j in range(4)]
            self.assertEqual(
                [r["event"] for r in sample], ["queued", "caught", "mixed", "rapid"]
            )
            self.assertTrue(
                all(set(r["routes"]) == {"beam", "flint", "margin"} for r in sample)
            )
        self.assertEqual(data["recovery"], recovery)
        self.assertEqual(
            sum("margin" in c["routes"] for c in data["clips"].values()), 152
        )
        self.assertNotIn("margin", recovery["combined"]["values"])
        self.assertIn("margin", recovery["signal stall"]["values"])
        for i in range(0, 96, 4):
            clips = [data["clips"][f"signal {i + j}"] for j in range(4)]
            self.assertEqual(
                [c["event"] for c in clips],
                ["isolated", "acceleration", "burst", "stall"],
            )
            for item in clips:
                self.assertEqual(item["step"], clips[0]["step"])
                self.assertEqual(
                    set(item["routes"]),
                    {"arc", "beam", "flint"}
                    | ({"margin"} if item["event"] == "stall" else set()),
                )
                for r in item["routes"].values():
                    wrong = [
                        j
                        for j, n in enumerate(r["phase"], 7)
                        if int(n) != (item["offset"][j] - j) % 4
                    ]
                    self.assertEqual(r["wrong"], wrong)
