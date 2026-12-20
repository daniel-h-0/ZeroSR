"""Check DirectY's byte sampler reference without Vulkan or a GPU."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "direct15"), str(ROOT), *sys.path]):
    import check
    from vulkan.verify import byte_cubic, direct_sampler


class DirectSampler(unittest.TestCase):
    def test_checkerboard_phase_and_clamp(self):
        # Zero-weight DirectY output on lavapipe (LLVM 23.1.5). Include
        # the upper-left border and one complete interior cell.
        board = np.indices((10, 12)).sum(axis=0) % 2
        rgb = np.repeat(board[:, :, None], 3, axis=2).astype("f")
        for side, corner, cell in [
            (3, [[0, 146], [146, 126]],
             [[35, 128, 220], [128, 128, 127], [220, 127, 35]]),
            (4, [[0, 48], [48, 90]],
             [[68, 68, 187, 187], [68, 68, 187, 187],
              [187, 187, 68, 68], [187, 187, 68, 68]]),
        ]:
            out = np.rint(byte_cubic(rgb, side).clip(0, 1) * 255)
            self.assertEqual(out.shape, (5 * side, 6 * side, 3))
            np.testing.assert_array_equal(out[:2, :2, 0], corner)
            np.testing.assert_array_equal(out[side:2*side, side:2*side, 0], cell)

    def test_select_only_on_byte_probe_match(self):
        frame = np.random.default_rng(7).integers(0, 256, (96, 96, 4), dtype="u1")
        rgb = frame[:, :, :3].astype("f") / 255
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)

            def call(mode, precision, network):
                self.assertEqual((mode, precision), ("spatial", "32"))
                first, last = check.read(network)
                self.assertEqual(first.shape[0], 16)
                self.assertFalse(first.any() or last.any())
                self.assertEqual((tmp / "input.rgba").read_bytes(), frame.tobytes())
                return output[None]

            output = np.rint(check.cubic(rgb) * 255).clip(0, 255).astype("u1")
            self.assertIs(direct_sampler(call, tmp, frame), check.cubic)
            output = np.rint(byte_cubic(rgb, 3) * 255).clip(0, 255).astype("u1")
            self.assertIs(direct_sampler(call, tmp, frame), byte_cubic)
            output[0, 0, 0] ^= 2
            self.assertIs(direct_sampler(call, tmp, frame), check.cubic)
