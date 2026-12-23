# Grid and Grid Lite

These **fixed-ratio** models predict luma corrections for a single RGB
frame. Both input sizes produce 1920 × 1080. For other sizes see
[Continuous Grid](CONTINUOUS.md). For the Windows comparison, press
**F7** in [RC1 Arena](../distribution/windows.md) for stock versus Grid
or **F8** for stock versus Grid Lite.

[Vulkan replay](../vulkan/README.md#grid-and-grid-lite) · [Lines 4](../vulkan/README.md#lines-4) · [Shared motion at 720p](../vulkan/README.md#optional-zerofg-motion)

| Model | Real input | Depth | Scalars incl. slopes | Nominal convolution MACs per frame |
|---|---:|---:|---:|---:|
| [Grid20](Grid20.g20) | 960 × 540 | 5 | 2,120 | 1,082,419,200 |
| [Grid20 Lite](Grid20Lite.g20) | 960 × 540 | 3 | 952 | 485,222,400 |
| [Grid15](Grid15.g15) | 1280 × 720 | 6 | 3,568 | 2,455,142,400 |
| [Grid15 Lite](Grid15Lite.g15) | 1280 × 720 | 3 | 1,816 | 862,617,600 |

[Windows kit](../tools/grid/README.md) · [Eight paired OpenMW runs](../docs/progress/grid/README.md) · [Offline viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/grid-v1/ZeroSR-Grid.html)

## Run

Follow the [build instructions](../vulkan/README.md#desktop) first.
Run the following in `vulkan/`. Set `out` to the absolute build directory,
`small` to a 960 × 540 clip directory and `large` to a 1280 × 720 clip
directory. Each clip needs a tightly packed, top-down RGBA8 sequence
named `input.rgba`. The suffix selects the size. Each output needs a new
filename. The compact backend requires Vulkan `shaderFloat16`.

```sh
python3 -I verify.py "$out/zsr" "$out/shaders" --grid-only
"$out/zsr" "$out/shaders" ../networks/Grid20.g20 "$small" spatial compact "$out/grid-spatial.rgba" 1
"$out/zsr" "$out/shaders" ../networks/Grid20.g20 "$small" lines4 compact "$out/grid-lines.rgba" 1
"$out/zsr" "$out/shaders" ../networks/Grid15Lite.g15 "$large" lines4 compact "$out/grid-lite.rgba" 1
```

Use `lines4` for independent motion or `lines4-bridge` with a matching
720p pair stream. Append `+` for Detail. The measurements below keep
it off unless stated. Use `wall-compact` for resident wall-clock timing.

## How it works

The other [direct cores](../docs/offline-pipeline.md#spatial-correction) pack 2 × 2 pixels before the first convolution. Here all hidden features stay on the **original input grid**. A one-pixel shift moves those features by one pixel. This avoids learning four different alignments for every hidden feature. At 1.5× the final layer still needs the parity of the two-pixel cell.

* Take display-space Rec.709 luma differences against the central sample in each 3 × 3 neighborhood. The trainer subtracts the first kernel's mean. Subtracting the center color before conversion to half in the shader keeps flat interiors flat.
* Each hidden output has eight channels with learned negative slopes and no bias. Store two RGBA16F planes, ping-pong between layers, clamp each layer at its own edge.
* At 2× use one 3 × 3 head per pixel to emit 2 × 2 phases. At 1.5× evaluate a 4 × 4 head once per 2 × 2 cell to emit 3 × 3 phases. Phases run left to right then top to bottom. The last dispatch reconstructs the Catmull–Rom RGB base at pixel centers, adds the same correction to all channels and writes the clamped result directly. A work item shares a 5 × 5 or 6 × 6 patch of RGB point taps across all phases.
* Dense MAC counts above include the center coefficient and exclude slopes, the cubic base and Lines. Fewer parameters need not imply fewer MACs or a smaller working set. In particular Grid20 has more convolution MACs than [Sintel20](SINTEL.md).

[Files](grid.py) begin with `ZSG20v1 depth 8` or `ZSG15v1 depth 8`, followed by ASCII HWIO weights for each layer and eight slopes immediately after each hidden kernel. Depth includes the output layer. The [runtime](grid.h) checks the scale, depth (2–8), channel count, coefficient count, finite range (absolute value ≤16) and first-kernel DC tolerance (≤0.00001 per channel). These checks validate the file layout. Evaluate new fits on the actual half path before use.

## Desktop results on native renders

The following evaluation, timings and training results come from research revision `05ff48ec`. The model files match this checkout by SHA-256. The [standalone run](../docs/progress/grid/README.md) uses a separate set of eight inputs with two moving compasses. It measures image quality on Windows. Neither run measures performance on a handheld.

These are paired differences in RGB PSNR (dB) against the original ZeroSR20 or ZeroSR15 with the same motion and presentation settings. The main reference averages each 2 × 2 block of a separately rendered 4K image. The native column instead scores the same predictions against the 1080p game render. Each clip has 24 real frames. Pool squared error over all RGB samples in frames 4–23, excluding a four-pixel output border, before converting to dB. Average those per-clip differences equally. Except for the spatial and Detail columns, everything uses Lines 4 with Detail off. The full controller and independent motion are common to all rows.

| Game and input | Clips | Grid spatial | Sintel Lines | Grid Lines | Lite Lines | Grid Lines native | Grid with Detail |
|---|---:|---:|---:|---:|---:|---:|---:|
| OpenMW 540p | 15 | +0.651 | +0.099 | +0.120 | +0.056 | +0.094 | +0.215 |
| OpenMW 720p | 15 | +0.487 | +0.095 | +0.112 | +0.057 | +0.104 | +0.155 |
| OpenMW 720p 4× MSAA | 15 | +0.113 | +0.020 | +0.033 | −0.012 | +0.043 | +0.048 |
| Six other routes 540p | 6 | +0.644 | +0.055 | +0.101 | +0.056 | +0.087 | +0.236 |
| Six other routes 720p | 6 | +0.309 | +0.104 | +0.131 | +0.082 | +0.136 | +0.176 |
| Six other routes 720p 4× MSAA | 6 | +0.105 | +0.041 | +0.053 | +0.035 | +0.059 | +0.076 |
| OpenArena 540p | 6 | +0.468 | +0.319 | +0.314 | +0.193 | +0.247 | +0.603 |
| OpenArena 540p 4× MSAA | 6 | +0.201 | +0.068 | +0.106 | +0.016 | +0.062 | +0.395 |
| OpenArena 720p | 6 | +0.358 | +0.260 | +0.250 | +0.154 | +0.234 | +0.350 |
| OpenArena 720p 4× MSAA | 6 | +0.170 | +0.128 | +0.137 | +0.053 | +0.133 | +0.190 |

* OpenMW uses Fort, Brake, Cinder, Dive, Drum, Gale, Gust, Heel, Jetty, Lee, Squall, Swoop, Thicket, Vault and Wheel. The other six are Apex, Spirewalk, Marker, Strider, Fresco and Shell. OpenArena uses world windows 0–5 with messages and HUD removed. These evaluation scenes have been reused across experiments. Poses, resolutions and neighboring real frames are correlated. The two reference constructions sometimes disagree.
* Grid gained 0.371 dB spatially (86/87), 0.121 through Lines (84/87) and 0.212 with Detail on both sides (87/87). Through Lines it beat the optional Sintel fits in 50/87 by 0.017 dB on average. Fort, Jetty and Lee with MSAA lost 0.006, 0.015 and 0.006 dB against stock. Against native 1080p, all 87 improved (+0.108 dB).
* Mean absolute RGB error fell by 0.024 levels, and mean absolute change in signed RGB error between adjacent frames fell by 0.032. Both fell in all 87 comparisons. The latter metric is screen-space and includes motion. The rate of pixels missing by over 40 levels in any channel fell on 64/87, but rose from 15.33 to 15.86 per 10,000 on OpenArena 540p MSAA.
* Replay the 30 OpenMW 720p comparisons from the first set with the same checked mode 64 records for both cores. `lines4-bridge` gained 0.109 dB with AA off and 0.033 with MSAA (27/30 overall). Both mean absolute RGB error and the adjacent-frame measure fell in every case. Producer cost and live scheduling are outside this comparison.

### Regressions

* In the [lettering tests](../tools/diagnostics/LETTERING.md) across nine sequences with artificial strings drawn by the game, the mean absolute luma error near the upper test compass against the native 1080p target increased from 15.69 to 16.58 levels at 540p and from 6.70 to 7.02 at 720p. Across the seven measured regions (counting only available boxes), mean error increased by 1.06 and 0.30 levels. 720p captions improved by 0.18. A better score over the scenery can hide less readable glyphs.
* Average the one- and four-sample versions of the procedural scenes equally. Grid through Lines lost 0.201 dB on the 540p turn and 0.273 on the 720p turn. The first three frames after the cut at frame 16 lost 0.291 and 0.396 dB respectively. With each of the four cores at each input size, Lines gave byte-identical RGB on the cut and next three frames against a fresh run starting at the cut. This points to reconstruction quality even after a clean reset.
* A local controlled test used seven 24-frame sections of a 4K 120 Hz HEVC racing recording, selecting every fourth frame from seconds 391, 407, 423, 455, 471, 487 and 503. Decode limited-range BT.709 to full-range RGBA8. Average 2 × 2 pixels for the target. Score all pixels after four startup frames. Taking only the central 2 × 2 samples of each 4 × 4 input footprint at 540p or the center of each 3 × 3 footprint at 720p gave +0.152 and +0.040 dB for Grid over stock Lines. Averaging the **whole** input footprint flipped the results to −0.637 and −0.222 dB. Compression, any existing reconstruction and the chosen filters matter. This test does not characterize a game's native low-resolution render. The recording and decoded frames stay outside this project.

The GPU scoring harness used the Vulkan runner's implementation with in-memory input and output. Its results matched the standalone runner byte for byte on four seven-frame replays spanning both sizes, Lite, Detail and shared motion. Repeated submissions with independent histories agreed.

## Cost on one desktop GPU

RTX 5080, Vulkan timestamps in microseconds, compact convolution, `--packed-controller`, `lines4`. Compare two 24-frame OpenMW lettering sequences per size (Marker with reverse and Dive with paired glide), eight rounds apiece. Rotate the four cores and reverse each order on the next round. Run five passes per capture. Drop the first pass and frames 0–3 on every remaining pass. Each model and size has 1,280 observations. The table shows pooled medians and p95. Total includes spatial, motion, reconstruction and finish. These are GPU compute times with resident inputs.

| Input | Model | Spatial median | Total median | Total p95 | Runner allocation MiB |
|---|---|---:|---:|---:|---:|
| 540p | ZeroSR20 | 157.66 | 1,063.14 | 1,140.98 | 81.07 |
| 540p | Sintel20 | 110.85 | 1,013.57 | 1,080.65 | 81.06 |
| 540p | Grid20 | 77.98 | 985.57 | 1,044.26 | 81.52 |
| 540p | Grid20 Lite | 45.02 | 947.97 | 1,005.57 | 81.52 |
| 720p | ZeroSR15 | 200.90 | 1,316.77 | 1,422.63 | 101.42 |
| 720p | Sintel15 | 202.72 | 1,315.62 | 1,382.74 | 101.42 |
| 720p | Grid15 | 162.13 | 1,285.14 | 1,337.70 | 108.90 |
| 720p | Grid15 Lite | 75.81 | 1,199.78 | 1,277.77 | 108.90 |

Both Grid sizes and both Lite variants beat the corresponding stock spatial and total medians in every paired round. Full Grid reduces total median by 7.3% at 540p and 2.4% at 720p. Lite reduces it by 10.8% and 8.9%. At 720p the extra 7.48 MiB remains even with Lite. The runner allocates both feature buffers for all four models in the Grid family. Driver memory outside explicit allocations is unmeasured.

```sh
"$out/zsr" --packed-controller "$out/shaders" ../networks/Grid15.g15 "$large" lines4 compact - 5
```

### Implementation checks

* Use `verify.py --grid-only` for the four files. Compare the shader with the [NumPy evaluator](grid.py) at all four borders and in the interior of noise, monochrome, checkerboard and diagonal patterns. The largest observed channel difference was one level on both the desktop GPU and Mesa llvmpipe. All four flat inputs and the sampled interiors of all 256 colored mosaic tiles were exact. The checks also cover the first real frame, an active turn, submission equivalence and malformed files.
* The full `verify.py --fast` run passed on the RTX 5080. SPIR-V validation passed for all 73 shaders. The 69 pre-existing binaries matched the previous build byte for byte with the same tools. On Linux, the Grid checks also passed under Vulkan synchronization validation on llvmpipe.
* Both Android arm64 loaders compiled for API 33. The offline Turnip compiler check for Adreno 740 reported 12/12/24/16 registers and 16/16/8/12 waves for GridFirst, GridHidden, Grid15 and Grid20 respectively. All four had zero reported spill loads and stores. Unrolling the full 1.5× cubic head with separate bilinear reads per phase had caused extensive spilling in development. The shared point-tap implementation avoids it on this compiler.
* These checks measured compilation and desktop output. A later [Thor replay](../vulkan/SHARED_HISTORY.md#thor-diagonal-coverage-replay-20-december-2026) tested Grid15 Lite with Turnip and shared motion. That replay did not measure system-loader performance, battery use or gameplay.

## Training and validation

**Sintel © copyright Blender Foundation | www.sintel.org**. [Sharing terms](https://durian.blender.org/sharing/), [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), [Xiph PNGs](https://media.xiph.org/sintel/sintel-4k-png/). Only coefficients are included. No game frames, text samples, video clips, teacher predictions or pretrained weights enter this training run.

Use the [Sintel preparation instructions](SINTEL.md#training-recipe) and the same verified 9,354 training and 1,728 validation patches from separate windows. From this directory run the following with a CUDA build of PyTorch, NumPy and Pillow. Use fresh output directories. The three-layer commands write the same base filenames inside their own folders. Add `Lite` to the filenames for use beside the deeper models.

```sh
python -I sintel.py list
python -I sintel.py prepare "$images" "$bank"
python -I train_grid.py "$bank" "$output/full540" --side 4
python -I train_grid.py "$bank" "$output/full720" --side 3
python -I train_grid.py "$bank" "$output/lite540" --side 4 --depth 3
python -I train_grid.py "$bank" "$output/lite720" --side 3 --depth 3
```

[Training](train_grid.py) uses 64 random 48 × 48 input patches per step with the same four degradation families, weights and random flips/transpositions as the Sintel fits. Optimize mean absolute luma error after removing six **output** pixels per side. Start with a zero final kernel and negative slopes of 0.15. Use seed 248173, 24,576 fused AdamW steps and cosine learning rate from 0.0018 down to 1.5% of that. Each fit writes a JSON receipt including script and file hashes, validates the serialized coefficients and compares a random image including its borders against NumPy. The original training runs reproduced their model bytes and validation scores on Linux, RTX 5080 and PyTorch 2.8.0+cu128 with deterministic cuDNN selection and TF32 off. The standalone trainer imports the shared functions from [sintel_fit.py](sintel_fit.py). Export, reload and image comparisons ran here for all four shapes. The full training runs were not repeated for the standalone package. Different stacks may round differently.

Validation luma PSNR in dB, floating point before Vulkan rounding, six-pixel border removed. From left to right the input uses the central sample footprint, a half blend with area averaging, full area averaging or antialiased bicubic reduction of the target. See [input construction](train_sintel.py).

| Fit | Center | Blend | Area | Bicubic |
|---|---:|---:|---:|---:|
| Grid20 | 30.4585 | 31.6524 | 32.0685 | 31.8774 |
| Grid20 Lite | 30.2898 | 31.4788 | 31.9177 | 31.7649 |
| Grid15 | 30.7632 | 32.9535 | 33.9772 | 33.9864 |
| Grid15 Lite | 30.4350 | 32.7190 | 33.8065 | 33.7819 |

SHA-256 of the ASCII files with LF line endings

```text
d353fc0cb95ca234a5fafcaddecb8accfe0367f68c739491cb86c0586503b9f1  Grid20.g20
b94b8aa386da322b6765f3bb3d37dda4a4a9d61bd57a04dc7e5c687683791d0e  Grid20Lite.g20
3eaf06f90c6fc2f9e2c945a8238537713723cd62c642654c7717a7f14bddb79f  Grid15.g15
2499915a0cba3fc195f76740ef3d780ccd4c8a295e88d8a5a1216776b18a9d63  Grid15Lite.g15
```
