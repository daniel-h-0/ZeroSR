"""Check the Lines 4 reset fixture without a GPU."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

import numpy as np


SRC = Path(__file__).resolve().parents[2]


class ShortBridge(unittest.TestCase):
    def exercise(self, fault=None):
        spec = importlib.util.spec_from_file_location("zerosr_verify", SRC / "vulkan/verify.py")
        suite = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(suite)
        turn = np.arange(4, dtype=np.uint8)[:, None, None, None] + np.zeros((4, 16, 24, 4), np.uint8)
        suite.yaw_frames = lambda *a, **kw: turn
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)

            def call(mode, precision):
                frames = np.fromfile(tmp / "input.rgba", np.uint8).reshape((-1, *turn.shape[1:]))
                stream = len(frames) == 2 * len(turn)
                resets = [len(turn)] if stream else []
                self.assertEqual((tmp / "motion.bin").read_bytes(), suite.records(frames, resets))
                if stream:
                    np.testing.assert_array_equal(frames[len(turn)-1], frames[len(turn)])
                if mode == "spatial":
                    return frames
                out = frames.copy()
                out[1:] += 1
                if stream:
                    out[len(turn)] -= 1
                    if fault == "leak" and mode.endswith("+"):
                        out[len(turn)+2, 0, 0, 0] += 1
                    if fault == "vacuous":
                        out[len(turn)-1] = turn[0]
                if fault == "inert":
                    out[2] = frames[2]
                return out

            suite.short_bridge_guard(call, tmp)

    def test_identical_endpoints_with_real_reset(self):
        self.exercise()

    def test_rejects_stale_detail_or_inactive_history(self):
        for fault, message in (("leak", "pre-cut history changed"),
                               ("inert", "did not resume"), ("vacuous", "lacks distinct")):
            with self.subTest(fault=fault), self.assertRaisesRegex(AssertionError, message):
                self.exercise(fault)


if __name__ == "__main__":
    unittest.main()
