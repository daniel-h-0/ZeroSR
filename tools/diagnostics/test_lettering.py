"""Checks for paired, engine-rendered text and cleared regions."""
import importlib.util
import tempfile
import unittest
from unittest.mock import patch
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
        for name in ("glide-pair", "reverse-pair"):
            check(dict(on, labels=name), off)
        with self.assertRaises(ValueError):
            check(dict(on, labels="other-pair"), off)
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

    def test_companion_rejects_a_swinging_lamp_next_to_the_lettering(self):
        lab = self.lettering
        clean = np.zeros((24, 24, 170, 3), dtype=np.uint8)
        top = clean.copy()
        for i in range(24):
            x = 154 - i*6
            top[i, 6:12, x:x+6] = 130
            top[i, 5, x:x+6] = (0, 0, 3)
        lower = (top > 0).astype(np.uint8) * 25
        top[7:13] = 0  # The lettering disappears into a bright cloud.
        top[6, :5, -5:] = 60  # A coincident upper change for one tick.
        drift = lower.copy()
        drift[6, :5, -5:] = 60
        drift[11, 10:14, 4:6] = 150
        with self.assertRaisesRegex(ValueError, "border"):
            lab.masks("north", drift, clean)
        guide = lab.companion(top, clean, "glide-pair")
        np.testing.assert_array_equal(guide, lower.max(-1) > 0)
        expected = lab.window("north", lower, clean, lower)
        actual = lab.window("street", drift, clean, lower, upper=guide)
        self.assertEqual(actual.pop("excluded"), 33)
        self.assertEqual(actual, expected)
        self.assertGreater(actual["vacated"], 0)
        for wrong in (None, guide[:1], top[..., 2]):
            with self.assertRaisesRegex(ValueError, "upper"):
                lab.masks("street", lower, clean, upper=wrong)
        with self.assertRaisesRegex(ValueError, "missing"):
            lab.masks("street", lower, clean, upper=np.zeros_like(guide))
        with self.assertRaisesRegex(ValueError, "lower"):
            lab.masks("north", lower, clean, upper=guide)

    def test_compass_reversal_registers_weak_strokes_without_wrapping(self):
        lab = self.lettering
        clean = np.zeros((24, 6, 170, 3), dtype=np.uint8)
        top = clean.copy()
        path = [9, 9, 9, 9, 21, 33, 45, 57, 69, 87, 105, 123, 141, 141, 141,
                135, 129, 123, 105, 87, 69, 51, 33, 15]
        expected = np.zeros(top.shape[:-1], dtype=bool)
        for i, x in enumerate(path):
            expected[i, 4, x] = True
            expected[i, 1, x-7] = True
            if x >= 14:
                expected[i, 2, x-14] = True
        for i in (1, 8, 22):
            top[i, 4, path[i], 0] = 3
            top[i, 4, path[i]+1, 0] = 2
            top[i, 1, path[i]-7, 0] = 11
        for i in (5, 9, 16):
            top[i, 2, path[i]-14, 1] = 10
        top[2, 1, -1] = 40
        top[3, 1, -1] = 40
        np.testing.assert_array_equal(lab.companion(top, clean, "reverse-pair"), expected)
        with self.assertRaisesRegex(ValueError, "paired"):
            lab.companion(top, clean, "reverse")

    def test_lower_compass_is_optional_and_has_the_same_shape(self):
        lab = self.lettering
        self.assertEqual(lab.STREET[0], lab.BOX["north"][0])
        self.assertEqual(lab.STREET[2:], lab.BOX["north"][2:])
        sample = np.broadcast_to(np.uint8(0), (24, 1080, 1920, 3))
        def check(tag, a, b, c, d, *, upper):
            self.assertEqual(tag == "street", upper is not None)
            if upper is not None:
                self.assertEqual(a.shape[:-1], upper.shape)
            return {"mae": 0, "jump": 0}
        with patch.object(lab, "window", side_effect=check):
            basic = lab.measure(sample, sample, sample)
            paired = lab.measure(sample, sample, sample, pattern="glide-pair")
        self.assertEqual(set(basic["labels"]), set(lab.BOX))
        self.assertNotIn("street", basic["labels"])
        self.assertEqual(set(paired["labels"]), {*lab.BOX, "street"})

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
