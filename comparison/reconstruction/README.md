# Compare ZeroSR reconstruction under motion

**Use Focal for the best overall motion scores in the nine-pan replay.
Keep Balanced as the sharp contrast reference and Crest as a control
for stalls.** These are untimed host experiments. The Android profiles
are unchanged.

The [matching integration](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/e56c774e65864f80b8410182699573274fc6d58a/integration/droiddeck-dev/zerosr/measurements/FOCAL.md)
contains the replay builders, network coefficients, measurements and
known regressions. This tool reads that checkout's observations and
runs its consistency checks before comparing candidates. No graphics
device, captures or internet access are required for scoring.

## Run

Use Python 3.11 or later with NumPy. Put the two repositories side by
side, or set `--kit` to a trusted Neuron+ repository. The tool imports
Python code from that path. From the ZeroSR root, run

```sh
python3 comparison/reconstruction/compare.py
python3 comparison/reconstruction/compare.py --route worker --sheets
python3 comparison/reconstruction/compare.py --kit ../zerofg-neuron-plus --sheets --json
python3 -m unittest discover -s comparison/reconstruction
```

The integration test uses the adjacent checkout or `ZEROFG_KIT`.
Use integration commit `e56c774e65864f80b8410182699573274fc6d58a`
to reproduce these results. The JSON output retains unrounded values,
the Focal executable digest and the frontier for each comparison.

## Read the tables

Each star marks a candidate on the Pareto frontier **within that table**.
A candidate drops out only if another is at least as good on every
measure and strictly better on one. Exact ties remain. There is no
weighting across measures, timing claim or statistical significance
threshold. Compare raw differences as well as stars.

The first tables cover 720p to 1080p with four-phase history.
GPU means the continuous shader and worker means the portable
integer reference. Both ran in software Vulkan. Each footprint has
nine pans, including six original pans and a vertical half-pixel pan
on sheet 8. Each sheet follows a different set of 192 Sintel patches.
The four RMS columns use 8-bit luminance units, lower is better.

| Detail values in output order | What they measure |
|---|---|
| Image | Error against the high-resolution target |
| Adjacent | Error change after registration to the preceding frame |
| Cycle | Error change four frames apart with exact integer alignment |
| Fine | Error in detail relative to four neighbors |
| Contrast | Target-aligned detail amplitude, closest to one wins |

On all nine sharp pans the GPU frontier contains Balanced and Focal.
On the original six it also contains Crest. Focal's contrast rises
from Crest's .3276 to .3338 there, but cycle error rises from 1.793
to 1.807. Balanced reaches .4289 contrast with 2.492 cycle error.
On sheet 8 Focal reduces cycle error from 4.330 to 4.006, below
Glide's 4.113 and Lab 13 Full's 4.481. The integer route shows
the same tradeoff. These observations informed development.

The recovery tables always use the integer route against Full.
The columns count wrong decisions before disruption, wrong decisions
from disruption onward, clips affected after disruption, first surviving
picture RMS, recovery RMS and clips ending wrong. Lower is better for all.
Recovery RMS gives each clip equal weight. The event rows are subsets
of the totals. For example, Focal cuts rapid mistakes from 44 to 17,
yet ends wrong on ten of 96 burst clips against nine for Crest.
On the 32 new clips it cuts mistakes from 82 to 75, with three extra
errors on the split schedule. Game pictures are skipped while the
integer worker replies on time. This leaves late NPU replies untested.
