"""Source-grid filters, PReLU order, scale-specific phases and file integrity."""

import hashlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None

SRC = Path(__file__).resolve().parents[1]
ROOT = SRC / "direct15"

if np is not None:
    with patch.object(sys, "path", [str(SRC), *sys.path]):
        from direct15 import check, grid


@unittest.skipIf(np is None, "needs NumPy")
class Grid(unittest.TestCase):
    def test_sintel_models_round_trip_and_keep_constant_colors(self):
        cases = [
            ("Grid20.g20", 4, 5, 2120, "d353fc0cb95ca234a5fafcaddecb8accfe0367f68c739491cb86c0586503b9f1"),
            ("Grid15.g15", 3, 6, 3568, "3eaf06f90c6fc2f9e2c945a8238537713723cd62c642654c7717a7f14bddb79f"),
            ("Grid20Lite.g20", 4, 3, 952, "b94b8aa386da322b6765f3bb3d37dda4a4a9d61bd57a04dc7e5c687683791d0e"),
            ("Grid15Lite.g15", 3, 3, 1816, "2499915a0cba3fc195f76740ef3d780ccd4c8a295e88d8a5a1216776b18a9d63"),
        ]
        for name, side, depth, params, sha in cases:
            with self.subTest(name=name):
                path = ROOT / name
                layers, slopes = grid.read(path, side)
                self.assertEqual(len(layers), depth)
                self.assertEqual(sum(a.size for a in layers + slopes), params)
                text = grid.serialize(side, layers, slopes)
                self.assertEqual(path.read_text(encoding="ascii"), text)
                self.assertEqual(hashlib.sha256(text.encode("ascii")).hexdigest(), sha)
                with self.assertRaises(ValueError):
                    grid.read(path, 7-side)
                color = np.array([.47, .28, .98], dtype=np.float32)
                src = np.broadcast_to(color, (10, 12, 3))
                target = grid.reference(src, side, layers, slopes)
                np.testing.assert_allclose(target, np.broadcast_to(color, (5*side, 6*side, 3)), atol=2e-6)

    def test_signed_slope_and_heads_cover_the_expected_phase(self):
        src = np.full((6, 8, 3), .4, dtype=np.float32)
        src[:, :3] = .6
        for side, phase_width in ((3, 3), (4, 2)):
            first, head = [np.zeros(grid.shape(side, 2, i), dtype=np.float32) for i in range(2)]
            first[6, 0, 1, 1] = 1
            first[6, 0, 1, 0] = -1
            slope = np.zeros(8, dtype=np.float32)
            slope[6] = .5
            # Only x=3 has a negative step. Select the second pixel in
            # the 3:2 cell or the current pixel in the 2:1 cell.
            j = 1 if side == 3 else 3
            for k in range(phase_width**2):
                head.fill(0)
                head[k, 6, 1, 2 if side == 3 else 1] = 1.
                raw = check.cubic(src, side)
                raw[k//phase_width::phase_width, j*phase_width + k%phase_width] -= .1
                result = grid.reference(src, side, [first, head], [slope])
                np.testing.assert_allclose(result, raw, atol=2e-6)

    def test_reject_truncated_wrong_scale_and_nonfinite_inputs(self):
        w, a = grid.read(ROOT / "Grid15.g15", 3)
        with self.assertRaises(ValueError):
            grid.reference(np.ones((6, 5, 3)), 3, w, a)
        text = grid.serialize(3, w, a)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.g15"
            for bad in (text + "0", text[:-200], text.replace("ZSG", "ZSR"), "ZSG15v1 1 8\n"):
                p.write_text(bad, encoding="ascii")
                with self.assertRaises(ValueError):
                    grid.read(p, 3)
        for slopes in (a[1:], [a[0][:-1], *a[1:]], [a[0]*np.nan, *a[1:]]):
            with self.assertRaises(ValueError):
                grid.serialize(3, w, slopes)
        w[0][0, 0, 1, 1] += .1
        with self.assertRaisesRegex(ValueError, "uniform"):
            grid.serialize(3, w, a)

    @unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch required")
    def test_trainer_round_trip_including_all_borders(self):
        import json
        import torch
        with patch.object(sys, "path", [str(SRC), *sys.path]):
            from direct15 import train_grid
        with tempfile.TemporaryDirectory() as tmp, torch.random.fork_rng(devices=[]):
            torch.manual_seed(43)
            for side, depth in ((3, 6), (3, 3), (4, 5), (4, 3)):
                net = train_grid.Model(side, depth)
                folder = Path(tmp) / f"{side}-{depth}"
                train_grid.save(folder, net, {}, 0)
                report = json.loads((folder / "report.json").read_text())
                self.assertEqual(report["depth"], depth)
                self.assertIn("sintel_fit.py", report["scripts"])
                for fn, expected in report["files"].items():
                    self.assertEqual(hashlib.sha256((folder / fn).read_bytes()).hexdigest(), expected)
