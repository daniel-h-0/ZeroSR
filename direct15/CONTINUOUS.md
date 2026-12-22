# Continuous Grid Lite and Full

Choose the output geometry first. Both axes can vary independently. The
model works directly from the original scene, so 75% of 2048 × 1152
means 1536 × 864 input. The [fixed-ratio Vulkan runner](../vulkan/README.md)
accepts only 540p or 720p input and always outputs 1080p.

[Render an image](#render-an-image-on-cpu) · [Model](#model) · [Reproduce the checks](#reproduction-and-limits) · [Android NPU path](#npu-sr) · [Thor game measurements](#thor-game-measurements-2026-12-20-utc)

## Android resolution controls

In [DroidDeck Zero 04](https://github.com/daniel-h-0/zerofg-neuron-plus/releases/tag/dd-zero-04) (or [Zero 03](https://github.com/daniel-h-0/zerofg-neuron-plus/releases/tag/dd-zero-03)) choose **75%** or **Custom %** under Follow
screen or game resolution. Choose Grid Lite, Grid Full or NPU SR for ZeroSR. Use one
resolution control at a time. The in-game FSR/DLSS replacement and the
Neuron+ frame generator have independent sizing rules. A game's own mode can
override the requested dimensions. Check the live Zero summary for the
actual input, output and corrected frame count.

| Active output rectangle | Requested input at 75% |
|---|---|
| 1920 × 1080 | 1440 × 810 |
| 2048 × 1152 | 1536 × 864 |
| 2560 × 1600 | 1920 × 1200 |
| 1080 × 2400 | 810 × 1800 |

The percentage is per axis. Custom accepts 12.50 through 99.99%, within
DroidDeck's existing 8× limit. For 100% choose native. Follow stores a
percentage, game settings store the full precision divisor. Existing divider
choices retain their semantics. DroidDeck still rounds requests to even sides,
observes its minimum sizes and adapts to the available window. The compositor
uses the actual scene and destination, including odd sides or a letterboxed
viewport. It accepts the existing 64-pixel minimum and 4096-pixel output
limit per axis. No neural correction is requested at unity or if either
dimension shrinks. An unchanged axis alongside a growing one is supported.

The Kotlin regression covers all 8,750 two-decimal settings in both
controls on six panels, including portrait Follow. On 1920 × 1080 these
resolve to 1,262 distinct Follow sizes. For example, 99.98% and 99.99%
round back to native. The separate game resolution control clamps to
at least 320 × 240. Very small requests can change aspect ratio there.
The valid range of the selector describes geometry. Detail quality still
depends on the source and the trained range of the model.

## Render an image on CPU

Use a Python 3.10+ environment with NumPy and Pillow. In this directory,
give [render_grid.py](render_grid.py) an RGB image, a new PNG filename
and the output width and height. For a 1536 × 864 source, compare

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B render_grid.py input.png base.png 2048 1152 --mode base
python3 -B render_grid.py input.png lite.png 2048 1152 --mode lite
python3 -B render_grid.py input.png full.png 2048 1152 --mode full
```

This offline spatial comparison keeps the continuous head at **all**
ratios so it can be evaluated independently of every fixed-size path.
It accepts odd sides, portrait and independent axis scales. The base
is the clamped five-fetch filter. Both neural modes correct RGB using
one residual from Rec.709 luma. The output retains the source at unity.
The renderer requires Pillow mode `RGB`. It rejects grayscale, palette and
RGBA files, downscaling on either axis and existing output files.

A 128 × 128 destination tile uses the full frame's sample centers.
Its source patch includes a halo large enough for the model, two
convolutions for Lite and five for Full. Each tile clips this halo at
the real frame boundaries. Peak scratch storage is independent of frame
area. Source and output images still occupy full frames in memory.

For inference, combine the three scale terms once per geometry, project
each of the four neighboring feature vectors to nine moments and apply
the two axis bases. Training still constructs all 216 columns because it
must solve for the weights. Run `python3 -B check_continuous.py --benchmark`
for an isolated comparison of the decoders on 16,384 sample positions
at 75%. It checks floating predictions within 1e-12 and exact R8 codes
before timing. On Linux x86-64 with NumPy 2.5.5 and system CBLAS, the
median of 11 calls changed from 25.30 to 7.57 ms for Lite and 22.98 to
6.54 ms for Full. Peak traced allocation fell from 65.00 to 10.50 MiB
in both cases. Timings exclude feature extraction, image I/O and base
filtering. They apply only to the NumPy implementation.

## Model

The Android GPU path keeps the specialized [fixed heads](GRID.md)
for exact 3:2 and 2:1 upscales on both axes. For other upscales, Lite
and Full each use a frozen Grid15 feature extractor at source resolution
and a learned continuous output layer. This is diagnostic head 5. It
writes an output-sized R8 correction. The shader and base filter both sample at
`p = (destination + 0.5) * q - 0.5`, where `q = input / output` per axis.
There is no intermediate resolution, crop or fixed-ratio image to scale again.

For each of eight channels take the four clamped neighbors around p. Along
each axis, with fraction f and endpoint values A and B, form three moments

    m[k] = (1-f) f^k A + f (f-1)^k B,  k = 0, 1, 2

Taking both axes gives 9 × 8 values. A corner leaving the support has zero
weight at the boundary. Each coefficient is a linear combination of learned
weights for 1, 1−qx² and 1−qy². Only the footprint terms saturate above 4×
per axis, outside training. Positions always use the original q. First-layer
differences reject DC and the constant zeroth moment is zero at unity.
R8 rounds and clips the final correction using the existing 0.46 range.

[Training](continuous.py) solves a regularized least-squares residual against
the same five-fetch clamped Catmull-Rom base used by the compositor. Each
head sees 524,288 samples from 128 deterministic analytic fields. Point
samples and integrated footprints include independent horizontal and vertical
ratios. No game captures enter training. A 0.75 residual gain was selected
on development scenes to reduce moving stroke error. It is independent of
the requested scale. The original model credit and terms are in [NOTICE](NOTICE.txt).

## Reproduction and limits

Run from `direct15/` with Python 3.10+ and NumPy. The byte plans and
archived-frame comparisons also use Pillow. These checks load the
[checked-in head](grid_continuous.h) used by Zero 03 and Zero 04.

```sh
export OPENBLAS_NUM_THREADS=1
python3 -B -m unittest test_continuous
python3 -B check_continuous.py
```

To reproduce the learned coefficients and byte plans, use fresh outputs.

```sh
out=$(mktemp -d)
python3 -B continuous.py "$out/head.h"
python3 -B continuous_int8.py "$out/plans" --header "$out/grid_q8.h"
cmp grid_continuous.h "$out/head.h"
```

The fit writes a separate header. The checks above still read the
checked-in one. Linux x86-64 NumPy 2.5.5 with scipy-openblas reproduced
the shipped headers exactly. A build of the same NumPy version with
system CBLAS changed some coefficients by up to 2.87e-7 and affected
byte-plan calibration. A failed `cmp` means the fit differs. Keep the
checked-in coefficients for comparisons.

For a cross-check, set `TRIAL` to the Android integration's `jitter_trial`
directory and add `--check-runtime "$TRIAL"` to the plan generation
command. It compares the checked-in head, generated Lite calibration
and shader decode constants with their Android counterparts.

For archived frames, run `python3 -B check_continuous.py --archive DIRECTORY`.
It reads every fourth sorted `arm*/in_00.rgba` under that directory. Each
file must contain one 1280 × 720 RGBA8 frame. Use `--readback DIRECTORY`
instead for the six GPU fixtures from the Android `suite/host_chain.py`.
The CPU tests exercise seams, identity, flat fields and rotated detail.

Development metrics are luma PSNR differences in dB against the base
filter after 8-bit rounding. Positive is better. At 75%, the 1920 × 1080
and 2048 × 1152 tests share the same local phases and 32 unseen texture
fields, giving identical scores.
The temporal columns measure the error in successive differences on eight
synthetic positions. They do not measure presentation jitter or temporal lock.

| 75% | Texture | Lettering | Lettering change | Rotation | Rotation change |
|---|---:|---:|---:|---:|---:|
| Lite | +0.64 | +0.46 | +0.03 | +1.16 | +0.91 |
| Full | +0.74 | +0.93 | +0.00 | +2.24 | +1.53 |

Four archived 1280 × 720 game inputs served as surrogate targets. At 75%
Lanczos reduction gave +0.60/+1.00 dB, bilinear +0.56/+0.81 and nearest
+0.12/+0.12. At 90% nearest gave −0.07/−0.12. Sampling matters. These are
reduced captures, not paired native renders. The RTX 3080 Laptop and
Lavapipe checks differ from the CPU reference by at most two 8-bit levels
on the six patterned fixtures. See the device measurements below for game results.

## Eight-bit feature experiment

Run `python3 -B continuous_int8.py "$NEW_PLAN_DIR"` with NumPy and Pillow
to generate two selftest plans and reproduce the CPU evaluation. Each plan
consumes luma in lane zero of a four-byte input pixel, with the other lanes
unused. Convolutions require per-layer edge replication
(`THOR_NPU_ST_BORDER=edge`). The exported output is eight channels of
features per input pixel. Decode with the last tensor's scale and offset
before evaluating the same continuous output head on the destination grid.

This separates the static graph size from the panel size. The reference
processes source tiles with two pixels of overlap on each side for Lite,
five for Full. A final partial tile shifts inward to align its actual edge
with the last row or column. For an image narrower than one tile, the reference
uses the shorter axis as the graph size. Assemble the valid features before
applying the head so output phase never resets at tile boundaries.

On the CPU the 64 × 64 tiles reproduced the entire 327 × 183 feature map
for both plans. At 75%, eight-bit features plus the floating head gave
+0.64/+0.71 dB texture, +0.46/+0.93 lettering and +1.19/+2.16 rotation.
Rotation change improved +0.88/+1.23 dB. The 8-channel output alone costs
10,616,832 bytes at 1536 × 864 before tile overlap.

## NPU SR

The v73 and v81 package recipes include the matching QAIRT backend and
`libQnnHtpPrepare.so`. Build with one SDK version throughout. Use the calibration
check above when changing input encoding or model coefficients, and recompile
the shader when its decoder changes.

The old 1280 × 720 and 960 × 540 inputs to 1920 × 1080 keep their exact
ZeroSR15 and ZeroSR20 contexts. For other upscales, both ends negotiate
side 5 and a compact feature plane. Vulkan packs one luma byte per input
pixel, including partial words. The HTP worker prepares a graph at that
shape once per connection. Two edge-padded convolutions and PReLUs run on
the NPU. The three all-zero input lanes in the selftest plan are omitted.
This graph uses the whole image. The tiled experiment above is independent.

The compositor uploads eight bytes per source pixel as two adjacent RGBA8
texels, then evaluates the Lite head in Vulkan at the exact output pixel
centers. This requires Vulkan storage image support for R8 and enough room
for a texture twice the source width. The lane uses the existing one-source
delay and fence checks. It skips the direct cell and same-source timeline
optimizations. A missing, stale or late result leaves the base spatial
filter in place. It never selects a GPU feature extractor automatically.
Check actual coverage after changing resolution. Initial graph preparation
and texture allocations can take multiple frames. The v81 packaging path
has not been tested on a v81 device.

## Thor game measurements, 2026-12-20 UTC

The results below use development builds. Each observation
applies to the stated workload, hardware and software.

A signed private Lab build on the 8283f43 base ran Gloomwood at the
Fishery gramophone, loading the same normal save each time. The game ran
near 30 fps with FG, jitter and temporal reconstruction off. The test
changed only the spatial route inside each session. It used the exact
1152 × 648 size at 60% and DroidDeck Follow percentage values for the other
upscales. The first two launches used a test profile with an extra lab-only
key. The app parked the compositor, so those runs used verified live
configuration switches. With the current schema the NPU profile
activated automatically at 85% and 77.5%. The private APK was temporary.

The fractional request yielded 1488 × 836. The game's aspect fit mapped
this to 1920 × 1079, leaving one row outside the viewport on the 1080p
panel. The remaining tests filled 1920 × 1080. This respects the existing
presentation mode.

After three seconds of warm-up per route, the harness repeated the same
right-stick sequence and sampled SurfaceFlinger on the advancing
`droiddeck_wayland_game` child. A frozen parent history made the first 60%
stationary timing unusable. The table uses separate runs with input,
roughly nine seconds each, deduplicating presentation timestamps and
excluding history that predated the window. Layer presentation
rates measure neither input latency nor isolated inference times. The
30 fps ceiling hides differences above it. The control disables SR.
“NPU wait” enables the existing bounded wait for a pending matching source.

| Input | Control | Lite | Full | NPU async | NPU wait |
|---|---:|---:|---:|---:|---:|
| 60% | 29.60 | 29.68 | 29.72 | 29.71 | 29.77 |
| 75% | 29.71 | 29.71 | 29.72 | 29.69 | 29.71 |
| 77.5% | 29.77 | 29.66 | 29.71 | 29.76 | 29.71 |
| 85% | 29.69 | 29.66 | 29.40 | 29.69 | 29.63 |

Separate half-second S3 windows count new sources and matching corrections,
so their denominators need not equal the SF samples. Startup and scene
changes can miss corrections. The first 600 recorded renders at the 85%
launch included just 346 corrections. In the settled 85% stationary test,
async covered 224/226 and bounded wait 226/226. With stick input these
were 270/270 and 272/272. At 85%, the 95th-percentile presentation
interval was 41.7 ms for Full versus 33.3 ms for the control and NPU.
At 77.5% the 95th percentile was 41.7 ms for all five paths. Across
the four camera runs, async covered 1,098/1,098 and wait 1,115/1,115.
These short trials cannot establish a speed ranking across games.

For a reproducible implementation check, capture one `dump_frames=1`
input/output pair at strength 1 with temporal off. Use
`python3 -B check_capture.py npu DIRECTORY` or substitute `lite` or `full`.
The comparison uses 100,000 seeded positions per capture and the matching
source. At 60%, 75%, 77.5% and 85%, the
99th percentile of absolute RGB error was one code value on every path.
GPU mean absolute errors were 0.035–0.041 and HTP errors 0.131–0.170.
Comparing the async NPU frames against floating Lite on those same inputs
gave 0.091–0.119 mean absolute error, p99 one and peak nine codes.
Those numbers measure implementation agreement. They leave the question
of fidelity to a native render open.

Independent worker-only measurements with a patterned input and 20 warm
executions averaged 6.96 ms at 1440 × 810, 8.47 ms at 1632 × 918 and
7.71 ms at 1536 × 864 for a 2048 × 1152 target. Building and finalizing
these graphs took about 255–280 ms. Presentation, transfers and Vulkan
reconstruction are outside these worker times.

### Comparison with native Gloomwood

A fifth launch rendered the same room at 1920 × 1080. With SR disabled,
it presented 29.76 fps stationary. The reference is the unprocessed
input to a separate 1:1 pass. The gramophone's gold scrollwork and fine
grain are visibly softer at 60%. Most of the improvement comes from
raising the input to 75%. The difference between models is subtler.

Use a fixed crop x=[240,1110), y=[80,950) on the wood and gramophone
to avoid the flickering lamp and swaying hand. For each frame form
luma with coefficients (0.2126, 0.7152, 0.0722), subtract a Gaussian blur
of sigma 1.5 pixels and compute Pearson correlation with native detail
in the crop. Higher means closer alignment. For each captured input,
compare the actual output with the CPU five-fetch base using that
same input, rounded to RGB8. Each cell shows base → device.

| Input | Lite | Full | NPU async | NPU wait |
|---|---|---|---|---|
| 60% | .7520 → .7601 | .7523 → .7653 | .7520 → .7568 | .7523 → .7573 |
| 75% | .8705 → .8767 | .8666 → .8749 | .8696 → .8729 | .8683 → .8712 |
| 85% | .8825 → .8872 | .8801 → .8864 | .8799 → .8817 | .8846 → .8866 |

The 77.5% viewport was a row shorter, so it is excluded from the
correlation test. Against bilinear, async scored .7568 vs .7508 at
60%, .8729 vs .8692 at 75%, and .8817 vs .8825 at 85%. The small
differences at 85% and between modes are within the variation seen
between exposures. This single scene cannot establish perceptual or
temporal superiority. FSR1 and SGSR were outside the comparison.

### Worker range and loading

The game build logged a transient worker failure and reconnect around
level loading at 85% and 77.5%. The private continuous worker now retains
its graph through up to 90 seconds of idle time. The shared server and
fixed models retain 20 seconds. Socket closure still ends the connection.
This change was tested independently on the Thor after the game runs.
A single 1488 × 836 graph ran four requests, sat idle for 23 seconds,
and served 20 more without reconnecting. A full game launch on the
revised timeout remains unverified.

The same standalone worker test yielded these warm means. Output sizes
are protocol targets. This test runs feature extraction only. It exercises
neither the Android size picker nor the display or Vulkan decoder.

| Requested geometry | HTP ms |
|---|---:|
| 240 × 135 → 1920 × 1080 | 0.68 |
| 1488 × 836 → 1920 × 1079 | 7.37 |
| 1918 × 1078 → 1920 × 1080 | 10.93 |
| 810 × 1800 → 1080 × 2400 | 10.05 |
| 1920 × 1200 → 2560 × 1600 | 11.99 |
| 2880 × 1620 → 3840 × 2160 | 26.59 |

Those measurements used the earlier edge-replication graph. At 75% of
4K, its inference alone exceeded the 16.67 ms budget for 60 fps.

### Continuous HTP borders, 20 December 2026

The private Android worker now uses inclusive mirror padding for the
one-pixel border on each continuous Lite convolution. At this width
the two padding rules read the same sample. Wider padding would need
its own proof. Neither the weights nor the target footprint changed.

| Original input → requested output | Graph median, ms | Worker round trip, ms |
|---|---:|---:|
| 1440 × 810 → 1920 × 1080 | 6.952 → 2.021 | 8.462 → 3.371 |
| 1536 × 864 → 2048 × 1152 | 7.711 → 2.307 | 9.365 → 3.908 |
| 1079 × 607 → 1440 × 900 | 3.883 → 1.223 | 4.817 → 1.957 |
| 810 × 1800 → 1080 × 2400 | 10.049 → 2.524 | 11.972 → 3.671 |
| 2880 × 1620 → 3840 × 2160 | 26.717 → 9.728 | 32.969 → 14.830 |

The extended Thor v73 run used A/B/B/A order and 60 timed requests
per process. At all 11 sizes the final feature planes matched across
each A/B pair in this run and a shorter repeat. The 720p fixed graph
also matched. At 75% of 4K, the new median round trip leaves less than
2 ms of a 60 fps frame budget. Its p95 was 17.326 ms.
See the [worker protocol and results](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/thor-npu/ideas/jitter_trial/suite/HTP.md#continuous-grid-lite-on-thor)
for measured percentiles, test data and startup times. Timings exclude
Vulkan reconstruction, frame generation and presentation. The v81
graph passed offline compilation only.

### Thor continuous projection, 20 December 2026

The Android compositor precomputes the output coefficients once per
geometry. A stock Adreno 740 comparison used the same patterns, weights
and effects chain on both sides of that change. At 75% the table gives
pooled GPU medians in milliseconds before → after, in A, B, B, A order
with four warmups and 64 samples per leg. The final pass is included in
the effect. The packed decoder used 12 samples per leg and injected
precomputed Q8 feature buffers, excluding HTP execution.

| Geometry | Full effect | Lite effect | Full final pass | Packed final pass |
| --- | ---: | ---: | ---: | ---: |
| 1440×810 → 1920×1080 | 7.54 → 7.18 | 3.38 → 3.03 | 1.06 → 0.71 | 1.28 → 0.82 |
| 1536×864 → 2048×1152 | 8.54 → 8.14 | 4.07 → 3.44 | 1.21 → 0.80 | 1.45 → 0.93 |

The 1152p Lite baseline legs differed (4.20 and 3.84 ms). Both exceeded
the corresponding new medians (3.44 and 3.44). Across the two directions
of comparison and six geometries including odd and asymmetric sizes,
Lite matched every pixel. Full differed at two of 9,420,924 comparisons,
packed at 16 of 9,420,924, all by one level per affected channel.
The packed path's 73,728 CPU probes per revision gave the same 0.213
mean absolute error and peak of two. These timings exclude presentation.

### Skyrim at 75% on the Thor, 20 December 2026

> These runs predate the TSR and the accumulator of 21 December. DroidDeck's [temporal stage has changed since](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/thor-npu/ideas/jitter_trial/TEMPORAL.md).

A diagnostic build switched between the original and precomputed
continuous Grid Lite output heads in one game session. The swapchain
and compositor input were both 1440×810, and the output was 1920×1080.
Setting the desktop alone left Skyrim's swapchain at 1280×720 in the
first attempt. That run produced no matched jitter IDs and was discarded
at the menu. Check the game's own resolution before evaluating phase.

The second launch used the same outdoor save, RGSS4 with game TAA off,
automatic detection on, no queue feedback, and Neuron+ mode 70 after SR.
The jitter probe passed in the world. Each comparison used four 30-second
windows of the idle camera orbit in original, updated, updated, original
order, after seven seconds of settling per switch. The integrated game
used the continuous GPU scaler and NPU frame generation. It did not use
the optional shared Lines algorithms in the offline Vulkan runner.

| Cap × multiplier | Lite head | Fresh fps | Source skips | Temporal lock | Generated cuts | Batch median / p95 (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 40 × 3 | Original | 37.15 | 93 | 65.49% | 14 | 109.05 / 128.36 |
| 40 × 3 | Updated | 37.46 | 83 | 72.51% | 4 | 109.80 / 127.70 |
| 30 × 3 | Original | 30.00 | 0 | 100% | 0 | 48.77 / 52.47 |
| 30 × 3 | Updated | 30.00 | 0 | 100% | 0 | 46.73 / 51.56 |
| 30 × 4 | Updated | 30.00 | 0 | 100% | 1 | 50.33 / 54.38 |

Values pool two windows per row. Fresh fps counts new source frames at
compositor entry. Source skips count missing source serials. Temporal lock
is the fraction of generated groups with the compositor locked to the
jitter sequence. A cut drops a generated frame. Batch time runs from
the start of a group to its GPU fence and includes queuing. It does
not measure display scanout or input latency.

The updated 40 × 3 stationary sample reached 39.97 fresh fps and 96.25%
lock. During the orbit neither 40 × 3 pair cleared 80% lock consistently.
One exploratory Full run near the transition to orbit reached 35.94
fresh fps with 61% lock. Treat all three as diagnostics. In particular,
the 40 × 3 differences mix dropped work with scene and thermal drift.
The 30 × 3 comparison held phase throughout. Its two updated medians of
45.65 and 48.95 ms overlap the original range of 47.19 to 49.39 ms.

Two subsequent 30 × 4 windows with the updated head kept all 1,800
fresh source frames, submitting 5,402 of 5,403 requested generated
frames in the independently timed group windows. At this resolution
30 × 4 is the more promising route to a 120 Hz target. The observation
is limited to the orbit on this device, without a panel cadence trace.
No product setting changed.
