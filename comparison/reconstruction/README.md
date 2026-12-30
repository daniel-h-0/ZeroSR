# Compare ZeroSR reconstruction under motion

**Arc recovers 30–31% of Prism’s contrast gap to Balanced on the
original six sharp pans at 1.5×.** All four pooled errors decrease.
On averaged input Arc takes the lead on all five pooled measures.
False corrections during acceleration decrease, but the isolated-skip
gain varies across sets. Android profiles remain unchanged.

The [matching integration](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/97d6e454b17028547ef8e7192eed92ab6f92e9b5/integration/droiddeck-dev/zerosr/measurements/ARC.md)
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
python3 comparison/reconstruction/compare.py --html arc.html
python3 comparison/reconstruction/compare.py --route worker --sheets
python3 comparison/reconstruction/compare.py --kit ../zerofg-neuron-plus --sheets --json
python3 -m unittest discover -s comparison/reconstruction
```

The integration test uses the adjacent checkout or `ZEROFG_KIT`.
Use integration commit `97d6e454b17028547ef8e7192eed92ab6f92e9b5`
to reproduce these results. The JSON output retains unrounded values,
both trial executable digests and the quality frontier for each comparison.

Open the generated `arc.html` locally or through a remote file preview.
It embeds the scores and phase streams and makes no network requests.
Choose Prism, Lift, Focal or Balanced as the baseline for the detail and
small-pan deltas. Select a route, footprint and pan. In the recovery
section, try **Recovered skip** for Pulse 11. Select **Matched pair**,
then **Show skip** to switch events while keeping the patches and camera
fixed. **New patches** opens the later test with motion reversed.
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

The main pan tables cover 720p to 1080p with four-phase history.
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

The sharp frontier contains Balanced and Arc on both routes, for the
original six, all nine and the vertical half-pixel pan. Balanced retains
more contrast. Arc has lower error in the other four columns. Contrast
is pooled over patches, so high-detail patches have more influence.

| Pans | GPU contrast | GPU cycle | Integer contrast | Integer cycle |
|---|---:|---:|---:|---:|
| Six sharp · Lab 13 Full | .3253 | 2.384 | .3253 | 2.384 |
| Six sharp · Balanced | .4289 | 2.492 | .4460 | 2.481 |
| Six sharp · Lift | .3470 | 1.766 | .3644 | 1.759 |
| Six sharp · Prism | .3400 | 1.750 | .3563 | 1.739 |
| Six sharp · Arc | .3677 | 1.692 | .3834 | 1.681 |
| Nine sharp · Balanced | .4789 | 5.135 | .4845 | 5.080 |
| Nine sharp · Prism | .4311 | 3.731 | .4366 | 3.683 |
| Nine sharp · Arc | .4373 | 3.705 | .4427 | 3.657 |
| Nine averaged · Lift | .3288 | 1.574 | .3419 | 1.580 |
| Nine averaged · Prism | .3409 | 1.585 | .3526 | 1.592 |
| Nine averaged · Arc | .3439 | 1.554 | .3546 | 1.557 |

Arc closes about 13% of the remaining sharp contrast gap across all
nine pans. Contrast falls on sheets 6 and 7. Sharp cycle error rises
0.16–0.36% on sheets 0 and 7. On sheet 8, vertical half-pixel motion,
all five measures improve over Prism on both routes. All nine averaged
pans improve on four-frame stability against Prism.

## Small patches

The sweep to 384 × 288 pools twelve clips per scale. The default change
is from Prism to Arc in percent. Lower is better. The JSON includes
Lift, Focal and Balanced under `against`. Balanced has no history digest.
At widths 252, 256 and 260, Arc improves image, adjacent and cycle errors
against Prism on both routes. It also clears Focal’s cycle error at 260.
The other six widths reproduce every Prism display and history.

The `reverse` tables cover 24 more pans at 1.5×. Each footprint has
six velocities in both directions on different content. All four
pooled errors fall on each route and footprint against Prism. Sharp
contrast improves, but averaged contrast slips .4339 → .4332 GPU and
.4591 → .4569 integer. The large pans and sweep informed development.

## Recovery

The integer worker delivers on time throughout. Columns count wrong
phases before the disruption, wrong phases from disruption onward,
affected clips, first surviving picture RMS, recovery RMS and clips
ending wrong. Lower is better. RMS gives each clip equal weight.

Phase, Revised and Surge hold Focal reconstruction fixed with the Lift,
Prism and Arc phase rules respectively. The earlier 224 clips form
`combined`. Revised and Surge tie at 2.861 RMS, with 255 wrong phases
after disruption and 15 clips ending wrong. The complete models have
the same phase decisions. Recovery RMS rises from 2.881 for Prism to
2.888 for Arc. Split bursts still miss 32 frames and stalls six.

| Separate controls | Clips per event | Wrong after skip, Prism → Arc | Wrong during acceleration, Prism → Arc |
|---|---:|---:|---:|
| Pulse | 20 | 11 → 1 | 20 → 4 |
| Surge | 24 | 9 → 9 | 19 → 12 |
| Transfer | 24 | 13 → 13 | 12 → 9 |

Pulse changes patches between events. Surge pairs the same patches
and camera motion. Both informed the rule. Transfer uses new patches,
reverses motion and changes the starting phase after the models were
frozen. Skip RMS increases slightly on Transfer, 2.745 → 2.750.
These groups stay separate from `combined`. Event breakdowns overlap
their parent groups. Routes without observations across a whole group
are omitted.

These are quality replays. The offline Adreno compiler reported higher
register pressure for Arc. Hardware speed, power, precision and late
replies remain unqualified.
