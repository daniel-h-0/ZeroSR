"""Offline checks for the optional ZeroSR Vulkan build. No Vulkan runtime needed."""

import importlib.util
import io
import struct
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:
    np = None

SRC = Path(__file__).resolve().parents[2]


def spirv(*body):
    return struct.pack(f"<{5 + len(body)}I", 0x07230203, 0x10300, 0, 50, 0, *body)


# Minimal OpEntryPoint GLCompute %3 "main". The label occupies two words
# including its NUL terminator. These fixtures exercise reflection only.
ENTRY = (5 << 16 | 15, 5, 3, int.from_bytes(b"main", "little"), 0)


def decorate(target, kind, value):
    return (4 << 16 | 71, target, kind, value)


class ShaderBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("zerosr_make", SRC / "vulkan/make.py")
        cls.make = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.make)

    def test_subset_has_no_oracle_and_guards_partial_workgroups(self):
        text = self.make.source(SRC)
        for name in ["Gray", "Shrink", "Flow", "WideFlow", "Median", "HistoryGradient", "HistoryRefine"]:
            body = text.split("void " + name + "(", 1)[1].split("\n}", 1)[0]
            self.assertIn("id.x>=w_ || id.y>=h_", body)
        for name in ["HistoryConsensus", "HistoryResolve", "HistoryFinish", "HistoryContour", "FoldY", "DirectY", "Cell"]:
            self.assertEqual(text.count("void " + name + "("), 1)
        self.assertIn('#include "resolve_weights.hlsl"', text)
        self.assertNotIn("void Render(", text)
        self.assertNotIn("void HistorySamples(", text)
        self.assertNotIn("Texture2D<float4> truth", text)
        for name in ["Pack8", "Direct8", "DirectY20"]:
            self.assertEqual(text.count("void " + name + "("), 1)
        self.assertIn("packedLuma : register(u7)", text)
        self.assertIn("corrections : register(t18)", text)

    def test_lines_uses_only_the_inference_shader_and_estimated_camera(self):
        text = self.make.source(SRC)
        self.assertIn('#include "lines.hlsl"', text)
        self.assertIn("Texture2D<float4> indexRef : register(t15)", text)
        self.assertNotIn("TurnSamples", text)
        self.assertNotIn("matched_turns", text)
        self.assertNotIn("matched_lab", text)
        body = (SRC / "shaders/lines.hlsl").read_text(encoding="utf-8")
        self.assertIn('#include "line_weights.hlsl"', body)
        self.assertNotIn("Texture2D", body)
        self.assertNotIn("register(", body)

    def test_lines_reuses_search_and_reads_both_inputs_during_resolve(self):
        manifest = [
            "P2HistoryConsensus HistoryConsensus 1 2 5 11 33 36",
            "LineHistoryConsensus HistoryConsensus 1 2 5 11 33 36",
            "R2HistoryResolve HistoryResolve 0 4 11 32",
            "R2HistoryResolve16 HistoryResolve 0 4 11 32",
            "LineHistoryResolve HistoryResolve 0 3 4 11 15 32",
            "LineHistoryResolve16 HistoryResolve 0 3 4 11 15 32",
            "HistoryGradient HistoryGradient 1 5 24 36 48",
            "LineHistoryGradient HistoryGradient 1 4 5 24 36 48",
            "HistoryRefine HistoryRefine 3 6 7 10 24 36 48 49",
            "LineHistoryRefine HistoryRefine 3 6 7 10 24 36 48 49",
            "LineHistoryBridge HistoryBridge 6 7 10 33 48",
            "P2HistoryCamera HistoryCamera 11 24 36 49",
            "Line2HistoryCamera HistoryCamera 11 24 36 49",
            "Line2HistoryConsensus HistoryConsensus 1 2 5 11 33 36",
            "Line2HistoryResolve HistoryResolve 0 3 4 11 15 32",
            "Line2HistoryResolve16 HistoryResolve 0 3 4 11 15 32",
            "Line3HistoryCamera HistoryCamera 6 7 11 24 36 48 49",
            "Line3HistoryConsensus HistoryConsensus 1 2 5 11 33 36",
            "Line3HistoryResolve HistoryResolve 0 3 4 11 15 32",
            "Line3HistoryResolve16 HistoryResolve 0 3 4 11 15 32",
            "Line3PackedHistoryResolve16 HistoryResolve 0 3 4 11 15 32",
            "LineHistoryContour HistoryContour 4 10 32",
            "Line4HistoryConsensus HistoryConsensus 1 2 5 11 33 36",
            "Line4HistoryResolve HistoryResolve 0 3 4 11 15 32",
            "Line4HistoryResolve16 HistoryResolve 0 3 4 11 15 32",
            "Line4PackedHistoryResolve16 HistoryResolve 0 3 4 11 15 32",
            "Line4HistoryContour HistoryContour 4 10 32",
            "Line4HistoryCamera HistoryCamera 6 7 11 24 36 48 49",
        ]
        check = self.make.check_history_layout
        check(manifest)
        for index, binding in ((1, " 11"), (4, " 3 "), (4, " 15 "), (4, " 11 "), (5, " 15 "),
                               (7, " 4 "), (9, " 3 "), (10, " 10 "), (10, " 33 "),
                               (12, " 11 "), (13, " 5 "), (14, " 15 "), (15, " 3 "),
                               (16, " 6 "), (16, " 7 "), (16, " 48 "), (17, " 5 "), (18, " 15 "), (19, " 3 "),
                               (20, " 4 "), (22, " 5 "), (23, " 3 "), (24, " 3 "), (25, " 3 "), (26, " 10 "),
                               (27, " 6 "), (27, " 7 "), (27, " 48 "), (27, " 36 ")):
            with self.subTest(index=index, binding=binding), self.assertRaises(ValueError):
                check(manifest[:index] + [s.replace(binding, " ") for s in manifest[index:]])

    def test_half_controller_only_narrows_generated_networks(self):
        source = self.make.source(SRC)
        half = self.make.half_controller(SRC, source)
        self.assertEqual(source, self.make.source(SRC))
        for kind, name, width in (("phase", "phase", 2), ("matched", "match", 3), ("line", "line", 4)):
            self.assertNotIn(f'#include "{kind}_weights.hlsl"', half)
            self.assertIn(f"half{width} {name}Weights(half4 ", half)
            header = (SRC / f"shaders/{kind}_weights.hlsl").read_text(encoding="utf-8").strip()
            start = half.index(f"half{width} {name}Weights(")
            end = half.index("\n}", start) + 2
            restored = half[start:end].replace("half(0)", "0").replace("half", "float")
            self.assertEqual(restored, header[header.index(f"float{width} {name}Weights("):])
        self.assertNotIn('#include "recurrent_weights.hlsl"', half)
        self.assertIn("half4 finishProjection(", half)
        self.assertIn("saturate(half(0.2) * ", half)
        self.assertEqual(half.count("void project"), 21)
        self.assertIn("float3 recurrentModel(", half)
        self.assertIn("float3 recoverChroma(", half)
        self.assertIn("float4 motionWeights(", half)
        self.assertIn("float4 turnWeights(", half)
        self.assertIn("Texture2D<float4> indexRef", half)
        with self.assertRaises(ValueError):
            self.make.half_controller(SRC, source.replace('#include "phase_weights.hlsl"', ""))

    def reflect(self, raw, *, require_half=False):
        return self.make.bindings(raw, name="fixture", entry="main", require_half=require_half)

    def test_half_capability_must_match_the_shader_variant(self):
        for capability in (1, 9):  # Shader and Float16
            raw = spirv(2 << 16 | 17, capability, *ENTRY, *decorate(1, 33, 9))
            self.assertEqual(self.reflect(raw, require_half=capability == 9), "9")
            with self.assertRaisesRegex(ValueError, "Float16"):
                self.reflect(raw, require_half=capability != 9)

    def test_binding_list_uses_only_binding_decorations(self):
        # Include unrelated decorations and an instruction with Binding's value.
        code = spirv(
            2 << 16 | 17,
            33,
            *ENTRY,
            *decorate(9, 34, 0),
            *decorate(9, 33, 38),
            *decorate(12, 33, 0),
            *decorate(15, 6, 16),
            *decorate(13, 33, 24),
        )
        self.assertEqual(self.reflect(code), "0 24 38")

    def test_exactly_one_matching_compute_entry_is_required(self):
        binding = decorate(9, 33, 24)
        for entries in ((), (*ENTRY, *ENTRY), (ENTRY[0], 4, *ENTRY[2:]),
                        (*ENTRY[:3], int.from_bytes(b"test", "little"), 0)):
            with self.subTest(entries=entries), self.assertRaisesRegex(ValueError, "compute entry point"):
                self.reflect(spirv(*entries, *binding))

    def test_short_entries_count_and_names_end_inside_the_instruction(self):
        binding = decorate(9, 33, 24)
        short = (4 << 16 | 15, 5, 4, int.from_bytes(b"run\0", "little"))
        self.assertEqual(self.make.bindings(spirv(*short, *binding), name="short",
                                           entry="run", require_half=False), "24")
        with self.assertRaisesRegex(ValueError, "compute entry point"):
            self.reflect(spirv(*ENTRY, *short, *binding))
        with self.assertRaisesRegex(ValueError, "OpEntryPoint"):
            self.reflect(spirv(*ENTRY, 3 << 16 | 15, 5, 4, *binding))
        # A name ending exactly at a word boundary still needs a NUL.
        unterminated = (5 << 16 | 15, 5, 4, ENTRY[3], ENTRY[3])
        with self.assertRaisesRegex(ValueError, "OpEntryPoint"):
            self.make.bindings(spirv(*unterminated, *binding), name="bad",
                               entry="mainmain", require_half=False)

    def test_malformed_or_ambiguous_modules_fail_before_packaging(self):
        first = (*ENTRY, *decorate(9, 33, 24))
        for code in [
            b"x",
            bytes(24),
            spirv(*ENTRY),
            spirv(*ENTRY, 0),
            spirv(*first)[:-4],
            spirv(*first) + b"x",
            spirv(*first, *decorate(10, 33, 24)),
            spirv(*first, *decorate(9, 34, 1)),
            spirv(*first, 2 << 16 | 71, 2),
            spirv(*first, 3 << 16 | 71, 2, 33),
        ]:
            with self.subTest(length=len(code)), self.assertRaises(ValueError):
                self.reflect(code)


