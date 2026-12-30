# Compare ZeroSR reconstruction under motion

**Flint improves contrast and all four motion error measures over
Beam on the six original sharp pans at 1.5×.** Balanced still carries
more sharp detail. Across nine pans Beam also remains competitive.
A new test shows why recovering from repeated pauses requires
distinguishing a queue from a catch-up. Android profiles are unchanged.

The [matching integration](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/1b60d6d0100c992ddbfbe6347a9dceb676843352/integration/droiddeck-dev/zerosr/measurements/FLINT.md)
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
python3 comparison/reconstruction/compare.py --html flint.html
python3 comparison/reconstruction/compare.py --route worker --sheets
python3 comparison/reconstruction/compare.py --kit ../zerofg-neuron-plus --sheets --json
python3 -m unittest discover -s comparison/reconstruction
```

The integration test uses the adjacent checkout or `ZEROFG_KIT`.
Use integration commit `1b60d6d0100c992ddbfbe6347a9dceb676843352`
to reproduce these results. The JSON output retains unrounded values,
the three executable digests, static compiler counters and the quality
frontier for each comparison.

Open the generated `flint.html` locally or through a remote file preview.
It embeds the scores and phase streams and makes no network requests.
Choose Beam, Arc, Prism, Lift, Focal or Balanced for the detail and scale
comparisons. Start with the original six, then inspect sharp pans 2
and 5 individually. The register table shows offline estimates for
one compiler and GPU identity.

The recovery section opens on **Wrong after pause**. The first
release plays the next queued picture. The second catches up. Look at
the blue bars on the timeline and try **Catch up twice** on the same
patches. **Stall recovery** shows a case where Flint’s preference for
catch-up helps. Select any phase for the image error on that arrival.

**Next example** searches for a gain or regression for the first
model against the second. Try Margin vs Flint, then Flint vs Beam.
**All clips** includes older controls. A comparison only searches
clips available for both models. Totals always cover the full event
group. Each `paired` entry in JSON counts improvements, ties and
regressions for Flint against Beam, separately for phase misses and
image RMS. The release counts compare all three programs.

Use a new filename for each run. The HTML template in this directory
needs the data from the command above.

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
| Six sharp · Lab 13 Full | 0.3253 | 2.384 | 0.3253 | 2.384 |
| Six sharp · Balanced | 0.4289 | 2.492 | 0.4460 | 2.481 |
| Six sharp · Arc | 0.3677 | 1.692 | 0.3834 | 1.681 |
| Six sharp · Beam | 0.3763 | 1.684 | 0.3927 | 1.674 |
| Six sharp · Flint | 0.3778 | 1.678 | 0.3945 | 1.668 |
| Nine sharp · Lab 13 Full | 0.3925 | 4.521 | 0.3925 | 4.521 |
| Nine sharp · Balanced | 0.4789 | 5.135 | 0.4845 | 5.080 |
| Nine sharp · Arc | 0.4373 | 3.705 | 0.4427 | 3.657 |
| Nine sharp · Beam | 0.4411 | 3.699 | 0.4468 | 3.650 |
| Nine sharp · Flint | 0.4410 | 3.694 | 0.4467 | 3.646 |
| Nine averaged · Lab 13 Full | 0.2888 | 1.848 | 0.2888 | 1.848 |
| Nine averaged · Balanced | 0.3351 | 2.117 | 0.3470 | 2.140 |
| Nine averaged · Arc | 0.3439 | 1.554 | 0.3546 | 1.557 |
| Nine averaged · Beam | 0.3468 | 1.545 | 0.3578 | 1.548 |
| Nine averaged · Flint | 0.3458 | 1.537 | 0.3568 | 1.540 |

Lab 13 Full is the same reference in both columns. Balanced and
Flint form the quality frontier on the original six sharp pans.
Flint recovers 2.9% on GPU and 3.3% on integer of Beam’s remaining
contrast gap to Balanced. These figures divide the contrast gain
over Beam by the difference between Balanced and Beam using unrounded
values. Cycle error falls 0.35% and 0.33% respectively.

On the −1.5 horizontal pan, sharp contrast rises 2.6–2.8% and cycle
error falls about 1.2%. At +1.25 horizontally, the added contrast
costs about 1.2% in cycle error. The vertical half-pixel output
matches Beam exactly. Across all nine sharp pans, Beam retains
slightly higher contrast. On the nine averaged pans, Flint reduces
cycle error by 0.53% but increases image error 0.08–0.09%.
The sharp frontier expands to Balanced, Beam and Flint and the
averaged frontier contains Beam and Flint on both routes.

### Nine scales

At 384 × 288 output with twelve pans per width, these are the three
widths where Flint changes the picture or saved history compared
with Beam. Positive changes indicate higher error.

| Width | Route | Image | Adjacent | Cycle |
| --- | --- | ---: | ---: | ---: |
| 252 | GPU | +0.164% | +0.064% | +0.178% |
| 252 | Integer | +0.156% | +0.041% | +0.155% |
| 256 | GPU | +0.137% | +0.061% | +0.020% |
| 256 | Integer | +0.148% | +0.060% | +0.057% |
| 260 | GPU | +0.073% | +0.041% | +0.004% |
| 260 | Integer | +0.069% | +0.030% | +0.031% |

At 128, 192, 240, 272, 288 and 320 the 144 displays and histories
match exactly. All 216 phase streams match. The JSON includes five
other baselines. Balanced has no recorded history digests.

The separate small-patch test uses six velocities with both signs.
On averaged patches, Flint recovers most of Beam’s cycle deficit
against Arc. It still trails Arc by 0.24% on GPU and 0.42% on integer.
Contrast on both footprints falls relative to Beam.

### Missed projections

In order, the six recovery values count wrong phases before and after
disruption, clips affected after disruption, image RMS at the first
affected arrival, image RMS throughout recovery and clips ending
wrong. Lower is better. The table shows Beam → Flint. Clean counts
clips with no errors from disruption onward, so higher is better.

| Test | Clips | Wrong | Clean | End | First | RMS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Combined | 224 | 201 → 208 | 161 → 158 | 5 → 6 | 3.030 → 3.009 | 2.762 → 2.768 |
| Pair | 16 | 24 → 25 | 10 → 10 | 0 → 0 | 3.537 → 3.534 | 3.043 → 3.152 |
| Rapid | 16 | 21 → 19 | 9 → 10 | 1 → 1 | 2.373 → 2.374 | 2.832 → 2.737 |
| Split | 16 | 25 → 26 | 8 → 6 | 0 → 0 | 3.747 → 3.747 | 3.359 → 3.348 |
| More skips | 16 | 10 → 8 | 10 → 11 | 0 → 0 | 3.440 → 3.439 | 2.835 → 2.750 |
| Signal | 96 | 87 → 76 | 71 → 72 | 6 → 4 | 2.712 → 2.780 | 2.630 → 2.574 |
| Signal burst | 24 | 37 → 39 | 13 → 12 | 2 → 2 | 3.069 → 3.067 | 2.991 → 3.001 |
| Signal stall | 24 | 30 → 16 | 19 → 22 | 4 → 2 | 2.284 → 2.284 | 2.738 → 2.461 |

Combined covers the earlier 224 clips. Flint reduces phase errors
in five, ties in 210 and regresses in nine. It recovers faster on
rapid skips but adds seven misses on the Drain test alone. Pulse,
Surge, Transfer and Signal contribute 232 additional development
clips. Three Signal stall clips account for all 14 saved frames.
Phase, Revised and Surge keep Focal reconstruction and use the Lift,
Prism and Arc phase rules respectively.

### Two releases

The new 64 clips pair four deliveries on each of 16 previously unused
patch sets. Each quartet has fixed motion, footprint and start. Queued
and Caught repeat twice, release, take an ordinary step, repeat twice
and release again. Queued advances one step on both releases, Caught
advances three, Mixed takes one then three. Rapid skips six pictures
over seven arrivals with no holds. This tests different patches from
the same Sintel bank. It does not measure new games.

Flint favours catch-up after two repeats. Margin changes only that
decision, requiring a 16% residual advantage either way and retaining
the earlier motion decision on close calls. Both rules were fixed
before reading the new results. Margin ran on the 64 new clips and
all 88 earlier controls containing repeats. The comparison excludes
it from groups with incomplete observations.

Read the next two tables as **Beam → Flint → Margin**. Drain and
Stall are the two older controls most affected by the release rule.

| Test | Clips | Wrong | Clean | End | RMS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Drain | 16 | 9 → 16 → 9 | 11 → 9 → 11 | 0 → 0 → 0 | 2.529 → 2.657 → 2.529 |
| Stall | 24 | 30 → 16 → 32 | 19 → 22 → 18 | 4 → 2 → 5 | 2.738 → 2.461 → 2.775 |
| New Set | 64 | 61 → 92 → 61 | 52 → 41 → 52 | 2 → 6 → 2 | 2.426 → 2.578 → 2.416 |
| Queued | 16 | 8 → 25 → 8 | 15 → 8 → 15 | 0 → 2 → 0 | 2.264 → 2.616 → 2.263 |
| Caught | 16 | 10 → 10 → 10 | 15 → 15 → 15 | 1 → 1 → 1 | 2.205 → 2.167 → 2.162 |
| Mixed | 16 | 8 → 22 → 8 | 15 → 11 → 15 | 0 → 2 → 0 | 2.245 → 2.555 → 2.241 |
| Rapid | 16 | 35 → 35 → 35 | 7 → 7 → 7 | 1 → 1 → 1 | 2.920 → 2.920 → 2.920 |

First and Second count misses on the two releases out of 16 each.
Interval includes the first release and the next ordinary arrival.
Remainder covers the second release through the end. These counts
exclude the held frames.

| Delivery | First | Interval | Second | Remainder |
| --- | ---: | ---: | ---: | ---: |
| Queued | 1 → 5 → 1 | 2 → 8 → 2 | 1 → 4 → 1 | 2 → 9 → 2 |
| Caught | 1 → 1 → 1 | 2 → 2 → 2 | 1 → 1 → 1 | 4 → 4 → 4 |
| Mixed | 1 → 5 → 1 | 2 → 8 → 2 | 1 → 3 → 1 | 2 → 6 → 2 |

Flint adds 31 misses across eleven of the new runs. Margin restores
Beam’s phase stream in all 64. RMS improves by 0.44% overall, with
13 wins, 32 ties and 19 regressions. Margin gives up Flint’s Signal
stall gains. All three miss 35 phases on the new rapid sequence.
Beam has the lowest image error on that sequence before rounding.

### Register pressure

The compiler report uses a local Mesa 25.0.0-devel Turnip build with
an emulated Adreno 740. Grouping the phase shader’s 40-tap loop in
batches of eight cuts register use from 48 to 24. The maximum waves
per core rise from two to four. Both display passes stay at 24
registers and four waves. Flint adds display instructions and takes
384 additional texture samples per phase fragment when testing a
two-repeat release. These static counters cannot establish device
speed or energy use. Late worker replies remain untested.

Sintel © Blender Foundation, www.sintel.org, CC BY 3.0. The report
contains measurements only.
