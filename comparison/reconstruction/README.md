# Compare ZeroSR reconstruction under motion

**Prism recovers about 11% of the contrast gap between Lift and
Balanced on nine sharp pans at 1.5×.** Four-frame error improves on
both routes. Lift still preserves more contrast on the original six.
The revised phase rule alone gives the lowest recovery error. These
are untimed host experiments. Android profiles remain unchanged.

The [matching integration](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/e2defaf544f50b3a545110ceff4f5310ef92aad6/integration/droiddeck-dev/zerosr/measurements/PRISM.md)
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
python3 comparison/reconstruction/compare.py --html prism.html
python3 comparison/reconstruction/compare.py --route worker --sheets
python3 comparison/reconstruction/compare.py --kit ../zerofg-neuron-plus --sheets --json
python3 -m unittest discover -s comparison/reconstruction
```

The integration test uses the adjacent checkout or `ZEROFG_KIT`.
Use integration commit `e2defaf544f50b3a545110ceff4f5310ef92aad6`
to reproduce these results. The JSON output retains unrounded values,
both trial executable digests and the quality frontier for each comparison.

Open the generated `prism.html` locally or through a remote file preview.
It embeds the scores and phase streams and makes no network requests.
Choose Lift, Focal or Balanced as the baseline for the detail and
small-pan deltas. Select a route, footprint and pan. In the recovery
section, try Isolated miss and compare Phase with Revised.
The highlighted column marks the first disruption. Select a phase for
the error on that frame. The report always includes individual pans.
Choose a new filename on each run. The template in this folder needs
the data from the command above.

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

## Results

On both routes the nine sharp pans leave Balanced and Prism on the
frontier. Balanced leads on contrast. Prism improves all five measures
over Lift. The following values pool the patches, so detailed scenes
have more influence on contrast than quiet ones.

| Sharp input | GPU contrast | GPU cycle | Integer contrast | Integer cycle |
|---|---:|---:|---:|---:|
| Lab 13 Full | .3925 | 4.521 | .3925 | 4.521 |
| Balanced | .4789 | 5.135 | .4845 | 5.080 |
| Focal | .4144 | 4.022 | .4194 | 3.968 |
| Lift | .4253 | 3.783 | .4309 | 3.735 |
| Prism | .4311 | 3.731 | .4366 | 3.683 |

- On the vertical half-pixel pan, cycle error falls from 4.023 to 3.979
  on GPU and 3.973 to 3.935 on integer. Contrast rises to .4409 and .4420.
- Across the original six sharp pans, motion error falls but contrast
  slips from .3470 to .3400 GPU and .3644 to .3563 integer. Lift stays
  on that frontier. On the nine averaged pans, Prism gains contrast but
  loses 0.70–0.77% on cycle error.

## Small patches

The sweep to 384 × 288 pools twelve clips per scale. The CLI reports
percentage changes from Lift. Lower is better. The JSON includes
comparisons to Focal and Balanced under `against`. The Balanced records
contain display digests only, so its history count is omitted.

At widths 252, 256 and 260 Prism cuts cycle error 4.29–5.68% versus
Lift. It also beats Focal at 252 and 256. At 260 it still trails Focal
by 0.11% GPU and 0.24% integer. All six other widths reproduce Lift’s
displays and stored histories exactly.

The `reverse` tables use 24 additional pans with six velocities in both
directions at 1.5×. Each direction uses different patches. Both footprints
reduce all four errors versus Lift on both routes when pooled. Sharp
contrast decreases slightly on both. The main pans and sweep informed
development. The reverse and acceleration checks followed the fit.

## Recovery

The recovery tables always use the integer worker with on-time replies.
They count wrong phases before disruption, wrong phases from disruption
onward, affected clips, first surviving picture RMS, recovery RMS and
clips ending wrong. Lower is better. RMS gives each clip equal weight.
A game picture may repeat or be skipped. Delayed worker replies remain
untested.

**Phase** and **Revised** use Focal reconstruction with the Lift and
Prism phase rules respectively. Across 224 earlier clips, Revised cuts
misses from 256 to 255. Only `skip 4` changes. Frame 22 now recovers
immediately, matching Focal. Split bursts stay at 32 misses and stalls
at six. Fifteen clips still end wrong. Revised is the sole remaining
choice on the combined recovery frontier with 2.861 RMS. The full Prism
replay has the same phase decisions and 2.881 RMS, down from Lift’s 2.901.

The 40 separate `pulse` controls compare skipped pictures with the same
camera displacement under normal jitter order. Only Focal, Phase and
Revised were replayed here. All three tie, with 11 wrong frames on
isolated skips and 20 during acceleration. These trials do not enter
the combined result. Other event breakdowns overlap their parent groups.
Routes without observations across a whole group are omitted.
