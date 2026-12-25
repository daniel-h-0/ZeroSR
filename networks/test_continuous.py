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
        from networks import continuous as c, check_continuous as check, render_grid


@unittest.skipIf(np is None, "needs NumPy")
class Continuous(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = c.load(c.HEADER)

    def test_model_and_identity(self):
        self.assertEqual(c.HEADER.read_text(), c.header(self.models))
        self.assertEqual(hashlib.sha256(c.HEADER.read_bytes()).hexdigest(),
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

    def test_folded_head_agrees_with_training_matrix(self):
        rng = np.random.default_rng(672)
        src = rng.random((13, 17))
        x, y = rng.uniform(-.5, 1., (2, 1000))
        _, coords = c.samples(src, x*17, y*13)
        for model, trunk in zip(self.models, c.TRUNKS, strict=True):
            features = c.features(src, trunk)
            for qx, qy in ((.75, .75), (1., .5), (.125, .96), (.47, 1.)):
                reference = c.design(features, coords, max(.25, qx), max(.25, qy)) @ model.ravel()
                result = c.decode(features, coords, c.project(model, qx, qy))
                np.testing.assert_allclose(result, reference, rtol=0, atol=1e-12)
                np.testing.assert_array_equal(c.residual(result), c.residual(reference))

    def test_rgb_odd_tiles_and_boundaries(self):
        rng = np.random.default_rng(163)
        src = rng.integers(0, 256, (19, 23, 3), dtype=np.uint8)
        rgb = src.astype(np.float32)/255
        luma = rgb @ np.float32([.2126, .7152, .0722])
        for w, h in ((31, 25), (23, 59), (99, 19)):
            qx, qy = 23/w, 19/h
            yy, xx = np.mgrid[:h, :w]
            x, y = (xx.ravel()+.5)*qx-.5, (yy.ravel()+.5)*qy-.5
            base = np.column_stack([c.samples(rgb[..., k], x, y)[0] for k in range(3)])
            _, coords = c.samples(luma, x, y)
            for mode in ("base", "lite", "full"):
                expected = base.copy()
                if mode != "base":
                    i = 0 if mode == "lite" else 1
                    z = c.features(luma, c.TRUNKS[i])
                    delta = c.design(z, coords, max(.25, qx), max(.25, qy)) @ self.models[i].ravel()
                    expected += c.residual(delta)[:, None]
                expected = np.rint(expected.clip(0, 1)*255).reshape(h, w, 3)
                got = render_grid.render(src, w, h, mode, tile=11)
                np.testing.assert_array_equal(got, expected)

    def test_cpu_renderer_contract(self):
        rgb = np.full((5, 9, 3), [10, 0, 244], dtype=np.uint8)
        for mode in ("base", "lite", "full"):
            np.testing.assert_array_equal(render_grid.render(rgb, 9, 5, mode), rgb)
            np.testing.assert_array_equal(render_grid.render(rgb, 12, 10, mode),
                                          np.broadcast_to(rgb[0, 0], (10, 12, 3)))
        for args in [(rgb, 8, 10), (rgb, 10, 4), (rgb, 12, 10, "other"),
                     (rgb, 12, 10, "full", 0), (rgb[:, :, 0], 12, 10)]:
            with self.assertRaises(ValueError):
                render_grid.render(*args)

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
    def test_capture_check_follows_the_shader(self):
        """A dump computed as jitter_sr.frag does (max3 over RGB, then the smaller pair) scores zero."""
        import tempfile

        with patch.object(sys, "path", [str(SRC), *sys.path]):
            from networks import check_capture
        w, h, ow, oh = 64, 36, 96, 54
        rng = np.random.default_rng(12)
        src = np.full((h, w, 4), (200, 210, 235, 255), np.uint8)
        src[rng.random((h, w)) < .06] = (40, 90, 30, 255)       # twigs before the sky
        rgb = src[..., :3].astype(np.float32)/255
        y, x = (v.ravel() for v in np.mgrid[:oh, :ow])
        px, py = (x+.5)*w/ow, (y+.5)*h/oh

        def tap(u, v):                                          # a clamped bilinear fetch at texel coordinates
            u, v = u-.5, v-.5
            i, j = np.floor(u).astype(int), np.floor(v).astype(int)
            fu, fv = (u-i)[:, None], (v-j)[:, None]
            at = lambda a, b: rgb[np.clip(b, 0, h-1), np.clip(a, 0, w-1)]
            return (at(i, j)*(1-fu) + at(i+1, j)*fu)*(1-fv) + (at(i, j+1)*(1-fu) + at(i+1, j+1)*fu)*fv

        def middle(p):
            t = np.floor(p-.5)+.5
            f = p-t
            w1, w2 = 1.5*f**3-2.5*f**2+1, -1.5*f**3+2*f**2+.5*f
            return t, t+w2/(w1+w2)
        (tx, mx), (ty, my) = middle(px), middle(py)
        up, left, mid, right, down = tap(mx, ty-1), tap(tx-1, my), tap(mx, my), tap(tx+2, my), tap(mx, ty+2)
        iso = np.minimum(abs(mid-.5*(left+right)).max(1), abs(mid-.5*(up+down)).max(1))
        t = ((iso-.025)/.06).clip(0, 1)
        gray = rgb @ np.float32([.2126, .7152, .0722])
        base, coords = zip(*(c.samples(rgb[..., i], px-.5, py-.5) for i in range(3)))
        delta = c.design(c.features(gray, c.TRUNKS[0]), coords[0], w/ow, h/oh) @ c.load(c.HEADER)[0].ravel()
        delta = np.rint(delta*127/.46).clip(-128, 127)*(.46/127)
        damped = delta*(1-.95*t*t*(3-2*t))
        self.assertGreater(abs(damped-delta).max()*255, 5)      # (the hold matters on this picture)
        out = np.full((oh, ow, 4), 255, np.uint8)
        out[y, x, :3] = np.rint((np.stack(base, 1)+damped[:, None]).clip(0, 1)*255)
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            src.tofile(folder/"in_00.rgba")
            out.tofile(folder/"out_00.rgba")
            line = f"idx=00 mode=1 locked=0 gside=5 fidx=9 pid=7 j=(0.0000,0.0000) in={w}x{h} out={ow}x{oh}"
            for tail in ("", " yflip=0", " yflip=1"):            # dumps from before and after yflip was recorded
                (folder/"meta.txt").write_text(line+tail+"\n")
                self.assertEqual(check_capture.compare(folder, "lite", 5000)[2], 0)
            (folder/"meta.txt").write_text(line+" other=1\n")
            with self.assertRaises(ValueError):
                check_capture.compare(folder, "lite", 100)

    def test_plan_reloads_tiled_borders_and_preserves_flat_fields(self):
        import tempfile

        with patch.object(sys, "path", [str(SRC), *sys.path]):
            from networks import continuous_int8 as q8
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
