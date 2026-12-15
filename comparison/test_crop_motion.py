"""NumPy-only checks for the training crop exporter."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np

if __package__:
    from . import crop_motion, zsr_streams as streams
else:
    import crop_motion
    import zsr_streams as streams


class MotionCrops(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_cli_preserves_archive_and_rejects_boolean_coordinates(self):
        source = self.root / "input.rgba"
        source.write_bytes(bytes(2 * 540 * 960 * 4))
        field = self.root / "field.f32"
        np.zeros(16 + 135 * 240 * 4, "<f4").tofile(field)
        trust = self.root / "trust.f32"
        np.array([1, 0, 0, 0, 0, 0], "<f4").tofile(trust)
        windows = self.root / "windows.json"
        dest = self.root / "windows.npz"
        command = [sys.executable, "-B", crop_motion.__file__, source, field, trust,
                   windows, dest, "--length", "2"]
        windows.write_text("[[0, true, 1]]", encoding="utf-8")
        result = subprocess.run(command, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"integer triples", result.stderr)
        self.assertFalse(dest.exists())

        windows.write_text("[[0, 37, 112]]", encoding="utf-8-sig")
        subprocess.run(command, check=True, capture_output=True)
        with np.load(dest, allow_pickle=False) as data:
            self.assertEqual(data["cells"].shape, (1, 2, 2, 22, 22))
            np.testing.assert_array_equal(data["trust"], [[0, 1]])
            np.testing.assert_array_equal(data["offset"], [[5, 4]])
        original = dest.read_bytes()
        windows.write_text("[[0, 0, 0]]", encoding="utf-8")
        result = subprocess.run(command, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(dest.read_bytes(), original)

    def test_field_crop_phase_padding_and_axes(self):
        for height in (540, 720):
            h, w = streams.size_at(height)
            yy, xx = np.indices((h // 4, w // 4), dtype=np.float32)
            grid = np.stack((xx, -yy), -1)
            step = 2 if height == 720 else 1
            origins = [[16 + x, 20 + y] for x in range(0, 4, step) for y in range(0, 4, step)]
            points = np.array([[0, 0], [w - 80, h - 80]] + origins)
            tiles = crop_motion.crop_cells(grid, points)
            start, offset, k = crop_motion.tiles_for(points, 80)
            self.assertEqual(tiles.shape, (len(points), 2, 22, 22))
            np.testing.assert_array_equal(start * 4 + offset, points)
            for (x, y), tile in zip(start, tiles):
                ix = np.clip(x + np.arange(k), 0, w // 4 - 1)
                iy = np.clip(y + np.arange(k), 0, h // 4 - 1)
                np.testing.assert_array_equal(tile[0], np.broadcast_to(ix, (k, k)))
                np.testing.assert_array_equal(tile[1], np.broadcast_to(-iy[:, None], (k, k)))

        for bad in ([], [[1, 0]], [[0, 1]], [[0, -2]], [[1202, 0]], [[0, 642]], [[1.1, 2]]):
            with self.assertRaises(ValueError):
                crop_motion.crop_cells(grid, bad)
        with self.assertRaises(ValueError):
            crop_motion.crop_cells(grid, [[0, 0]], extent=78)

    def test_crops_overlap_start_cold_and_keep_internal_resets(self):
        import hashlib

        source = self.root / "input"
        field = self.root / "xy"
        trust = self.root / "control"
        source.write_bytes(bytes(5 * 540 * 960 * 4))
        record = np.zeros((4, 16 + 135 * 240 * 4), "<f4")
        pair = np.arange(1, 5)[:, None]
        record[:, 16::4] = pair
        record[:, 19::4] = pair ** 2
        record.tofile(field)
        votes = np.zeros((4, 6), "<f4")
        votes[:, 0] = (1, .5, 0, 1)
        votes.tofile(trust)
        selections = [[2, 7, 8], [0, 3, 6], [1, 0, 0]]
        data = crop_motion.collect(source, field, trust, selections, length=3)
        np.testing.assert_array_equal(data["windows"], selections)
        np.testing.assert_array_equal(data["trust"], [[0, 0, 1], [0, 1, .5], [0, .5, 0]])
        np.testing.assert_array_equal(data["cells"][:, :, 0, 0, 0], [[0, 3, 4], [0, 1, 2], [0, 2, 3]])
        for name, path in [("source", source), ("field", field), ("trust", trust)]:
            self.assertEqual(data[name + "_sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        for bad in ([], [[-1, 0, 0]], [[3, 0, 0]], [[0, 0]], [[0, 0, .5]]):
            with self.assertRaises(ValueError):
                crop_motion.collect(source, field, trust, bad, length=3)
        # Corruption after the selected window still matters.
        record[3, 19] = 0
        record.tofile(field)
        with self.assertRaises(ValueError):
            crop_motion.collect(source, field, trust, [[0, 0, 0]], length=2)


if __name__ == "__main__":
    unittest.main()
