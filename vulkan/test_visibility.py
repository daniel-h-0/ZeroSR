"""Small host checks for the visibility scorer and input filters."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

with patch.object(sys, "path", [str(Path(__file__).resolve().parent), *sys.path]):
    import check_visibility as visibility
    from check_visibility import error_scores, transform


class Visibility(unittest.TestCase):
    def test_temporal_error_excludes_startup_and_uses_later_region(self):
        # Alternate the foreground between two pixels. The actual scene
        # brightens each frame, but only the signed red-channel error matters.
        mask = np.array([[1, 0], [0, 1], [1, 0], [0, 1]], dtype=bool)[:, None]
        truth = np.full((4, 1, 2, 4), 255, dtype="u1")
        truth[..., :3] = np.arange(80, 160, 20)[:, None, None, None]
        image = truth.copy()
        offsets = np.array([[80, -80], [1, 2], [4, 0], [2, -3]])
        image[:, 0, :, 0] = truth[:, 0, :, 0] + offsets
        values = error_scores(image, truth, mask, temporal=True)
        np.testing.assert_allclose(values, np.array([5/3, 29/3, 17/3, 4, 9, 6.5])/3)
        self.assertEqual(values[:3], error_scores(image, truth, mask))

    def test_low_contrast_preserves_step_location(self):
        image = np.full((1, 4, 4), 255, dtype="u1")
        image[0, :2, :3] = 0
        transform(image, "contrast", .8)
        np.testing.assert_array_equal(image[0, :, 0], [26, 26, 230, 230])
        self.assertTrue((image[..., 3] == 255).all())

    def test_transitions_compare_exposure_once_per_motion(self):
        # Every spatial comparison wins. Only the temporal exposure of
        # the seven transition clips should make this check fail.
        seen = []

        def measure(args, root, shape):
            self.assertTrue(args.temporal)
            seen.append(shape)
            shared = (1, 1, 1, 3 if shape in visibility.TRANSITIONS else 0, 1, 1)
            return {"spatial": (3,)*6, "lines4": (2,)*6,
                    "lines4-bridge": shared, "lines-checked": (1,)*6}

        with patch.object(visibility, "measure", measure), patch("builtins.print"), patch.object(
            sys, "argv", ["check", "publisher", "zsr", "shaders", "--transitions", "--color", "--check"]
        ):
            with self.assertRaisesRegex(AssertionError, "temporal exposed"):
                visibility.main()
        self.assertTrue(all(seen.count(name) == 1 for name in visibility.TRANSITIONS))

    def test_saturated_grille_moves_across_both_colors(self):
        image, mask = visibility.scene(90, "saturated-grille")
        np.testing.assert_array_equal(image[..., 0] > image[..., 1], mask)
        self.assertTrue(np.any(mask[:-1] & ~mask[1:], axis=(1, 2)).all())
        self.assertTrue(np.any(~mask[:-1] & mask[1:], axis=(1, 2)).all())

    def test_emblem_exposes_and_covers_pixels_on_each_step(self):
        image, mask = visibility.scene(90, "soft-emblem")
        self.assertEqual(image.shape, (6, 90, 160, 4))
        self.assertTrue((image[..., 3] == 255).all())
        self.assertTrue((mask[:-1] & ~mask[1:]).any(axis=(1, 2)).all())
        self.assertTrue((~mask[:-1] & mask[1:]).any(axis=(1, 2)).all())

    def test_emblem_filters_only_the_source(self):
        def impulse(x, y, t):
            frame = np.zeros((3, 3, 4), dtype="u1")
            frame[..., 3] = 255
            frame[1, 1, :3] = 255
            return frame, frame[..., 0] > 0

        with patch.object(visibility, "emblem", impulse):
            source, mask = visibility.scene(720, "soft-emblem")
            truth, reference = visibility.scene(1080, "soft-emblem")
        np.testing.assert_array_equal(source[0, 1, :, 0], [28, 143, 28])
        np.testing.assert_array_equal(truth[0, 1, :, 0], [0, 255, 0])
        np.testing.assert_array_equal(mask, reference)

    def test_opt_in_scenes_check_each_profile(self):
        for flag, target in (("--saturation", "saturated-grille"), ("--emblem", "soft-emblem")):
            with self.subTest(flag=flag):
                self.check_scene(flag, target)

    def check_scene(self, flag, target):
        seen = []

        def measure(args, root, shape):
            seen.append(shape)
            # A single mode loses despite a strong two-mode mean.
            checked = (1, 1, 11 if shape == target else 1)
            return {"spatial": (12,)*3, "lines4": (10,)*3,
                    "lines4-bridge": (1,)*3, "lines-checked": checked}

        argv = ["check", "publisher", "zsr", "shaders", "--check"]
        with patch.object(visibility, "measure", measure), patch("builtins.print"), patch.object(
            sys, "argv", argv
        ):
            visibility.main()
            self.assertNotIn(target, seen)
            argv.append(flag)
            with self.assertRaisesRegex(AssertionError, target + ".*lines-checked.*moving frames"):
                visibility.main()
            self.assertEqual(seen.count(target), 1)

    def test_soft_borders_and_alpha(self):
        source = np.zeros((3, 3, 4), dtype="u1")
        source[0, 0, :3] = 100
        source[..., 3] = 255
        for weight, row in ((None, [60, 10, 10]), (.1, [80, 10, 0])):
            with self.subTest(weight=weight):
                image = source.copy()
                transform(image, "soft", weight)
                np.testing.assert_array_equal(image[0, :, 0], row)
                self.assertTrue((image[..., 3] == 255).all())


if __name__ == "__main__":
    unittest.main()
