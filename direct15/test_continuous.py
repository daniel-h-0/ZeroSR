"""Coordinate and weight contract of the variable-scale ZeroSR output layers."""
from pathlib import Path
import hashlib
import sys
import unittest
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None

SRC = Path(__file__).resolve().parents[1]
if np is not None:
    with patch.object(sys, "path", [str(SRC), *sys.path]):
        from direct15 import continuous as c, check_continuous as check


@unittest.skipIf(np is None, "needs NumPy")
class Continuous(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = c.load(check.HEADER)

    def test_model_and_identity(self):
        self.assertEqual(check.HEADER.read_text(), c.header(self.models))
        self.assertEqual(hashlib.sha256(check.HEADER.read_bytes()).hexdigest(),
                         "ccb942bf4fff3f3f4fc4e215954526cf5cc1c5db45ec52aea0145615243cbf51")
        self.assertFalse(self.models[:, 0, 0, 0].any())
        y, x = np.mgrid[:19, :27]
        src = (x*47 + y*27) % 256
        image = check.predict(src/255, x.ravel(), y.ravel(), 1., 1., self.models)
        for result in image:
            np.testing.assert_array_equal(result, src.ravel())

    def test_constant_odd_edges_and_one_axis(self):
        y, x = np.mgrid[:53, :23]
        for level in (0, 63, 127, 255):
            src = np.full((11, 23), level/255.)
            out = check.predict(src, x.ravel(), (y.ravel()+.5)*11/53-.5, 1., 11/53, self.models)
            np.testing.assert_array_equal(out, level)

    def test_seams_and_scale_response(self):
        rng = np.random.default_rng(9783)
        src = rng.random((29, 31))
        x = np.array([0, 2, 13, 18, 29, 30])
        y = np.array([0, 5, 16, 27, 11, 28])
        for model, trunk in zip(self.models, c.TRUNKS, strict=True):
            features = c.features(src, trunk)

            def correction(x, y, qx=.75, qy=.75):
                _, coords = c.samples(src, x, y)
                return c.design(features, coords, qx, qy) @ model.ravel()

            for a, b in ((x+.125, y), (x, y+.25), (x, y)):
                np.testing.assert_allclose(correction(a-1e-8, b-1e-8), correction(a+1e-8, b+1e-8), atol=2e-7)
            self.assertGreater(abs(correction(x, y, .6, .9)-correction(x, y, .9, .6)).max(), 1e-4)

    def test_75_percent_rotated_detail(self):
        scene = check.rotate(.28)
        y, x = np.mgrid[:48, :64]
        src = np.rint(c.integrate(scene, x, y, 1., 1., 1.)*255)/255
        y, x = np.mgrid[9:55, 9:75]
        x, y = (x.ravel()+.5)*.75-.5, (y.ravel()+.5)*.75-.5
        reference = c.integrate(scene, x, y, .75, .75, 1.)*255
        mse = np.mean((check.predict(src, x, y, .75, .75, self.models) - reference)**2, axis=1)
        self.assertTrue(np.all(mse[1:] < .9*mse[0]), mse)


@unittest.skipIf(np is None, "needs NumPy")
class ByteFeatures(unittest.TestCase):
    def test_plan_reloads_tiled_borders_and_preserves_flat_fields(self):
        import importlib.util
        import tempfile

        if importlib.util.find_spec("PIL") is None:
            self.skipTest("QNN lab needs Pillow")
        with patch.object(sys, "path", [str(SRC), *sys.path]):
            from direct15 import continuous_int8 as q8
        rng = np.random.default_rng(384)
        with tempfile.TemporaryDirectory() as temp:
            for name in c.TRUNKS:
                q, nodes = q8.export(Path(temp)/name, name)
                for shape in ((43, 87), (67, 51), (23, 21)):
                    image = rng.integers(0, 256, shape, dtype=np.uint8)
                    np.testing.assert_array_equal(q8.encode(image, q, nodes), q8.tiled(image, q, nodes, 32))
                for level in (0, 19, 129, 255):
                    raw = q8.encode(np.full((15, 21), level, np.uint8), q, nodes)
                    np.testing.assert_array_equal(q.real(nodes[-1]["name"], raw), 0)
                with self.assertRaises(ValueError):
                    q8.tiled(image, q, nodes, 4)
