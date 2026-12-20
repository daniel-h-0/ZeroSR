"""The shared-motion turn probe exposes only real RGB and validated hints."""

import hashlib
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy as np
except ImportError:
    np = None

SRC = Path(__file__).resolve().parent


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, SRC / filename)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


@unittest.skipIf(np is None, "needs NumPy")
class StackedTurn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.check = module("zerosr_stack", "stack_check.py")

    def test_motion_has_an_independent_zero_control(self):
        z = self.check
        raw = np.arange(z.RECORD * (z.COUNT-1), dtype=np.int64).astype("u1").tobytes()
        result = z.clear_hints(raw)
        for offset in range(0, len(result), z.RECORD):
            row = result[offset:offset+z.RECORD]
            self.assertEqual(row[:16], raw[offset:offset+16])
            self.assertEqual(row[20:32], raw[offset+20:offset+32])
            self.assertFalse(any(row[16:20]))
            self.assertFalse(any(row[32:]))
        for bad in (raw[1:], raw + b"\0"):
            with self.assertRaises(ValueError):
                z.clear_hints(bad)

    def test_yaw_is_calibrated_in_input_pixels(self):
        for displacement, curve in self.check.TURNS:
            focal, angle = self.check.geometry(displacement, curve)
            self.assertAlmostEqual(focal*np.tan(angle), displacement)
            self.assertAlmostEqual((640/focal)**2 * displacement, curve)
            self.assertLess(angle*3 + np.arctan(640/focal), np.pi/2)

    def test_diagonal_rotates_the_ray_and_preserves_the_central_pose(self):
        z = self.check
        focal, angle = z.geometry(*z.DIAGONAL[0][:2])
        rgb = z.image(focal, 0, False, degrees=37)
        np.testing.assert_array_equal(rgb, z.image(focal, 0, False))
        # Check the sign and both components independently at one real
        # pixel. The horizontal case has its own expression in the probe.
        x, y = 797, 124
        ray = np.array([(x+.5-640)/focal, (y+.5-360)/focal, 1.])
        target = np.array([np.cos(np.deg2rad(37)), np.sin(np.deg2rad(37)), 0.])
        axis = np.cross([0., 0., 1.], target)
        rotated = (ray*np.cos(angle) + np.cross(axis, ray)*np.sin(angle)
                   + axis*np.dot(axis, ray)*(1 - np.cos(angle)))
        px, py, pz = rotated
        u = focal*np.arctan2(px, pz)
        v = focal*np.arctan2(py, np.hypot(px, pz))
        expected = round(float(z.environment(u, v, False)))
        self.assertEqual(z.image(focal, angle, False, degrees=37)[y, x], expected)

    def test_roll_matches_the_closed_form_at_zero_and_moves_both_axes(self):
        z = self.check
        for d, bend, direction in z.DIAGONAL:
            focal, yaw = z.geometry(d, bend)
            m = z.step_matrix(yaw, direction, 0)
            np.testing.assert_allclose(m.T @ m, np.eye(3), atol=1e-12)
            x, y = np.meshgrid(np.arange(16, 1280, 32)-640., np.arange(16, 720, 32)-360.)
            rays = np.stack([x, y, np.full_like(x, focal)], axis=-1)
            mapped = rays @ m.T
            actual = mapped[..., :2]*(focal/mapped[..., 2:]) - rays[..., :2]
            expected, _ = z.expected_motion((d, bend), direction)
            np.testing.assert_allclose(actual, expected[:len(y)], atol=1.e-10)
        # At +90 degrees the later point (x,y) lies at (-y,x) in the earlier view.
        motion, valid = z.expected_motion((0, 940), 0, pitch=4, roll=90)
        x, y = np.meshgrid(np.arange(2, 1280, 4)-640., np.arange(2, 720, 4)-360.)
        np.testing.assert_allclose(motion, np.stack((-y-x, x-y), axis=-1), atol=1.e-10)
        np.testing.assert_array_equal(valid, abs(x) < 360)
        self.assertEqual(len(z.ROLLING), 24)

    def test_survey_arc_keeps_exact_endpoints_and_rotates_the_neighbors(self):
        z = self.check
        with mock.patch.dict("sys.modules", {"stack_check": z}):
            survey = module("zerosr_roll", "roll_check.py")
        steps = [(0., 0., 0.)]*6
        steps[3] = (7.25, -31., 23.)
        original = z.CameraPath(340., steps)
        pose = z.step_matrix(.35, -60., 32.)
        original.views = [pose @ view for view in original.views]
        arc = survey.arc(original)
        self.assertEqual(arc.steps[3], steps[3])
        for i in (3, 4):
            np.testing.assert_array_equal(arc.views[i], original.views[i])
        for i, rotation in enumerate(arc.rotations):
            np.testing.assert_allclose(arc.views[i] @ rotation, arc.views[i+1], atol=1e-12)
            if i != 3:
                self.assertFalse(np.allclose(arc.views[i], arc.views[i+1]))
        self.assertEqual(original.steps, tuple(steps))

    def test_rolling_frame_uses_successive_ray_rotations(self):
        z = self.check
        d, bend, degrees, roll = z.ROLLING[0]
        focal, yaw = z.geometry(d, bend)
        step = z.step_matrix(yaw, degrees, roll)
        # Mock only the sampling stage. The relative rotation must be
        # the same across frame zero, the center and the final frame.
        poses = []

        def take(f, angle, cables, ref, *, degrees, pose):
            poses.append(pose)
            return np.array([[41]], dtype="u1")

        with mock.patch.object(z, "image", take):
            raw = z.render((d, bend), True, degrees=degrees, roll=roll)
        self.assertTrue(np.all(raw[..., 3] == 255))
        np.testing.assert_array_equal(poses[len(poses)//2], np.eye(3))
        for prev, cur in zip(poses, poses[1:]):
            np.testing.assert_allclose(prev.T @ cur, step, atol=2.e-7)
        # Pixel (0,0) of a positive quarter turn samples the upper right.
        image = z.image(640, 0, True, pose=z.step_matrix(0, 0, 90).astype("f"))
        x0, y0 = 359.5, -639.5
        u = 640*np.arctan2(x0, 640)
        v = 640*np.arctan2(y0, np.hypot(x0, 640))
        self.assertEqual(image[0, 0], round(z.environment(u, v, True)))

    def test_guide_error_uses_inverse_rotation_and_only_observable_sites(self):
        z = self.check
        turn, degrees = (195, 70), -31
        expected, valid = z.expected_motion(turn, degrees)
        f, angle = z.geometry(*turn)
        theta = np.deg2rad(degrees)
        axis = np.array([-np.sin(theta), np.cos(theta), 0.])
        x, y = 16*32+16-640, 12*32+16-360
        ray = np.array([x/f, y/f, 1.])
        r = (ray*np.cos(angle) + np.cross(axis, ray)*np.sin(angle)
             + axis*np.dot(axis, ray)*(1 - np.cos(angle)))
        np.testing.assert_allclose(expected[12, 16], f*r[:2]/r[2] - [x, y])
        self.assertTrue(valid[12, 16])
        self.assertFalse(valid[-1].any())
        self.assertFalse(valid[:, -1].any())
        data = bytearray((z.COUNT-1)*z.RECORD)
        missing = z.camera_error(data, turn, degrees)
        self.assertEqual(missing, dict(guided=0, samples=0, median=None, p95=None))
        data[16] = 3
        grid = np.frombuffer(data, "<i2", offset=32, count=23*40*4).reshape(23, 40, 4)
        grid[..., :2] = -2048
        grid[valid, 2:] = np.rint(expected[valid]*16)
        result = z.camera_error(data, turn, degrees)
        self.assertEqual(result["guided"], 1)
        self.assertEqual(result["samples"], valid.sum())
        self.assertLess(result["p95"], .045)
        with self.assertRaises(ValueError):
            z.camera_error(data[:-1], turn, degrees)

    def test_newer_comparison_supplies_only_presented_rgb_to_both_estimators(self):
        z = self.check
        rgb = np.arange(z.COUNT*4, dtype="u1").reshape(z.COUNT, 1, 1, 4)
        target = np.full((z.COUNT, 1, 1, 1), 120, "u1")
        streams = {}
        calls = []

        def export(cmd, **kwargs):
            self.assertEqual(kwargs["input"], rgb.tobytes())
            mode = int(cmd[-1])
            record = bytearray(z.RECORD)
            record[16] = 1 if mode == 60 else 4
            streams[mode] = bytes(record)*(z.COUNT-1)
            return mock.Mock(stdout=streams[mode])

        def replay(live, raw, hints, profile):
            self.assertEqual(raw, rgb.tobytes())
            calls.append((hints, profile))
            return rgb

        with mock.patch.object(z.subprocess, "run", export), mock.patch.object(z, "replay", replay), \
                mock.patch.object(z, "render", side_effect=[rgb, target]) as frames:
            result = z.compare("live", ["producer"], (36, 205), degrees=37, modes=(59, 60),
                               method="lines", detail=True, wide_search=True, bridge=True, lines2=True, lines3=True,
                               lines4=True)
        self.assertEqual(frames.call_count, 2)
        self.assertEqual(result["mode60_flags"], [1]*(z.COUNT-1))
        self.assertEqual(result["mode59_flags"], [4]*(z.COUNT-1))
        self.assertEqual(calls, [(None, "lines+"), (z.clear_hints(streams[60]), "lines-checked+"),
                                 (None, "lines-wide+"), (streams[60], "lines-bridge+"),
                                 (None, "lines2+"), (streams[60], "lines2-bridge+"),
                                 (None, "lines3+"), (streams[60], "lines3-bridge+"),
                                 (None, "lines4+"), (streams[60], "lines4-bridge+"),
                                 (streams[59], "lines-checked+"),
                                 (streams[60], "lines-checked+")])
        self.assertEqual(result["wide_search"], result["independent"])
        with self.assertRaisesRegex(ValueError, "Lines"):
            z.compare("live", ["producer"], (36, 205), method="pivot2", wide_search=True)

    def test_roll_reports_all_frame_errors_and_preserves_the_warm_average(self):
        z = self.check
        rgb = np.zeros((z.COUNT, 1, 1, 4), "u1")
        target = np.arange(1, z.COUNT+1, dtype="u1").reshape(z.COUNT, 1, 1, 1)
        reset = bytearray((z.COUNT-1) * z.RECORD)
        reset[z.RECORD + 16] = 4
        with mock.patch.object(z.subprocess, "run", return_value=mock.Mock(stdout=bytes(reset))), \
                mock.patch.object(z, "render", side_effect=[rgb, target]), \
                mock.patch.object(z, "replay", return_value=rgb):
            scores = z.compare("live", ["producer"], (0, 720), roll=24,
                               method="lines", modes=(60, 61), bridge=True)
        self.assertEqual(scores["focal"], 720)
        self.assertEqual(scores["curvature"], 0)
        self.assertEqual(scores["mode61_flags"][1], 4)
        self.assertEqual(scores["frame_mse"]["bridge"], [1, 4, 9, 16, 25, 36, 49])
        self.assertAlmostEqual(scores["bridge"], np.mean(20*np.log10(255/np.arange(5., 8.))))

    def test_motion_diagnostics_skip_explicit_resets_without_suppressing_image_scores(self):
        z = self.check
        rgb = np.zeros((z.COUNT, 1, 1, 4), "u1")
        payload = bytes((z.COUNT - 1) * (16 + 180 * 320 * 4) * 4)
        reset = bytearray((z.COUNT - 1) * z.RECORD)
        reset[2*z.RECORD + 16] = 4
        requests = []

        def export(cmd, **kwargs):
            return mock.Mock(stdout=bytes(reset) if cmd[-1] == "61" else bytes(len(reset)))

        def replay(live, raw, hints, profile, *, field=False):
            requests.append((profile, field))
            return payload if field else rgb

        with mock.patch.object(z.subprocess, "run", export), mock.patch.object(z, "replay", replay), \
                mock.patch.object(z, "render", side_effect=[rgb, rgb[..., :1] + 120]):
            scores = z.compare("live", ["producer"], (36, 205), method="lines", modes=(60, 61),
                               wide_search=True, bridge=True, lines2=True, lines3=True, lines4=True, coverage=True)
        self.assertEqual(scores["mode61"], scores["independent"])
        self.assertEqual(scores["mode61_field"], {"skipped": "producer reset"})
        self.assertEqual(scores["mode61_coverage"], scores["mode61_field"])
        self.assertEqual(scores["lines4_bridge_coverage"], scores["mode61_field"])
        self.assertGreater(scores["lines4_coverage"]["false_full"], 0)
        self.assertEqual(scores["bridge_field"], scores["mode61_field"])
        self.assertEqual(scores["lines2_bridge_field"], scores["mode61_field"])
        self.assertIn(("lines2-bridge", False), requests)
        self.assertNotIn(("lines2-bridge", True), requests)
        self.assertGreater(scores["lines2_field"]["samples"], 0)
        self.assertEqual(scores["lines3_bridge_field"], scores["mode61_field"])
        self.assertIn(("lines3-bridge", False), requests)
        self.assertNotIn(("lines3-bridge", True), requests)
        self.assertGreater(scores["lines3_field"]["samples"], 0)
        self.assertEqual(scores["lines4_bridge_field"], scores["mode61_field"])
        self.assertIn(("lines4-bridge", False), requests)
        self.assertNotIn(("lines4-bridge", True), requests)
        self.assertGreater(scores["lines4_field"]["samples"], 0)
        self.assertIn(("lines-bridge", False), requests)
        self.assertNotIn(("lines-bridge", True), requests)
        # A continuous synthetic turn also clears producer cuts in the zero control.
        self.assertEqual(scores["zero_field"], scores["mode60_field"])
        self.assertGreater(scores["wide_search_field"]["samples"], 0)
        self.assertEqual(requests.count(("lines-checked", False)), 3)
        self.assertEqual(requests.count(("lines-checked", True)), 2)

    def test_both_bridges_keep_each_producers_resets_and_seeds(self):
        z = self.check
        rgb = np.zeros((z.COUNT, 1, 1, 4), "u1")
        payload = bytes((z.COUNT - 1) * (16 + 180 * 320 * 4) * 4)
        reset = bytearray((z.COUNT - 1) * z.RECORD)
        reset[2*z.RECORD + 16] = 4
        streams = {"62": bytes(reset), "63": bytes(len(reset))}
        requests = []

        def export(cmd, **kwargs):
            return mock.Mock(stdout=streams[cmd[-1]])

        def replay(live, raw, hints, profile, *, field=False):
            if profile.endswith("-bridge+"):
                requests.append((profile, hints, field))
                if not field and hints == streams["62"]:
                    older = rgb.copy()
                    older[3, 0, 0, 0] = 23 if profile.startswith("lines4") else 17
                    return older
            return payload if field else rgb

        with mock.patch.object(z.subprocess, "run", export), mock.patch.object(z, "replay", replay), \
                mock.patch.object(z, "render", side_effect=[rgb, rgb[..., :1] + 120]):
            scores = z.compare("live", ["producer"], (36, 205), method="lines", modes=(62, 63),
                               detail=True, both_bridges=True, lines4=True, fields=True)
        self.assertEqual(scores["changed_pairs"], [3])
        proof = scores["sha256"]
        self.assertEqual(proof["input"], hashlib.sha256(rgb).hexdigest())
        self.assertEqual(proof["reference"], hashlib.sha256(bytes([120])*z.COUNT).hexdigest())
        for mode, raw in streams.items():
            self.assertEqual(proof["records"]["mode"+mode], hashlib.sha256(raw).hexdigest())
        self.assertEqual(proof["outputs"]["lines4_bridge"], hashlib.sha256(rgb).hexdigest())
        self.assertNotEqual(proof["outputs"]["lines4_bridge"], proof["outputs"]["lines4_bridge_old"])
        for version in ("lines", "lines4"):
            profile = version + "-bridge+"
            key = "bridge" if version == "lines" else version + "_bridge"
            rows = scores[key + "_changes"]
            self.assertEqual(len(rows), z.COUNT)
            self.assertEqual(rows[3]["old"], [23 if version == "lines4" else 17, 0, 0])
            self.assertEqual(rows[3]["new"], [0, 0, 0])
            self.assertEqual(rows[3]["reference"], 120)
            self.assertTrue(0 <= rows[3]["dense"] <= 255)
            self.assertEqual(rows[:3] + rows[4:], [{"mae": 0., "peak": 0, "over16": 0}]*(z.COUNT-1))
            self.assertEqual(scores[key + "_old_field"], {"skipped": "producer reset"})
            self.assertGreater(scores[key + "_field"]["samples"], 0)
            self.assertIn((profile, streams["62"], False), requests)
            self.assertNotIn((profile, streams["62"], True), requests)
            self.assertIn((profile, streams["63"], True), requests)
            self.assertIn((profile, streams["63"], False), requests)
        with self.assertRaisesRegex(ValueError, "require Lines"):
            z.compare("live", ["producer"], (36, 205), both_bridges=True)

    def test_bridge_changes_track_pixels_ignore_alpha_and_keep_the_sign_of_the_example(self):
        z = self.check
        before = np.zeros((3, 2, 3, 4), "u1")
        after = before.copy()
        before[..., 3] = 255
        before[1, 1, 2, :3] = (250, 90, 18)
        after[1, 1, 2, :3] = (0, 70, 15)
        after[1, 1, 0, 0] = 16
        after[2, 0, 0, 1] = 17
        cold, pair, later = z.bridge_changes(before, after)
        self.assertEqual(cold, {"mae": 0., "peak": 0, "over16": 0})
        self.assertEqual(pair, {"mae": 289/18, "peak": 250, "over16": 1, "x": 2, "y": 1,
                                "old": [250, 90, 18], "new": [0, 70, 15]})
        self.assertEqual(later["peak"], 17)
        self.assertEqual(later["over16"], 1)
        with self.assertRaisesRegex(ValueError, "matching"):
            z.bridge_changes(before, after[1:])

    def test_cli_keeps_previous_defaults_and_allows_new_endpoint_pair(self):
        z = self.check
        with mock.patch.object(z, "compare", return_value={}) as run, mock.patch("builtins.print"):
            for args, expect in [([], (57, 58)), (["--diagonal"], (59, 60)),
                                 (["--wide", "--modes", "60", "61"], (60, 61)),
                                 (["--rolling", "--method", "lines", "--lines2", "--lines3", "--lines4"], (60, 61)),
                                 (["--rolling", "--modes", "61", "62"], (61, 62)),
                                 (["--rolling", "--method", "lines", "--modes", "62", "63",
                                   "--lines4", "--both-bridges", "--coverage"], (62, 63)),
                                 (["--rolling", "--method", "lines", "--modes", "64", "65",
                                   "--lines4", "--both-bridges", "--coverage"], (64, 65)),
                                 (["--wide", "--method", "lines", "--modes", "66", "67",
                                   "--lines4", "--both-bridges"], (66, 67)),
                                 (["--rolling", "--method", "lines", "--modes", "67", "68",
                                   "--lines4", "--both-bridges", "--coverage"], (67, 68)),
                                 (["--rolling", "--method", "lines", "--modes", "68", "69",
                                   "--lines4", "--both-bridges", "--coverage"], (68, 69)),
                                 (["--rolling", "--method", "lines", "--modes", "69", "70",
                                   "--lines4", "--both-bridges", "--coverage"], (69, 70)),
                                 (["--rolling", "--method", "lines", "--modes", "70", "71",
                                   "--lines4", "--both-bridges", "--coverage"], (70, 71))]:
                with mock.patch("sys.argv", ["stack_check", "live", "producer", *args]):
                    z.main()
                self.assertEqual(run.call_args.kwargs["modes"], expect)
                self.assertEqual(run.call_args.kwargs["lines2"], "--lines2" in args)
                self.assertEqual(run.call_args.kwargs["lines3"], "--lines3" in args)
                self.assertEqual(run.call_args.kwargs["lines4"], "--lines4" in args)
                self.assertEqual(run.call_args.kwargs["both_bridges"], "--both-bridges" in args)
                self.assertEqual(run.call_args.kwargs["coverage"], "--coverage" in args)
            with mock.patch("sys.stderr"):
                for pair in [("61", "61"), ("60", "49"), ("61", "72")]:
                    with mock.patch("sys.argv", ["stack_check", "live", "producer", "--modes", *pair]), \
                            self.assertRaises(SystemExit):
                        z.main()
            self.assertEqual(run.call_count, 12)
            self.assertEqual(run.call_args.kwargs["roll"], z.ROLLING[0][3])

    def test_cable_at_a_changed_pixel_has_partial_coverage(self):
        z = self.check
        turn, degrees, roll = (90, 212), -28, -8.2
        args = (turn, degrees, roll, True, 6, 130, 781)
        self.assertEqual(round(z.dense_pixel(*args, samples=2)), 168)
        self.assertAlmostEqual(z.dense_pixel(*args), 156.18, delta=.12)
        self.assertAlmostEqual(z.dense_pixel(*args), z.dense_pixel(*args, samples=128), delta=.12)

    def test_single_case_matches_the_full_sequence(self):
        z = self.check
        args = ["stack_check", "live", "producer", "--rolling"]
        with mock.patch.object(z, "compare", return_value={}) as run, mock.patch("builtins.print"):
            with mock.patch("sys.argv", [*args, "--all"]):
                z.main()
            self.assertEqual(run.call_count, len(z.ROLLING))
            expected = run.call_args_list[22]
            run.reset_mock()
            with mock.patch("sys.argv", [*args, "--case", "22"]):
                z.main()
            self.assertEqual(run.call_args_list, [expected])
            for invalid in [["-1"], [str(len(z.ROLLING))], ["0", "--all"]]:
                with mock.patch("sys.argv", [*args, "--case", *invalid]), mock.patch("sys.stderr"):
                    with self.assertRaises(SystemExit):
                        z.main()
            self.assertEqual(run.call_count, 1)

    def test_select_individual_turns_for_later_producers(self):
        z = self.check
        argv = ["stack_check", "live", "producer", "--method", "lines", "--both-bridges",
                "--modes", "63", "64", "--lines4", "--coverage", "--regions"]
        with mock.patch.object(z, "compare", return_value={}) as run, mock.patch("builtins.print"):
            with mock.patch("sys.argv", argv + ["--rolling", "--case", "22"]):
                z.main()
            run.assert_called_once()
            self.assertEqual(run.call_args.args[2], z.ROLLING[22][:2])
            self.assertEqual(run.call_args.kwargs["degrees"], z.ROLLING[22][2])
            self.assertEqual(run.call_args.kwargs["roll"], z.ROLLING[22][3])
            self.assertEqual(run.call_args.kwargs["modes"], (63, 64))
            for name in ("both_bridges", "lines4", "coverage", "regions"):
                self.assertTrue(run.call_args.kwargs[name])
            run.reset_mock()
            with mock.patch("sys.stderr"):
                for opts in [["--case", "22"], ["--rolling", "--all", "--case", "0"],
                             ["--rolling", "--case", "-1"], ["--rolling", "--case", str(len(z.ROLLING))]]:
                    with mock.patch("sys.argv", argv + opts), self.assertRaises(SystemExit):
                        z.main()
            run.assert_not_called()
            with mock.patch("sys.argv", argv + ["--diagonal", "--all"]):
                z.main()
            self.assertEqual([r.args[2] for r in run.call_args_list], [v[:2] for v in z.DIAGONAL])

    def test_field_scoring_uses_visible_cells_and_skips_camera_headers(self):
        z = self.check
        turn = (290, 45)
        truth, valid = z.expected_motion(turn, 38, pitch=4)
        self.assertEqual(truth.shape, (180, 320, 2))
        self.assertTrue(0 < valid.sum() < valid.size)
        data = np.zeros((z.COUNT - 1, 16 + valid.size * 4), "<f4")
        data[:, :16] = 91
        field = data[:, 16:].reshape(z.COUNT - 1, 180, 320, 4)
        field[..., :2] = truth
        field[:, ~valid, :2] = -1000
        y, x = np.argwhere(valid)[0]
        field[0, y, x, 0] += 3
        result = z.field_error(data.tobytes(), turn, 38)
        self.assertEqual(result["samples"], (z.COUNT - 1) * valid.sum())
        self.assertEqual(result["total"], (z.COUNT - 1) * valid.size)
        self.assertEqual(result["over2"], 1)
        self.assertLess(result["p95"], .001)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            z.field_error(data.tobytes()[:-4], turn, 38)
        field[0, y, x, 0] = np.nan
        with self.assertRaisesRegex(ValueError, "nonfinite"):
            z.field_error(data.tobytes(), turn, 38)

    def test_advection_uses_subpixel_sampling_and_clamps_at_last_center(self):
        z = self.check
        field = np.array([[[0, 1], [1, 2]], [[4, 8], [5, 9]]], dtype="f")
        xy = np.array([[2, 2], [3, 4], [6, 6], [.5, 7.5], [6.5, .75]])
        np.testing.assert_array_equal(z.advect(field, xy) - xy,
                                      [[0, 1], [2.25, 4.75], [5, 9], [4, 8], [1, 2]])

    def test_three_step_access_uses_camera_projection_and_stops_on_first_exit(self):
        z = self.check
        sites = 180*320
        total = (z.COUNT-3)*sites
        turn = (0, 720)
        data = np.zeros((z.COUNT-1, 16 + sites*4), "<f4")
        field = data[:, 16:].reshape(-1, 180, 320, 4)
        data[:, :16] = 1000
        self.assertEqual(z.field_error(data.tobytes(), turn, 0)["over2"], 0)
        info = z.history_coverage(data.tobytes(), turn, 0)
        self.assertEqual(info["counts"][3][3], total)
        self.assertEqual(info["shared_full"], total)
        self.assertEqual(info["p95"], 0)
        # A quarter-turn loses the side columns immediately. They would
        # re-enter after two steps. Neither path can use the missing frame.
        core = (z.COUNT-3)*180**2
        for sign in (-1, 1):
            field.fill(0)
            info = z.history_coverage(data.tobytes(), turn, 0, roll=90*sign)
            self.assertEqual(info["false_full"], total-core)
            self.assertEqual(info["over2"], core)
            y, x = np.mgrid[-358:360:4, -638:640:4]
            field[..., 0] = -sign*y - x
            field[..., 1] = sign*x - y
            info = z.history_coverage(data.tobytes(), turn, 0, roll=90*sign)
            self.assertEqual(info["counts"][0][0], total-core)
            self.assertEqual(info["shared_full"], core)
            self.assertEqual(info["false_full"] + info["lost_full"] + info["over2"], 0)
            self.assertLess(info["p95"], 1e-8)
            # Leaving out-of-view sites stationary cannot change the
            # one-step visible error, but invents three predecessors.
            field[:, abs(x) > 360, :2] = 0
            self.assertEqual(z.field_error(data.tobytes(), turn, 0, roll=90*sign)["over2"], 0)
            false = z.history_coverage(data.tobytes(), turn, 0, roll=90*sign)
            self.assertEqual(false["false_full"], total-core)
            self.assertEqual(false["shared_full"], core)
            self.assertEqual(false["over2"], 0)

    def test_coverage_walks_backwards_and_handles_no_shared_endpoints(self):
        z = self.check
        sites = 180*320
        data = np.zeros((z.COUNT-1, 16 + sites*4), "<f4")
        field = data[:, 16:].reshape(-1, 180, 320, 4)
        field[[0, -1], ..., 0] = 1280
        info = z.history_coverage(data.tobytes(), (0, 720), 0)
        self.assertEqual(info["counts"][3], [sites, 0, sites, 2*sites])
        field.fill(0)
        field[2, ..., 0] = 1280
        field[3, ..., 0] = -1280
        info = z.history_coverage(data.tobytes(), (0, 720), 0)
        self.assertEqual(info["counts"][3], [2*sites, sites, sites, 0])
        self.assertEqual(info["lost_full"], 4*sites)
        self.assertIsNone(info["p95"])
        self.assertEqual(info["over2"], 0)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            z.history_coverage(data.tobytes()[:-4], (0, 720), 0)
        field[1, 2, 3, 0] = np.inf
        with self.assertRaisesRegex(ValueError, "nonfinite"):
            z.history_coverage(data.tobytes(), (0, 720), 0)

    def test_regions_follow_output_centers_before_sampling_limits(self):
        z = self.check
        # Project into the previous frame analytically on the horizontal axis.
        turn = (406, 45)
        depth = z.output_history(turn, 0, 0)
        self.assertEqual(depth.shape, (1080, 1920))
        focal, yaw = z.geometry(*turn)
        x = (np.arange(1920) + .5) * (2 / 3) - 640
        a = np.arctan(x / focal)
        want = sum((a + k*yaw <= np.arctan(639.5 / focal)) for k in (1, 2, 3))
        np.testing.assert_array_equal(depth[540], want)
        self.assertEqual(set(np.unique(depth[540])), {0, 1, 2, 3})
        self.assertTrue((depth[:60] <= depth[540]).all())

    def test_regions_conserve_error_and_cap_startup(self):
        z = self.check
        depth = np.array([[0, 1], [2, 3]], dtype="u1")
        error = np.zeros((5, 2, 2, 3), "f")
        error[:, 0, 1] = [-16, 1, 0]
        error[:, 1, 0] = [17, -20, 9]
        error[:, 1, 1] = [-100, 10, 0]
        rows = z.region_errors(error, depth)
        self.assertEqual([r["pixels"] for r in rows],
                         [[4, 0, 0, 0], [1, 3, 0, 0], [1, 1, 2, 0], [1]*4, [1]*4])
        self.assertEqual(rows[2]["over16"], [0, 0, 2, 0])
        self.assertEqual(rows[-1]["rgb_sse"], [0, 257, 770, 10100])
        for row, e in zip(rows, error):
            self.assertEqual(sum(row["rgb_sse"]), float((e*e).sum()))
            self.assertEqual(sum(row["over16"]), 2)
        with self.assertRaisesRegex(ValueError, "grid"):
            z.region_errors(error[:, :1], depth)
        with self.assertRaisesRegex(ValueError, "prior views"):
            z.region_errors(error, depth+1)

    def test_regions_keep_warm_average_and_use_same_masks_on_both_sides_of_reset(self):
        z = self.check
        raw = np.zeros((z.COUNT, 1, 2, 4), dtype="u1")
        labels = np.array([[1, 3]], dtype="u1")
        frames = raw.copy()
        frames[:] = np.arange(1, z.COUNT+1)[:, None, None, None]
        reset = bytearray((z.COUNT-1)*z.RECORD)
        reset[2*z.RECORD+16] = 4

        def export(cmd, **kwargs):
            return mock.Mock(stdout=bytes(reset) if cmd[-1] == "62" else bytes(len(reset)))

        with mock.patch.object(z.subprocess, "run", export), mock.patch.object(z, "replay", return_value=frames), \
                mock.patch.object(z, "render", side_effect=[raw, raw[..., :1]]*2), \
                mock.patch.object(z, "output_history", return_value=labels) as geometry:
            args = dict(method="lines", modes=(62, 63), both_bridges=True, lines4=True)
            plain = z.compare("live", ["producer"], (36, 205), **args)
            marked = z.compare("live", ["producer"], (36, 205), regions=True, **args)
        geometry.assert_called_once_with((36, 205), 0, 0)
        self.assertEqual(plain, {k: v for k, v in marked.items() if not k.endswith("_regions")})
        rows = marked["lines4_bridge_regions"]
        self.assertEqual(rows, marked["lines4_bridge_old_regions"])
        self.assertEqual(rows[3]["pixels"], [0, 1, 0, 1])
        self.assertEqual(rows[-1]["rgb_sse"], [0, 147, 0, 147])
        self.assertAlmostEqual(marked["lines4_bridge"], np.mean(20*np.log10(255 / np.arange(5, 8))))

    def test_sweeps_compose_in_replay_order_and_keep_the_middle_pose(self):
        z = self.check
        with self.assertRaises(ValueError):
            z.CameraPath(0, [(5, 0, 0)]*6)
        with self.assertRaises(ValueError):
            z.CameraPath(480, [(5, 0, 7)])
        paths = list(z.changing_turns())
        self.assertEqual(len(paths), 24)
        path = paths[15]
        np.testing.assert_allclose(path.views[3], np.eye(3), atol=1e-14)
        self.assertTrue(any(not np.allclose(a @ b, b @ a)
                            for a, b in zip(path.rotations, path.rotations[1:])))
        for i, step in enumerate(path.rotations):
            np.testing.assert_allclose(path.views[i].T @ path.views[i+1], step, atol=1e-14)
        positions = []

        def sample(focal, angle, cables, reference, *, degrees, pose):
            self.assertEqual(focal, path.focal)
            positions.append(pose)
            return np.zeros((1, 1), "u1")

        with mock.patch.object(z, "image", sample):
            z.render(path, True)
        np.testing.assert_allclose(positions, path.views, atol=1e-7)
        self.assertAlmostEqual(z.dense_pixel(path, 0, 0, True, 3, 530, 441),
                               z.dense_pixel((0, path.focal), 0, 0, True, 3, 530, 441), places=5)

    def test_changing_motion_compares_the_correct_pair_after_missing_guides(self):
        z = self.check
        path = list(z.changing_turns())[19]
        records = np.zeros((z.COUNT-1, z.RECORD), "u1")
        vectors = records.view("<i2")[:, 16:].reshape(z.COUNT-1, 23, 40, 4)
        grid = np.zeros((z.COUNT-1, 16 + 180*320*4), "<f4")
        actual = grid[:, 16:].reshape(z.COUNT-1, 180, 320, 4)
        sites = 0
        for i in range(z.COUNT-1):
            field, _ = z.expected_motion(path, 0, pitch=4, pair=i)
            actual[i, ..., :2] = field
            if i not in (1, 3, 4):
                continue
            guide, valid = z.expected_motion(path, 0, pitch=32, pair=i)
            sites += int(valid.sum())
            records[i, 16] = 1
            vectors[i, valid, 2:] = np.rint(16*guide[valid]).astype("<i2")
        result = z.camera_error(records.tobytes(), path, 0)
        self.assertEqual(result["guided"], 3)
        self.assertEqual(result["samples"], sites)
        self.assertLess(result["p95"], .045)
        records[:, 16] = 0
        self.assertIsNone(z.camera_error(records.tobytes(), path, 0)["p95"])
        self.assertLess(z.field_error(grid.tobytes(), path, 0)["p95"], .0001)
        self.assertGreater(z.field_error(grid[::-1].tobytes(), path, 0)["over2"], 10000)

    def test_reversal_cannot_restore_visibility_across_an_earlier_exit(self):
        z = self.check
        path = z.CameraPath(640, [(200, 0, 0), (-200, 0, 0)]*3)
        starts = np.array([[48., 360.], [640., 360.], [1232., 360.]])
        labels = []
        for end in range(z.COUNT):
            visible, ideal = z.visible_history(starts, path, 0, 0, end=end)
            labels.append(visible)
            if end == 2:
                np.testing.assert_allclose(ideal, starts, atol=1e-9)
        # At frame 2 the left point first exits and then re-enters, so
        # it has no usable history. The right point stayed inside both
        # preceding views and can use both of them.
        expected = [[0, 0, 0], [1, 1, 0], [0, 2, 2], [3, 3, 0], [0, 3, 3], [3, 3, 0], [0, 3, 3]]
        np.testing.assert_array_equal(labels, expected)
        errors = np.ones((z.COUNT, 1, 3, 3), "f")
        errors[:, 0, 0] = 24.
        buckets = z.region_errors(errors, np.array(labels, "u1")[:, None])
        for frame, row in enumerate(buckets):
            self.assertEqual(row["over16"][expected[frame][0]], 1)
            self.assertEqual(sum(row["rgb_sse"]), 3*24**2+6)
        grid = np.zeros((z.COUNT-1, 16+180*320*4), "<f4")
        counts = z.history_coverage(grid.tobytes(), path, 0)
        self.assertEqual(counts["total"], 4*180*320)
        self.assertGreater(counts["false_full"], 10000)
        self.assertEqual(counts["lost_full"], 0)

    def test_cli_changing_case_checks_the_full_history_from_frame_zero(self):
        z = self.check
        argv = ["stack_check", "live", "producer", "--changing", "--case", "7", "--smooth"]
        with mock.patch.object(z, "compare", return_value={}) as run, mock.patch("builtins.print"), \
                mock.patch("sys.argv", argv):
            z.main()
        path = run.call_args.args[2]
        self.assertIsInstance(path, z.CameraPath)
        self.assertEqual(run.call_args.kwargs["modes"], (63, 64))
        self.assertEqual(path.focal, 936)
        self.assertGreater(path.steps[2][0], 0)
        self.assertLess(path.steps[3][0], 0)
        frames = np.zeros((z.COUNT, 1, 1, 4), "u1")
        ref = np.arange(1, z.COUNT+1, dtype="u1").reshape(-1, 1, 1, 1)
        with mock.patch.object(z.subprocess, "run", return_value=mock.Mock(stdout=bytes(6*z.RECORD))), \
                mock.patch.object(z, "render", side_effect=[frames, ref]), \
                mock.patch.object(z, "replay", return_value=frames):
            scores = z.compare("live", ["producer"], path, modes=(63, 64), cables=False)
        self.assertEqual(scores["steps"], path.steps)
        self.assertEqual(scores["frame_mse"]["independent"], [1, 4, 9, 16, 25, 36, 49])
        self.assertAlmostEqual(scores["independent"], np.mean(20*np.log10(255 / np.arange(5, 8))))

    def test_reference_stays_outside_the_replay(self):
        z = self.check
        raw = b"rgb data"
        hints = b"paired checksums"

        def fake(cmd, **kwargs):
            self.assertEqual(cmd[1], "--sr-lab")
            folder = Path(cmd[2])
            self.assertEqual({p.name for p in folder.iterdir()}, {"input.rgba", "motion.bin"})
            self.assertEqual((folder/"input.rgba").read_bytes(), raw)
            self.assertEqual((folder/"motion.bin").read_bytes(), hints)
            self.assertEqual(cmd[3:], ["720", "pivot2-checked", "ZeroSR15.z15"])
            (folder / cmd[4]).mkdir()
            (folder / cmd[4] / "ZeroSR15.rgba").write_bytes(b"short")
            return mock.Mock(returncode=0)

        with mock.patch.object(z.subprocess, "run", fake), self.assertRaises(ValueError):
            z.replay(Path("unused"), raw, hints, "pivot2-checked")


if __name__ == "__main__":
    unittest.main()
