"""Small host checks for the visibility scorer and input filters."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

with patch.object(sys, "path", [str(Path(__file__).resolve().parent), *sys.path]):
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
