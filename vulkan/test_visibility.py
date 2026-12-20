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

    def test_saturated_grille_is_opt_in_and_checks_each_profile(self):
        seen = []

        def measure(args, root, shape):
            seen.append(shape)
            # A single mode loses despite a strong two-mode mean.
            checked = (1, 1, 11 if shape == "saturated-grille" else 1)
            return {"spatial": (12,)*3, "lines4": (10,)*3,
                    "lines4-bridge": (1,)*3, "lines-checked": checked}

        argv = ["check", "publisher", "zsr", "shaders", "--check"]
        with patch.object(visibility, "measure", measure), patch("builtins.print"), patch.object(
            sys, "argv", argv
        ):
            visibility.main()
            self.assertNotIn("saturated-grille", seen)
            argv.append("--saturation")
            with self.assertRaisesRegex(AssertionError, "saturated-grille.*lines-checked.*moving frames"):
                visibility.main()
            self.assertEqual(seen.count("saturated-grille"), 1)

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
