"""Check the moving line chart independently of the GPU and any checkpoint."""

import hashlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

SRC = Path(__file__).resolve().parent


class LineChart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("zerosr_line_chart", SRC / "line_chart.py")
        cls.chart = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "path", [str(SRC), *sys.path]), mock.patch.dict(sys.modules):
            spec.loader.exec_module(cls.chart)
            spec = importlib.util.spec_from_file_location("zerosr_edges", SRC / "edge_chart.py")
            cls.edges = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.edges)

    def test_boundary_area(self):
        e = self.edges
        x = np.array([-1., -.5, -.25, 0., .25, .5, 1.])
        np.testing.assert_allclose(e.coverage(x, 1., 0.), np.clip(.5+x, 0., 1.))
        np.testing.assert_allclose(e.coverage(x, 1., -1.), [0., .125, .28125, .5, .71875, .875, 1.])
        for a, b in [(0., 1.), (.45, 1.), (-.1, .1)]:
            np.testing.assert_allclose(e.coverage(x, a, b), 1-e.coverage(-x, b, -a))
        with self.assertRaises(ValueError):
            e.coverage(x, 0., 0.)
        self.assertLess(abs((e.RIGHT[1]-e.LEFT[1])@e.chart.LUMA), 1.)

    def test_analytic_boundary_matches_sampled_rays(self):
        # Independent 64 x 64 integration at partially covered pixels from
        # different panels. Include perspective, rotation and both polarities.
        e = self.edges
        c = e.chart
        sites = c.sections("bank", first=10)
        x, y, valid, mask, _, d = sites["poses"][0]
        row, col = np.nonzero(valid[:, None] & mask & (np.abs(d) < .42))
        self.assertGreater(len(row), 100)
        row, col = row[::47], col[::47]
        a = x[row, col]
        b = y[row, col]
        image = e.render("bank", 10, 1080, 0)
        offsets = (np.arange(64)+.5)/64-.5
        px, py = c.plane(a[:, None, None]-959.5+offsets, b[:, None, None]-539.5+offsets[:, None],
                         c.camera("bank", 10))
        i, j = [np.floor(t[:, 0, 0]/c.PITCH).astype(int) for t in (px, py)]
        _, ax, ay, _, _, h = c.panel(i, j)
        _, across = c.coords(px-(i[:, None, None]+.5)*c.PITCH, py-(j[:, None, None]+.5)*c.PITCH,
                             ax[:, None, None], ay[:, None, None])
        amount = (across >= 0.).mean((1, 2))[:, None]
        expected = e.LEFT[h] + (e.RIGHT[h]-e.LEFT[h])*amount
        np.testing.assert_allclose(image[b, a, :3], expected, atol=1.6)
        with self.assertRaises(ValueError):
            e.render("bank", 0, 1080, 1)
        with self.assertRaises(ValueError):
            e.render("bank", 0, 720, 0)

    def test_hue_only_error_is_visible(self):
        e = self.edges
        sites = e.chart.sections("pan", first=10)
        ref = e.reference("pan", sites)
        orig = e.score(sites, ref, ref)
        self.assertGreater(orig["all"]["pairs"], 500)
        self.assertEqual(orig["all"]["mae"], 0.)
        self.assertEqual(orig["all"]["normal_rms"], 0.)
        self.assertEqual(orig["all"]["transition_excess"], 0.)
        test = ref.copy()
        test[-1, sites["color"] == 1] = e.LEFT[1]
        broken = e.score(sites, ref, test)
        self.assertEqual(broken["neutral"]["mae"], 0.)
        self.assertGreater(broken["isoluminant"]["over_48_pct"], 5.)
        self.assertGreater(broken["isoluminant"]["jitter_rms"], 1.)
        with self.assertRaises(ValueError):
            e.score(sites, ref, test[1:])

    def test_same_rays_in_both_directions(self):
        c = self.chart
        x = np.array([-960., -322., 162., 960.])
        y = np.array([540., 0., 95., -540.])
        for key in c.STEPS:
            for index in (0, c.COUNT//2, c.COUNT-1):
                a = c.camera(key, index)
                u, v = c.plane(x, y, a)
                r, s = c.plane(u, v, a.T)
                np.testing.assert_allclose((r, s), (x, y), atol=1e-9)
                if index == c.COUNT//2:
                    np.testing.assert_array_equal((u, v), (x, y))
                else:
                    self.assertGreater(np.max(abs(u-x)), 12)

    def test_reference_labels_distinguish_missing_and_invented_material(self):
        c = self.chart
        p = c.sections("bank", first=9)
        # Evaluate the analytic chart at each scanline's actual pixel center.
        # The scorer can be tested without rendering a full RGBA sequence.
        labels = []
        for coords in p["poses"]:
            x, y = coords[:2]
            u, v = c.plane(x-959.5, y-539.5, c.camera("bank", 9 + len(labels)))
            i, j = np.floor(u/c.PITCH).astype(int), np.floor(v/c.PITCH).astype(int)
            kind, a, b, width, gap, _ = c.panel(i, j)
            along, normal = c.coords(u-(i+.5)*c.PITCH, v-(j+.5)*c.PITCH, a, b)
            labels.append(c.stroke(along, normal, kind, width, gap))
        ref = np.array(labels, dtype="f")
        same = c.score(p, ref, ref)
        none = c.score(p, ref, np.zeros_like(ref))
        full = c.score(p, ref, np.ones_like(ref))
        for key in ("all", "fine", "bold", "light", "dark"):
            self.assertGreater(same[key]["valid"], 0)
            for stat in ("mae", "wire", "weak", "motion", "filled", "joined", "flicker"):
                self.assertEqual(same[key][stat], 0)
            for stat in ("samples", "pairs", "breaks", "valid"):
                self.assertEqual(same[key][stat], none[key][stat])
                self.assertEqual(same[key][stat], full[key][stat])
            self.assertEqual(none[key]["weak"], 100)
            self.assertEqual(none[key]["motion_count"], 0)
            self.assertIsNone(none[key]["motion"])
            self.assertEqual(full[key]["filled"], 100)
            self.assertEqual(full[key]["joined"], 100)
        with self.assertRaises(ValueError):
            c.score(p, ref, ref[:-1])
        ref[0, 0, 0] = np.nan
        with self.assertRaises(ValueError):
            c.score(p, ref, ref)

    def test_render_and_check_input(self):
        c = self.chart
        single = c.render("pan", 3, 540, 1)
        aa = c.render("pan", 3, 540, 2)
        self.assertEqual(single.shape, (540, 960, 4))
        self.assertTrue(np.all(single[..., 3] == 255))
        self.assertGreater(np.count_nonzero(single != aa), 500)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.rgba"
            single.tofile(path)
            self.assertEqual(c.check_input(path, [single]), hashlib.sha256(single).hexdigest())
            with self.assertRaises(ValueError):
                c.check_input(path, [aa])
            with self.assertRaises(ValueError):
                c.check_input(path, [single, aa])
            with self.assertRaises(ValueError):
                c.prediction(path)
            with path.open("ab") as f:
                f.write(b"x")
            with self.assertRaises(ValueError):
                c.check_input(path, [single])
        with self.assertRaises(ValueError):
            c.render("pan", 0, 720, 8)
        with self.assertRaises(ValueError):
            c.camera("pan", c.COUNT)
        with self.assertRaises(ValueError):
            c.sections("bank", first=c.COUNT-1)


if __name__ == "__main__":
    unittest.main()
