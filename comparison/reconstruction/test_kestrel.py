"""Check how the offline comparison reports direction, skipped pictures and replies."""

import json
import os
import tempfile
import unittest
from pathlib import Path

import kestrel_report as report
import tide


class Accounting(unittest.TestCase):
    def test_sheet_sensitivity(self):
        from array import array

        class Trial:
            @staticmethod
            def pooled(kept, arm):
                # One unusually easy high-contrast sheet for the candidate.
                assert len(kept) == 8
                special = arm == "kestrel_gpu" and any(s["sheet"] == 1 for s in kept)
                return array(
                    "d", [2 if special else 4, 2, 3, 4, 1.25 if special else 0.5, 6]
                )

        rows = [{"sheet": i} for i in reversed(range(9))]
        omit = report.leave_one_out(Trial, rows, "gpu")
        self.assertEqual(set(omit), {str(i) for i in range(9)})
        for i in omit:
            effect = 0 if i == "1" else -50
            for model in ("lark", "balanced"):
                self.assertEqual(omit[i][model], [effect, 0, 0, 0, effect, 0])
        for bad in (rows[:-1], rows + [rows[0]], rows[1:] + [rows[1]]):
            with self.assertRaisesRegex(ValueError, "each sheet"):
                report.leave_one_out(Trial, bad, "gpu")

    def test_higher_error_and_unit_contrast(self):
        earlier = [1, 3, 2, 4, 0.94, 2]
        later = [1, 3, 2.00000000001, 3, 1.11, 3]
        change = report.differences(later, earlier)
        # Do not erase small increases, or reward oversharpening.
        self.assertEqual(change["lost"], [2, 4, 5])
        self.assertGreater(change["delta"][2], 0)
        self.assertAlmostEqual(change["delta"][3], -25)
        self.assertAlmostEqual(change["delta"][5], 50)
        perfect = [0, 0, 0, 0, 1, 0]
        self.assertEqual(
            report.differences(perfect, perfect), {"delta": [0] * 6, "lost": []}
        )
        self.assertEqual(
            report.differences(earlier, perfect),
            {"delta": [None] * 6, "lost": list(range(6))},
        )
        with self.assertRaises(ValueError):
            report.differences(earlier[:4], later)

    def example(self):
        # The first seven pictures prime the renderer. A triple loss at
        # index 12 changes the expected offset to three. The former
        # renderer misses earlier, at onset, and on the last picture.
        zeros = "0" * 25
        target = zeros[:5] + "3" * 20
        return {
            "event": "triple",
            "offset": [j + 3 * (j >= 12) for j in range(32)],
            "results": {
                "lark_worker": {
                    "ms": [0] * 20,
                    "phase": "1" + zeros[1:6] + target[6:-1] + "0",
                    "wrong": [7, 12, 31],
                },
                "kestrel_worker": {
                    "ms": [0] * 20,
                    "phase": target,
                    "wrong": [],
                },
            },
        }

    def test_first_and_following_arrival(self):
        row = report.trace(self.example())
        self.assertEqual(row["frame"], 12)
        self.assertEqual(row["expected"], row["kestrel"])
        count = report.aggregate([row])
        self.assertEqual(
            count["lark"],
            {
                "count": 1,
                "before": 1,
                "first": 0,
                "next": 1,
                "after": 2,
                "clean": 0,
                "last": 1,
            },
        )
        self.assertEqual(
            count["kestrel"],
            {
                "count": 1,
                "before": 0,
                "first": 1,
                "next": 1,
                "after": 0,
                "clean": 1,
                "last": 0,
            },
        )

    def test_equal_totals_can_hide_new_errors(self):
        left = report.trace(self.example())
        right = {**left, "kestrel": left["lark"], "lark": left["kestrel"]}
        both_miss = {**left, "kestrel": "2" * 25}
        self.assertEqual(
            report.changes([left, right]),
            {k: {"new": 1, "fixed": 1} for k in ("before", "onset", "later")},
        )
        self.assertEqual(report.changes([both_miss])["onset"], {"new": 0, "fixed": 0})
        with self.assertRaises(ValueError):
            report.changes([{**left, "lark": left["lark"][1:]}])

    def test_first_distinction(self):
        row = report.trace(self.example())
        cases = [dict(row, delay=d, shared=d != 0) for d in (0, 1, None)]
        self.assertEqual(
            report.distinction(cases, "lark"),
            {
                "count": 3,
                "at_onset": 0,
                "shared": 2,
                "undetermined": 1,
                "right_after_split": 1,
                "at_first_distinct": 1,
                "clean_from_distinct": 0,
            },
        )
        correct = report.distinction(cases, "kestrel")
        self.assertEqual(correct["at_onset"], 3)
        self.assertEqual(correct["clean_from_distinct"], 2)
        with self.assertRaises(ValueError):
            report.distinction([dict(row, shared=False, delay=1)], "lark")

    def test_inconsistent_vote_rejected(self):
        for key, value in (("wrong", [7, 31]), ("ms", [0] * 19), ("phase", "0" * 24)):
            record = self.example()
            record["results"]["lark_worker"][key] = value
            with self.subTest(field=key), self.assertRaises(ValueError):
                report.trace(record)

    def test_independent_template(self):
        snippet = {"format": "kestrel-v1", "clip": "</script>"}
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "report.html"
            tide.save(dest, snippet)
            text = dest.read_text()
            self.assertNotIn("@DATA@", text)
            self.assertNotIn('"</script>"', text)
            self.assertEqual(
                json.JSONDecoder().raw_decode(text.split("const data=", 1)[1])[0],
                snippet,
            )
            with self.assertRaises(FileExistsError):
                tide.save(dest, snippet)
        with self.assertRaises(ValueError):
            tide.collect(Path("."), kestrel=True, lark=True)


