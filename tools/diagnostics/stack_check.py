"""Compare independent SR and ZeroFG motion on reproducible turns and rolls."""

import argparse
import json
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np

RECORD = 7392
COUNT = 7
TURNS = ((185, 35), (290, 45), (406, 45), (445, 56))
# (central displacement, perspective curvature, direction in degrees).
# In screen coordinates positive angles point down from the horizontal.
DIAGONAL = (
    (36, 205, 37), (40, 82, -58), (22, 140, -17), (74, 122, 69),
    (53, 49, 27), (112, 155, -38), (185, 35, -62), (290, 45, 41),
)
# Broader, deliberately difficult sample. Report this separately from
# the eight initial turns. A few neighboring parameters are correlated.
WIDE = (
    (45, 155, 20), (45, 155, -50), (175, 74, -38), (165, 125, 45),
    (125, 95, 25), (195, 70, -31), (95, 140, -21), (160, 100, 35),
    (160, 100, -35), (160, 100, 70), (232, 73, 69), (254, 40, 35),
    (254, 40, -63), (290, 45, 38), (290, 45, 51), (290, 45, -52),
    (310, 65, -50), (350, 85, 25), (366, 38, 35), (410, 31, -31),
    (220, 54, -31), (240, 30, 53), (260, 35, 22), (280, 36, -69),
    (260, 40, -12), (232, 42, 12), (95, 140, 65), (82, 65, 52),
    (130, 77, -62), (152, 44, -45), (75, 38, 73), (87, 62, 45),
)

# Same center shift, bend and direction convention, plus roll in degrees
# per real frame. With zero shift the second entry gives focal length
# instead, since zero curvature cannot determine the lens. These are
# stress tests and include faster rotations than normal play.
ROLLING = (
    (54, 58, -15, 2), (104, 132, 23, -1), (20, 143, 62, .8), (235, 73, -53, -3),
    (160, 70, 32, 6), (290, 45, 41, -7), (35, 205, -22, -3.8), (125, 77, 95, 8),
    (310, 65, -50, 4), (130, 77, -62, -9.5), (55, 52, 110, 15), (220, 54, -31, 2.8),
    (12, 8, 15, 1), (40, 32, -22, -9), (70, 34, 205, -4), (89, 12, 190, 3.7),
    (0, 740, 0, 1.5), (0, 940, 0, 8), (0, 720, 0, 24), (0, 410, 0, -1),
    (180, 138, 16, -2.2), (136, 136, 51, 15), (90, 212, -28, -8.2), (310, 38, 17, 12),
)


def geometry(displacement, curvature):
    """Choose a lens and yaw from the central shift and quadratic coefficient."""
    if not displacement:
        return curvature, 0.
    focal = 640 * math.sqrt(displacement / curvature)
    return focal, math.atan(displacement / focal)


def step_matrix(yaw, degrees, roll):
    """Rotate a ray from the later frame into the coordinates of the earlier one."""
    def spin(angle):
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        return np.array(((c, -s, 0), (s, c, 0), (0, 0, 1)))

    axis = spin(degrees)
    c, s = math.cos(yaw), math.sin(yaw)
    rotate = np.array(((c, 0, s), (0, 1, 0), (-s, 0, c)))
    return axis @ rotate @ axis.T @ spin(roll)


def environment(u, v, cables):
    # Vary the frequencies in both directions. The sharp version adds
    # silhouettes plus diagonal cables that can disappear between samples.
    light = 120 + 19*np.sin(.027*u+.031*v) + 16*np.cos(.023*u-.042*v)
    light += 21*np.sin(.081*u-.036*v) + 13*np.cos(.057*u+.096*v)
    light += 17*np.sin(.13*u+.073*v) + 17*np.cos(.11*u-.149*v)
    light += 12*np.sin(.25*v-.228*u) + 9*np.cos(.344*u-.208*v)
    light += 14*np.sin(.726*u+.218*v) + 11*np.cos(.55*u-.649*v)
    light += 8*np.sin(.95*u+1.27*v) + 7*np.cos(2.09*u-1.494*v)
    if cables:
        light += 19*np.sign(np.sin(.481*u+.031*v) * np.cos(.0981*v-.0177*u))
        light = np.where(np.mod(u-.229*v+38., 72.) < 1.3, 25., light)
    return light.clip(0, 255)


