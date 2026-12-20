# ZeroSR Vulkan replay

This runner reconstructs one 1920 × 1080 RGBA8 frame per input frame. Use
960 × 540 or 1280 × 720 input. For arbitrary panel sizes use
[Continuous Grid](../direct15/CONTINUOUS.md) instead. The default replay
requires no game, frame generator or vendor AI SDK.

[Build](#desktop) · [File replay](#frame-comparison) · [Raw video](#binary-streaming) · [Shared motion](#optional-zerofg-motion) · [Thor replay](#thor-diagonal-coverage-replay-20-december-2026) · [Android builds](#android-and-hexagon)

Run the examples from the repository root. The runner owns its images
and submits one frame at a time. See [the pipeline](../docs/pipeline.md)
for history buffers and vector conventions.

## Desktop

Use C++17, Vulkan headers and a working Vulkan loader, Python 3.10 or newer, NumPy, a [DXC build with SPIR-V support](https://github.com/microsoft/DirectXShaderCompiler/releases/tag/v1.10.2611) and `spirv-val`. Install Pillow if using the calibration and correction tools. Use a fresh build directory. The examples assume the compilers and validator are on PATH.

```sh
mkdir -p build
python3 -I vulkan/make.py . build/shaders --dxc dxc --validator spirv-val
c++ -std=c++17 -O2 -I. vulkan/main.cpp -ldl -o build/zsr
python3 -I vulkan/verify.py build/zsr build/shaders
```

On Windows, from an x64 MSVC developer shell with the Vulkan SDK environment set, use the following commands. The Windows Kits version of DXC may lack SPIR-V support. Point `--dxc` at the standalone executable if needed.

```bat
mkdir build
python -I vulkan\make.py . build\shaders --dxc dxc.exe --validator spirv-val.exe
cl /std:c++17 /EHsc /O2 /MD /I. /I"%VULKAN_SDK%\Include" vulkan\main.cpp /Fo:build\main.obj /Fe:build\zsr.exe
python -I vulkan\verify.py build\zsr.exe build\shaders --fast
```

`make.py` takes the portable sections of the lab shaders and combines them with the files in this directory. Some includes in the complete lab source belong to other experiments. Compile through the script to select only the required sections. Keep `shaders.txt` and `shaders.sha256` with all 73 validated modules. The [kit packagers](../distribution/README.md) verify the reflected entries and bindings, then compare module hashes. Rebuild the shaders and executable from the same source revision.

The baseline verification checks both resolutions, model reconstruction, history, motion records, cuts, scrolling and output integrity. `--fast` adds kernels requiring shaderFloat16, including optional half-precision history networks. Use a supported device. For CPU-only checks on Linux, run [`bash check.sh`](../check.sh) from the repository root with a C++17 compiler and Vulkan headers. This covers model parsing, coefficient packing and DMA-BUF policy in a temporary directory.

For the direct models, the verifier first runs one noise frame with zero
network weights to isolate RGB interpolation. Some Vulkan samplers, including
lavapipe with LLVM 23.1.5, round each horizontal and vertical blend's delta
in byte space. If the probe matches that calculation within one level and
below 0.01 mean absolute error, the CPU reference uses it for both input
sizes, all precisions and external correction replay. Otherwise it uses
standard cubic interpolation.
The reconstruction error limits and Grid reference are unchanged.

## Binary streaming

Use a single fixed-size sequence of tightly packed, top-down, opaque RGBA8
frames. The model suffix sets the input size. A raw stream carries no size
or timing metadata. Nine 720p frames occupy the same number of bytes as
sixteen 540p frames, so verify dimensions and frame count before and after
a run. Use a new destination for each example. Shell redirection can
truncate an existing file.

```sh
build/zsr --stream build/shaders direct15/Grid15.g15 lines4 < input720.rgba > build/stream.rgba
python3 -I vulkan/check_stream.py build/zsr build/shaders
```

Streams use the compact spatial kernels (`shaderFloat16`) and full history
controller. Choose `lines4` (default), `lines4+` for Detail or `spatial` for
single-frame reconstruction. Diagnostics go to stderr. Only the
[Android Turnip build](../distribution/android.md) accepts a custom driver
path after the mode. See the [FFmpeg example](../distribution/windows.md#reconstruct-video).
Use file replay for checked motion or other controller choices.

## Grid and Grid Lite

[Model design, training and desktop results](../direct15/GRID.md) · [Windows binaries](../tools/grid/README.md) · [OpenMW comparison](../docs/progress/grid/README.md)

Use `compact` or `wall-compact` with a Vulkan device that supports `shaderFloat16`. Grid uses two eight-channel feature buffers at input resolution. Four compute shaders implement the first layer, repeated hidden layers and two scale-specific output layers. For the replay examples, put `input.rgba` in [each clip directory](#frame-comparison).

```sh
python3 -I vulkan/verify.py build/zsr build/shaders --grid-only
build/zsr build/shaders direct15/Grid20.g20 clip540 lines4 compact build/grid540.rgba 1
build/zsr build/shaders direct15/Grid15Lite.g15 clip720 lines4 compact build/lite720.rgba 1
```

`--fast` includes the Grid checks. `--grid-only` limits the run to these four models. Start each model with a fresh history.

For CPU checks, leave assertions enabled. PyTorch adds the optional export check.

```sh
c++ -std=c++17 -O2 -I. direct15/check_grid.cpp -o build/check_grid
build/check_grid
python3 -I -m unittest discover -s direct15 -p 'test_grid.py'
```

## Motion diagnostics

For display-only tests, the [color stability probe](../tools/diagnostics/README.md#color-stability)
bypasses motion and the spatial network.

Arena 0.7.0 adds camera and field export to the headless Vulkan runner. Build the executable **and all 73 current modules** together. Run these commands from the repository root with two or more consecutive frames in `clip720/input.rgba`. Use the same model, temporal profile and precision as the image run. The output names must be new.

```sh
build/zsr --sr-camera build/shaders direct15/ZeroSR15.z15 clip720 lines4 compact camera.f32 1
build/zsr --sr-field build/shaders direct15/ZeroSR15.z15 clip720 lines4 compact field.f32 1
```

| Option | Little-endian float32 per pair | 540p bytes | 720p bytes |
|---|---|---:|---:|
| `--sr-camera` | Four camera vectors of four values each | 64 | 64 |
| `--sr-field` | Same header plus one four-value vector per 4 × 4 input cell | 518,464 | 921,664 |

The first record maps real frame 1 back to frame 0. There are N−1 records. Cells are in row order at (2 + 4i, 2 + 4j) in input pixels. The first two components are backward displacement and the last is its squared length. This is the refined field in ZeroSR. The optional Neuron+ hint is a separate 7,392-byte record.

Use one pass with an output file. These commands suppress timing and image readback. Leave `ZSR_TRACE` unset. For `lines4-bridge`, supply the [matching hints](#optional-zerofg-motion). Split the clip at producer resets and discard partial diagnostic output on failure. A field can exist even if a later test rejects history for the displayed pixel.

### Roll reversal

[Desktop measurements](motion-070.json) used an RTX 5080 on Windows, compact spatial inference and the default controller. Run `python -I vulkan/verify.py build/zsr build/shaders --fast` with the appropriate executable extension. The camera angles were −52°, −28°, −9°, 0°, −5°, −20° and −44°. The scorer measures endpoint distance at cell centers and excludes projections within two input pixels of the edge or beyond it.

| Input and motion | Largest pairwise 95th percentile in input pixels |
|---|---:|
| 540p independent | 0.0587 |
| 720p independent | 0.0494 |
| 720p Neuron+ 64 or 65 | 0.0279 |

The two producers gave identical records and identical refined fields across the six transitions at 720p. Each record contained a camera hint. To reproduce the bridge measurement, use `verify.roll_frames(720)` from [verify.py](verify.py) as the RGBA input, export the motion with the adapter and run `--sr-field` with `lines4-bridge`. Pass the result to `verify.read_diagnostic(path, "field", 720, 7)` and then `verify.roll_errors(rows, 720)`. The verifier's zero-filled hints exercise the record format and cannot substitute for the measured vectors.

### Sampling boundary on Lee

The [Lee 540p replay](../docs/progress/camera/README.md) provides a concrete example. At pixel (296, 522) in output frame 10, the current position is (148.25, 261.25) in input coordinates. Take field record 9 and follow the vector to frame 9 with [advect](../tools/diagnostics/stack_check.py). Keep the field in float32 and interpolate in float64. Subtract 0.5 and round down to find the upper-left input texel.

| Backend | Previous position | Green levels in the 2 × 2 neighborhood |
|---|---|---|
| Windows D3D11 | 88.50162, 259.21312 | 226, 227, 226, 67 |
| Windows Vulkan | 88.49986, 259.21008 | 226, 226, 225, 226 |

The two estimates straddle 88.5. A horizontal shift of less than 0.002 input pixels changes which two columns contribute. Only one neighborhood contains the dark sample with value 67. This observation explains how two close motion estimates can feed different inputs to reconstruction. It does not establish the cause of every edge artifact.

The separate training study at `86080581` records an adjacent sample neighborhood for each active full history near a boundary. The recorded phases and values are checked before half-precision storage. This lets training experiments compare both possible neighborhoods while keeping the other samples fixed. The collector needs the research capture environment and stays outside the Windows package. The released model inputs and weights did not change.

### Shader cost

`Line4HistoryCamera` replaces the Lines 3 pass for Lines 4 only. It uses the same image bindings and adds no dispatch. In the offline Turnip study for Adreno 740 at `0e1f85d4`, the two camera passes compiled to 7,165 and 7,211 instructions respectively. Both used 48 registers with a limit of four waves and no spill loads or stores. The instruction count does not establish the runtime cost of the additional image reads. The replay and field results above are desktop measurements.

## Frame comparison

Place consecutive frames in a directory as `input.rgba`. Use raw RGBA8, row-major from the top left, no padding or headers. Supply only real frames at a fixed size. Each 540p frame has 2,073,600 bytes. Each 720p frame has 3,686,400. Use `clip540/input.rgba` or `clip720/input.rgba` for the examples below. Keep the input and output paths separate.

```sh
build/zsr build/shaders direct15/ZeroSR20.z20 clip540 pivot2+ 16 build/baseline.rgba 1
build/zsr build/shaders direct15/ZeroSR20.z20 clip540 lines3 16 build/lines.rgba 1
build/zsr build/shaders direct15/ZeroSR15.z15 clip720 lines3 16 build/large.rgba 1
```

The model extensions `.g15` and `.z15` select 720p, while `.g20` and `.z20` select 540p. Each output is a raw 1920 × 1080 RGBA8 stream with 8,294,400 bytes per frame. Require a fresh output path, successful exit, a completion message and the expected size. Use one pass when saving.

- `spatial` uses a single image. `pivot2` adds temporal reconstruction. `lines` adds checks for narrow strokes, separate foreground movement and stationary color panels. Append `+` for the display-only Detail pass.
- `16` selects half storage and FP32 arithmetic. `32` selects full storage. `fast` and `compact` use half precision for subsequent convolutions. The optional `--half-controller` flag changes the history networks independently.
- For timing, substitute `-` for the output path and use multiple passes. Discard pass zero and frames 0–3 in every measured pass. Plain GPU timestamps exclude transfers and CPU waits. Keep the same device and driver when comparing modes.

```sh
build/zsr build/shaders direct15/ZeroSR15.z15 clip720 lines3 compact - 8
build/zsr --half-controller build/shaders direct15/ZeroSR15.z15 clip720 lines3 compact - 8
```

`lines2` is the comparison point for [Lines 3](../docs/progress/README.md). Use `lines3` for the independent search and `lines3-bridge` with checked pair records at 720p. Keep the same direct model and precision on both sides. Add `+` only to compare the optional display finish. Refresh the entire shader directory after updating.

## Lines 4

Use `lines4` for independent motion and `lines4-bridge` with a 720p pair stream. Both support the `+` display option. The [initial comparisons](../docs/progress/README.md#lines-4-results) include measured changes on desktop replays. Rebuild the shaders and executable together.

```sh
build/zsr build/shaders direct15/ZeroSR15.z15 clip720 lines4 compact build/lines4.rgba 1
```

## Packed controller

`--packed-controller` is an optional variant for Lines 3 and Lines 4, including their bridge and Detail profiles. It requires `shaderFloat16`. Select either this flag or `--half-controller`. The packed variant also keeps normalized samples, window weights and intermediate color statistics at half precision. It retains all 84 network inputs. Projection, history mixing and output formats stay unchanged.

```sh
build/zsr --packed-controller build/shaders direct15/ZeroSR15.z15 clip720 lines3 compact - 8
```

For Lines 3, offline Turnip compilation with Mesa 26.3.2 targeting Adreno 740 produced the following static counts. The extra loop increases conversion and stall estimates. The six-wave limit is a compiler result. Handheld frame time still needs measurement.

| Controller | Instructions | Conversions | Estimated SY stalls | Registers | Maximum waves per core |
|---|---:|---:|---:|---:|---:|
| Half | 9,420 | 77 | 345 | 48 | 4 |
| Packed | 8,993 | 91 | 455 | 32 | 6 |

The desktop comparison used the compact backend on an RTX 5080, changing only the controller flag. Each replay includes 24 OpenMW frames. The independent runs cover seven 540p and eight 720p inputs. Both bridge groups use the same eight 720p inputs and mode 62 motion. RGB differences include startup. PSNR uses [frames 4–23](../docs/progress/README.md#openmw-results) against reduced 4K.

| Profile | Runs | Mean absolute change /255 | Peak /255 | Channels changing by >4 | Largest absolute PSNR change, dB |
|---|---:|---:|---:|---:|---:|
| lines3 | 15 | 0.00280 | 20 | 1,244 | 0.000613 |
| lines3-bridge | 8 | 0.00256 | 19 | 504 | 0.000606 |
| lines3-bridge+ | 8 | 0.00299 | 19 | 498 | 0.000540 |

Of 4,628,275,200 channel comparisons, 292,054 changed by more than one level. The largest change, 20 levels, occurred on Pine at 540p. The [verification suite](verify.py) also checks unsupported profiles, incompatible controller flags and resets.

### Lines 3 repeatability

Lines 3 now compiles only the level 6 contour path used by both hosts.
`python3 -I vulkan/verify.py build/zsr build/shaders --fast` checks
independent Lines 3 across compact and wall-clock submissions.

A separate RTX 3080 Laptop test under concurrent Vulkan load ran
`lines3 compact` with Grid15Lite and the default controller 30 times
on each of the [slow and slow-striped clips](#checking-more-than-one-silhouette).
Each six-frame output had one hash per clip. At `133d58d`, 14 of the
60 interleaved launches differed from the most common output for their
clip. This checks repeatability on one driver and precision setting.

### Lines 4 register use

The [0.3.0 release](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.3.0) contains the original Lines 4 resolve. The subsequent source revision specializes the shader for level 6 with contour enabled, the configuration both runners use. It reuses four neighboring brightness samples for a small detail correction. This removes the earlier per-channel guard on that term, so clipping and rounding can differ.

Two uncached offline Turnip compiles for Adreno 740 agreed. STP and LDP count spill and reload instructions. The packed variant reduced register use from 48 to 32. The maximum wave count is a compiler limit. A handheld speedup remains unverified.

| Shader | Instructions before → after | Registers before → after | Max waves before → after | STP/LDP before → after |
|---|---:|---:|---:|---:|
| Line4HistoryResolve | 10,376 → 9,514 | 48 → 48 | 4 → 4 | 6/6 → 0/0 |
| Line4HistoryResolve16 | 9,616 → 8,786 | 48 → 48 | 4 → 4 | 0/0 → 0/0 |
| Line4PackedHistoryResolve16 | 9,176 → 8,376 | 48 → 32 | 4 → 6 | 0/0 → 0/0 |

Only the three resolve modules changed among 68 validated SPIR-V modules. A desktop Vulkan turn followed by a stop differed from 0.3.0 by at most one RGB level across 540p and 720p inputs and all three controller settings. The separate 12-run D3D11 study measured less than 0.000005 dB change in warm PSNR with independent motion and Detail off.

### Short histories in Arena 0.8.0

The [Lee roof](../docs/progress/history/README.md#sampling-across-a-roof-edge) shows why the [previous position](#sampling-boundary-on-lee) matters. Lines 4 now interpolates the four older samples at the projected point. After a cut, it checks two motion records before using the wider brightness range. The change leaves the network weights, motion format and number of dispatches intact.

[Twenty desktop replays](short-history.csv) compare D3D11 with three Vulkan controllers on the compact spatial path at `e0590124`. The tests cover Lee, Gale, Cinder, Dive and Heel on an RTX 5080. At 720p they include both independent motion and Neuron+ mode 64. Detail is enabled in the rows marked `1`. The scores use the [same warm frames and reduced 4K reference](../docs/progress/history/README.md#fifteen-openmw-routes) as the D3D11 comparison. The channel differences cover all 24 frames.

* For all three controllers, warm RGB PSNR differed from D3D11 by less than 0.00142 dB. Individual pixels could still differ substantially.
* On Lee at 540p, the largest full precision Vulkan difference from D3D11 fell from 81 levels in 0.7.0 to 30 with Detail on, and from 74 to 25 with Detail off. The largest remaining difference across the 20 replays was 72 on Gale with one sample and mode 64.
* Packed and half precision differed by at most 0.01448 levels on average per replay. The largest individual difference was 64 on Gale with 4× MSAA.

The Vulkan fast suite passed at both input heights. Separate D3D11 and packed Vulkan tests checked recovery after a scene cut with Detail on and off. At 720p an explicit motion reset between two identical images also cleared history.

Only the three resolve shaders below changed among the 69 validated modules. Two cold compilations with Turnip targeting Adreno 740 gave the same counts. These offline compiler results cannot predict frame time on the handheld.

| Module | Instructions, 0.7.0 → 0.8.0 | Registers | Maximum waves | STP/LDP |
|---|---:|---:|---:|---:|
| `Line4HistoryResolve` | 9,597 → 9,681 | 48 | 4 | 0/0 |
| `Line4HistoryResolve16` | 8,879 → 8,964 | 48 | 4 | 0/0 |
| `Line4PackedHistoryResolve16` | 8,447 → 8,509 | 32 | 6 | 0/0 |

### Short histories in Arena 0.6.0

The offline Turnip compiler study for Adreno 740 compared the 0.5.0 shaders with the short-history changes in research revision `6ccd3d32`. Four of 68 modules changed. Two uncached compiles agreed. Register counts, maximum waves and spill instruction counts stayed the same for these four modules.

| Shader | Instructions before → after | Registers | Max waves | STP/LDP |
|---|---:|---:|---:|---:|
| Line4HistoryConsensus | 1,633 → 1,705 | 13 | 14 | 0/0 |
| Line4HistoryResolve | 9,514 → 9,597 | 48 | 4 | 0/0 |
| Line4HistoryResolve16 | 8,786 → 8,879 | 48 | 4 | 0/0 |
| Line4PackedHistoryResolve16 | 8,376 → 8,447 | 32 | 6 | 0/0 |

The extra search runs only at a disputed textured edge. The packed projection uses the identity `weight × (dx² + dy² + radius) = 1` to derive the vertical second moments from existing sums. This saves three accumulators and can change rounding. The estimated SY stall count for the packed shader rose from 315 to 351. Only device measurements can establish the cost.

The 0.6.0 desktop build passed SPIR-V validation on 68 modules and `verify.py --fast` on Windows. The new reset check starts a second turn with the same image that ended the first. A producer reset must discard the preceding history and reproduce a fresh run, with Detail both on and off. See [the frame tests](../tools/diagnostics/HISTORY.md#short-histories-in-arena-060).

### Stroke filter cost

Arena 0.4.0 adds a learned stroke adjustment in the existing display pass. Only `Line4HistoryContour` changed among 68 validated SPIR-V modules relative to the optimized build. Offline Turnip compilation for Adreno 740 increased the instruction count for that pass from 1,027 to 1,829. The estimate stayed at eight waves with no spill loads or stores. The adjustment is conditional. Device timing is still open.

In 14 desktop comparisons the warm RGB PSNR difference between D3D11 and Vulkan stayed within 0.0046 dB. The mean packed versus half difference stayed under 0.002 channel levels, but an individual channel differed by 29 on Skiff at 720p.

## Optional ZeroFG motion

The optional host adapter exports motion for **adjacent real 1280 × 720
frames**. Each 7,392-byte record maps the current frame to the previous
one. Use `lines4` for independent motion, `lines4-bridge` to reuse the
record with Lines 4 or `lines-checked` for the original Lines controller.
Shared paths skip the independent coarse search but retain local refinement
and reset handling.

Set `FG` to the root of a [Neuron+ checkout](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/main/bench/resident)
containing `bench/`. Run the host check first. It prints the highest tested
mode for that checkout. The adapter accepts 48 and 52 through the lower
of 71 and the producer's maximum. Omitting the argument selects 52.
The example needs mode 70, the desktop build above and a new folder
`clip720` containing `input.rgba` with at least two frames.

```sh
bash check.sh "$FG"
c++ -std=c++17 -O2 -I. -I"$FG" neuron_motion.cpp -pthread -o build/neuron-motion
build/neuron-motion 70 < clip720/input.rgba > clip720/motion.bin
build/zsr build/shaders direct15/Grid15Lite.g15 clip720 lines4 compact build/independent.rgba 1
build/zsr build/shaders direct15/Grid15Lite.g15 clip720 lines4-bridge compact build/bridge.rgba 1
```

Check the producer exit status before using the file. For 24 frames,
expect 23 records (170,016 bytes). The runner rejects a wrong count or
mismatched endpoint checksums. For [paired comparisons](../tools/diagnostics/HISTORY.md#run-the-tests),
keep the model and controller fixed and reset history on both sides.

The [Thor comparison](#thor-coverage-on-fifty-clips) reports where
sharing still loses to independent motion. The [integrated replay](#combined-thor-replay-with-detail) checks
Detail and the [isolated timing replay](#thor-replay-with-deferred-color-fitting-20-december-2026)
measures the cost of color fitting on three clips.
See the host results on [filtered texture](#default-contrast-on-a-filtered-pan)
and [moving colors](#color-changes-at-moving-edges). Earlier results use
the revisions named in each comparison.

### Early motion from the mode 70 worker

The [shared motion bench](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/BUILDING.md#shared-motion-bench)
uses this checkout with the pinned DroidDeck worker. It compares the original,
unarmed and armed producers, then feeds the published records into
`lines4-bridge` and `lines-checked`. Pass `--check-only` to the replay when
using software Vulkan. This keeps the startup, cut, pixel and stale-pair
checks and skips the repeated timing passes.

Pass `--check-visibility` to check both sides of the moving silhouette.
On changed patches, the shared Lines resolve tests the local fit against
camera motion and compares the reprojected color with the current image.
When the old surface is unreliable, it rejects that history. If the
four current taps mix stable and changing samples, the correction favors
the changed taps. On a flat previous patch, this bias grows with the
fraction of the pixel that changed. Both real images are already bound.
The correction adds no pass, allocation or motion fields. Independent
motion, exact holds and cut resets bypass it.

On the earlier llvmpipe sign replay, the Lines 4 bridge at
`9b9975a` increased exposed RGB mean squared error from 24.09 (independent)
to 30.70. The first guard at `080806b` brought it to 20.23. Newly covered error moved from
228.63 to 229.27, still below independent at 235.53. Independent motion
retains an advantage on other scenes. Whole-frame scores can hide both
effects.

### Checking more than one silhouette

When local and camera hints coincide, the producer may have missed
a sliding object. If the best seed still fits poorly, probe up to 32
source pixels along both axes. Bridge does this on a 16-pixel grid and
Checked on the 4-pixel refinement grid. Rebuild the host and shaders
together so Checked requests this search. Both paths keep the spatial
prediction on smooth patches during fitted turns and coherent pans,
except during fast roll.

If the old footprint was nearly flat and both sides changed, the four
current taps can still distinguish a textured side from a flat one. Shift
the sample toward the textured side and blend at most 32% of that estimate
into the existing prediction, weighted by the changed area.
These checks reuse the existing images, buffers and dispatches.

Build the host publisher from the [shared motion bench](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/BUILDING.md#shared-motion-bench)
and use its output directory as `$out`. From this repository run

```sh
python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr build/shaders --color --stress --variants --check
python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr build/shaders --color --stress --variants --transfer --transitions --check
```

Both commands start with five six-frame clips of rectangles or ovals.
`--color` adds ten speeds and directions, `--stress` adds eight textured
scenes and `--variants` adds eight recolored or softened versions.
The second command adds 18 grayscale or filtered clips with `--transfer`
and checks [temporal error on exposed pixels](#departing-foreground)
on seven of the 49.
Use [`--saturation`](#color-changes-at-moving-edges) for a grille or
[`--emblem`](#default-contrast-on-a-filtered-pan) for a filtered pan.
For a shorter [Detail comparison](#detail-on-prefiltered-input) use `--sampling`.
Only the 720p input gets softened. Only the scorer sees the 1080p mask.

`--check` requires Bridge and Checked to beat independent Lines 4 on exposed
pixels, covered pixels and whole moving frames. Covered pixels must also
beat spatial. Omit it to print scores alone. `--temporal` also reports
mean squared changes in RGB error between consecutive warm frames,
using the later frame’s exposed and covered regions. Only the optional
[transition test](#departing-foreground) checks a temporal score.
Add `--detail` to compare the three Detail (+) profiles against one
another and plain spatial.

On an RTX 3080 Laptop GPU, compact Grid15Lite produced the following
exposed RGB MSE using the host mode 70 publisher. Arrows compare the
initial visibility guard at `c9fbdb6` with the added checks.

| Foreground | Independent Lines 4 | Lines 4 Bridge | Lines Checked |
| --- | ---: | ---: | ---: |
| Left | 84.15 | 91.19 → 65.67 | 87.07 → 63.78 |
| Right | 49.75 | 51.39 → 38.44 | 49.36 → 37.75 |
| Down | 15.13 | 8.45 → 6.12 | 8.22 → 6.21 |
| Smooth oval | 12.28 | 15.62 → 9.22 | 13.33 → 9.43 |
| Striped oval | 15.35 | 19.87 → 14.46 | 19.07 → 15.02 |

These scenes guided the original search. Before the [diagonal fit](#diagonal-coverage-in-shared-motion), independent Lines 4 won on
covered pixels in three of five comparisons with Bridge and on whole
frames for the downward slide (16.07 versus 16.19). On a separate test
with a translating checker pattern behind the smooth oval, exposed error
decreased but whole-frame error increased slightly (56.83 to 56.86
for Bridge, 54.85 to 54.88 for Checked). Keep sharing opt-in.

### Thor shared-motion results, 20 December 2026

These measurements cover the first guard at `080806b`, before the
additional foreground search and edge checks above.

Mode 70 ×2 published 34 complete 720p motion records across six input
sequences on a v73 cDSP. The observer saw every record before the reply,
with no stale, torn or foreign record. After checking input integrity,
the capture harness inserted the two input checksums for file replay.
The original and guarded consumers replayed the same records on Adreno
740 with DD-Turnip 1.7.0 and compact Grid15Lite at 1080p. The stock Vulkan
driver rejected the temporal runner's RGBA32F image requirements. These
results measure replay separately from generation and display.

On the moving sign, RGB MSE uses the reference mask on eight moving frames.
GPU times exclude startup, the cut and one warmup pass. Each comparison
used independent, old, new, new, old, independent order, with 24 timed
frames per leg. Both shared profiles exactly reset on startup and the cut.
The two independent outputs were each unchanged by the patch. Independent
Lines differed from spatial on the cut by 2,325 channels on both revisions.

| Profile | Exposed | Covered | Whole frame | GPU median ms | GPU p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Independent Lines 4 | 24.12 | 235.52 | 17.294 | 18.98 | 40.26 |
| Lines 4 Bridge | 30.50 → 19.90 | 227.09 → 227.44 | 17.433 → 17.348 | 28.93 → 28.83 | 45.71 → 45.36 |
| Independent Lines | 24.16 | 235.11 | 17.050 | 24.79 | 34.60 |
| Lines Checked | 24.12 → 20.12 | 234.57 → 235.01 | 17.141 → 17.165 | 21.03 → 15.77 | 33.48 → 19.78 |

The faster Checked run still exceeded 16.67 ms at p95. With the half
controller it measured 15.79 ms median. With the packed controller, Bridge
slowed from 26.47 to 27.18 ms. Keep both opt-in.

Five further synthetic clips used six frames each with camera pitch,
different foreground velocities and separate 720p and 1080p sampling.
The table reports exposed RGB MSE only. The guard improved both consumers
on every clip. Independent Lines 4 still won four comparisons against
Bridge. Whole-frame error increased for Bridge on both curved objects.

| Foreground | Independent Lines 4 | Bridge | Independent Lines | Checked |
| --- | ---: | ---: | ---: | ---: |
| Rectangle moving left | 83.71 | 103.36 → 90.91 | 78.46 | 89.83 → 85.01 |
| Rectangle moving right | 49.72 | 69.24 → 51.46 | 58.00 | 81.72 → 49.38 |
| Rectangle moving down | 15.41 | 31.46 → 8.46 | 26.37 | 29.29 → 8.26 |
| Smooth oval | 12.43 | 21.29 → 15.72 | 16.49 | 20.50 → 13.36 |
| Textured oval | 15.53 | 20.48 → 19.94 | 20.29 | 22.50 → 19.13 |

### Thor follow-up with foreground search

Replayed the same six scenes with the first guard (`c9fbdb6`) and
the updated search (`8056161`). Each clip used the same mode 70 ×2
records for all consumers. As above, input was 720p, output 1080p
and the backend was compact Grid15Lite on Adreno 740 via DD-Turnip 1.7.0.
The capture saw all 34 records before reply and none stale, torn or
foreign. Both independent controls reproduced their original sign
pixels byte for byte. The table gives RGB MSE on newly exposed pixels.
Lower is better.

| Clip | Independent Lines 4 | Bridge before → after | Independent Lines | Checked before → after |
| --- | ---: | ---: | ---: | ---: |
| Sign | 24.12 | 19.90 → 18.48 | 24.16 | 20.12 → 18.84 |
| Left | 83.71 | 90.91 → 66.05 | 78.46 | 85.01 → 62.69 |
| Right | 49.72 | 51.46 → 38.45 | 58.00 | 49.38 → 37.77 |
| Down | 15.41 | 8.46 → 6.13 | 26.37 | 8.25 → 6.23 |
| Smooth oval | 12.43 | 15.72 → 9.08 | 16.49 | 13.36 → 9.39 |
| Striped oval | 15.53 | 19.94 → 14.48 | 20.29 | 19.13 → 15.04 |

Both updates beat independent Lines 4 on newly exposed pixels across
these six clips. Both also beat spatial on covered pixels. Relative
to independent Lines 4, Bridge won on four covered regions and five
of six clips by mean error across the moving frames.
The smooth and striped ovals still favored independent motion on
covered regions. On downward motion Bridge narrowly lost the
whole-frame comparison (16.183 vs 16.105). Checked beat independent
Lines 4 on covered pixels only for the sign. The color scenes above
were tested on the laptop only.

On the moving sign, Bridge also improved whole-frame MSE from 17.348
to 16.712, against 17.294 for independent Lines 4. Checked changed from
17.165 to 17.170, against 17.050 for independent Lines. Timings pool
48 moving frames per arm in two blocks, excluding the first and cut
frames. They cover the Vulkan runner, separate from the DSP and display.

| Sign path | Median GPU ms | p95 GPU ms |
| --- | ---: | ---: |
| Independent Lines 4 | 18.87 | 41.42 |
| Bridge before → after | 28.78 → 18.49 | 45.23 → 22.50 |
| Independent Lines | 25.32 | 34.88 |
| Checked before → after | 15.74 → 16.28 | 19.76 → 22.24 |

The updated Checked block medians differed (15.57 and 17.51 ms).
The timing improvement for Bridge on this sequence does not imply
a general speedup. Keep both shared modes opt-in.

### Diagonal coverage in shared motion

The first diagonal fit (`b1fe6f0`) handles a shared motion cell that
crosses a silhouette. Estimate the edge normal from the first luma
moment of the existing 3×3 patch. The bright fraction gives a position
within that patch. Project the output pixel onto the normal to estimate
its coverage. Blend up to 65% of the resulting luma into the current
prediction, with less weight on ambiguous edges or a flat previous
patch. The fit uses the existing resolve taps and keeps the motion
record, network, dispatch count and independent path selection unchanged.

On an RTX 3080 Laptop GPU, both shared modes reduced covered and
whole-frame RGB MSE against ZeroSR `27a2385` on all 15 visibility clips
and the moving sign. These are synthetic 720p to 1080p replays with
compact Grid15Lite. Independent Lines 4 pixels matched the old output
byte for byte on the original 12 clips.

| Host measurement | Independent Lines 4 | Bridge before → after | Checked before → after |
| --- | ---: | ---: | ---: |
| Smooth oval, covered | 10.934 | 12.695 → 9.136 | 13.122 → 9.655 |
| Striped oval, covered | 38.378 | 44.744 → 37.285 | 44.994 → 37.375 |
| Down, moving frames | 16.071 | 16.185 → 16.027 | 16.489 → 16.368 |

Both shared modes beat independent Lines 4 on exposed pixels in all
16 clips, though exposure error sometimes rose against the previous
shared build. On the slow color clip Bridge went from 53.70 to 55.02
on exposed pixels, against 90.23 for independent. Whole-frame error
there still favored independent at 1.564 against 1.583 for Bridge and
5.109 for Checked. Independent also had lower whole-frame error on
the fixed-camera and slow striped clips, and lower covered error on
the fast striped clip. Keep sharing opt-in.

In a separate sign replay on that laptop, median Vulkan time for Bridge
changed from 2.322 to 2.336 ms. Checked rose from 1.482 to 1.586 ms.
The NVIDIA driver reported 128 → 168 registers for `LineHistoryResolve`
and 255 for both builds of `Line4HistoryResolve`. Timings cover 96
moving frames per version in four blocks each (ABBA then BAAB), skipping
the first pass, startup and cuts. They exclude motion publication.

### Thor diagonal coverage replay, 20 December 2026

Replayed the moving sign and five original silhouettes on Adreno 740
with DD-Turnip 1.7.0 and the same 720p to 1080p compact Grid15Lite setup.
Each clip reused a single mode 70 motion stream across the shared arms.
The sign used captured DSP output. The other five used the host publisher.
All 36 outputs had opaque alpha and matched spatial on startup and cuts.

| Thor RGB MSE | Independent Lines 4 | Bridge before → after | Checked before → after |
| --- | ---: | ---: | ---: |
| Smooth oval, covered | 10.912 | 12.673 → 9.045 | 13.157 → 9.538 |
| Striped oval, covered | 38.208 | 44.778 → 37.500 | 45.067 → 37.617 |
| Down, moving frames | 16.105 | 16.183 → 16.027 | 16.497 → 16.375 |
| Sign, moving frames | 17.294 | 16.712 → 16.517 | 17.170 → 16.933 |

Bridge beat independent Lines 4 on exposed pixels, covered pixels and
moving frames in all six clips. Checked still trailed independent Lines 4
on covered pixels and moving frames for left, right and down. On the
smooth oval, Bridge exposed error rose from 9.077 to 9.144, below 12.429
for independent Lines 4.

For the sign, Bridge median GPU time rose from 18.455 to 18.555 ms and
p95 from 22.584 to 22.614 ms. Both builds allocated 104,946,432 Vulkan
bytes. This offscreen ABBA test included 48 moving frames per build
after excluding each block’s first pass, startup and cuts. It measures
GPU replay and leaves game performance and display pacing untested.

### Shared motion on pans and moving edges

These results describe `36375d5`. [Color coverage](#color-coverage-on-newly-visible-edges)
supersedes its textured-background results.

A well-supported pan can bypass history before the full neighborhood
fetch. A changed corner has less influence on an otherwise stationary
footprint. A clean diagonal can cross a flat patch, with less
weight at high contrast. The older Thor replay above predates these changes.

On an RTX 3080 Laptop GPU and llvmpipe, Bridge and Checked both beat
independent Lines 4 on all three measures for the 15 standard clips and
the moving sign. Each synthetic 720p to 1080p replay used compact
Grid15Lite and a single mode 70 stream per clip. The sign used captured
DSP records. The other clips used the host worker.

| RTX RGB MSE | Independent Lines 4 | Bridge, `142b609` → `36375d5` | Checked, `142b609` → `36375d5` |
| --- | ---: | ---: | ---: |
| Slow, moving frames | 1.564 | 1.583 → 1.314 | 5.109 → 1.318 |
| Slow striped, moving frames | 2.528 | 2.547 → 2.213 | 6.893 → 2.210 |
| Fixed camera, moving frames | 2.459 | 2.555 → 2.446 | 2.529 → 2.436 |
| Fast striped, covered | 34.356 | 35.545 → 34.192 | 32.154 → 31.237 |
| Left, covered | 195.645 | 175.104 → 174.959 | 209.769 → 175.440 |

Compared with the previous shared build, exposed error sometimes rose,
by up to 0.122 for Bridge and 0.500 for Checked. Independent Lines,
Lines 4 and Pivot 2 Checked matched their earlier RTX output byte for byte.
With `--stress`, both shared modes won on all eight exposed and covered
regions but lost seven whole-frame comparisons each at this revision.

Across two RTX runs, median GPU time on the slow clip fell from
4.31–4.40 to 2.30–2.32 ms for Bridge and 2.60–2.62 to 1.60–1.61 ms
for Checked. On the sign, Bridge fell from 2.41–2.43 to 2.36–2.39 ms
and Checked rose from 1.59–1.60 to 1.66–1.72 ms. Each run used ABBA
then BAAB, dropping warmup passes, startup and cuts. That left 60 slow
and 96 sign frames per arm. Times exclude publication and display.

### Color coverage on newly visible edges

When shared motion loses a surface, `19f771e` estimates coverage from
the stronger red–blue or green–magenta edge in the same 3×3 patch.
It also reduces the pull of changed taps on textured backgrounds.

On the RTX 3080 Laptop GPU and llvmpipe, both shared modes beat independent
Lines 4 on exposed pixels, covered pixels and moving frames in **24/24**
clips. These were the 23 [visibility tests](#checking-more-than-one-silhouette)
and the separate sign replay with captured mode 70 records. All used
compact Grid15Lite from 720p to 1080p.

| RTX moving-frame RGB MSE | Independent Lines 4 | Bridge, `36375d5` → `19f771e` | Checked, `36375d5` → `19f771e` |
| --- | ---: | ---: | ---: |
| Patch | 2.641 | 3.018 → 2.564 | 3.072 → 2.558 |
| Slow triangle | 8.323 | 8.336 → 8.305 | 8.343 → 8.310 |
| Turning panel | 7.585 | 7.617 → 7.446 | 7.732 → 7.487 |

Against `36375d5`, each mode improved 23/24 RTX whole-frame scores.
MSE rose by about 0.0001 on the downward slide. Both modes reduced the
mean squared frame-to-frame change in RGB error on all 24, excluding
pairs touching startup or a cut. Some regions lost quality. Bridge
exposed MSE on the slow oval rose from 50.05 to 52.31, against 90.23
for independent Lines 4. Lines, Lines 4 and Pivot 2 Checked each matched
its own previous output byte for byte on all 24 RTX replays.

Eight extra RTX variants tested grayscale, green edges, channel rotation
and softened inputs. Both modes improved over `36375d5` on all eight
whole-frame scores. Independent Lines 4 still won on both grayscale
clips and against Checked on one softened clip. It won on covered pixels
in both softened clips. At `19f771e`, `--variants --check` reproduced
these nine losses on the RTX. [Fine and soft edges](#shared-motion-on-fine-and-soft-edges)
reports the follow-up.

In two RTX runs with the ABBA then BAAB protocol, median sign time
changed by −0.01 and +0.05 ms for Bridge and rose by 0.06 ms for Checked.
On the slow oval both modes added 0.03–0.04 ms, while independent Lines 4
added 0.07–0.20 ms. In one turning panel run, Bridge rose from 4.18 to
4.39 ms and Checked from 2.25 to 2.33 ms. Keep sharing opt-in.

### Default contrast on a filtered pan

At `a73d234`, shared Lines can restore contrast on softened texture
with Detail off. Cut looks for a strong edge that levels off on one side
and checks for gradients in more than one direction. Two supporting
samples allow half the usual four-neighbor correction and three allow
all of it. A repeat keeps the count and a cut clears it. Only the
display changes. The test adds 1 KiB of group memory and reads six
more taps per candidate edge. Rebuild the host and shaders together.

```sh
python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr build/shaders --emblem --temporal --check
```

`--emblem` adds a moving silhouette over a rotating pattern. Only the
720p input is filtered. On llvmpipe with compact Grid15Lite, whole-frame
RGB MSE fell from **28.59 to 23.03** for Bridge and **30.58 to 25.06** for
Checked against `1f73031`. Independent Lines 4 scored 27.71. Checked
covered MSE rose from 5.65 to 5.66, still below independent at 7.16.

Replace `--check` with `--detail` to see the remaining loss. Detail is
unchanged on this clip. Checked+ scores 14.10 against independent at
12.64 and Bridge+ at 12.12 on whole frames.

### Color changes at moving edges

At `1f73031`, shared Lines rechecks two-tone edges that change color
during a pan. It compares signed mean changes across RGB in the existing
3×3 patch. Equal shifts in all three channels skip this extra check.

Both shared profiles beat independent Lines 4 on exposed, covered and
whole-frame RGB MSE in all [49 generated clips](#checking-more-than-one-silhouette)
on the RTX 3080 Laptop GPU with Detail off. Each won exposed temporal
MSE in 37. On 48 other synthetic clips with different shapes and textures,
independent still won whole-frame MSE in 21 against Bridge and 31 against
Checked. Arrows compare `241095e` with `1f73031` using compact Grid15Lite
at 720p → 1080p.

| RGB MSE | Independent | Bridge | Checked |
| --- | ---: | ---: | ---: |
| RTX, `soft-roll-triangle` covered | 295.31 | 288.98 → 287.18 | 300.72 → 289.75 |
| RTX, same with Detail | 283.55 | 279.41 → 277.70 | 291.21 → 279.60 |
| RTX, `slow-striped` exposed | 103.00 | 73.75 → 71.82 | 74.81 → 71.97 |
| RTX, grille whole frame | 39.544 | 37.244 → 37.241 | 35.523 → 35.518 |
| llvmpipe, grille whole frame | 39.534 | 37.230 → 37.227 | 35.519 → 35.514 |

On the RTX grille, Bridge exposed and covered MSE rose by 0.39 and 0.90.
Checked lost exposed temporal MSE to independent by 78.56. Its covered
RGB MSE rose by 0.11 on `soft-turning-panel`.

Median RTX time changed by −0.07% to +0.42% across both profiles on
the sign and three triangles (`soft`, `soft-roll`, `gray-slow`). Each run
used ABBA then BAAB, six passes per launch, skipping pass zero and resets.

Build both revisions and use the current script to compare their grille
scores. `--check` tests each profile against independent and spatial.

```sh
for shaders in build/shaders-241095e build/shaders; do
  python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr "$shaders" --saturation --temporal --check
done
```

### Departing foreground

A wrong foreground color can raise temporal error even if the next
frame reveals the right background. At `860e7cc`, shared Lines limits
the pull of a changed corner on a flat foreground. Weak evidence for
a new surface also reduces edge fitting and contour smoothing.

```sh
python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr build/shaders --transitions --check
```

This adds seven clips to the five originals. Both shared profiles must
beat independent Lines 4 on mean exposed temporal MSE across the seven,
weighted equally. On the RTX 3080 Laptop GPU, independent scored 290.43.
From `d473feb` through `860e7cc` to `1f73031`, Bridge scored
300.79 → 283.74 → 283.53 and Checked scored 301.54 → 284.42 → 284.09.
Adding `--detail` passes this comparison but fails the covered RGB check
against plain spatial on both gray triangles in both profiles.

With Detail off, `860e7cc` raised each profile’s exposed temporal wins
over independent from 24 to 37 of the [49 generated clips](#checking-more-than-one-silhouette).
Against `d473feb`, exposed RGB MSE rose in 46 clips. The average increases
over all 49 were 2.91 for Bridge and 3.06 for Checked, easing to 2.85 and
2.97 at `1f73031`. Checked lost covered RGB on `soft-roll-triangle`
at `860e7cc`.

On 48 other synthetic clips, both profiles at `860e7cc` improved exposed
temporal MSE over `d473feb` on 18, tied on 27 and lost on three. These
results use compact Grid15Lite at 720p → 1080p.

### Shared motion on fine and soft edges

`133d58d` keeps contour smoothing when a shared hint loses a surface
outside a fitted turn. It reduces the influence of changed taps on
ambiguous textures and protects smooth pans above half a source pixel.

On an RTX 3080 Laptop GPU and llvmpipe, both profiles passed all 31
[generated clips](#checking-more-than-one-silhouette) and a separate
sign replay using captured mode 70 records. These results use compact
Grid15Lite, 720p → 1080p, without Detail. The commands above generate
host records. Repeating the sign result requires the recorded pairs.

| RTX RGB MSE | Independent Lines 4 | Bridge, `19f771e` → `133d58d` | Checked, `19f771e` → `133d58d` |
| --- | ---: | ---: | ---: |
| Gray patch, whole | 2.426 | 2.565 → 2.363 | 2.582 → 2.346 |
| Gray patch, exposed | 78.50 | 52.49 → 70.36 | 48.66 → 69.16 |
| Gray rising patch, whole | 2.333 | 2.431 → 2.325 | 2.432 → 2.325 |
| Soft fast triangle, whole | 44.226 | 34.209 → 33.836 | 45.188 → 34.223 |
| Soft triangle, covered | 212.43 | 212.72 → 200.70 | 213.03 → 202.46 |

At `133d58d` both modes won whole-frame MSE on the 18 extra clips.
`--transfer --check` reported five losses on both drivers. Both modes
lost exposed pixels on `gray-slow-triangle` and `gray-spin-triangle`.
Checked also lost covered pixels on `soft-roll-triangle`. Against
`19f771e`, exposed MSE rose most on `gray-spin-patch` (+38.04 for Bridge,
+35.70 for Checked on RTX).

Across all 50 RTX clips Bridge improved 44 whole-frame scores over
`19f771e` and Checked improved 45. The rest tied. Both beat independent
Lines 4 on whole-frame temporal error but lost on exposed temporal error
in 25 clips each. With Detail enabled, whole-frame MSE rose over
`19f771e` on six softened clips for Bridge and three for Checked.
The [Detail follow-up](#detail-on-prefiltered-input) addresses those losses.

In two RTX timing runs without Detail, the sign median changed by
+0.01 and −0.01 ms for Bridge and +0.06 and +0.07 ms for Checked.
On the slow oval both changed by at most 0.04 ms. Each run used ABBA
then BAAB, four passes per launch, omitting pass zero and reset frames.

### Thor coverage on fifty clips

On Adreno 740 with DD-Turnip 1.7.0, both profiles at `133d58d` improved
whole-frame error over independent Lines 4 on 49 of 50 clips. The
remaining clip, `gray-roll-patch`, regressed by 0.00062 for Bridge
and 0.00087 for Checked. The gains on exposed pixels were less uniform,
especially from one frame to the next.

| Clips with lower error than independent Lines 4 | Bridge | Checked |
| --- | ---: | ---: |
| RGB, whole frame | 49 | 49 |
| RGB, newly exposed | 48 | 48 |
| RGB, newly covered | 50 | 49 |
| Change in RGB error, whole frame | 50 | 50 |
| Change in RGB error, newly exposed | 26 | 26 |
| Change in RGB error, newly covered | 42 | 45 |

The two gray triangles and the covered region on `soft-roll-triangle`
showed the same spatial losses as on desktop. There were no ties.
Each clip counts once. This
replay used 49 generated clips and a recorded moving sign, compact
Grid15Lite at 720p → 1080p, Detail off. The sign used captured DSP
records and the other clips used host motion. The run covered 1,848
frames in 260 invocations, including controls and timing passes.

### Detail on prefiltered input

At `2a2e82c`, shared Lines keeps the spatial color on protected ramps
during turns and pans. It can apply Detail if a smaller slope extends a
strong edge in the same direction. When strong edges are scarce, Lines
uses the smoothed ramp estimate. Rebuild Cut, Resolve and Contour
together. A second display bit records the filter estimate.

```sh
python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr build/shaders --sampling --detail --temporal --check
```

This adds ten softened clips and four sharp, low-contrast controls to
the five originals. At `2a2e82c` on RTX and llvmpipe, Bridge+ and Checked+
beat independent Lines 4+ on whole-frame MSE in all 19. They won whole-frame
temporal MSE on the ten softened clips but lost exposed temporal MSE on
five. At [`1f73031`](#color-changes-at-moving-edges), both passed `--check`
on RTX. Only `soft-fast-triangle` and `soft-fast-panel` still lost exposed
temporal MSE among the ten.

Against `35bad90`, both shared profiles improved all ten softened RTX
whole-frame scores and tied the other nine. On `soft-triangle`, Bridge+
fell from 32.31 to 15.38 and Checked+ from 32.80 to 15.84. Covered MSE
rose by up to 0.292 on `soft-turning-panel`. With Detail off, both
shared profiles matched their previous output byte for byte on the 49
generated clips and the recorded sign.

Independent Lines 4 occasionally varied on `thin` under concurrent
Vulkan load. One comparison differed by one level in four channels.
Eight isolated RTX runs per build with and without Detail gave one
hash per profile.

On densely textured pans, the background can outvote softened edges.
Shared Lines now accepts shoulders on over a third of steep slopes
when they cover over 2.5% of all sampled directions. To avoid
sharpening an unfiltered texture, this extra path also requires at
least one vote above 60% support among slopes of 0.20 or greater.
This Detail test reuses the same samples and adds 256 bytes of group memory.

```sh
python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr build/shaders --dense --detail --temporal --check
```

`--dense` adds two views of one moving triangle. One filters only the
720p input. The other keeps sharp edges at 80% contrast on both grids.
On llvmpipe with compact Grid15Lite, changing just the filter estimate
from `d473feb` lowered whole-frame temporal MSE on the softened clip
from 58.92 to 30.60 for Bridge+ and from 58.97 to 30.67 for Checked+.
Independent Lines 4+ scored 31.06. Both shared profiles retained their
scores on the sharp control. The earlier shader fails the whole-frame
RGB check on the softened clip.

### Combined Thor replay with Detail

The integrated `d473feb` includes both the Detail change and deferred
color fitting. We compared it with `133d58d` in 122 launches on Adreno
740 with DD-Turnip 1.7.0. Each of the following comparisons used compact
Grid15Lite at 720p → 1080p with the same saved motion on both sides.

* On all ten softened clips, both shared profiles with Detail beat the
  earlier build and independent Lines 4+ on whole-frame RGB and temporal
  error. On the soft triangle, whole-frame MSE fell from 32.44 to 15.44
  for Bridge+ and 32.94 to 15.91 for Checked+.
* Each lost exposed temporal error to Lines 4+ on five of ten. Checked+
  also lost covered RGB error by 6.00 on the rolling soft triangle.
  Against the earlier build, covered RGB error rose on seven clips for
  Bridge+ and six for Checked+, by at most 0.30.
* RGBA bytes matched across revisions for all 14 independent Detail
  controls and both shared profiles on four low-contrast Detail controls
  and six clips with Detail off.
* With Detail off, the sign's median GPU time fell from 20.25 to 18.89 ms
  for Bridge and 18.54 to 17.06 ms for Checked. Each result used 48 warm
  frames per build and profile, excluding resets. The isolated test below
  separates the timing change from the Detail update.

### Thor replay with deferred color fitting, 20 December 2026

The shared resolve now fits two color axes only after it rejects a
motion hint. It revisits the current 3×3 patch in that case. Holds and
accepted histories skip the color fit. Luma fitting stays unchanged.

This test applied the optimization to `133d58d` in isolation, before
the Detail update. The integrated build at `d473feb` includes both
changes and uses different shaders.

On Adreno 740 with DD-Turnip 1.7.0, both shared profiles reproduced
`133d58d` frame for frame on ten synthetic clips, including startup and
the sign cut. We compared RGBA bytes in separate single-pass runs.
The replay used saved 720p motion records, compact Grid15Lite at 1080p,
the default controller and no Detail.

| Clip | Bridge median ms | Bridge p95 ms | Checked median ms | Checked p95 ms |
| --- | ---: | ---: | ---: | ---: |
| Sign | 20.23 → 18.93 | 23.89 → 22.34 | 18.60 → 16.86 | 22.57 → 20.50 |
| Fixed camera | 21.27 → 19.97 | 21.50 → 20.21 | 16.31 → 14.76 | 16.51 → 15.00 |
| Fast panel | 26.50 → 26.88 | 48.15 → 49.35 | 36.65 → 36.87 | 40.94 → 37.19 |

GPU times cover the resident Vulkan passes. Each clip used ABBA for
Bridge and BAAB for Checked, with the original shader as A. Four passes
per launch yielded 48 sign frames per version and profile, 30 on each
other clip, after dropping pass zero and reset frames. Both fast-panel
medians rose slightly. The two original block medians varied by more
than the change in each case. This short replay excludes live motion
generation, display and sustained gameplay.

<details>
<summary>Tested resolve shaders (SHA-256)</summary>

Turnip reported 48 registers, a maximum of four waves per core and
zero private loads and stores in all four executables. Estimated SY
stall cycles fell from 586 to 361 for Bridge and 710 to 475 for
Checked. Those are compiler estimates.

```text
A  Line4HistoryResolve.spv  f96240da5c183f8879ab3ce136c59f0a9adb21bad5fc8c114f1748d8ece95e8a
B  Line4HistoryResolve.spv  e18ef63cf05443c4f62a66daf864d3ba46fa8b6c6e0daa1ded4d7304e395ca60
A  LineHistoryResolve.spv   03fcf3f71575222403c5b2483e622b07e4f00c52f2cd74940189442ce929091b
B  LineHistoryResolve.spv   08d161f0870bcca3e6e869aafa502b442fd5402cbbc29767c13446fb06e1d3b0
```

</details>

## Compiled shader statistics

If the Vulkan device exposes pipeline executable statistics, run `python3 vulkan/stats.py build/zsr build/shaders`. Pass individual kernel names from `shaders.txt` to narrow the list. Keep the reported shader and runner hashes with your results. Compare counters on the same driver. Instruction counts alone do not measure frame time.

## Android and Hexagon

Set `$CXX` to the arm64-capable NDK clang++ executable. The system loader build uses the same headers and shaders. For Turnip, supply your own adrenotools checkout, its built libraries, companion objects and a compatible driver.

```sh
"$CXX" --target=aarch64-linux-android33 -std=c++17 -O3 -static-libstdc++ -I. \
  vulkan/main.cpp -ldl -llog -o build/zsr-android

"$CXX" --target=aarch64-linux-android33 -std=c++17 -O3 -static-libstdc++ -I. \
  -DZSR_ADRENOTOOLS -I"$ADRENOTOOLS/include" vulkan/main.cpp \
  "$LOADER/libadrenotools.a" "$LOADER/lib/linkernsbypass/liblinkernsbypass.a" \
  -ldl -llog -o build/zsr-turnip
```

For a custom driver, keep `libmain_hook.so` and `libhook_impl.so` beside `libvulkan_freedreno.so` in a writable scratch directory. Pass the absolute driver path as the final argument. Omitting it selects the system loader. Verify the selected driver in the output.

For the optional Hexagon tensor processor path, add `-DZSR_HTP -I"$QAIRT/include/QNN"` to the Android build. The runner dynamically loads the QNN runtime. It needs a compatible compiled context and matching device libraries for execution. Neither those files nor a device-specific graph provider are included.

```sh
OPENBLAS_NUM_THREADS=1 python3 -I direct15/quantize.py build/plan720
OPENBLAS_NUM_THREADS=1 python3 -I direct15/quantize.py build/plan540 --height 540
```

These commands create calibration plans, weights and manifests for a separate context build. Both models process four luma samples per input cell, using six convolutions and 16 hidden channels. ZeroSR15 produces nine correction channels for each 3 × 3 output block. ZeroSR20 produces sixteen for 4 × 4. The experimental HTP boundary handles the spatial correction. Vulkan still handles motion, history and presentation. Supply `--input 540` before the shader directory for a 540p HTP context or prerecorded correction stream.

Keep [the model notice](../direct15/NOTICE.txt) with the weights. See the [checked results](../docs/results.md) for the scope of the desktop and Android checks.

## Stroke direction in Arena 0.10.0

The [stroke filter](../matched/STROKES.md) changed `Line4HistoryContour` alone in a 69-module comparison with 0.9.0. Two cold offline compilations per version for Adreno 740 put the full shader at 1,873 and 2,108 instructions, respectively. Both reported 24 registers, eight waves per core and no STP or LDP. Flat or inactive pixels can skip parts of the shader. The instruction count cannot predict elapsed time or energy on the handheld. See [desktop stability and replay results](../docs/progress/steering/README.md).

## Lines 4 history clipping

Lines 4 now computes the [local color bound](../history.hlsl#L1612-L1624) inside the [fallback](../recurrent.hlsl#L257-L269). It skips those reads when the history weight or gate is zero, or the sample lies outside the old frame. The projection uses the original sample. Older controllers still compute the bound earlier because they can use the clipped brightness as an input.

### Desktop output

The [comparison hashes](../docs/progress/clipping.json) pair the shaders in Arena 0.10.0 with this change. The RTX 5080 replay used stock spatial models, independent motion and 24 OpenMW frames per input. Each setting ran on D3D11 and on Vulkan with compact spatial inference and three controller variants. We compared each backend with its own previous output, including the first four frames.

| Input | Detail | Matching 24-frame outputs |
|---|---|---:|
| Lee 540p | Off and on | 8 / 8 |
| Gust 540p | Off | 4 / 4 |
| Dive 720p | Off | 4 / 4 |
| Gale 720p with 4× MSAA | Off and on | 8 / 8 |

All four D3D11 runs with Detail off also matched the [published outputs](../docs/progress/steering/measurements.json). The [0.10.0 comparison viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.10.0/ZeroSR-Lines.html) still shows that release. Its ZIP predates the scheduling change. Build from this checkout to test the new shaders.

The original lab comparison covered 20 D3D11 and 60 Vulkan outputs, including 720p shared mode 64 records. Each matched its own baseline. Removing clipping entirely failed a separate test. On frame 2 of Gale at 540p, one blue value moved from 96 to 123 against a reference of 36.

### Desktop timing

An instrumented RTX 5080 build measured the packed Lines 4 resolve on Lee, Drum and Heel with 540p and 720p inputs plus 720p with 4× MSAA. It used compact spatial inference, independent motion and Detail off. The lab rotated four shader variants over 144 replays per clip, discarded 16 warm-up replays and the first four frames, and took the median of 32 samples per variant at each remaining position. The 180 positions had equal weight.

| Mean of frame-position medians | Resolve time |
|---|---:|
| Arena 0.10.0 shaders | 417.40 µs |
| Duplicate baseline | 417.62 µs |
| Deferred clipping | 414.65 µs |
| Deferred clipping with explicit center reuse, experimental | 414.50 µs |

The deferred version saved 2.75 µs in the resolve pass. All 180 position medians fell. Total GPU time fell by 2.76 µs in that instrumented run but rose by 3.99 µs in a separate unmodified runner. The latter used eight launches per clip with 19 replays each, discarding the first three passes. The two measurements do not establish a frame-rate gain.

### Offline Adreno compiler

Only three of the 69 validated SPIR-V modules changed. The offline Adreno 740 compiler reported the following estimates. Both revisions had zero STP and LDP instructions. The packed shader's SS / SY stall estimates increased from 13 / 290 to 23 / 356. Actual cost depends on how many lanes skip the neighborhood reads together. Turnip and handheld timings remain open.

| Controller | Instructions before → after | Registers | Maximum waves per core |
|---|---:|---:|---:|
| Full | 9,681 → 9,701 | 48 | 4 |
| Half | 8,964 → 8,982 | 48 | 4 |
| Packed | 8,509 → 8,554 | 32 | 6 |

## Sliding foreground check

[The test](verify.py) draws a row of marks on a translucent strip over a camera turn. The strip moves left by three input pixels per frame at 540p and four at 720p. For each ink site the test looks up the backward vector in its 4 × 4 input cell. Both components must be within 0.35 input pixels of the known translation. The test requires at least 48% of sites to pass and checks that the camera turn is still present. The known shift goes only to the scorer.

[Field measurements and OpenMW results](../docs/progress/compass/README.md) cover the full controller on desktop Vulkan and separate D3D11 replays. The shared-motion format is unchanged.
