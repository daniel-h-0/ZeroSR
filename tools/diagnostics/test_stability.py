"""Check the inputs and scorekeeping for the Lines 4 presentation probe."""

import hashlib
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy as np
except ImportError:
    np = None

SOURCE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location("zerosr_" + name, SOURCE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(sys, "path", [str(SOURCE), *sys.path]):
        spec.loader.exec_module(module)
    return module


@unittest.skipIf(np is None, "NumPy required")
class StrokeStability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = load("stability")

    def patches(self, sheet):
        s = self.s
        grid = sheet.reshape(s.HEIGHT // 5, 5, s.WIDTH // 5, 5, 4)
        pairs = grid.transpose(0, 2, 1, 3, 4).reshape(-1, 2, 5, 5, 4)
        np.testing.assert_array_equal(s.centers(sheet), pairs[:, :, 2, 2])
        np.testing.assert_array_equal(pairs[:, 0, 2, 2], pairs[:, 1, 2, 2])
        np.testing.assert_array_equal(pairs[:, 0, :, :, 3], pairs[:, 1, :, :, 3])
        return pairs

    def test_only_one_neighbor_changes(self):
        s = self.s
        for kind, channels in (("green", 1), ("rgb", 3)):
            plate = s.sheet(8431, kind)
            np.testing.assert_array_equal(plate, s.sheet(8431, kind))
            pairs = self.patches(plate)
            diff = np.subtract(pairs[:, 0], pairs[:, 1], dtype=np.int16)
            delta = np.abs(diff)
            self.assertEqual(delta.max(), 1)
            self.assertTrue((delta.sum(axis=(1, 2, 3)) == channels).all())
            self.assertTrue((delta.max(axis=3).sum(axis=(1, 2)) == 1).all())
            if kind == "green":
                self.assertFalse(delta[..., (0, 2)].any())

    def test_symmetries_leave_center_and_controls_intact(self):
        s = self.s
        for kind in ("transpose", "mirror", "half-turn", "invert"):
            src = s.symmetry(4789, kind)
            original = src.copy()
            pairs = src.reshape(s.HEIGHT // 5, 5, s.WIDTH // 5, 5, 4)
            pairs = pairs.transpose(0, 2, 1, 3, 4).reshape(-1, 2, 5, 5, 4)
            before, after = pairs[:, 0], pairs[:, 1]
            if kind == "invert":
                np.testing.assert_array_equal(before[..., :3], 255 - after[..., :3])
                np.testing.assert_array_equal(before[..., 3], after[..., 3])
            else:
                self.patches(src)
                if kind == "transpose":
                    np.testing.assert_array_equal(after, before.transpose(0, 2, 1, 3))
                else:
                    rows = -1 if kind == "half-turn" else 1
                    np.testing.assert_array_equal(after, before[:, ::rows, ::-1])
            out = src.copy()
            out[..., 3] = 255
            digest = hashlib.sha256(out).digest()
            report = s.measure(src, out, invert=(kind == "invert"))
            self.assertEqual(report["all"]["peak"], 0)
            np.testing.assert_array_equal(src, original)
            self.assertEqual(hashlib.sha256(out).digest(), digest)
        with self.assertRaisesRegex(ValueError, "unknown symmetry"):
            s.symmetry(4789, "scale")

    def test_one_side_of_color_tie(self):
        pairs = self.patches(self.s.corners(3299)).astype(np.int32)
        self.assertTrue((pairs[..., 3] == 15).all())
        delta = np.abs(pairs[:, 0] - pairs[:, 1])
        self.assertTrue((delta.sum(axis=(1, 2, 3)) == 1).all())
        self.assertTrue((delta[:, 3, 2].sum(axis=-1) == 1).all())

        def energy(y, x):
            return ((pairs[:, :, y, x, :3] - pairs[:, :, 2, 2, :3]) ** 2).sum(axis=-1)

        east, south = energy(2, 3), energy(3, 2)
        np.testing.assert_array_equal(east[:, 0], south[:, 0])
        self.assertTrue((south[:, 1] < east[:, 1]).all())

    def test_per_pair_maximum_includes_last_tile(self):
        s = self.s
        src = np.zeros((s.HEIGHT, s.WIDTH, 4), np.uint8)
        out = src.copy()
        out[..., 3] = 255
        out[-3, -3, :3] = (15, 32, 9)
        out[-3, -8, :3] = (0, 1, 255)
        out[2, 2, :3] = (1, 3, 15)
        r = s.measure(src, out)
        self.assertEqual(r["all"]["peak"], 246)
        self.assertEqual(r["all"]["above"]["15"], 1)
        self.assertEqual(r["all"]["above"]["7"], 2)
        self.assertEqual(r["all"]["pair"], r["all"]["count"] - 1)
        self.assertEqual(r[s.CASES[-1]]["peak"], 246)
        with self.assertRaises(ValueError):
            s.measure(src, src)
        src[-3, -3, 0] = 1
        with self.assertRaises(ValueError):
            s.measure(src, out)



if __name__ == "__main__":
    unittest.main()