def image(focal, angle, cables, reference=False, *, degrees=0, pose=None):
    """Sample a static spherical environment, centered on the middle real frame."""
    height, width, scale, samples = (1080, 1920, 1.5, 2) if reference else (720, 1280, 1., 1)
    sky = np.zeros((height, width), np.float32)
    cs, sn = np.float32(np.cos(angle)), np.float32(np.sin(angle))
    ax, ay = np.float32(math.cos(math.radians(degrees))), np.float32(math.sin(math.radians(degrees)))
    for j in range(samples):
        y = ((np.arange(height, dtype="f")[:, None]+(j+.5)/samples)/scale-360) / focal
        for i in range(samples):
            x = ((np.arange(width, dtype="f")+(i+.5)/samples)/scale-640) / focal
            if pose is not None:
                tx, ty, z = (a*x + b*y + c for a, b, c in pose)
                u = np.arctan2(tx, z) * focal
                v = np.arctan2(ty, np.sqrt(tx*tx + z*z)) * focal
            elif degrees and angle:
                # Rotate a camera ray in the plane spanned by the viewing
                # direction and the chosen axis on the screen. Keep the
                # orthogonal component unchanged, then map to the same sky.
                along, across = ax*x + ay*y, ax*y - ay*x
                moved, z = cs*along + sn, cs - sn*along
                tx, ty = ax*moved - ay*across, ay*moved + ax*across
                u = np.arctan2(tx, z) * focal
                v = np.arctan2(ty, np.sqrt(tx*tx + z*z)) * focal
            else:
                u = np.arctan2(cs*x+sn, cs-x*sn) * focal
                v = np.arctan2(y, np.sqrt(1+x*x)) * focal
            sky += environment(u, v, cables)
    return np.rint(sky/(samples*samples)).astype("u1")


def render(turn, cables, *, reference=False, degrees=0, roll=0):
    focal, step = geometry(*turn)
    channels = 1 if reference else 4
    h, w = (1080, 1920) if reference else (720, 1280)
    rgb = np.empty((COUNT, h, w, channels), "u1")
    rotation = step_matrix(step, degrees, roll) if roll else None
    for k, frame in enumerate(rgb):
        t = k - COUNT//2
        pose = np.linalg.matrix_power(rotation, t).astype("f") if roll else None
        frame[..., :3] = image(focal, step*t, cables, reference, degrees=degrees, pose=pose)[..., None]
    if not reference:
        rgb[..., 3] = 255
    return rgb


def expected_motion(turn, degrees, *, pitch=32, roll=0):
    """Map new-frame tile centers into the preceding frame for scoring only."""
    if pitch not in (4, 32):
        raise ValueError("expected endpoint hints or the 4-pixel field")
    d, c = turn
    ax, ay = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    x = np.arange(0, 1280, pitch) + pitch / 2 - 640
    y = np.arange(0, 720, pitch)[:, None] + pitch / 2 - 360
    if roll or not d:
        focal, step = geometry(*turn)
        pose = step_matrix(step, degrees, roll)
        a, b, z = (u*x + v*y + w*focal for u, v, w in pose)
        px, py = a*focal/z, b*focal/z
        valid = (abs(y) < 360) & (z > 0) & (abs(px) < 640) & (abs(py) < 360)
        return np.stack([px-x, py-y], axis=2), valid
    along, across = ax*x + ay*y, ax*y - ay*x
    # Perspective projection of a ray rotated forward by one step in
    # camera space. A ray on the new optical axis maps to +d in the old view.
    z = 1 - along*c/(640**2)
    parallel = (along+d)/z - along
    normal = across*(math.sqrt(1+d*c/(640**2))/z - 1)
    dx, dy = ax*parallel - ay*normal, ay*parallel + ax*normal
    valid = ((abs(y) < 360) & (z > 0) & (abs(dx+x) < 640) & (abs(dy+y) < 360))
    return np.stack([dx, dy], axis=2), valid


