#!/usr/bin/env bash
# CPU fixtures. Optional second checkout exercises the offline motion adapter.
set -euo pipefail
if (( $# > 1 )); then
    echo "usage: bash check.sh [NEURON_PLUS_ROOT]" >&2
    exit 2
fi
if (( $# )); then
    fg=$(cd "$1" && pwd)
    test -f "$fg/bench/resident/adaptive/pipeline.h" || {
        echo "expected a Neuron+ checkout at $fg" >&2
        exit 2
    }
fi
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
compile() {
    local name=$1
    shift
    "${CXX:-c++}" -std=c++17 -O2 -I. "$@" "$name.cpp" -o "$tmp/${name##*/}"
}
for name in networks/check_model networks/check_grid vulkan/check_coefficients vulkan/check_dma; do
    compile "$name"
    "$tmp/${name##*/}"
done
compile vulkan/check_replay_cache
"$tmp/check_replay_cache" "$tmp/cache"
if (( $# )); then
    compile shared_motion/check_neuron_pair -I"$fg" -pthread
    "$tmp/check_neuron_pair"
    compile shared_motion/neuron_motion -I"$fg" -pthread
    # Two identical 720p inputs must yield one 32-byte header and a 40x23 grid.
    head -c $((2 * 1280 * 720 * 4)) /dev/zero > "$tmp/inputs"
    "$tmp/neuron_motion" < "$tmp/inputs" > "$tmp/default"
    test "$(wc -c < "$tmp/default")" -eq $((32 + 40 * 23 * 8))
    "$tmp/neuron_motion" 52 < "$tmp/inputs" | cmp - "$tmp/default"
    for mode in 47 49 50 51 72 +52 052 52x; do
        if "$tmp/neuron_motion" "$mode" < "$tmp/inputs" > /dev/null; then
            echo "unexpected mode accepted: $mode" >&2
            exit 1
        fi
    done
fi
