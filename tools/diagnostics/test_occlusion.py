"""Guard against reporting a camera border or a moving pole as recovered background."""

import importlib.util
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy as np
except ImportError:
    np = None


SRC = Path(__file__).resolve().parent


def module(name):
    spec = importlib.util.spec_from_file_location(name, SRC / (name + ".py"))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


@unittest.skipIf(np is None, "needs NumPy")
class MovingForeground(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.turns = module("stack_check")
        with mock.patch.dict("sys.modules", {"stack_check": cls.turns}):
            cls.lab = module("occlusion_check")

    def test_latest_producer_takes_only_real_endpoints(self):
        args = ["occlusion_check", "live", "--producer", "producer", "--mode", "69"]
        with mock.patch("sys.argv", args), mock.patch("builtins.print"), \
                mock.patch.object(self.lab, "compare", return_value={}) as call:
            self.lab.main()
        call.assert_called_once_with(Path("live").resolve(), 0, sharp=True, detail=False,
                                     producer=["producer"], mode=69)

    def test_registration_and_release(self):
        for t in range(5):
            small, large = list(self.lab.boxes(t)), list(self.lab.boxes(t, 1.5))
            self.assertEqual(len(small), 8)
            for a, b in zip(small, large):
                self.assertEqual(tuple(x * 1.5 for x in a[:4]), b[:4])
                self.assertEqual(a[4], b[4])
                self.assertTrue(3 <= b[0] < b[2] <= 1917)
                self.assertTrue(3 <= b[1] < b[3] <= 1077)
        for t in (-1, 5, 6):
            self.assertFalse(list(self.lab.boxes(t)))
        original = np.zeros((7, 720, 1280, 4), "u1")
        original[..., 3] = 255
        image = self.lab.composite(original, 1)
        self.assertTrue((image[..., 3] == 255).all())
        self.assertFalse(original[..., :3].any())
        self.assertTrue(np.array_equal(image[5:], original[5:]))
        self.assertEqual(image[4, 180, 50].tolist(), [12, 23, 35, 255])

    def test_most_recent_cover_and_rim(self):
        labels = self.lab.labels((0, 895, 0, 0))
        self.assertEqual(labels.shape, (7, 1080, 1920))
        self.assertEqual(labels[0, 120, 231], 5)  # inside rim
        self.assertEqual(labels[0, 120, 230], 5)  # outside rim
        self.assertEqual(labels[0, 120, 240], 1)
        self.assertEqual(labels[0, 600, 528], 5)  # narrow pole
        # This site is covered on frames 0 and 1. The last cover wins.
        self.assertEqual(labels[:, 180, 330].tolist(), [1, 1, 2, 3, 4, 0, 0])
        # After the sign disappears there is no rim or interior.
        self.assertEqual(labels[4:, 282, 108].tolist(), [1, 2, 3])
        self.assertFalse(np.isin(labels[5:], [1, 5]).any())

    def test_roll_maps_output_centers_into_previous_input(self):
        x, y, visible = next(self.lab.history_maps((0, 895, 0, 90)))
        # A 90-degree rotation takes (u,v) to (-v,u). The two grids
        # have a 3:2 scale and their first center is at half a pixel.
        self.assertEqual((x[480, 990], y[480, 990]), (679, 380))
        self.assertTrue(visible[480, 990])
        self.assertFalse(visible[480, 1800])

    def test_past_border_interrupts_history(self):
        # A site hidden three images ago but outside the frame
        # in between cannot get a third-age label on re-entry.
        x = np.full((1, 1920), 180, "i2")
        y = np.full_like(x, 120)
        open_view = np.ones_like(x, bool)
        missing = open_view.copy()
        missing[0, 0] = False
        maps = [(x, y, open_view), (x, y, missing), (x, y, open_view)]
        with mock.patch.object(self.lab, "history_maps", return_value=maps):
            # Each row sees the same ray pattern. Test outside the current sign.
            with mock.patch.object(self.lab, "boxes", side_effect=lambda t, s=1:
                                  [(154, 66, 266, 226, None)] if t == 0 else []):
                mask = self.lab.labels((0, 895, 0, 0))
        self.assertEqual(mask[1, 0, :2].tolist(), [2, 2])
        self.assertEqual(mask[3, 0, :2].tolist(), [0, 4])

    def test_distinct_residuals_and_empty_regions(self):
        a = np.zeros((1, 5, 4), "u1")
        a[0, :, 0] = (16, 17, 255, 10, 126)
        a[..., 3] = 255
        b = np.zeros((1, 5, 3), "u1")
        clean = a.copy()
        clean[0, 0, 2] = 80
        r = self.lab.score_frame(a, b, np.array([[2, 2, 5, 1, 0]]), clean)
        self.assertEqual(r["first"], dict(pixels=2, rgb_sse=545, over16=1,
                                          clean_max_channel_sum=80, clean_over16=1))
        self.assertEqual(r["rim"], dict(pixels=1, rgb_sse=65025, over16=1))
        self.assertEqual(r["foreground"]["rgb_sse"], 100)
        self.assertFalse(any(r["second"].values()))

    def test_each_history_has_only_its_own_input_and_motion(self):
        z = self.turns
        frames = np.zeros((7, 1, 1, 4), "u1")
        truth = np.full((7, 1, 1, 1), 139, "u1")
        hints = []
        predictions = []

        def export(cmd, *, input, capture_output, check):
            self.assertEqual(cmd, ["producer", "65"])
            self.assertTrue(check and capture_output)
            hints.append(bytes([input[0]]) * (6*z.RECORD))
            return mock.Mock(stdout=hints[-1])

        def replay(live, raw, motion, profile):
            self.assertEqual(profile, "lines4-bridge+")
            self.assertEqual(motion, hints[-1])
            self.assertEqual(len(raw), 28)
            predictions.append(raw)
            return frames.copy()

        def render(turn, sharp, *, reference=False, **kw):
            self.assertEqual(len(predictions), 2 if reference else 0)
            return truth if reference else frames

        mask = np.zeros((7, 1, 1), "u1")
        with mock.patch.object(z.subprocess, "run", export), mock.patch.object(z, "render", render), \
                mock.patch.object(z, "replay", replay), mock.patch.object(self.lab, "labels", return_value=mask), \
                mock.patch.object(self.lab, "composite", side_effect=lambda a, scale: a + 1):
            self.lab.compare("live", 0, detail=True, producer=["producer"], mode=65)
        self.assertEqual(predictions, [bytes(28), bytes([1])*28])
        self.assertNotEqual(hints[0], hints[1])
        with self.assertRaises(ValueError):
            self.lab.compare("live", 0, producer=["producer"])
        with mock.patch.object(z.subprocess, "run", return_value=mock.Mock(stdout=b"")):
            with self.assertRaisesRegex(ValueError, "incomplete motion"):
                z.export_motion(["producer"], b"raw", 65)


if __name__ == "__main__":
    unittest.main()
