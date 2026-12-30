# Compare ZeroSR reconstruction under motion

**Lift recovers some of Balanced's sharp detail at 1.5× while reducing
average motion error. For recovery after skips, the phase change alone
works better.** These are untimed host comparisons. Android profiles
remain unchanged.

The [matching integration](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/5d1e77f2aa0c98102e02b98aa0601fdb9e25b1ad/integration/droiddeck-dev/zerosr/measurements/LIFT.md)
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
python3 comparison/reconstruction/compare.py --html lift.html
python3 comparison/reconstruction/compare.py --route worker --sheets
python3 comparison/reconstruction/compare.py --kit ../zerofg-neuron-plus --sheets --json
python3 -m unittest discover -s comparison/reconstruction
```

The integration test uses the adjacent checkout or `ZEROFG_KIT`.
Use integration commit `5d1e77f2aa0c98102e02b98aa0601fdb9e25b1ad`
to reproduce these results. The JSON output retains unrounded values,
both trial executable digests and the quality frontier for each comparison.

Open the generated `lift.html` locally or through a remote file preview.
It embeds the scores and phase streams and makes no network requests.
Choose a route, footprint and pan, then select a split burst or stall.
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

Across the nine sharp pans, Balanced and Lift are the two remaining
choices on both routes under these measures. The same holds for the
original six. Lift closes about one sixth of the contrast gap to Balanced
on the full set. Four-frame error improves even on the original six.

| Sharp input | GPU contrast | GPU cycle | Integer contrast | Integer cycle |
|---|---:|---:|---:|---:|
| Lab 13 Full | .3925 | 4.521 | .3925 | 4.521 |
| Balanced | .4789 | 5.135 | .4845 | 5.080 |
| Focal | .4144 | 4.022 | .4194 | 3.968 |
| Lift | .4253 | 3.783 | .4309 | 3.735 |

Inspect the individual pans too. Sheet 6 accounts for much of the cycle
gain. On vertical sheet 8, sharp contrast rises but cycle worsens
4.006 → 4.023 GPU and 3.951 → 3.973 integer. Focal and Lift both
remain on the frontier for that sheet and for the averaged footprint.
These observations informed development.

The separate 384 × 288 sweep pools twelve clips per scale. Positive
percentages mean higher error. At widths 252, 256 and 260 the adjacent
error falls slightly while cycle error rises 3.90–4.85%. At the other
six widths all pictures and stored histories match Focal byte for byte.
The small sweep uses different patches from the 1080p test.

## Recovery

The recovery tables always use the integer worker with on-time replies.
They count wrong phases before disruption, wrong phases from disruption
onward, affected clips, first surviving picture RMS, recovery RMS and
clips ending wrong. Lower is better. RMS gives each clip equal weight.
A game picture may repeat or be skipped. Delayed worker replies remain
untested.

**Phase** uses Focal reconstruction with only Lift's phase correction.
Across 224 clips it cuts misses from 272 to 256 and recovery RMS from
2.883 to 2.862. Full Lift records the same misses with 2.901 RMS.
Crest has no observation on the 32 new schedules, so it is omitted
from that group and the combined result. Event rows overlap their
respective totals.

- On split bursts, Phase cuts misses from 40 to 32, below Crest's 37.
  Check `fresh 27` and `fresh 29`.
- After stalls, misses fall from ten to six and wrong endings from
  three to two. Check `pilot 2`. Crest ties on counts with slightly
  better RMS. Rapid and triple-skip scores match Focal.
- Phase changes only six clips. Five improve and `skip 4` newly misses
  frame 22. The new restart schedule still has two wrong endings.
