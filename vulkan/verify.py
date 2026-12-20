"""Compare the Vulkan core against NumPy and exercise resets and pair identity."""

import argparse
import itertools
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np


def fnv(frame):
    value = 2166136261
    for c in frame.tobytes():
        value = ((value ^ c) * 16777619) & 0xFFFFFFFF
    return value


def records(frames, resets):
    sums = [fnv(x) for x in frames]
    return b"".join(
        struct.pack("<8I", 0x314D535A, 1280, 720, i, 4 if i in resets else 2, a, b, 0)
        + bytes(40 * 23 * 8)
        for i, (a, b) in enumerate(itertools.pairwise(sums), 1)
    )


def scroll_guard(call, tmp, seed, test_half=False):
    # A full integer camera scroll supplies no new sampling phases. A
    # half-texel shift and exact repeats exercise the two opposite branches.
    tex = seed.astype("u2")
    clean = (tex + np.roll(tex, 1, axis=0) + np.roll(tex, 1, axis=1) + np.roll(tex, (1, 1), axis=(0, 1))) // 4
    half = (clean + np.roll(clean, 1, axis=1)) // 2
    shifted = np.roll(clean, 2, axis=1)
    np.stack([clean, half, clean, shifted, shifted]).astype("u1").tofile(tmp / "input.rgba")
    spatial = call("spatial", "16")
    neutral = call("resolve2", "16")
    detail = call("resolve2+", "16")
    if not np.array_equal(neutral[0], spatial[0]):
        raise AssertionError("Resolve 2 initial frame contains history")
    if not np.array_equal(neutral[3:], spatial[3:]) or not np.array_equal(detail[3:], spatial[3:]):
        raise AssertionError("integer scroll should hold the unfiltered spatial output")
    if np.array_equal(spatial[1], neutral[1]) or np.array_equal(neutral[1], detail[1]):
        raise AssertionError("fractional motion lost history or Detail")
    if np.array_equal(call("contour+", "16")[1], detail[1]):
        raise AssertionError("Resolve 2 inactive at fractional motion")
    for mode in ("pivot+", "pivot2+", "lines+"):
        pivot = call(mode, "16")
        if not np.array_equal(pivot[3:], spatial[3:]) or np.array_equal(pivot[1], spatial[1]):
            raise AssertionError(mode + " changed integer scroll or lost fractional reconstruction")
    if test_half:
        line = call("lines+", "16", half=True)
        if not np.array_equal(line[3:], spatial[3:]) or np.array_equal(line[1], spatial[1]):
            raise AssertionError("half controller lost scroll protection or fractional reconstruction")
    print(seed.shape[0], "integer and fractional scroll checks passed.")


def yaw_frames(height, ambiguous=False, *, focal_ratio=.91, step=.0085, skyline=False):
    """A reproducible perspective turn. The runtime receives only the rendered RGB."""
    width = height * 16 // 9
    y, x = np.ogrid[:height, :width]
    x, y = x + .5 - width / 2, y + .5 - height / 2
    focal = focal_ratio * height
    result = np.empty((5, height, width, 4), np.uint8)
    for i, rgb in enumerate(result):
        a = (i - 2) * step
        depth = focal * np.cos(a) - x * np.sin(a)
        u = (x * np.cos(a) + focal * np.sin(a)) * focal / depth
        v = y * focal / depth
        if ambiguous:
            signal = 124 + 36 * np.cos(.12 * u + .05 * v) + 31 * np.sin(.22 * v - .27 * u)
            signal += 22 * np.sin(.73 * u + .23 * v) + 21 * np.cos(.31 * u - .66 * v)
            signal += 14 * np.sin(3.5 * u + .4 * v)
        else:
            signal = 124 + 20 * np.cos(.017 * u + .024 * v) + 19 * np.cos(.032 * u - .013 * v)
            signal += 17 * np.sin(.063 * u + .071 * v) + 15 * np.sin(.104 * u - .045 * v)
            signal += 12 * np.cos(.12 * u + .31 * v) + 12 * np.sin(.26 * v - .27 * u)
            signal += 10 * np.sin(.73 * u + .23 * v) + 10 * np.cos(.31 * u - .66 * v)
            if skyline:
                # Sharp details, featureless sky and diagonal cables challenge
                # the initial polynomial on a fast turn. Keep one view of a
                # fixed surface, with no frame-dependent pattern or jitter.
                signal += 13*np.cos(1.11*u - .47*v) + 13*np.sin(.194*u - 1.05*v)
                signal += 21*np.sign(np.sin(.43*u + .02*v) * np.cos(.025*v - .01*u))
                signal = np.where(v < height*(-.21 + .08*np.cos(.019*u)), 183 - .05*v, signal)
                signal = np.where(abs((v + .46*u) % 73 - 36) < 1.1, 34, signal)
            signal += 8 * np.sin(3.5 * u + .4 * v)
            if skyline:
                signal = signal.clip(0, 255)
        rgb[..., :3] = np.rint(signal)[..., None]
        rgb[..., 3] = 255
    return result


def sliding_ticks(height):
    """Marks moving left during a camera turn, with their visible pixel sites."""
    video = yaw_frames(height, step=.0098)
    step = height // 180
    row = height // 12
    y, x = np.mgrid[:8, :240]
    j, u = x // 12, x % 12
    top = (j * 37 + 3) % 4
    ink = ((u < 2) & (y >= top)) | ((u < 7) & (y == top))
    ink |= ((u == 6) & (y < 6) & (y >= top)) | ((u < 7) & (y == 5) & (j % 3 == 0))
    outline = np.zeros_like(ink)
    for shift in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        outline |= np.roll(ink, shift, axis=(0, 1))
    # A tinted strip still lets the camera motion show through.
    strip = video[:, row-9:row+18, :, :3]
    strip[:] = np.rint(.15 * strip + .85 * 76)
    cols = []
    for i, frame in enumerate(video):
        col = (video.shape[2] - ink.shape[1]) // 2 + (2 - i) * step
        patch = frame[row:row+8, col:col+ink.shape[1], :3]
        patch[outline] = (16, 12, 6)
        patch[ink] = (244, 230, 205)
        cols.append(col)
    return video, (row + y[ink], np.array(cols)[:, None] + x[ink]), step


