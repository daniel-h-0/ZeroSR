"""Checks for paired, engine-rendered text and cleared regions."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "needs NumPy")
class Lettering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = Path(__file__).with_name("lettering.py")
        spec = importlib.util.spec_from_file_location("lettering", src)
        cls.lettering = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.lettering)

    def test_matched_lettering_and_pose_identity(self):
        check = self.lettering.check_pair
        on = dict(labels="reverse", route="dial", poses_sha256="b"*64, frames=24)
        off = dict(on, labels="none")
        check(on, off)
        for bad in (dict(on), dict(off, route="dashui"), dict(off, frames=22),
                    dict(off, poses_sha256="d"*64), dict(off, msaa=4)):
            with self.assertRaises(ValueError):
                check(on, bad)
        with self.assertRaises(ValueError):
            check(dict(on, poses_sha256=""), dict(off, poses_sha256=""))

        with self.assertRaisesRegex(ValueError, "msaa"):
            check(dict(on, msaa=8), dict(off, msaa=8))

    def test_stream_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "short.rgba"
            path.write_bytes(b"abcd")
            with self.assertRaisesRegex(ValueError, "24 full"):
                self.lettering.video(path)

    def test_lettering_rejects_mixed_input_heights(self):
        size = self.lettering.input_height
        a, b = 24*960*540*4, 24*1280*720*4
        self.assertEqual(size(a, a), 540)
        self.assertEqual(size(b, b), 720)
        for pair in ((a, b), (a, a-1), (a+4, a+4)):
            with self.assertRaisesRegex(ValueError, "same size"):
                size(*pair)

    def test_lettering_warm_region_and_links_follow_the_reference(self):
        off = np.zeros((24, 18, 30, 3), dtype=np.uint8)
        on = off.copy()
        on[:, 4:10, 2:7] = 100
        mask, lost = self.lettering.masks("small", on, off)
        self.assertFalse(lost.any())
        self.assertFalse(mask[:4].any() or mask[..., -1].any())
        self.assertEqual(mask.sum(), 20*10*9)
        out = on.copy()
        out[:4] = 255
        out[4::2, 2:12, :9] += 20
        out[:, :, 15:] = 222
        row = self.lettering.window("small", on, off, out)
        self.assertEqual(row["links"], 19*10*9)
        self.assertAlmostEqual(row["mae"], 10)
        self.assertAlmostEqual(row["jump"], 20)
        self.assertIsNone(row["vacated_mae"])
        self.assertEqual(row["frame_mae"][:4], [None]*4)
        for x, y in ((0, 5), (-2, 6), (6, -1), (6, 1)):
            clipped = on.copy()
            clipped[11, y, x] = 120
            with self.assertRaisesRegex(ValueError, "border"):
                self.lettering.masks("north", clipped, off)
            stationary, _ = self.lettering.masks("small", clipped, off)
            np.testing.assert_array_equal(stationary, mask)
            clipped[:13, y, x] = 120
            with self.assertRaisesRegex(ValueError, "border"):
                self.lettering.masks("small", clipped, off)
        broken = on.copy()
        broken[9] = 0
        with self.assertRaisesRegex(ValueError, "missing"):
            self.lettering.masks("faint", broken, off)

    def test_vacated_ink_uses_only_the_previous_visible_strokes(self):
        off = np.zeros((24, 18, 30, 3), dtype=np.uint8)
        on = off.copy()
        on[:8, 5:11, 10:15] = 150
        on[12:20, 5:11, 10:15] = 150
        with self.assertRaises(ValueError):
            self.lettering.masks("dark", on, off)
        drift = off.copy()
        drift[8, 9, 11] = 50
        with self.assertRaises(ValueError):
            self.lettering.masks("caption", on, drift)
        out = on.copy()
        out[8, 5:11, 10:15] = 60
        out[9] = 90
        row = self.lettering.window("caption", on, off, out, off)
        self.assertEqual(row["pixels"], 12*90)
        self.assertEqual(row["vacated"], 60)
        self.assertEqual(row["vacated_over20"], 30)
        self.assertAlmostEqual(row["vacated_mae"], 30)
        self.assertEqual(row["mae"], 0)
        # An incoming stroke within two pixels is still covered.
        on[8:, 5:11, 12:17] = 130
        _, lost = self.lettering.masks("north", on, off)
        self.assertFalse(lost[8].any())

    def test_strict_thresholds_and_last_caption(self):
        off = np.zeros((24, 20, 20, 3), np.uint8)
        on = off.copy()
        on[:8, 5:11, 4:9, 0] = 10
        on[12:20, 5:11, 4:9, 0] = 10
        on[:, 12:16, 11:16, 0] = 9
        out = on.copy()
        out[8:10, :, :, 1] = 20
        out[20:, :, :, 2] = 21
        row = self.lettering.window("caption", on, off, out, off)
        self.assertEqual(row["vacated"], 60)
        self.assertEqual(row["vacated_over20"], 30)
        self.assertAlmostEqual(row["vacated_delta"], 20.5)
        self.assertIsNone(row["frame_mae"][20])


if __name__ == "__main__":
    unittest.main()
