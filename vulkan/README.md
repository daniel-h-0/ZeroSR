# ZeroSR Vulkan replay

This runner reconstructs one 1920 × 1080 RGBA8 frame per input frame. Use
960 × 540 or 1280 × 720 input. For arbitrary panel sizes use
[Continuous Grid](../direct15/CONTINUOUS.md) instead. The default replay
requires no game, frame generator or vendor AI SDK.

[Build](#desktop) · [File replay](#frame-comparison) · [Raw video](#binary-streaming) · [Shared motion](#optional-zerofg-motion) · [Shared results](#shared-motion-results) · [Android builds](#android-and-hexagon)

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

The baseline verification checks both resolutions, model reconstruction, history, motion records, cuts, scrolling and output integrity. `--fast` adds kernels requiring shaderFloat16, including optional half-precision history networks. Use a supported device. For CPU-only checks on Linux, run [`bash check.sh`](../check.sh) from the repository root with a C++17 compiler and Vulkan headers. This covers model parsing, coefficient packing, DMA-BUF policy and local replay cache files in a temporary directory.

For the direct models, the verifier first runs one noise frame with zero
network weights to isolate RGB interpolation. Some Vulkan samplers, including
lavapipe with LLVM 23.1.5, round each horizontal and vertical blend's delta
in byte space. If the probe matches that calculation within one level and
below 0.01 mean absolute error, the CPU reference uses it for both input
sizes, all precisions and external correction replay. Otherwise it uses
standard cubic interpolation.
The reconstruction error limits and Grid reference are unchanged.

## Optional pipeline cache for file replays

On Linux and Android (API 30+ builds), `--pipeline-cache DIR` lets repeated
file replays reuse Vulkan pipeline data. The visibility checker forwards
the same option to its replays. Both leave caching off by default.
Reuse can reduce setup time across processes. It does not
measure in-game performance. Leave it off to compare cold startup.

```sh
cache=$(mktemp -d)
build/zsr --pipeline-cache "$cache" build/shaders direct15/Grid15Lite.g15 clip720 lines4 compact build/first.rgba 1
build/zsr --pipeline-cache "$cache" build/shaders direct15/Grid15Lite.g15 clip720 lines4 compact build/second.rgba 1
cmp build/first.rgba build/second.rgba
```

Use a private, local directory (0700) with one writer on the same device
and driver. Never load downloaded or shared caches. The driver consumes
opaque data and checksums only detect damage. The runner reports initial
and saved bytes on stderr. A driver may save only a header. A successful
replay atomically updates `zsr-v1.cache` (32 MiB payload limit). If the
cache is damaged or incompatible, use a fresh directory. Streams and
shader statistics do not use this option.

On Adreno 740 with Turnip `d3833b65ac`, a six-frame 720p → 1080p Bridge
replay took 2.07–2.09 s without a cache. Creating the first 335,109-byte
payload took 2.07 s including the replay. The two warm launches took
0.36 and 0.37 s. All 15 outputs across Bridge, Checked with Detail and
independent Lines 4 matched their uncached controls byte for byte.
These are process times for `soft-emblem` with compact Grid15Lite.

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

### Intermittent differences

If a repeated replay changes, [isolate one history resolve](REPEAT_RESOLVE.md).
The diagnostic compares every byte before contour processing. It reproduced
intermittent differences on one desktop GPU with Lines at 540p and Lines 4
at 720p. Keep the full replay checks enabled.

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

See [results by test set](#shared-motion-results) for errors across
whole frames and on newly exposed or covered pixels.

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
and checks [temporal error on exposed pixels](SHARED_HISTORY.md#departing-foreground)
on seven of the 49.
Use [`--saturation`](SHARED_HISTORY.md#color-changes-at-moving-edges) for a grille or
[`--emblem`](SHARED_HISTORY.md#default-contrast-on-a-filtered-pan) for two filtered pans.
For a shorter [Detail comparison](SHARED_HISTORY.md#detail-on-prefiltered-input) use `--sampling`.
Only the 720p input gets softened. Only the scorer sees the 1080p mask.

`--check` requires Bridge and Checked to beat independent Lines 4 on exposed
pixels, covered pixels and whole moving frames. Covered pixels must also
beat spatial. Omit it to print scores alone. `--temporal` also reports
mean squared changes in RGB error between consecutive warm frames,
using the later frame’s exposed and covered regions. Only the optional
[transition test](SHARED_HISTORY.md#departing-foreground) checks a temporal score.
Add `--detail` to compare the three Detail (+) profiles against one
another and plain spatial.

<a id="thor-shared-motion-results-20-december-2026"></a>
<a id="thor-follow-up-with-foreground-search"></a>
<a id="thor-diagonal-coverage-replay-20-december-2026"></a>
<a id="thor-coverage-on-fifty-clips"></a>
<a id="diagonal-coverage-in-shared-motion"></a>
<a id="color-changes-at-moving-edges"></a>
<a id="default-contrast-on-a-filtered-pan"></a>

### Shared motion results

Use independent Lines 4 as the baseline. With shared motion, try Bridge
first. It keeps the Lines 4 controller. Checked uses the older controller.
All scores here use host mode 70 motion at 720p → 1080p with compact
Grid15Lite, Detail off. Each clip has equal weight.

| Test at ZeroSR `a73d234` | Bridge | Checked |
|---|---:|---:|
| Lower RGB error than independent on exposed, covered and whole frames, llvmpipe | 49/49 | 49/49 |
| Lower temporal error on exposed pixels, same clips | 38/49 | 35/49 |
| Lower / equal / higher whole-frame RGB error, 48 other clips on RTX 3080 Laptop | 17 / 17 / 14 | 13 / 11 / 24 |

The 49 clips use the second command above. The 48-clip comparison
counts even tiny differences. Of those 48, 29 Bridge results and 26
Checked results were within 0.01 RGB MSE of independent on an 8-bit
scale. These counts describe numerical error. They cannot establish a
visible difference.

To reproduce the 48 harder cases, run without `--check`. The strict
per-region test has known failures here.

```sh
python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr build/shaders --hard --temporal
```

The two `hard-whole` rows count wins, ties and losses against independent
Lines 4 for `novel`, `wall` and `field` (each numbered `-00` through `-15`).
They exclude the five starting clips. Adding `--emblem` runs `wall-07`
once under its `soft-emblem` name. The extra `soft-badge` clip is outside
the hard count, so the combined run has 54 distinct clips.
Each comparison uses the integer sum
of squared RGB errors over the same five warm frames. Near-ties can look
identical in the rounded MSE columns.

At `1f73031`, independent won 21 of those 48 comparisons against Bridge
and 31 against Checked. Both shared modes improved whole-frame error on
ten clips and matched the previous output on 38. On one filtered pan,
covered error increased by 0.0019 for Bridge and 0.0159 for Checked.
Sharing remains opt-in.

The [filtered pan example](SHARED_HISTORY.md#default-contrast-on-a-filtered-pan)
explains the contrast check and a remaining loss with Detail enabled.
The [earlier Thor replays](SHARED_HISTORY.md#thor-coverage-on-fifty-clips)
use other shader revisions. Their timings exclude game rendering.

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

Lines 4 now computes the [local color bound](../history.hlsl#L1628-L1640) inside the [fallback](../recurrent.hlsl#L257-L269). It skips those reads when the history weight or gate is zero, or the sample lies outside the old frame. The projection uses the original sample. Older controllers still compute the bound earlier because they can use the clipped brightness as an input.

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
