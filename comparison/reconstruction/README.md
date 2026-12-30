# Compare ZeroSR reconstruction under motion

**Beam recovers 14–15% of Arc’s remaining contrast gap to Balanced on
the six original sharp pans at 1.5×.** Beam lowers all four pooled
errors on those pans, all nine sharp pans and all nine averaged pans.
Small averaged patches and some skips remain harder. Android
profiles are unchanged.

The [matching integration](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/c0cdf381cc35c1401ed5820846b6703ad94b2092/integration/droiddeck-dev/zerosr/measurements/BEAM.md)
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
python3 comparison/reconstruction/compare.py --html beam.html
python3 comparison/reconstruction/compare.py --route worker --sheets
python3 comparison/reconstruction/compare.py --kit ../zerofg-neuron-plus --sheets --json
python3 -m unittest discover -s comparison/reconstruction
```

The integration test uses the adjacent checkout or `ZEROFG_KIT`.
Use integration commit `c0cdf381cc35c1401ed5820846b6703ad94b2092`
to reproduce these results. The JSON output retains unrounded values,
the Beam and Arc executable digests, static compiler counters and the quality frontier for each comparison.

Open the generated `beam.html` locally or through a remote file preview.
It embeds the scores and phase streams and makes no network requests.
Choose Arc, Prism, Lift, Focal or Balanced as the baseline for the detail
and scale comparisons. Select the route, input and pan. Try the original
six first, then look at individual pans. The register table shows
offline estimates for one compiler and GPU identity.

In the recovery section, **New patches** opens the Signal set. Switch
between four deliveries of the same patches. **Next example** can find
cases with higher or lower RMS, fewer or more phase errors, and cases
where tracking improves but RMS rises. Try **Shorter burst error**
and **Correct phase, higher RMS** to see how those measures differ.
Choose **All clips** to include the older controls. The filter only
affects navigation. Totals cover the entire selected event group.
The breakdown counts clips that improve, tie or regress separately
for phase misses and image RMS. In JSON each `paired` entry stores the
three counts in that order.
The outlined column marks the first disruption. Select a phase to
inspect its error. The report always includes individual pans.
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

| Set | GPU contrast | GPU cycle | Integer contrast | Integer cycle |
|---|---:|---:|---:|---:|
| Six sharp · Balanced | 0.4289 | 2.492 | 0.4460 | 2.481 |
| Six sharp · Arc | 0.3677 | 1.692 | 0.3834 | 1.681 |
| Six sharp · Beam | 0.3763 | 1.684 | 0.3927 | 1.674 |
| Nine sharp · Balanced | 0.4789 | 5.135 | 0.4845 | 5.080 |
| Nine sharp · Arc | 0.4373 | 3.705 | 0.4427 | 3.657 |
| Nine sharp · Beam | 0.4411 | 3.699 | 0.4468 | 3.650 |
| Nine averaged · Balanced | 0.3351 | 2.117 | 0.3470 | 2.140 |
| Nine averaged · Arc | 0.3439 | 1.554 | 0.3546 | 1.557 |
| Nine averaged · Beam | 0.3468 | 1.545 | 0.3578 | 1.548 |

Beam and Balanced are the two remaining choices on the sharp
frontier for the original six and all nine. On the nine averaged
pans Beam leads on all five pooled measures. This comparison
excludes runtime cost.

The recovered share uses unrounded contrast and divides Beam’s gain
over Arc by the gap from Arc to Balanced. Sharp contrast remains below
Balanced. The large sharp vertical half-pixel pan changes by less than
0.0001 in cycle error, while the fast −1.5 horizontal pan is about 1.8%
worse than Arc on cycle. On smaller averaged patches moving in both
directions, contrast improves but cycle error rises by 1.49% on GPU
and 1.89% on integer.

### Nine scales

The output is 384 × 288 with twelve pans per width. The default percent
change is from Arc to Beam. The JSON also compares against Balanced,
Focal, Lift and Prism. The three widths where the displays differ are
shown below. Negative means less error.

| Width | Route | Image | Adjacent | Cycle |
| --- | --- | ---: | ---: | ---: |
| 252 | GPU | +0.35% | −0.16% | +0.65% |
| 252 | Integer | +0.38% | −0.11% | +0.72% |
| 256 | GPU | +0.13% | −0.12% | −0.17% |
| 256 | Integer | +0.14% | −0.12% | −0.20% |
| 260 | GPU | +0.05% | −0.67% | −0.43% |
| 260 | Integer | +0.08% | −0.63% | −0.44% |

At widths 128, 192, 240, 272, 288 and 320 the 144 displays and stored
histories match Arc exactly. The phase streams match across all 216
scale replays. Balanced has no recorded history hashes.

### Missed projections

The six recovery values count wrong phases before and after disruption,
affected clips, RMS on the first surviving frame, RMS across recovery
and clips ending wrong. Lower is better. The tables below show Arc → Beam.
A clean clip has no errors from the disruption onward. A clip can have
a wrong phase early and still end correctly.

The older 224 clips form the combined result. Both models miss 41
phases on the first affected frame. Across recovery, 24 clips have
fewer phase errors and nine have more. Image RMS falls in 151, ties
in one and rises in 72. Pulse, Surge, Transfer
and Signal are separate. Phase, Revised and Surge keep Focal
reconstruction with the Lift, Prism and Arc phase rules respectively.

| Test | Clips | Wrong | Clean | End | First | RMS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Combined | 224 | 255 → 201 | 151 → 161 | 15 → 5 | 3.008 → 3.030 | 2.888 → 2.762 |
| Triple | 16 | 35 → 26 | 9 → 9 | 2 → 0 | 2.941 → 2.965 | 2.944 → 2.763 |
| Split | 16 | 32 → 25 | 6 → 8 | 0 → 0 | 3.704 → 3.747 | 3.541 → 3.359 |
| Stalled | 16 | 6 → 3 | 13 → 14 | 2 → 0 | 2.163 → 2.141 | 2.568 → 2.481 |
| Restart | 16 | 13 → 6 | 12 → 15 | 2 → 0 | 2.516 → 2.454 | 2.426 → 2.170 |

Pair and Rapid add two and four wrong frames respectively. The
first affected frame on Split is worse despite lower RMS over
recovery. Transfer acceleration improves from nine to two phase errors,
while isolated skips on the same patches rise from 13 to 14.

Signal uses 24 additional groups of twelve patches. Each group keeps
the same starting phase, velocity and footprint across a single skip,
acceleration, two bursts and two stalls. The two footprints use
different content. The patches come from the Sintel training split
and are disjoint from the fit rows and earlier small-patch sets.
The builds were frozen before scoring these 96 cases.

Beam reduces phase errors on six of the 96 clips and ties on the other
90. The gain is concentrated. Two burst clips account for all eleven
saved frames. On clip 86 the seven-frame error at 25–31 shrinks to
frames 29–30. Stall 27 recovers both final frames. Both builds have
24 wrong frames before disruption.

Recovery RMS improves in 60 clips and rises in 36. The sharp single
skips are still a weak point, with RMS rising from 2.741 to 2.746.
On clip 36 both models follow every phase correctly but RMS rises
from 4.432 to 4.612. On the averaged single skips it falls from 2.196
to 2.073. Six clips still end out of phase, four after stalls.

| Test | Clips | Wrong | Clean | End | First | RMS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| New patches | 96 | 106 → 87 | 67 → 71 | 8 → 6 | 2.833 → 2.712 | 2.756 → 2.630 |
| Isolated | 24 | 15 → 15 | 18 → 18 | 0 → 0 | 3.083 → 3.069 | 2.484 → 2.433 |
| Acceleration | 24 | 10 → 5 | 19 → 21 | 0 → 0 | 2.788 → 2.319 | 2.478 → 2.304 |
| Burst | 24 | 48 → 37 | 12 → 13 | 3 → 2 | 3.083 → 3.069 | 3.154 → 2.991 |
| Stall | 24 | 33 → 30 | 18 → 19 | 5 → 4 | 2.304 → 2.284 | 2.850 → 2.738 |

### Register pressure

The static compiler report uses a local Mesa 25.0.0-devel Turnip build
with an emulated Adreno 740. Both display shaders drop from 48 to 24
registers and rise from two to four maximum waves per core. Instruction
counts increase. The phase pass still uses 48 registers and processes
eleven pixels instead of nine. The JSON includes the shader digests
and counters. Hardware precision, timing, power and late replies remain
unmeasured here.

Sintel © Blender Foundation, www.sintel.org, CC BY 3.0. The report
contains measurements only.