def slide_guard(call, tmp, height):
    video, (y, x), step = sliding_ticks(height)
    video.tofile(tmp / "input.rgba")
    data = call("lines4", "16", diagnostic="field")
    if np.any(data[:, 14] < .66):
        raise AssertionError("lost the turn behind scrolling marks")
    field = data[:, 16:].reshape(len(data), height // 4, -1, 4)
    # These are backward vectors at the current sites, in source pixels.
    motion = field[np.arange(len(data))[:, None], y // 4, x[1:] // 4, :2]
    error = np.abs(motion - (step, 0)).max(axis=-1)
    if np.mean(error <= .35) < .48:
        raise AssertionError("scrolling marks lost their local displacement")


def panel_guard(call, tmp, height, mode):
    # The panel stays on the screen as the camera turns, then holds.
    # Alternating saturated bars give every interior 3x3 patch a strong
    # edge and no neutral ink. The panel should use the current frame.
    yaw = yaw_frames(height)
    y, x = height // 3, yaw.shape[2] // 3
    for i, color in enumerate(((13, 46, 60), (15, 212, 18))):
        yaw[:, y:y+48, x+i:x+72:2, :3] = color
    frames = np.concatenate((yaw, yaw[[-1] * 2], yaw[:1]))
    frames[-1, ..., :3] = (221, 19, 241)
    frames.tofile(tmp / "input.rgba")
    result = call(mode+"+", "16")
    if np.any(result[5:7] != result[4]):
        raise AssertionError(mode+" changed a held panel")
    spatial = call("spatial", "16")
    if np.any(result[-1] != spatial[-1]):
        raise AssertionError(mode+" leaked the panel across a cut")
    # Predict the full-strength mix in the interior independently. Every
    # row is identical so interpolation depends only on horizontal phase.
    row = (y + 12) * 1080 // height
    xs = np.arange((x + 14) * 1080 // height, (x + 60) * 1080 // height)
    u = (xs + .5) * height / 1080 - .5
    col = np.floor(u).astype(int)
    weight = (u - col)[:, None]
    box = (1 - weight) * frames[4, y+12, col, :3] + weight * frames[4, y+12, col+1, :3]
    mix = .82 if height == 540 else .52
    base = spatial[4, row, xs, :3]
    error = np.abs(result[4, row, xs, :3] - ((1 - mix) * base + mix * box))
    if error.max() > 2:
        raise AssertionError(("unexpected screen panel", mode, height, error.mean(), error.max()))
    print(height, mode, "panel, hold and cut passed.")


def texture_cut(call, tmp, height, mode="lines"):
    # Independent low-contrast textures with the same palette. A color-only
    # check retains full trust both ways. Use blocks to stay below the
    # checkerboard veto. Verify actual RGB against a cold prediction.
    width = height * 16 // 9
    blocks = np.random.default_rng(236184).integers(
        -18, 19, (2, height // 3, (width + 2) // 3, 3), dtype=np.int16
    )
    rgba = np.full((2, height, width, 4), 255, np.uint8)
    rgba[..., :3] = np.repeat(np.repeat(128 + blocks, 3, 1), 3, 2)[:, :, :width]
    rgba[[0, 1, 0]].tofile(tmp / "input.rgba")
    if not np.array_equal(call(mode, "16"), call("spatial", "16")):
        raise AssertionError("Lines carried texture across a low-contrast edit")
    # A fixed, translucent panel can dominate brightness correlation even
    # though the two backgrounds are independent. Reuse their exact pixels.
    panel = rgba[:, height//4:height//2, width//8:7*width//8, :3]
    y, x = np.ogrid[:panel.shape[1], :panel.shape[2]]
    grid = np.where(((x//8) ^ (y//8)) % 2, 232, 24).astype(np.uint16)
    panel[:] = (panel.astype(np.uint16) + 3*grid[None, ..., None] + 2)//4
    rgba[[0, 1, 0]].tofile(tmp / "input.rgba")
    if not np.array_equal(call(mode, "16"), call("spatial", "16")):
        raise AssertionError("Lines carried texture across a translucent panel cut")

    # Keep the same panel during a real pan. History must still contribute.
    moving = yaw_frames(height, step=.018, skyline=True)
    panel = moving[:, height//4:height//2, width//8:7*width//8, :3]
    panel[:] = (panel.astype(np.uint16) + 3*grid[None, ..., None] + 2)//4
    moving.tofile(tmp / "input.rgba")
    delta = call(mode, "16")[2:] != call("spatial", "16")[2:]
    if not np.all(np.count_nonzero(delta[..., :3], axis=(1, 2, 3)) > 1000):
        raise AssertionError("Lines lost temporal reconstruction behind a translucent panel")
    print(height, mode, "same-palette and translucent panel checks passed.")


def write_cut_clip(path, turn):
    """Write the same stationary grid and camera turn used by both resolve checks."""
    y, x = np.ogrid[:turn.shape[1], :turn.shape[2]]
    grid = np.full_like(turn[0], 255)
    grid[..., :3] = np.where(((x // 4) ^ (y // 6)) % 2, 49, 240)[..., None]
    with path.open("wb") as stream:
        for _ in range(7):
            grid.tofile(stream)
        turn.tofile(stream)


def cut_recovery(call, tmp, height, mode):
    # Hold a high-contrast grid long enough to build stationary-edge
    # evidence. Even with a perfect first frame the running estimate can
    # silently affect subsequent frames of the new shot.
    turn = yaw_frames(height, step=.018, skyline=True)
    turn.tofile(tmp / "input.rgba")
    cold = call(mode, "16")
    if np.array_equal(cold[1:], call("spatial", "16")[1:]):
        raise AssertionError(mode+" never resumed temporal reconstruction")
    write_cut_clip(tmp / "input.rgba", turn)
    following = call(mode, "16")[-len(turn):]
    for frame, (a, b) in enumerate(zip(following, cold)):
        if not np.array_equal(a, b):
            raise AssertionError(("stationary edges leaked after a cut", mode, height, frame))
    print(height, mode, "post-cut recovery passed.")


def short_bridge_guard(call, tmp):
    """Check the first three reconstructions after an explicit producer reset."""
    turn = yaw_frames(720, step=.009, skyline=True)
    # Reverse the same shot before the cut. At the cut itself the two
    # endpoints are identical, so image comparison alone would signal hold.
    joined = np.concatenate((turn[::-1], turn))
    path, motion = tmp / "input.rgba", tmp / "motion.bin"
    turn.tofile(path)
    motion.write_bytes(records(turn, []))
    spatial = call("spatial", "16")
    profiles = ("lines4-bridge", "lines4-bridge+")
    fresh = {p: call(p, "16") for p in profiles}
    for i in (1, 2, 3):
        if np.count_nonzero(fresh[profiles[0]][i] != spatial[i]) < 1000:
            raise AssertionError(("bridge did not resume after startup", i))
    joined.tofile(path)
    motion.write_bytes(records(joined, [len(turn)]))
    for profile in profiles:
        stream = call(profile, "16")
        if np.array_equal(stream[len(turn)-1], fresh[profile][0]):
            raise AssertionError(("reset fixture lacks distinct pre-cut history", profile))
        for i, frame in enumerate(fresh[profile]):
            if not np.array_equal(stream[len(turn)+i], frame):
                raise AssertionError(("pre-cut history changed the restarted turn", profile, i))
    print("Lines 4 bridge reset on a repeated endpoint and short history passed.")


ROLL_ANGLES = (-52, -28, -9, 0, -5, -20, -44)


def roll_frames(height, *, reference=False):
    """A continuous camera roll that slows down, reverses, then speeds up."""
    rows = 1080 if reference else height
    width = rows*16//9
    y, x = np.ogrid[:rows, :width]
    x = (x.astype("f") + .5 - width/2) * (height/rows)
    y = (y.astype("f") + .5 - rows/2) * (height/rows)
    angles = np.deg2rad(ROLL_ANGLES).astype("f")
    focal = height * .917
    frames = np.empty((len(angles), rows, width, 4), dtype="u1")
    for frame, angle in zip(frames, angles):
        a, b = np.cos(angle), np.sin(angle)
        dx, dy = a*x - b*y, b*x + a*y
        u = np.arctan2(dx, focal) * focal
        v = np.arctan2(dy, np.sqrt(dx*dx + focal*focal)) * focal
        # A continuous, smooth signal on a sphere. Sample at the center
        # of each pixel on both grids. No filtering or artificial jitter.
        light = 120 + 19*np.sin(.027*u+.031*v) + 16*np.cos(.023*u-.042*v)
        light += 21*np.sin(.081*u-.036*v) + 13*np.cos(.057*u+.096*v)
        light += 17*np.sin(.13*u+.073*v) + 17*np.cos(.11*u-.149*v)
        light += 12*np.sin(.25*v-.228*u) + 9*np.cos(.344*u-.208*v)
        light += 14*np.sin(.726*u+.218*v) + 11*np.cos(.55*u-.649*v)
        light += 8*np.sin(.95*u+1.27*v) + 7*np.cos(2.09*u-1.494*v)
        frame[..., :3] = np.rint(np.clip(light, 0, 255))[..., None]
        frame[..., 3] = 255
    return frames


def read_diagnostic(path, kind, height, count):
    # Same little-endian pair layout as the Windows replay. Check the
    # byte length first. fromfile can silently discard trailing bytes.
    cells = height//4 * (height*4//9)
    stride = 16 + (4*cells if kind == "field" else 0)
    if count < 2 or path.stat().st_size != 4*(count-1)*stride:
        raise AssertionError("wrong diagnostic length")
    data = np.fromfile(path, "<f4").reshape(count-1, stride)
    if not np.isfinite(data).all():
        raise AssertionError("nonfinite camera or field")
    if kind == "field":
        v = data[:, 16:].reshape(-1, 4)
        square = np.square(v[:, :2].astype("d")).sum(axis=1)
        if not np.allclose(v[:, 3], square, rtol=2e-5, atol=1e-4):
            raise AssertionError("inconsistent squared motion")
    return data


def roll_errors(data, height):
    """Median and 95th percentile endpoint errors in the visible overlap."""
    width = height*16//9
    yy, xx = np.mgrid[2:height:4, 2:width:4]
    xy = np.stack([xx.ravel()-width/2, yy.ravel()-height/2], axis=1)
    actual = data[:, 16:].reshape(len(data), len(xy), 4)
    results = []
    # Frames sample R(angle) * p. A current sample at p came from
    # R(current - previous) * p in the previous frame.
    for field, delta in zip(actual, np.diff(np.deg2rad(ROLL_ANGLES)), strict=True):
        a, b = np.cos(delta), np.sin(delta)
        pos = xy @ [[a, b], [-b, a]]
        visible = (np.abs(pos) < [width/2-2, height/2-2]).all(axis=1)
        error = (pos - xy - field[:, :2])[visible]
        results.append(np.percentile(np.linalg.norm(error, axis=1), [50, 95]))
    return np.array(results)


def diagnostic_guard(call, tmp, height):
    # Include more than three pairs so the refined field wraps its ring.
    # Compare an independent two-frame run to catch a stale first slot.
    raw = roll_frames(height)
    path, motion = tmp / "input.rgba", tmp / "motion.bin"
    raw.tofile(path)
    call("spatial", "16", "temporal profile", diagnostic="camera")
    call("lines4", "16", "new output path", existing=True, diagnostic="field")
    call("lines4", "16", "separate runs", trace=tmp / "unexpected", diagnostic="field")
    mode = "lines4"
    field = call(mode, "16", diagnostic="field")
    print(height, "roll endpoint errors p50/p95", np.round(roll_errors(field, height), 4).tolist())
    camera = call(mode, "16", diagnostic="camera")
    if not np.array_equal(camera, field[:, :16]):
        raise AssertionError("camera and field headers differ")
    if not np.array_equal(field, call(mode, "wall-16", diagnostic="field")):
        raise AssertionError("motion changed across submission strategies")
    if np.array_equal(field[0, 16:], field[-1, 16:]):
        raise AssertionError("motion ignored the roll reversal")
    raw[:2].tofile(path)
    if not np.array_equal(field[:1], call(mode, "16", diagnostic="field")):
        raise AssertionError("first pair depends on future input")
    if height == 720:
        motion.write_bytes(records(raw[:2], []))
        shared = call("lines4-bridge", "16", diagnostic="field")
        if not np.array_equal(shared[:, :16], call("lines4-bridge", "16", diagnostic="camera")):
            raise AssertionError("bridge camera and field headers differ")
        motion.write_bytes(records(raw[:2], [1]))
        call("lines4-bridge", "16", "uninterrupted clips", diagnostic="field")
    raw[:1].tofile(path)
    call(mode, "16", "at least two frames", diagnostic="camera")
    print(height, "camera, refined field, submission and pair checks passed.", flush=True)


def check_submission(label, direct, resident):
    """Require identical RGBA8 frames. Report the first failing frame."""
    if direct.shape != resident.shape:
        raise AssertionError(f"{label} submission shapes differ {direct.shape} vs {resident.shape}")
    for frame, (a, b) in enumerate(zip(direct, resident, strict=True)):
        if not np.array_equal(a, b):
            diff = np.abs(a.astype("i2") - b)
            raise AssertionError(
                f"{label} changed across submission strategies at frame {frame}, "
                f"changed channels {np.count_nonzero(diff)}, peak {diff.max()}"
            )


def roll_guard(call, tmp, height):
    # Check the fast pairs separately. In the middle the turn may be
    # too small to distinguish confidently from other forms of motion.
    raw = roll_frames(height)
    np.concatenate((raw, raw[[-1, -1]])).tofile(tmp / "input.rgba")
    cold = call("spatial", "16")
    temporal = call("lines4", "16")
    if not np.array_equal(temporal[0], cold[0]) or np.any(temporal[-2:] != temporal[-3]):
        raise AssertionError("Lines 4 changed startup or drifted after roll")
    check_submission(f"{height}p lines4 roll", temporal, call("lines4", "wall-16"))
    if np.array_equal(cold[1:3], temporal[1:3]):
        raise AssertionError("Lines 4 lost history on the fast roll")
    # The reference stays inside this process. Report quality separately
    # from the startup, activity and synchronization checks above.
    target = roll_frames(height, reference=True)
    for label, result in (("spatial", cold), ("lines4", temporal)):
        errors = []
        for i in range(1, len(raw)):
            delta = result[i, ..., :3].astype("f") - target[i, ..., :3]
            errors.append(round(float(np.mean(delta**2, dtype=np.float64)), 5))
        print(height, label, "roll RGB MSE after startup", errors)


def rotation_guard(call, tmp, height, test_half=False):
    diagnostic_guard(call, tmp, height)
    roll_guard(call, tmp, height)
    slide_guard(call, tmp, height)
    texture_cut(call, tmp, height)
    texture_cut(call, tmp, height, "lines-wide")
    texture_cut(call, tmp, height, "lines2")
    texture_cut(call, tmp, height, "lines3")
    texture_cut(call, tmp, height, "lines4")
    for profile in ("lines", "lines2", "lines3", "lines4"):
        cut_recovery(call, tmp, height, profile)
        panel_guard(call, tmp, height, profile)
    yaw_frames(height).tofile(tmp / "input.rgba")
    baseline = call("resolve2+", "16")
    changes = {}
    for mode in ("pivot+", "pivot2+"):
        pivot = call(mode, "16")
        if not np.array_equal(pivot[0], baseline[0]):
            raise AssertionError(mode + " changed the initial frame")
        changes[mode] = np.count_nonzero(pivot[2:, ..., 1] != baseline[2:, ..., 1])
        if changes[mode] < 1000:
            raise AssertionError(mode + " inactive during camera turn")
        check_submission(f"{height}p {mode} turn", pivot, call(mode, "wall-16"))
    # Stop mid-turn. A newly fitted camera can lose rotation confidence even
    # when the history pixel is held. Its presentation must be held too.
    yaw = yaw_frames(height)
    stopped = np.concatenate((yaw, yaw[[-1] * 5]))
    stopped.tofile(tmp / "input.rgba")
    for suffix in ("", "+"):
        prev = call("pivot2" + suffix, "16")
        line = call("lines" + suffix, "16")
        if not np.array_equal(prev[0], line[0]):
            raise AssertionError("Lines changed the fresh spatial frame")
        if np.count_nonzero(line[4] != prev[4]) < 1000:
            raise AssertionError("Lines inactive before the stop")
        if np.any(line[5:] != line[4]):
            raise AssertionError("Lines presentation drifted after motion stopped")
        check_submission(f"{height}p lines{suffix} stop", line, call("lines" + suffix, "wall-16"))
    # The 540p case has a partial row on two pyramid levels. Confirm
    # that sparse search contributes and that repeats preserve the result.
    rapid = yaw_frames(height, step=.22, skyline=True)
    np.concatenate((rapid, rapid[[-1] * 3])).tofile(tmp / "input.rgba")
    cold = call("spatial", "16")
    for mode in ("lines-wide", "lines2", "lines3", "lines4"):
        wide = call(mode, "16")
        if not np.array_equal(wide[0], cold[0]) or np.any(wide[5:] != wide[4]):
            raise AssertionError(mode + " changed startup or drifted during a hold")
        if np.count_nonzero(wide[2:5] != cold[2:5]) < 1000:
            raise AssertionError(mode + " lost reconstruction on the rapid turn")
        check_submission(f"{height}p {mode} rapid turn", wide, call(mode, "wall-16"))
    stopped.tofile(tmp / "input.rgba")
    if test_half:
        for mode in ("pivot2+", "lines+", "lines-wide+", "lines2+", "lines3+", "lines4+"):
            full = call(mode, "compact")
            half = call(mode, "compact", half=True, height=height)
            check_submission(f"{height}p {mode} half", half, call(mode, "wall-compact", half=True))
            if not np.array_equal(full[0], half[0]) or np.any(half[5:] != half[4]):
                raise AssertionError(mode + " half controller changed startup or drifted after the stop")
            diff = np.abs(half[:5, ..., :3].astype("i2") - full[:5, ..., :3])
            print(height, mode, "half controller mean", diff.mean(), "peak", diff.max())
            if diff.mean() > 0.5:
                raise AssertionError(mode + " excessive controller deviation on the test turn")
            if mode in ("lines3+", "lines4+"):
                packed = call(mode, "compact", packed=True)
                check_submission(f"{height}p {mode} packed", packed, call(mode, "wall-compact", packed=True))
                if not np.array_equal(packed[0], half[0]) or np.any(packed[5:] != packed[4]):
                    raise AssertionError("packed controller changed startup or drifted after the stop")
                delta = np.abs(packed[:5, ..., :3].astype("i2") - half[:5, ..., :3])
                print(height, mode, "packed vs half mean", delta.mean(), "peak", delta.max())
                if delta.mean() > 0.1:
                    raise AssertionError("excessive packed controller deviation on the test turn")
    print(height, "Lines turn and hold passed.")
    # Without any low frequencies the periodic field has many plausible matches.
    # A disagreement between modes is informative, not a quality criterion.
    yaw_frames(height, ambiguous=True).tofile(tmp / "input.rgba")
    other = call("resolve2+", "16")
    for mode, change in changes.items():
        ambiguous = call(mode, "16")
        if not np.array_equal(ambiguous[0], other[0]):
            raise AssertionError(mode + " periodic input leaked history")
        periodic = np.count_nonzero(ambiguous[2:, ..., 1] != other[2:, ..., 1])
        print(height, mode, "turn passed, changed green samples", change, "periodic", periodic)


def grid_guard(call, src, tmp, rgb, side):
    """Check both depths, RGB phases, constant patches, replay and shape failures."""
    from check import verify_crops
    import grid

    height = rgb.shape[1]
    code = "15" if side == 3 else "20"
    path = tmp / "input.rgba"
    for suffix in ("", "Lite"):
        model = src / "direct15" / f"Grid{code}{suffix}.g{code}"
        weights, slopes = grid.read(model, side)
        print("checking", model.name, flush=True)
        rgb.tofile(path)
        spatial = call("spatial", "compact", network=model)
        verify_crops(rgb, spatial, side, len(weights),
                     lambda crop: grid.reference(crop, side, weights, slopes))
        del spatial

        # A 16x16 mosaic covers all byte levels and a variety of colors.
        # Check only interiors beyond the model's entire receptive field.
        y, x = np.mgrid[:height, :rgb.shape[2]]
        tile = (16 * (16*y//height) + 16*x//rgb.shape[2]).astype("u1")
        mosaic = np.stack([tile, 255-tile, 73*tile, tile], axis=2)
        mosaic.tofile(path)
        flat = call("spatial", "compact", network=model)[0]
        ys = (np.arange(16)*2+1)*height//32
        xs = (np.arange(16)*2+1)*rgb.shape[2]//32
        for dy in range(3):
            for dx in range(3):
                want = mosaic[ys[:, None], xs, :3]
                got = flat[(ys[:, None]*side)//2+dy, (xs*side)//2+dx, :3]
                np.testing.assert_array_equal(got, want)

        # Whole-texel scrolls can bypass reconstruction. Use a perspective
        # turn with subpixel displacement to exercise the temporal path.
        yaw_frames(height).tofile(path)
        current = call("spatial", "compact", network=model)
        history = call("lines4", "compact", network=model)
        if not np.array_equal(history[0], current[0]):
            raise AssertionError("Grid history affected the first frame")
        if np.count_nonzero(history[2:, ..., 1] != current[2:, ..., 1]) < 1000:
            raise AssertionError("Grid history inactive during turn")
        del current
        resident = call("lines4", "wall-compact", network=model, height=height)
        check_submission(f"{model.name} lines4", history, resident)
        del history, resident

    call("spatial", "16", "Grid requires compact", network=model)
    bad = tmp / f"invalid.g{code}"
    text = model.read_text(encoding="ascii")
    for content, problem in (
        (text.replace("ZSG", "ZSR", 1), "architecture or scale"),
        (text.splitlines()[0] + "\n", "invalid Grid coefficient"),
        (text + "\n0", "trailing data"),
    ):
        bad.write_text(content, encoding="ascii")
        call("spatial", "compact", problem, network=bad)
    rgb.tofile(path)


def byte_cubic(rgb, side):
    """DirectY on samplers that round the RGBA8 delta after each linear blend."""
    def taps(n):
        # Texel-center offsets in eighths. Each row describes the three
        # bilinear taps of one output phase in live.hlsl's cellAxis.
        i = np.arange(n * side // 2)
        if side == 3:
            phase = i % 3
            pos = (i // 3 * 2 + phase)[:, None] * 8 + np.array([
                [-13, -1, 5], [-13, -4, 5], [-13, -7, 5],
            ])[phase]
            weights = np.array([[-5, 300, -25], [-27, 324, -27], [-25, 300, -5]])[phase] / 270
        else:
            pos = (i * 4 - 2)[:, None] + [-8, 0, 8]
            weights = np.broadcast_to(np.array([-3, 38, -3]) / 32, pos.shape)
        first, fraction = np.divmod(pos, 8)
        return list(zip(first.clip(0, n - 1).T, (first + 1).clip(0, n - 1).T,
                        (fraction / 8).astype("f").T, weights.astype("f").T))

    def blend(image, left, right, t):
        a = image[left]
        # Ties to even apply to the signed delta, before adding a.
        return a + np.rint((image[right] - a) * t[:, None, None])

    # One tap at a time to avoid materializing nine 1080p RGB frames.
    h, w = rgb.shape[:2]
    src = np.rint(rgb * 255).swapaxes(0, 1)
    out = np.zeros((h * side // 2, w * side // 2, 3), "f")
    for a, b, t, wx in taps(w):
        row = blend(src, a, b, t).swapaxes(0, 1)
        for c, d, u, wy in taps(h):
            out += blend(row, c, d, u) * wx[None, :, None] * wy[:, None, None]
    return out / 255


def direct_sampler(call, tmp, rgb):
    from check import cubic, zero_correction

    # Isolate interpolation before testing learned weights. Use one model
    # for both scales and all precisions, never select per crop or pixel.
    model = tmp / "filter.z15"
    model.write_text(zero_correction(3, width=16), encoding="ascii")
    rgb.tofile(tmp / "input.rgba")
    # Leave 12 output pixels of margin at the crop's artificial edges.
    out = call("spatial", "32", network=model)[0, :132, :132, :3]
    crop = rgb[:96, :96, :3].astype("f") / 255
    expected = np.rint(byte_cubic(crop, 3)[:132, :132].clip(0, 1) * 255)
    err = np.abs(out - expected)
    if err.mean() < 0.01 and err.max() <= 1:
        print("Direct RGB: rounded byte sampler")
        return byte_cubic
    print("Direct RGB: standard cubic")
    return cubic


def exercise(exe, shaders, src, tmp, precisions, *, grid_only=False):
    sys.path.insert(0, str(src / "direct15"))
    from check import patterns, read, verify

    model = src / "direct15" / "ZeroSR15.z15"
    ws = read(model)
    seq = 0

    def call(mode, precision, error=None, existing=False, passes=1, network=None, trace=None,
             height=None, half=False, packed=False, diagnostic=None):
        nonlocal seq
        seq += 1
        path = tmp / f"{seq}.rgba"
        if existing:
            path.write_bytes(b"keep")
        options = [] if height is None else ["--input", str(height)]
        if half:
            options.append("--half-controller")
        if packed:
            options.append("--packed-controller")
        if diagnostic is not None:
            options.append("--sr-" + diagnostic)
        cmd = [exe, *options, shaders, network or model, tmp, mode, precision, path, str(passes)]
        env = os.environ.copy()
        env.pop("ZSR_TRACE", None)
        if trace is not None:
            env["ZSR_TRACE"] = str(trace)
        r = subprocess.run(cmd, env=env, check=False, capture_output=True, text=True, timeout=180)
        if error:
            if r.returncode != 1 or error not in r.stderr:
                raise AssertionError((cmd, r.returncode, r.stdout[-240:], r.stderr[-500:]))
            if existing and path.read_bytes() != b"keep":
                raise AssertionError("previous result overwritten")
            return
        if r.returncode or "completed 1 passes" not in r.stdout:
            raise RuntimeError((cmd, r.returncode, r.stdout[-240:], r.stderr[-500:]))
        if diagnostic is not None:
            if "exclude startup and timings" not in r.stdout or "pass frame" in r.stdout:
                raise AssertionError("invalid diagnostic timings")
            count = (tmp / "input.rgba").stat().st_size // rgb[0].nbytes
            data = read_diagnostic(path, diagnostic, rgb.shape[1], count)
            path.unlink()
            return data
        data = np.fromfile(path, "u1").reshape(-1, 1080, 1920, 4)
        path.unlink()
        if len(data) != (tmp / "input.rgba").stat().st_size // rgb[0].nbytes or not np.all(
            data[..., 3] == 255
        ):
            raise AssertionError("missing or non-opaque output")
        return data

    def compact_pair(mode):
        if "compact" not in precisions:
            return
        # Contraction and denormal handling may vary across compilers.
        # Report cross-kernel differences separately from submission errors.
        fast = call(mode, "fast")
        compact = call(mode, "compact")
        check_submission(f"{model.name} {mode} compact", compact, call(mode, "wall-compact"))
        peak, changes = 0, 0
        for a, b in zip(fast, compact, strict=True):
            diff = np.abs(a.astype("i2") - b)
            changes += np.count_nonzero(diff)
            peak = max(peak, int(diff.max()))
        print(f"{model.name} {mode} fast vs compact: {changes} changed channels, peak {peak}")

    if grid_only or "compact" in precisions:
        for side in (3, 4):
            rgb = patterns(side)
            grid_guard(call, src, tmp, rgb, side)
            del rgb
        if grid_only:
            return

    rgb = patterns()
    path = tmp / "input.rgba"
    path.write_bytes(b"x")
    call("spatial", "16", "whole RGBA8")
    interpolate = direct_sampler(call, tmp, rgb[4])
    rgb.tofile(path)
    call("spatial", "16", "new output path", existing=True)
    call("spatial", "16", "1 pass", passes=2)
    for mode in ("spatial", "resolve", "contour+"):
        call(mode, "16", "--half-controller needs resolve2", half=True)
    call("lines2", "16", "--packed-controller needs lines3", packed=True)
    call("lines3", "16", "usage:", half=True, packed=True)
    for precision in precisions:
        print("checking", precision, flush=True)
        verify(rgb, call("spatial", precision), ws, interpolate=interpolate)
    compact_pair("spatial")
    samples = np.stack([np.roll(rgb[7], i, axis=1) for i in (0, 1, 2, 2, 3, 4, 5)])
    samples.tofile(path)
    pairs = tmp / "motion.bin"
    blob = records(samples, [3])
    pairs.write_bytes(blob[:-1])
    call("resolve-checked", "16", "one motion record")
    call("lines-bridge", "16", "one motion record")
    call("lines2-bridge", "16", "one motion record")
    call("lines3-bridge", "16", "one motion record")
    call("lines4-bridge", "16", "one motion record")
    pairs.write_bytes(bytes([blob[0] ^ 1]) + blob[1:])
    call("resolve-checked", "16", "does not match")
    pairs.write_bytes(blob)
    samples[[1, 0, 2, 3, 4, 5, 6]].tofile(path)
    call("resolve-checked", "16", "does not match")
    call("lines-bridge+", "16", "does not match")
    call("lines2-bridge+", "16", "does not match")
    call("lines3-bridge+", "16", "does not match")
    call("lines4-bridge+", "16", "does not match")
    samples.tofile(path)
    base = call("spatial", "16")
    ordinary = call("resolve", "16")
    checked = call("resolve-checked", "16")
    detail = call("resolve-checked+", "16")
    contour = call("contour-checked", "16")
    contour_detail = call("contour-checked+", "16")
    second = call("resolve2-checked", "16")
    second_detail = call("resolve2-checked+", "16")
    pivot = call("pivot-checked", "16")
    pivot_detail = call("pivot-checked+", "16")
    pivot2 = call("pivot2-checked", "16")
    pivot2_detail = call("pivot2-checked+", "16")
    lines = call("lines-checked", "16")
    lines_detail = call("lines-checked+", "16")
    compact_pair("lines-checked+")
    bridged = call("lines-bridge", "16")
    bridge_detail = call("lines-bridge+", "16")
    compact_pair("lines-bridge+")
    turn = call("lines2-bridge", "16")
    turn_detail = call("lines2-bridge+", "16")
    compact_pair("lines2-bridge+")
    recurrent = call("lines3-bridge", "16")
    recurrent_detail = call("lines3-bridge+", "16")
    compact_pair("lines3")
    compact_pair("lines3-bridge+")
    strokes = call("lines4-bridge", "16")
    strokes_detail = call("lines4-bridge+", "16")
    compact_pair("lines4-bridge+")
    if not np.array_equal(strokes[[0, 3]], base[[0, 3]]) or not np.array_equal(
        strokes_detail[[0, 3]], detail[[0, 3]]
    ):
        raise AssertionError("Lines 4 bridge used history on a reset")
    if not np.array_equal(recurrent[[0, 3]], base[[0, 3]]) or not np.array_equal(
        recurrent_detail[[0, 3]], detail[[0, 3]]
    ):
        raise AssertionError("Lines 3 bridge used history on a reset")
    if not np.array_equal(turn[[0, 3]], base[[0, 3]]) or not np.array_equal(
        turn_detail[[0, 3]], detail[[0, 3]]
    ):
        raise AssertionError("Lines 2 bridge used history on a reset")
    if not np.array_equal(bridged[[0, 3]], base[[0, 3]]) or not np.array_equal(
        bridge_detail[[0, 3]], detail[[0, 3]]
    ):
        raise AssertionError("Lines bridge used history on a reset")
    if not np.array_equal(lines[[0, 3]], base[[0, 3]]) or not np.array_equal(
        lines_detail[[0, 3]], detail[[0, 3]]
    ):
        raise AssertionError("Lines used history on a reset")
    compact_pair("pivot-checked+")
    compact_pair("pivot2-checked+")
    if not np.array_equal(pivot2[[0, 3]], base[[0, 3]]) or not np.array_equal(
        pivot2_detail[[0, 3]], detail[[0, 3]]
    ):
        raise AssertionError("Pivot 2 applied before the first valid pair")
    if not np.array_equal(pivot[[0, 3]], base[[0, 3]]) or not np.array_equal(
        pivot_detail[[0, 3]], detail[[0, 3]]
    ):
        raise AssertionError("Pivot applied before the first valid pair")
    if not np.array_equal(second[[0, 3]], base[[0, 3]]) or not np.array_equal(
        second_detail[[0, 3]], detail[[0, 3]]
    ):
        raise AssertionError("Resolve 2 applied before the first valid pair")
    if not np.array_equal(contour[[0, 3]], base[[0, 3]]) or not np.array_equal(
        contour_detail[[0, 3]], detail[[0, 3]]
    ):
        raise AssertionError("Contour applied before the first valid pair")
    if not np.array_equal(ordinary[0], base[0]) or not np.array_equal(checked[[0, 3]], base[[0, 3]]):
        raise AssertionError("first or reset frame has history")
    if np.array_equal(checked, base) or np.array_equal(detail, checked) or np.array_equal(ordinary, base):
        raise AssertionError("unexpected no-op")
    half_cases, packed_cases = {}, {}
    if "compact" in precisions:
        for mode in ("resolve2-checked", "pivot-checked+", "pivot2-checked", "lines-checked+", "lines-bridge+",
                     "lines2-bridge+", "lines3-bridge+", "lines4-bridge+"):
            out = call(mode, "16", half=True)
            expected = detail if mode.endswith("+") else base
            if not np.array_equal(out[[0, 3]], expected[[0, 3]]):
                raise AssertionError(mode + " half controller used history on reset")
            half_cases[mode] = out[3:].copy()
        for mode in ("lines3-bridge", "lines4-bridge"):
            packed = call(mode, "16", packed=True)
            if not np.array_equal(packed[[0, 3]], base[[0, 3]]):
                raise AssertionError(mode + " packed controller used history on reset")
            packed_cases[mode] = packed[3:].copy()
    samples[3:].tofile(path)
    pairs.write_bytes(records(samples[3:], []))
    cases = [("resolve-checked", checked), ("resolve-checked+", detail),
             ("contour-checked", contour), ("contour-checked+", contour_detail),
             ("resolve2-checked", second), ("resolve2-checked+", second_detail),
             ("pivot-checked", pivot), ("pivot-checked+", pivot_detail),
             ("pivot2-checked", pivot2), ("pivot2-checked+", pivot2_detail),
             ("lines-checked", lines), ("lines-checked+", lines_detail),
             ("lines-bridge", bridged), ("lines-bridge+", bridge_detail),
             ("lines2-bridge", turn), ("lines2-bridge+", turn_detail),
             ("lines3-bridge", recurrent), ("lines3-bridge+", recurrent_detail),
             ("lines4-bridge", strokes), ("lines4-bridge+", strokes_detail)]
    for mode, want in cases:
        got = call(mode, "16")
        if not np.array_equal(got, want[3:]):
            raise AssertionError(mode + " leaked history across a reset")
    for mode, want in cases:
        if not np.array_equal(call(mode, "wall-16"), want[3:]):
            raise AssertionError(mode + " changed across submission strategies")
    for mode, want in half_cases.items():
        if not np.array_equal(call(mode, "wall-16", half=True), want):
            raise AssertionError(mode + " half controller leaked history across a reset")
    for mode, want in packed_cases.items():
        if not np.array_equal(call(mode, "wall-16", packed=True), want):
            raise AssertionError(mode + " packed controller leaked history across a reset")
    print("All spatial, motion stream and reset checks passed.")
    bridge(call, src, tmp, samples[3:], checked[3:], interpolate, test_half="compact" in precisions)

    # Stop on a textured frame while the temporal screen-edge estimate is
    # still changing. Display controls must stay with the held RGB.
    still = np.concatenate([samples[:3], samples[[2] * 4]])
    still.tofile(path)
    pairs.write_bytes(records(still, []))
    for suffix in ("", "+"):
        old = call("resolve-checked" + suffix, "16")
        result = call("contour-checked" + suffix, "16")
        if np.array_equal(old, result):
            raise AssertionError("unexpected Contour no-op")
        if np.any(result[3:] != result[2]):
            raise AssertionError("Contour drifted on exact repeats")
        matched = call("resolve2-checked" + suffix, "16")
        if np.any(matched[3:] != matched[2]):
            raise AssertionError("Resolve 2 drifted on exact repeats")
        for mode in ("pivot-checked", "pivot2-checked", "lines-checked", "lines-bridge",
                     "lines2-bridge", "lines3-bridge", "lines4-bridge"):
            pivot = call(mode + suffix, "16")
            if np.any(pivot[3:] != pivot[2]):
                raise AssertionError(mode + " drifted on exact repeats")
    print("Contour, Resolve 2, Pivot, Pivot 2 and Lines are repeat-stable.")
    short_bridge_guard(call, tmp)
    rotation_guard(call, tmp, 720, "compact" in precisions)
    scroll_guard(call, tmp, rgb[4], "compact" in precisions)

    # The external byte count is equal for both networks, but neither the
    # record tag nor the layout is interchangeable. Test those paths too.
    original = model
    model = src / "direct15" / "ZeroSR20.z20"
    ws = read(model, 4)
    rgb = patterns(4)
    rgb.tofile(path)
    call("spatial", "16", "input height", height=600)
    call("spatial", "16", "scale differ", network=original, height=540)
    call("resolve-checked", "16", "requires a 720p source")
    for precision in precisions:
        print("checking 540p", precision, flush=True)
        verify(rgb, call("spatial", precision), ws, interpolate=interpolate)
    compact_pair("spatial")
    samples = np.stack([np.roll(rgb[7], i, axis=1) for i in (0, 1, 2, 3)])
    samples.tofile(path)
    compact_pair("pivot+")
    compact_pair("pivot2+")
    compact_pair("lines+")
    call("lines-checked+", "16", "requires a 720p source")
    call("lines-bridge", "16", "requires a 720p source")
    call("lines2-bridge", "16", "requires a 720p source")
    call("lines3-bridge", "16", "requires a 720p source")
    call("lines4-bridge", "16", "requires a 720p source")
    base = call("spatial", "16")
    neutral = call("resolve", "16")
    if not np.array_equal(neutral[0], base[0]) or np.array_equal(neutral, base):
        raise AssertionError("unexpected 540p history")
    for mode in ("resolve", "contour+", "resolve2", "resolve2+", "pivot", "pivot+", "pivot2", "pivot2+"):
        if not np.array_equal(call(mode, "16"), call(mode, "wall-16", height=540)):
            raise AssertionError("540p output changed across submission strategies")
    bridge(call, src, tmp, samples, neutral, interpolate, 4, test_half="compact" in precisions)
    still = np.concatenate([samples, samples[[-1] * 3]])
    still.tofile(path)
    result = call("contour+", "16")
    if np.any(result[4:] != result[3]):
        raise AssertionError("540p Contour drifted on repeats")
    scroll_guard(call, tmp, rgb[4], "compact" in precisions)
    rotation_guard(call, tmp, 540, "compact" in precisions)
    print("540p spatial, temporal, layout, submission and repeat checks passed.")


def bridge(invoke, src, tmp, samples, checked, interpolate, side=3, test_half=False):
    sys.path.insert(0, str(src / "vulkan"))
    import corrections as stream

    # All phases, all four byte lanes, and both sides of the zero point.
    # The same snapshot changes codes across frames to detect stale tensors.
    pattern = np.array([0, 83, 123, 127, 128, 129, 143, 193, 255], np.uint8)
    if side == 4:
        pattern = np.append(pattern, np.array([32, 111, 50, 168, 243, 164, 223], np.uint8))
    h, w = samples.shape[1] // 2, samples.shape[2] // 2
    seq = tmp / f"records-{side}.bin"
    trace = tmp / f"packed-{side}.trace"

    def call(*args, **kw):
        return invoke(*args, **kw, height=2 * h)

    sums = [fnv(frame) for frame in samples]
    with seq.open("xb") as f:
        for i, key in enumerate(sums):
            raw = np.roll(pattern, i).tobytes() * (w * h)
            stream.put(f, i, key, raw, side * side)
    base = call("spatial", "replay", network=seq, trace=trace)
    for i, frame in enumerate(samples):
        rgb = interpolate(frame[:, :, :3].astype("f") / 255, side)
        codes = np.tile(np.roll(pattern, i).reshape(side, side), (h, w))
        expected = np.rint(255 * (rgb + (codes[:, :, None].astype("f") - 128) * (0.46 / 127)).clip(0, 1))
        diff = np.abs(expected - base[i, :, :, :3])
        if diff.mean() > 0.20 or diff.max() > 2:
            raise AssertionError(("correction phase, scale or sign", i, diff.mean(), diff.max()))
    with trace.open("rb") as f:
        for i, key in enumerate(sums):
            rgb = samples[i, :, :, :3].astype("f")
            y = np.rint(rgb @ np.array([0.2126, 0.7152, 0.0722], "f"))
            cells = y.reshape(h, 2, w, 2).transpose(0, 2, 1, 3).reshape(1, h, w, 4)
            _, raw = stream.read_trace(f, i, key, cells, side * side)
            if raw != np.roll(pattern, i).tobytes() * (w * h):
                raise AssertionError("corrections changed")
        if f.read(1):
            raise AssertionError("trailing trace data")
    out = call("resolve-checked" if side == 3 else "resolve", "replay", network=seq)
    if not np.array_equal(out[0], base[0]) or np.array_equal(out, base) or np.array_equal(out, checked):
        raise AssertionError("unexpected history use on external tensors")
    if test_half:
        mode = "lines-checked" if side == 3 else "lines"
        full = call(mode, "replay", network=seq)
        half = call(mode, "replay", network=seq, half=True)
        # The 540p fixture scrolls by one whole pixel. Lines may bypass
        # reconstruction entirely. Require both precisions to agree on that.
        bypass = np.array_equal(full, base)
        if not np.array_equal(half[0], base[0]) or np.array_equal(half, base) != bypass:
            raise AssertionError("half controller changed external startup or scroll protection")
        print("External", mode, "whole sequence bypass", bypass)
    call("spatial", "replay", "new trace path", network=seq, trace=trace)
    call("spatial", "wall-16", "trace requires", trace=tmp / "unexpected")
    for offset, why in [
        (0, "does not match"),
        (3, "does not match"),
        (4, "does not match"),
        (8, "does not match"),
        (12, "checksum"),
        (16 + stream.OUTPUT - 1, "checksum"),
    ]:
        with seq.open("r+b") as f:
            f.seek(offset)
            old = f.read(1)
            f.seek(offset)
            f.write(bytes([old[0] ^ 1]))
        call("spatial", "replay", why, network=seq)
        with seq.open("r+b") as f:
            f.seek(offset)
            f.write(old)
    with seq.open("r+b") as f:
        f.truncate(seq.stat().st_size - 1)
    call("spatial", "replay", "one correction record", network=seq)
    print("External luma, signed phases, trace integrity and temporal checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("shaders", type=Path)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--grid-only", action="store_true", help="only run compact Grid checks")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        exercise(
            args.executable.resolve(),
            args.shaders.resolve(),
            args.source.resolve(),
            Path(tmp),
            ["32", "16"] + (["fast", "compact"] if args.fast else []),
            grid_only=args.grid_only,
        )
