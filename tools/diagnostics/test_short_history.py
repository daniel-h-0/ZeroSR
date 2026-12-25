"""Check the packed Lines 4 moments and the reset fixture without a GPU."""
import importlib.util
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace as Fields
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


def packed_moment_error(shader):
    """Run the shader's own lines on sums taken here; return the largest error in what they derive."""
    def expression(pattern):
        found = re.findall(pattern, shader)
        assert len(found) == 1, f"{pattern}: {len(found)} matches"
        return found[0]

    alpha_text = expression(r"float4 alpha = rcp\((.+?)\);")
    radius_text = expression(r"float radius=(.+?);")
    block = shader.partition("float radius=")[2].partition("#endif")[0]
    lines = re.findall(r"^\s*(m\.\w+\.\w=.+?);", block, re.M)
    assert len(lines) == 4, lines

    rng = np.random.default_rng(107)
    corners = np.array([[0, 0], [1, 0], [0, 1], [1, 1]])
    errors = []
    for scale in (0., .4, 1.):
        # Four frames of four samples: each frame has one position inside its cell.
        delta = rng.random((1024, 4, 1, 2)) - corners
        dx2, dy2 = delta[..., 0]**2, delta[..., 1]**2
        value = rng.uniform(-1, 1, (1024, 4, 4))
        alpha = 1 / eval(alpha_text, {"scale": scale, "r": dx2 + dy2})

        def total(x):
            return x.sum((1, 2))

        signals = {"j2": 1., "b2": value, "a2": 1 - value**2}
        m = Fields(jacobian=Fields(x=total(alpha)), brightness=Fields(x=total(alpha * value)),
                   attenuation=Fields(x=total(alpha * signals["a2"])),
                   sum=Fields(x=total(value), y=total(value**2)),
                   value=Fields(z=rng.random(1024)), raw=Fields(),
                   **{name: Fields(x=total(alpha * signal * dx2)) for name, signal in signals.items()})
        names = {"m": m, "radius": eval(radius_text, {"scale": scale})}
        for line in lines:
            exec(line, names)
        errors += [np.abs(getattr(m, name).y - total(alpha * signal * dy2)).max()
                   for name, signal in signals.items()]
        errors.append(np.abs(m.raw.w - m.value.z).max())
    return max(errors)


class PackedMoments(unittest.TestCase):
    shader = (SRC / "shaders/recurrent.hlsl").read_text(encoding="utf-8")

    def test_derived_moments_match_direct_sums(self):
        self.assertLess(packed_moment_error(self.shader), 1e-9)

    def test_rejects_wrong_radius_or_sign(self):
        for right, wrong in (("float radius=.057", "float radius=.067"),
                             ("alpha = rcp(.057", "alpha = rcp(.067"),
                             ("-m.a2.x;", "+m.a2.x;")):
            with self.subTest(wrong=wrong):
                self.assertEqual(self.shader.count(right), 1)
                self.assertGreater(packed_moment_error(self.shader.replace(right, wrong)), 1e-3)


if __name__ == "__main__":
    unittest.main()