def camera_error(records, turn, degrees, *, roll=0):
    """Report guide coverage separately. An absent guide has no endpoint error."""
    if len(records) != (COUNT-1)*RECORD:
        raise ValueError("expected one motion record per real pair")
    available = np.frombuffer(records, "u1")[16::RECORD] & 1
    sites = np.frombuffer(records, "<i2").reshape(COUNT-1, RECORD//2)[:, 16:]
    guides = sites.reshape(COUNT-1, 23, 40, 4)[available != 0, :, :, 2:]/16.
    expected, valid = expected_motion(turn, degrees, roll=roll)
    distances = np.linalg.norm(guides[:, valid] - expected[valid], axis=-1)
    return dict(guided=len(guides), samples=distances.size,
                median=float(np.median(distances)) if distances.size else None,
                p95=float(np.percentile(distances, 95)) if distances.size else None)


def clear_hints(records):
    """Control with no cuts, local seeds or camera guide. Retain all input checksums."""
    if len(records) != (COUNT-1)*RECORD:
        raise ValueError("expected one motion record per real pair")
    clean = bytearray(records)
    for i in range(0, len(clean), RECORD):
        clean[i+16:i+20] = bytes(4)
        clean[i+32:i+RECORD] = bytes(RECORD-32)
    return clean


def field_vectors(data):
    """Skip the 16-float camera headers, leaving the 4-pixel inverse fields."""
    samples = 180 * 320
    if len(data) != (COUNT - 1) * (16 + samples * 4) * 4:
        raise ValueError("incomplete refined motion field")
    pairs = np.frombuffer(data, "<f4").reshape(COUNT - 1, -1)
    vectors = pairs[:, 16:].reshape(-1, 180, 320, 4)[..., :2]
    if not np.isfinite(vectors).all():
        raise ValueError("nonfinite motion vector")
    return vectors


def field_error(data, turn, degrees, *, roll=0):
    """Score the actual 4-pixel consensus field before any history rejection.

    The 16 floats at the start of each pair describe a separate fitted camera.
    Both the ray transform and visibility test are exclusive to this scorer.
    """
    vectors = field_vectors(data)
    expected, valid = expected_motion(turn, degrees, pitch=4, roll=roll)
    distances = np.linalg.norm(vectors[:, valid] - expected[valid], axis=-1)
    return dict(samples=distances.size, total=vectors[..., 0].size,
                over2=int(np.count_nonzero(distances > 2)),
                median=float(np.median(distances)) if distances.size else None,
                p95=float(np.percentile(distances, 95)) if distances.size else None)


def advect(field, xy):
    """One inverse step in input pixels, with bilinear clamp at field edges."""
    h, w = field.shape[:2]
    coord = np.clip(xy * .25 - .5, 0, (w-1, h-1))
    cell = coord.astype(np.intp)
    x0, y0 = cell.T
    x1, y1 = np.minimum(x0+1, w-1), np.minimum(y0+1, h-1)
    dx, dy = np.split(coord-cell, 2, axis=1)
    low = (1-dx)*field[y0, x0] + dx*field[y0, x1]
    high = (1-dx)*field[y1, x0] + dx*field[y1, x1]
    return xy + (1-dy)*low + dy*high


def inside(xy):
    """The projected center can be sampled without clamping."""
    return ((xy >= .5) & (xy <= (1279.5, 719.5))).all(axis=1)


def visible_history(start, turn, degrees, roll):
    """Count consecutive earlier views, returning the three-step projection too."""
    size = np.array((1280, 720))
    # The test has a constant step. All four windows see the same true
    # projection. Rotate the original rays without clipping to the viewport.
    focal, yaw = geometry(*turn)
    pose = step_matrix(yaw, degrees, roll)
    ray = np.column_stack((start - .5*size, np.full(len(start), focal)))
    actual = np.zeros(len(start), dtype=np.intp)
    for depth in range(3):
        ray = ray @ pose.T
        front = ray[:, 2] > 0
        ideal = ray[:, :2]*focal / np.where(front, ray[:, 2], 1)[:, None] + .5*size
        actual += (actual == depth) & front & inside(ideal)
    return actual, ideal


def output_history(turn, degrees, roll):
    """Label output pixel centers for scoring, in bounded strips of rows."""
    result = np.empty((1080, 1920), dtype=np.uint8)
    for top in range(0, len(result), 60):
        y, x = np.mgrid[top:top+60, :1920]
        start = (np.column_stack((x.ravel(), y.ravel())) + .5) * (2 / 3)
        steps, _ = visible_history(start, turn, degrees, roll)
        result[top:top+60] = steps.reshape(y.shape)
    return result


def region_errors(error, history):
    """Score all RGB pixels, including startup. Columns count possible prior views."""
    if error.shape[1:] != (*history.shape, 3) or history.ndim != 2:
        raise ValueError("expected RGB errors on the output grid")
    if history.dtype != np.uint8 or (history > 3).any():
        raise ValueError("expected zero to three prior views")
    rows = []
    for t, frame in enumerate(error):
        labels = np.minimum(history, min(t, 3)).ravel()
        squared = np.sum(np.square(frame, dtype=np.float32), axis=-1)
        large = np.max(np.abs(frame), axis=-1) > 16
        rows.append(dict(pixels=np.bincount(labels, minlength=4).tolist(),
                         rgb_sse=np.bincount(labels, weights=squared.ravel(), minlength=4).tolist(),
                         over16=np.bincount(labels[large.ravel()], minlength=4).tolist()))
    return rows


def history_coverage(data, turn, degrees, *, roll=0):
    """How many earlier frames can actually see each point on the dome?

    Compare geometric access before trust, tap selection and any rejection.
    Use input pixel centers as the bounds on *every* hop, including the first.
    An out-of-bounds point cannot return even if a later step re-enters.
    """
    vectors = field_vectors(data)
    y, x = np.mgrid[2:720:4, 2:1280:4]
    start = np.column_stack((x.ravel(), y.ravel())).astype(float)
    actual, ideal = visible_history(start, turn, degrees, roll)

    counts = np.zeros((4, 4), dtype=np.int64)
    errors = []
    for end in range(3, COUNT):
        xy = start
        predicted = np.zeros_like(actual)
        for depth in range(3):
            xy = advect(vectors[end-1-depth], xy)
            predicted += (predicted == depth) & inside(xy)
        counts += np.bincount(4*actual + predicted, minlength=16).reshape(4, 4)
        both = (actual == 3) & (predicted == 3)
        errors.append(np.linalg.norm(xy[both] - ideal[both], axis=1))
    distances = np.concatenate(errors)
    return dict(counts=counts.tolist(), total=int(counts.sum()),
                false_full=int(counts[:3, 3].sum()), lost_full=int(counts[3, :3].sum()),
                shared_full=distances.size, over2=int(np.count_nonzero(distances > 2)),
                p95=float(np.percentile(distances, 95)) if distances.size else None)


def replay(live, raw, motion, profile, *, field=False):
    # The reference is never written into the replay directory. Each new
    # process starts a fresh stream with exactly the same real endpoints.
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "input.rgba").write_bytes(raw)
        if motion is not None:
            (folder / "motion.bin").write_bytes(motion)
        cmd = [live, "--sr-field" if field else "--sr-lab", folder, "720", profile, "ZeroSR15.z15"]
        run = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if run.returncode:
            raise RuntimeError(run.stdout[-450:] + run.stderr[-450:])
        if field:
            return (folder / profile / "ZeroSR15.field.f32").read_bytes()
        path = folder / profile / "ZeroSR15.rgba"
        return np.fromfile(path, "u1").reshape(COUNT, 1080, 1920, 4)