@unittest.skipIf(np is None, "needs NumPy")
class RollReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("zerosr_verify", SRC / "vulkan/verify.py")
        cls.suite = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.suite)

    def test_sliding_marks_have_separate_motion_during_turn(self):
        suite = self.suite
        height = 540
        video, (y, x), step = suite.sliding_ticks(height)
        self.assertEqual(step, 3)
        np.testing.assert_array_equal(x[1:], x[:-1] - step)
        self.assertTrue(np.all(video[..., 3] == 255))
        for frame, cols in zip(video, x):
            self.assertTrue(np.all(frame[y, cols, :3] == (244, 230, 205)))

        data = np.zeros((4, 16 + 240 * 135 * 4), "<f4")
        data[:, 14] = 1
        data[:, 16::4] = step
        data[:, 19::4] = step**2

        def call(mode, precision, diagnostic):
            self.assertEqual((mode, precision, diagnostic), ("lines4", "16", "field"))
            return data

        with tempfile.TemporaryDirectory() as temp:
            suite.slide_guard(call, Path(temp), height)
            data[:, 16::4] *= -1
            with self.assertRaisesRegex(AssertionError, "local displacement"):
                suite.slide_guard(call, Path(temp), height)
            data[:, 14] = .25
            with self.assertRaisesRegex(AssertionError, "turn behind"):
                suite.slide_guard(call, Path(temp), height)

    def test_backward_field_obeys_the_input_grid_and_rotation_direction(self):
        suite = self.suite
        # Construct exact backward flow by rotating complex coordinates.
        height = 36
        y, x = np.mgrid[2:36:4, 2:64:4]
        z = (x-32 + 1j*(y-18)).ravel()
        angle = np.diff(np.deg2rad(suite.ROLL_ANGLES))
        pos = np.exp(1j*angle[:, None]) * z
        displacement = pos - z
        rows = np.zeros((len(angle), 16 + 4*z.size), "d")
        rows[:, 16::4] = displacement.real
        rows[:, 17::4] = displacement.imag
        # Include deliberately bad predictions outside the overlap.
        rows[:, 16::4][np.abs(pos.real) > 32] = 100.
        self.assertLess(suite.roll_errors(rows, height).max(), 1e-10)
        rows[:, 16:] *= -1
        self.assertGreater(suite.roll_errors(rows, height).min(), 1.)
        with self.assertRaises(ValueError):
            suite.roll_errors(rows[:-1], height)

    def test_diagnostic_layout_checks_pair_count_finite_values_and_motion(self):
        height = 540
        rows = np.zeros((2, 16+4*240*135), "<f4")
        rows[0, :16] = np.arange(16)
        rows[1, 16:20] = (3, -4, .1, 25)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "output"
            read = self.suite.read_diagnostic
            rows[:, :16].tofile(path)
            np.testing.assert_array_equal(read(path, "camera", height, 3), rows[:, :16])
            rows.tofile(path)
            np.testing.assert_array_equal(read(path, "field", height, 3), rows)
            for h, frames in ((720, 3), (height, 1), (height, 4)):
                with self.assertRaisesRegex(AssertionError, "length"):
                    read(path, "field", h, frames)
            with path.open("ab") as f:
                f.write(b"x")
            with self.assertRaisesRegex(AssertionError, "length"):
                read(path, "field", height, 3)
            rows[1, 19] = 5
            rows.tofile(path)
            with self.assertRaisesRegex(AssertionError, "squared"):
                read(path, "field", height, 3)
            rows[0, 5] = np.nan
            rows.tofile(path)
            with self.assertRaisesRegex(AssertionError, "nonfinite"):
                read(path, "field", height, 3)

    def test_center_pose_is_a_real_sample_and_all_frames_are_opaque(self):
        frames = self.suite.roll_frames(45)
        self.assertEqual(frames.shape, (7, 45, 80, 4))
        self.assertTrue(np.all(frames[..., 3] == 255))
        self.assertEqual(len({frame.tobytes() for frame in frames}), 7)
        # A factor-three output grid shares the input pixel centers.
        inputs = self.suite.roll_frames(360)
        reference = self.suite.roll_frames(360, reference=True)
        np.testing.assert_array_equal(inputs, reference[:, 1::3, 1::3])

    def exercise(self, fault):
        from unittest import mock

        suite = self.suite
        raw = suite.roll_frames(18)
        truth = np.full_like(raw, 17)
        sequence = np.concatenate((raw, raw[[-1, -1]]))
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)

            def render(mode, precision):
                self.assertEqual((work / "input.rgba").read_bytes(), sequence.tobytes())
                result = sequence.copy()
                if mode == "lines4":
                    # Changing only frames after the fast start should fail.
                    result[3:, ..., 0] ^= 1
                    if fault != "inert":
                        result[2, ..., 0] ^= 1
                    if fault == "hold":
                        result[-1, ..., 0] ^= 1
                    if fault == "startup":
                        result[0, ..., 0] ^= 1
                    if fault == "submit" and precision == "wall-16":
                        result[2, ..., 1] ^= 1
                return result

            with mock.patch.object(suite, "roll_frames", side_effect=[raw, truth]) as frames, \
                    mock.patch("builtins.print") as log:
                suite.roll_guard(render, work, 18)
                self.assertEqual(frames.call_args_list, [mock.call(18), mock.call(18, reference=True)])
                self.assertEqual(len(log.call_args_list), 2)
                for entry in log.call_args_list:
                    self.assertEqual(len(entry.args[-1]), len(raw) - 1)

    def test_checks_start_and_end_in_both_submission_modes(self):
        self.exercise(None)
        for fault, message in (("inert", "lost history"), ("hold", "drifted"),
                               ("startup", "startup"), ("submit", "submission")):
            with self.subTest(fault=fault), self.assertRaisesRegex(AssertionError, message):
                self.exercise(fault)




if __name__ == "__main__":
    unittest.main()
