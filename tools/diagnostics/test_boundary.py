"""Check the Lines 4 sampling probe without invoking the renderer."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

import numpy as np


SOURCE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, SOURCE / (name + ".py"))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


class Boundary(unittest.TestCase):
    def test_boundary_shift_is_limited_to_the_newest_sample(self):
        b = load("boundary")
        source = (SOURCE.parents[1] / "shaders/history.hlsl").read_bytes()
        for axis, amount in (("x", b"-.002,0."), ("y", b"0.,-.002")):
            adjusted = b.shifted(source, axis, -1)
            marker = b"old+float2(" + amount + b")/size"
            self.assertEqual(adjusted.count(marker), 1)
            self.assertEqual(adjusted.replace(marker, b"old"), source)
        for code, axis, sign in [(source*2, "x", 1), (b"", "x", 1), (source, "z", 1), (source, "x", 0)]:
            with self.assertRaises(ValueError):
                b.shifted(code, axis, sign)

    def test_boundary_stats_once_per_position(self):
        b = load("boundary")
        b.HEIGHT, b.WIDTH = 2, 3
        pixels = np.zeros((3, 2, 3, 4), "u1")
        pixels[..., 3] = 255
        with tempfile.TemporaryDirectory() as tmp:
            left, right = (Path(tmp)/name for name in ("a", "b"))
            pixels[1, 1, 2, 0] = 255
            pixels.tofile(left)
            pixels[1, 1, 2, :3] = [0, 255, 255]
            pixels[1, 0, 1, :3] = [30, 2, 7]
            pixels[2, 1, 0, 2] = 1
            pixels.tofile(right)
            result = b.compare(left, right, 3)
            self.assertEqual(result["over"], {1: 2, 5: 2, 15: 2, 30: 1})
            self.assertEqual(result["positions"], 12)
            self.assertEqual(result["max_channel_sum"], 286)
            self.assertEqual(result["peak"], 255)
            self.assertEqual(result["at"], dict(frame=1, x=2, y=1, minus=[255, 0, 0], plus=[0, 255, 255]))
            pixels[0, 0, 0, 0] = 5
            pixels.tofile(right)
            with self.assertRaisesRegex(ValueError, "initial frame"):
                b.compare(left, right, 3)
            with self.assertRaisesRegex(ValueError, "complete"):
                b.compare(left, right, 4)


if __name__ == "__main__":
    unittest.main()
