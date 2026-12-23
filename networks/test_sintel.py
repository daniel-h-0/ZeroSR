"""Independent spatial training inputs and integer-lattice checks. No movies or device needed."""

import errno
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None

SOURCE = Path(__file__).resolve().parents[1]
if np is not None:
    with patch.object(sys, "path", [str(SOURCE), *sys.path]):
        from networks import check, sintel


@unittest.skipIf(np is None, "NumPy required")
class SintelSamples(unittest.TestCase):
    def test_optional_checkpoints(self):
        for side, depth, count, file, expected in (
            (4, 4, 7488, "Sintel20.z20", "26493df3457fb884f2255b3305d137392341bb3580518f22c8e03dd96d388801"),
            (3, 6, 11088, "Sintel15.z15", "fc4785a27e08e1ee3cd60ab8c7eacfd8673e557a37d3e5146aae72bbc53da37d"),
        ):
            path = SOURCE / "networks" / file
            weights = check.read(path, side)
            self.assertEqual(len(weights), depth)
            self.assertEqual(sum(t.size for t in weights), count)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)

    def test_no_overlapping_frames(self):
        train, val = ([int(f.stem) for f in sintel.frames(s)] for s in ("train", "val"))
        self.assertEqual(len(train), 300)
        self.assertEqual(len(val), 54)
        self.assertEqual(len(set(train + val)), 354)
        self.assertLess(max(train), 15500)
        self.assertGreaterEqual(min(val), 15500)
        for start in range(0, len(train + val), 6):
            a = (train + val)[start : start + 6]
            self.assertEqual(a, list(range(a[0], a[0] + 6)))

    def test_replay_patch_coordinates_and_luma(self):
        rgb = np.zeros((211, 233, 3), dtype=np.uint8)
        self.assertEqual(list(sintel.patches(rgb, np.random.default_rng(7))), [])
        # Rec.709 primary lumas rounded in byte space.
        rgb[:, :82, 0] = 255
        rgb[:, 82:151, 1] = 255
        rgb[:, 151:, 2] = 255
        reference = np.array([54, 182, 18], dtype=np.uint8)[rgb.argmax(2)]
        a = list(sintel.patches(rgb, np.random.default_rng(7)))
        b = list(sintel.patches(rgb, np.random.default_rng(7)))
        self.assertEqual(len(a), 32)
        for (y, x, one), (j, i, two) in zip(a, b, strict=True):
            self.assertEqual((y, x), (j, i))
            np.testing.assert_array_equal(one, reference[y : y + 192, x : x + 192])
            np.testing.assert_array_equal(one, two)
        with self.assertRaises(ValueError):
            list(sintel.patches(rgb[:, :180], np.random.default_rng(7)))

    def test_retry_a_partly_consumed_read_on_a_mounted_volume(self):
        class Busy(io.BytesIO):
            requests = []

            def readinto(self, block):
                self.requests.append((self.tell(), len(block)))
                if len(self.requests) == 1:
                    return super().readinto(block[:137])
                if len(block) > 4096:
                    super().readinto(block[:11])
                    raise OSError(errno.ENOMEM, "busy mount")
                return super().readinto(block)

        data = bytes(range(251)) * 4300
        view = memoryview(bytearray(len(data)))
        stream = Busy(data)
        sintel.read_luma(stream, view, "train")
        self.assertEqual(stream.requests[:4], [(0, 1 << 20), (137, 1 << 20), (137, 65536), (137, 4096)])
        self.assertEqual(view.tobytes(), data)

    def test_luma_read_errors_are_bounded(self):
        for code, attempts in ((errno.EIO, 1), (errno.ENOMEM, 3)):
            stream = io.BytesIO()
            with patch.object(stream, "readinto", side_effect=OSError(code, "unavailable")) as read:
                with self.assertRaises(OSError) as error:
                    sintel.read_luma(stream, memoryview(bytearray(50)), "val")
                self.assertEqual(error.exception.errno, code)
                self.assertEqual(read.call_count, attempts)

    def test_sample_and_split_integrity(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            image = np.arange(192**2, dtype=np.uint8).tobytes()
            digest = hashlib.sha256(image).hexdigest()
            release = hashlib.sha256(b"PNG").digest()
            receipts = {"train": (2, 1, hashlib.sha256(release).hexdigest(), digest)}
            frame = Path("train/w0/00000000.png")
            body = dict(sources={frame.as_posix(): [release.hex(), [(1, 3)]]}, sha256=digest)
            (root / "train.y").write_bytes(image)
            receipt = root / "train.json"
            receipt.write_text(json.dumps(body))
            with (
                patch.object(sintel, "frames", return_value=[frame]),
                patch.object(sintel, "SPLITS", receipts),
            ):
                self.assertEqual(sintel.load(root, "train").tobytes(), image)
                for changed in (image[:-1], image + b"\0"):
                    (root / "train.y").write_bytes(changed)
                    with self.assertRaisesRegex(ValueError, "luma"):
                        sintel.load(root, "train")
                (root / "train.y").write_bytes(image[::-1])
                with self.assertRaisesRegex(ValueError, "luma"):
                    sintel.load(root, "train")
                (root / "train.y").write_bytes(image)
                receipt.write_text(json.dumps(body).replace(release.hex(), "ff" * 32))
                with self.assertRaisesRegex(ValueError, "release"):
                    sintel.load(root, "train")
                receipt.write_text(json.dumps(body).replace("train/", "val/"))
                with self.assertRaisesRegex(ValueError, "source list"):
                    sintel.load(root, "train")


@unittest.skipIf(np is None, "NumPy required")
class SpatialCells(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import torch
        except ImportError:
            raise unittest.SkipTest("optional PyTorch checks") from None
        with patch.object(sys, "path", [str(SOURCE), *sys.path]):
            from networks import train_sintel
        cls.torch = torch
        cls.cells = train_sintel

    def test_sampling_phase_and_kernel_order(self):
        t = self.torch
        image = t.zeros((1, 1, 192, 192), dtype=t.uint8)
        image[0, 0, 1:3, 1:3] = 144
        for side, expect in ((4, [144, 90, 36]), (3, [144, 104, 64])):
            low, high = self.cells.prepare(image, side)
            self.assertEqual(tuple(low.shape), (1, 4, 192 // side, 192 // side))
            self.assertEqual(low[0, :3, 0, 0].tolist(), expect)
            self.assertEqual(high[0, 0, :2, :2].tolist(), [[36, 36], [36, 36]])

    def test_crops_and_transforms_share_the_same_cell_origin(self):
        t = self.torch
        with t.random.fork_rng(devices=[]):
            t.random.default_generator.manual_seed(177)
            for side in [3, 4]:
                grid = t.arange(8 * 8, dtype=t.uint8).reshape(1, 1, 8, 8)

                def expand(n):
                    return grid.repeat_interleave(n, 2).repeat_interleave(n, 3)

                data = expand(2).expand(-1, 4, -1, -1), expand(side)
                low, high = self.cells.subset(data, 5, side, t.arange(4), 64)
                low, high = self.cells.transform(low, high)
                self.assertTrue(t.equal(low[:, :, ::2, ::2], high[:, :, ::side, ::side]))

    def test_checkpoint_and_flat_response(self):
        t = self.torch
        with tempfile.TemporaryDirectory() as tmp, t.no_grad(), t.random.fork_rng(devices=[]):
            for side in [3, 4]:
                net = self.cells.Model(16, 3, side)
                low = t.full((1, 1, 22, 22), 0.47)
                self.assertTrue(
                    t.allclose(net.single(low), t.full((1, 1, 11 * side, 11 * side), 0.47), atol=1e-5)
                )
                out = Path(tmp, str(side))
                self.cells.save(out, net, {}, 8)
                report = json.loads((out / "report.json").read_bytes())
                self.assertEqual(report["depth"], 3)
                for name, sig in report["files"].items():
                    self.assertEqual(hashlib.sha256((out / name).read_bytes()).hexdigest(), sig)


if __name__ == "__main__":
    unittest.main()
