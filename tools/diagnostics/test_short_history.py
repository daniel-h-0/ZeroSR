"""Check the Lines 4 projection and the reset fixture without a GPU."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

import numpy as np


SRC = Path(__file__).resolve().parents[2]


class Projection(unittest.TestCase):
    def test_packed_second_moments(self):
        path = (SRC / "shaders/recurrent.hlsl").read_text(encoding="utf-8")
        for line in ("m.j2.y=16.-radius*m.jacobian.x-m.j2.x;",
                     "m.b2.y=m.sum.x-radius*m.brightness.x-m.b2.x;",
                     "m.a2.y=16.-m.sum.y-radius*m.attenuation.x-m.a2.x;",
                     "m.raw.w=m.value.z;"):
            self.assertIn(line, path)
        rng = np.random.default_rng(107)
        pos = rng.random((1024, 4, 1, 2), dtype=np.float32)
        pos[:3] = np.array([0., .5, 1.])[:, None, None, None]
        corners = np.array([[0, 0], [1, 0], [0, 1], [1, 1]], np.float32)
        value = rng.uniform(-1, 1, (1024, 4, 4)).astype(np.float16).astype(np.float32)
        value[:3] = np.array([-1., 0., 1.])[:, None, None]
        # Repeat phase and value together for bursts of two or three views.
        for length in (2, 3, 4):
            order = {2: [0, 1, 0, 1], 3: [0, 1, 2, 2], 4: [0, 1, 2, 3]}[length]
            x2, y2 = np.moveaxis((pos[:, order] - corners) ** 2, -1, 0)
            v = value[:, order]
            for radius in (np.float32(.057), np.float32(.169)):
                a = 1 / (x2 + y2 + radius)
                for signal in (np.ones_like(v), v, 1 - v*v):
                    w = signal * a
                    total = signal.sum((1, 2))
                    y_moment = total - radius * w.sum((1, 2)) - (w*x2).sum((1, 2))
                    np.testing.assert_allclose(y_moment, (w*y2).sum((1, 2)), rtol=0, atol=5e-6)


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