class Integrated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kit = Path(os.environ.get("ZEROFG_KIT", tide.compare.DEFAULT))
        if not (
            kit / "integration/droiddeck-dev/zerosr/temporal_bench/kestrel_results.py"
        ).is_file():
            raise unittest.SkipTest("requires the Kestrel ZeroFG checkout")
        cls.result = tide.collect(kit, kestrel=True)

    def test_grid_and_directions(self):
        for route in report.ROUTES:
            views = self.result["motion"][route]
            scales = self.result["scales"][route]
            self.assertEqual(len(scales), 68)
            self.assertEqual(sum("pooled" in p for p in scales), 12)
            for point in scales:
                if "sheets" not in point:
                    continue
                self.assertEqual(set(point["sheets"]), set(map(str, range(9))))
                main = point["main"]
                for key, values in main["values"].items():
                    self.assertEqual(point["sheets"]["4"]["values"][key], values)
                if point["averaged"] and point["size"][1] != 720:
                    continue
                w, h = point["size"]
                foot = "Averaged" if point["averaged"] else "Sharp"
                sign = "reverse" if point["reverse"] else "forward"
                same = views[f"{foot} · {sign} · {w} × {h}"]
                for key, values in main["values"].items():
                    self.assertEqual(same["values"][key], values)
                self.assertTrue(set(report.CONTROLS).issubset(same["residual"]))
            eighths = self.result["eighths"][route]
            self.assertEqual(len(eighths), 64)
            self.assertEqual(sum(x["new"] for x in eighths), 48)

    def test_spatial_controls(self):
        for route in report.ROUTES:
            pts = self.result["spatial"][route]
            self.assertEqual(len(pts), 12)
            self.assertEqual(
                {(p["size"][1], p["reverse"], p["averaged"]) for p in pts},
                {
                    (h, r, a)
                    for h in (702, 720, 738)
                    for r in (True, False)
                    for a in (True, False)
                },
            )
            for p in pts:
                row = next(
                    s
                    for s in self.result["scales"][route]
                    if all(s[k] == p[k] for k in ("size", "reverse", "averaged"))
                )
                for key in ("values", "residual"):
                    series = p["jitter"][key]
                    self.assertEqual(
                        row["sheets"]["4"][key],
                        {k: v for k, v in series.items() if k != "exact_full"},
                    )
                    if not p["clock_changes"]:
                        self.assertEqual(series["full"], series["exact_full"])
                if p["size"][1] == 720 and not p["averaged"]:
                    self.assertEqual(len(p["clock_changes"]), 0 if p["reverse"] else 2)
                for part in ("values", "residual"):
                    v = p["single"][part]
                    self.assertEqual(set(v), set(report.REFERENCES) | {"full_matched"})
                    self.assertEqual(v["kestrel"], v["balanced"])
                    self.assertEqual(v["kestrel"], v["lark"])
                    self.assertNotEqual(v["full"], v["full_matched"])

    def test_case_counts_and_direction(self):
        for route in report.ROUTES:
            groups = self.result["cases"][route]
            self.assertEqual(
                {k: len(v) for k, v in groups.items()},
                {
                    "pans": 28,
                    "sweep": 68,
                    "sheets": 108,
                    "development": 16,
                    "challenge": 48,
                },
            )
            for rows in groups.values():
                self.assertEqual(len({r["name"] for r in rows}), len(rows))
                for r in rows:
                    self.assertEqual(set(r["against"]), set(r["values"]) - {"kestrel"})
                    for ref, record in r["against"].items():
                        self.assertEqual(
                            record,
                            report.differences(
                                r["values"]["kestrel"], r["values"][ref]
                            ),
                        )
                        self.assertTrue(
                            all(isinstance(x, float) for x in record["delta"])
                        )

    def test_matched_disruptions(self):
        raw = self.result
        self.assertEqual(len(raw["starts"]), 64 * 5 + 12 * 8)
        for cohort, count in (("original", 2804), ("fresh", 400)):
            rows = [r for r in raw["patches"].values() if r["cohort"] == cohort]
            self.assertEqual(len(rows), count)
            self.assertEqual(report.aggregate(rows), raw["groups"][cohort])
            self.assertEqual(report.changes(rows), raw["changes"][cohort])
        self.assertEqual(raw["groups"].keys(), raw["changes"].keys())
        for key, by_time in raw["changes"].items():
            earlier = raw["groups"][key]["lark"]
            later = raw["groups"][key]["kestrel"]
            diff = {k: v["fixed"] - v["new"] for k, v in by_time.items()}
            self.assertEqual(later["first"] - earlier["first"], diff["onset"])
            self.assertEqual(earlier["before"] - later["before"], diff["before"])
            self.assertEqual(
                earlier["after"] - later["after"], diff["onset"] + diff["later"]
            )
        for key, row in raw["patches"].items():
            if "partner" in row:
                partner = raw["patches"][row["partner"]]
                self.assertEqual(partner["partner"], key)
                self.assertEqual(partner["clean"], row["clean"])
        for key, row in raw["starts"].items():
            if row["shared"]:
                prefix = key.rsplit(" ", 1)[0]
                self.assertTrue(row["matches"])
                for other in row["matches"]:
                    partner = raw["starts"][f"{prefix} {other}"]
                    stop = row["frame"] - 6
                    self.assertNotEqual(
                        row["expected"][:stop], partner["expected"][:stop]
                    )
                    for k in report.PAIR:
                        self.assertEqual(row[k][:stop], partner[k][:stop])

    def test_deliveries(self):
        self.assertEqual(len(self.result["games"]), 21)
        self.assertEqual(len(self.result["misses"]), 5)
        self.assertEqual(len(self.result["switches"]), 6)
        for row in self.result["switches"]:
            for key in report.PAIR:
                self.assertEqual(
                    row["used"][key],
                    {"ready": 31, "stale": 0, "mixed": 19, "missing": 19},
                )


if __name__ == "__main__":
    unittest.main()
