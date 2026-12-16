"""Replay the Neuron+ optical-axis survey through ZeroSR with or without moving neighbors.

Offline only. Requires the sibling producer tree for its procedural cases.
The same central input images occur in both histories. A different result
can come from the other five pairs, even with identical central records.
"""
import argparse
import json
import math
from pathlib import Path
import sys
import os

import stack_check as turns


def arc(source):
    """Keep views 3 and 4 exactly, including the survey's starting orientation."""
    f = source.focal
    shift, axis, roll = source.steps[3]
    yaw = math.atan(shift/f)
    speeds = (.12, .23, .51, 1., .68, .29)
    steps = [(f*math.tan(yaw*v), axis, roll*v) for v in speeds]
    steps[3] = source.steps[3]
    path = turns.CameraPath(f, steps)
    path.views = [source.views[3] @ pose for pose in path.views]
    # Avoid changing even the last bit at a rasterization boundary.
    path.views[3:5] = source.views[3:5]
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("live", type=Path)
    parser.add_argument("producer")
    parser.add_argument("--wsl", action="store_true")
    parser.add_argument("--modes", type=int, nargs=2, choices=turns.MODES, default=(66, 68))
    parser.add_argument("--suite", choices=("grid", "random"), required=True)
    parser.add_argument("--case", type=int, nargs="+", required=True)
    parser.add_argument("--path", choices=("single", "arc", "both"), default="both")
    parser.add_argument("--coverage", action="store_true")
    args = parser.parse_args()
    if args.modes[0] == args.modes[1]:
        parser.error("select two distinct producer modes")
    # Use the producer's seed, view and texture definitions without a copy.
    root = os.environ.get("ZEROFG_ROOT")
    producer_tree = Path(root) if root else Path(__file__).resolve().parents[3] / "zerofg-neuron-plus"
    survey = producer_tree / "bench/resident/adaptive/stack"
    if not (survey / "rolls.py").is_file():
        parser.error("set ZEROFG_ROOT to a Neuron+ checkout containing the rotation survey")
    sys.path.insert(0, str(survey.resolve()))
    try:
        import rolls
    finally:
        sys.path.pop(0)
    if any(i not in range(rolls.SUITES[args.suite]) for i in args.case):
        parser.error("case outside the selected rotation suite")
    cmd = ["wsl.exe", "--exec", args.producer] if args.wsl else [args.producer]
    for index in args.case:
        fov, source, cables = rolls.sample(turns, args.suite, index)
        for style in ("single", "arc"):
            if args.path not in ("both", style):
                continue
            path = source if style == "single" else arc(source)
            result = turns.compare(args.live.resolve(), cmd, path, cables=cables, method="lines",
                                   modes=args.modes, lines4=True, both_bridges=True,
                                   coverage=args.coverage)
            result.update(suite=args.suite, case=index, fov=fov, path=style, modes=args.modes)
            print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
