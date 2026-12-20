"""Submission checks must reject isolated channel changes without byte wrap."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

with patch.object(sys, "path", [str(Path(__file__).resolve().parent), *sys.path]):
    from verify import check_submission


class Submission(unittest.TestCase):
    def test_identical_and_first_failure(self):
        direct = np.zeros((3, 1, 2, 4), dtype="u1")
        resident = direct.copy()
        check_submission("lines", direct, resident)
        resident[1, 0, 0, 2] = 255
        resident[2] = 1
        with self.assertRaisesRegex(AssertionError, r"lines .*frame 1, changed channels 1, peak 255"):
            check_submission("lines", direct, resident)
        with self.assertRaisesRegex(AssertionError, "shapes differ"):
            check_submission("lines", direct, resident[:2])


if __name__ == "__main__":
    unittest.main()
