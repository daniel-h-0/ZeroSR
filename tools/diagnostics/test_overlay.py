"""Check overlay geometry, paired input identity and visibility scores without a renderer."""

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy as np
except ImportError:
    np = None

SRC = Path(__file__).resolve().parent


@unittest.skipIf(np is None, "needs NumPy")
class PairedOverlay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("paired_overlay", SRC / "paired_overlay.py")
        cls.lab = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.lab)

    def test_schedule_and_geometry(self):
        m = self.lab
        for t in range(24):
            self.assertEqual(bool(m.alpha(t).any()), t < 8 or 12 <= t < 20)
        for key in m.LAYERS:
            self.assertFalse(np.array_equal(m.tile(key, 0), m.tile(key, 12)))
        for key in ("reading", "marker"):
            self.assertFalse(np.array_equal(m.tile(key, 4), m.tile(key, 5)))
        self.assertFalse(np.array_equal(m.tile("caption", 3), m.tile("caption", 4)))
        stamp = np.zeros((8, 9), bool)
        stamp[0, 0] = True
        expected = np.zeros_like(stamp)
        expected[:3, :3] = True
        np.testing.assert_array_equal(m.grow(stamp, 2), expected)

    def test_integrate_premultiplied_area(self):
        # Explicitly repeat the 1080p samples twice and average groups of
        # three or four. This tests both scales and both coordinate axes.
        m = self.lab
        for name, (x, y, w, h) in m.LAYERS.items():
            v = m.tile(name, 5).astype("f8")
            v[:, :, 3] /= 255
            v[:, :, :3] *= v[:, :, 3:]
            dense = v.repeat(2, 0).repeat(2, 1)
            for n, k in ((540, 4), (720, 3)):
                r, c, result = m.layer(name, 5, n)
                self.assertEqual((r * k, c * k), (y * 2, x * 2))
                expected = dense.reshape(2 * h // k, k, 2 * w // k, k, 4).mean((1, 3))
                np.testing.assert_allclose(result, expected, rtol=0, atol=5e-5)

    def test_change_can_improve_or_harm(self):
        m = self.lab
        a = np.zeros((1, 6, 4), "u1")
        b = a.copy()
        b[0, :, :3] = np.array([21, 20, 21, 48, 49, 255])[:, None]
        gt = a.copy()
        gt[0, 4, :3] = 49
        seen = np.array([[1, 1, 1, 0, 0, 1]], bool)
        current = np.array([[0, 0, 42, 0, 0, 255]], "u1")
        row, _ = m.compare(a, b, gt, current, seen, ~seen)
        self.assertEqual(row["cleared"], dict(pixels=0, delta_mae=None))
        self.assertEqual(row["uncovered"], dict(pixels=1, delta_mae=21))
        self.assertEqual(row["distant"], dict(pixels=2, delta_mae=-0.5))
        self.assertEqual(row["severe"], dict(pixels=1, delta_mae=-49))
        row, _ = m.compare(a, b, gt, current * 0, seen, ~seen)
        self.assertEqual(row["cleared"]["pixels"], 5)
        self.assertEqual(row["uncovered"]["pixels"], 3)
        self.assertEqual(row["rgb_sse"], 3 * (2 * 21**2 + 20**2 + 48**2 + 255**2))

    def test_stream_pair_proof_and_boundaries(self):
        m = self.lab
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(m, "COUNT", 2):
            p, dest = Path(tmp, "background"), Path(tmp, "pair")
            frame = np.full((540, 960, 4), 255, "u1")
            with p.open("xb") as f:
                for _ in range(3):
                    frame.tofile(f)
            proof = m.prepare(p, dest, 540)
            self.assertNotEqual(proof["clean"], proof["overlay"])
            m.check(dest, proof)
            with self.assertRaises(FileExistsError):
                m.prepare(p, dest, 540)
            with self.assertRaises(ValueError):
                m.check(dest, {**proof, "clean": "0" * 64})
            with self.assertRaises(ValueError):
                list(m.frames(p, 540, True))
            path = dest / "overlay" / "input.rgba"
            with path.open("r+b") as f:
                f.write(b"\0")
            with self.assertRaises(ValueError):
                m.check(dest, proof)
            with path.open("ab") as f:
                f.write(b"x")
            with self.assertRaises(ValueError):
                list(m.frames(path, 540, False))