def compare(live, producer, turn, *, cables=True, detail=False, method="pivot2",
            degrees=0, roll=0, modes=(57, 58), wide_search=False, bridge=False, lines2=False,
            lines3=False, fields=False, lines4=False, both_bridges=False, coverage=False, regions=False):
    bridge = bridge or both_bridges
    if (wide_search or bridge or lines2 or lines3 or lines4) and method != "lines":
        raise ValueError("wide search, bridge and versioned Lines profiles require Lines")
    raw = render(turn, cables, degrees=degrees, roll=roll).tobytes()

    def export(mode):
        result = subprocess.run([*producer, str(mode)], input=raw, capture_output=True, check=True)
        if len(result.stdout) != (COUNT-1)*RECORD:
            raise ValueError("incomplete motion export")
        return result.stdout

    if len(modes) != 2 or modes[0] == modes[1]:
        raise ValueError("compare two distinct motion modes")
    variants = {f"mode{mode}": export(mode) for mode in modes}
    labels = output_history(turn, degrees, roll) if regions else None
    start = 0 if roll or regions else 4
    truth = render(turn, cables, reference=True, degrees=degrees, roll=roll)[start:].astype("f")
    result = {"displacement": turn[0], "curvature": turn[1], "degrees": degrees,
              "cables": cables, "method": method, "detail": detail}
    if roll:
        # Report the whole sequence, including cold start. A producer reset
        # is indexed by the later real frame, one after its flag index.
        result.update(roll=roll, focal=geometry(*turn)[0], curvature=turn[1] if turn[0] else 0,
                      frame_mse={})
    for key, data in variants.items():
        result[key + "_flags"] = list(data[16::RECORD])
        result[key + "_guide"] = camera_error(data, turn, degrees, roll=roll)
    controls = {"independent": None, "zero": clear_hints(variants[f"mode{modes[-1]}"])}
    if wide_search:
        controls["wide_search"] = None
    if bridge:
        # Reuse the exact bytes of the second estimator, including resets.
        controls["bridge"] = variants[f"mode{modes[-1]}"]
    profiles = {"independent": method, "wide_search": "lines-wide", "bridge": "lines-bridge"}
    for name, enabled in (("lines2", lines2), ("lines3", lines3), ("lines4", lines4)):
        if enabled:
            controls[name] = None
            profiles[name] = name
            if bridge:
                controls[name + "_bridge"] = controls["bridge"]
                profiles[name + "_bridge"] = name + "-bridge"
    if both_bridges:
        # The checked profiles above use a different seed path. Replay both
        # endpoint estimators through each requested bridge with its own cuts.
        for name, profile in list(profiles.items()):
            if profile.endswith("-bridge") and name in controls:
                old = name + "_old"
                controls[old] = variants[f"mode{modes[0]}"]
                profiles[old] = profile
    for name, data in {**controls, **variants}.items():
        profile = profiles.get(name, method + "-checked") + ("+" if detail else "")
        rgb = replay(live, raw, data, profile)
        error = rgb[start:, :, :, :3] - truth
        mse = np.mean(error**2, axis=(1, 2, 3), dtype=np.float64)
        if regions:
            result[name + "_regions"] = region_errors(error, labels)
        if roll:
            result["frame_mse"][name] = mse.tolist()
        if not start:
            mse = mse[4:]
        result[name] = float(np.mean(10*np.log10(255**2/mse)))
        if fields or coverage:
            # An explicit producer reset leaves no valid field at that pair.
            # The diagnostic runner refuses discontinuous streams.
            if data is not None and any(flag & 4 for flag in data[16::RECORD]):
                result[name + "_field"] = {"skipped": "producer reset"}
                if coverage:
                    result[name + "_coverage"] = {"skipped": "producer reset"}
            else:
                payload = replay(live, raw, data, profile, field=True)
                result[name + "_field"] = field_error(payload, turn, degrees, roll=roll)
                if coverage:
                    result[name + "_coverage"] = history_coverage(payload, turn, degrees, roll=roll)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("live", type=Path)
    parser.add_argument("producer", help="executable name or path in the producer's environment")
    parser.add_argument("--wsl", action="store_true", help="run the producer in WSL")
    parser.add_argument("--detail", action="store_true")
    parser.add_argument("--smooth", action="store_true", help="remove the sharp silhouettes and cables")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--all", action="store_true", help="run all turns in the selected set")
    selection.add_argument("--case", type=int, metavar="INDEX",
                           help="run one zero-based route in the selected set (default 0)")
    series = parser.add_mutually_exclusive_group()
    series.add_argument("--diagonal", action="store_true", help="compare 59 and 60 on mixed-axis turns")
    series.add_argument("--wide", action="store_true", help="test a second group of harder mixed turns")
    series.add_argument("--rolling", action="store_true", help="add roll or rotate about the optical axis")
    parser.add_argument("--modes", type=int, nargs=2, metavar=("OLD", "NEW"),
                        choices=(48, *range(52, 65)), help="override the default producer pair, e.g. 63 64")
    parser.add_argument("--method", choices=("pivot2", "lines"), default="pivot2")
    parser.add_argument("--wide-search", action="store_true",
                        help="also run Lines with wide independent search on the same frames")
    parser.add_argument("--bridge", action="store_true",
                        help="check the second producer's hints on both the 16- and 4-pixel grids")
    parser.add_argument("--both-bridges", action="store_true",
                        help="run --bridge with both streams, suffixing the first producer's scores with _old")
    parser.add_argument("--lines2", action="store_true",
                        help="add Lines 2 with independent search and, with --bridge, the same pair records")
    parser.add_argument("--lines3", action="store_true",
                        help="add Lines 3 with independent search and, with --bridge, the same pair records")
    parser.add_argument("--lines4", action="store_true",
                        help="add Lines 4 with independent search and, with --bridge, the same pair records")
    parser.add_argument("--fields", action="store_true",
                        help="score refined vectors on pairs with a visible preceding surface")
    parser.add_argument("--coverage", action="store_true",
                        help="include --fields and trace three preceding observations through the fields")
    parser.add_argument("--regions", action="store_true",
                        help="score RGB by geometrically visible history, including startup")
    args = parser.parse_args()
    if (args.wide_search or args.bridge or args.both_bridges or args.lines2 or
            args.lines3 or args.lines4) and args.method != "lines":
        parser.error("wide search, bridges and --lines2 through --lines4 require --method lines")
    modes = (60, 61) if args.rolling else (59, 60) if args.diagonal or args.wide else (57, 58)
    if args.modes:
        if args.modes[0] == args.modes[1]:
            parser.error("compare two distinct motion modes")
        modes = tuple(args.modes)
    command = ["wsl.exe", "--exec", args.producer] if args.wsl else [args.producer]
    turns = WIDE if args.wide else DIAGONAL if args.diagonal else tuple((*turn, 0) for turn in TURNS)
    routes = ROLLING if args.rolling else tuple((*t, 0) for t in turns)
    if not args.all:
        index = 0 if args.case is None else args.case
        if not 0 <= index < len(routes):
            parser.error(f"--case must be in the range 0 to {len(routes)-1} for this set")
        routes = (routes[index],)
    for displacement, curve, degrees, roll in routes:
        result = compare(args.live.resolve(), command, (displacement, curve), cables=not args.smooth,
                         detail=args.detail, method=args.method, degrees=degrees, roll=roll,
                         modes=modes, wide_search=args.wide_search, bridge=args.bridge,
                         lines2=args.lines2, lines3=args.lines3, lines4=args.lines4, fields=args.fields,
                         both_bridges=args.both_bridges, coverage=args.coverage, regions=args.regions)
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
