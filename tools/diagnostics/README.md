# Reconstruction diagnostics

[ZeroSR](../../README.md) · [Windows arena](../arena/README.md) · [Game comparisons](../../docs/progress/README.md)

[Paired text measurements](LETTERING.md) compare engine-drawn letters with the same scene after the text is removed. Run `python tools/diagnostics/check_lettering.py` to verify all seven examples from the shipped PNGs with NumPy and Pillow.

Run the host tests from the repository root with Python 3.11 or newer,
NumPy and Pillow. The unit tests exercise the scorers, fixture logic and
shader checks without a running game.

```sh
python3 -I -m unittest discover -s tools/diagnostics
```

For the rendered comparisons below, use the [Windows tools](../README.md). The scorer has access to the reference geometry and the renderer receives only the input images. The shared motion test also supplies a record calculated from the two real frames.

From the repository root, build the arena or set `$live` to the extracted executable. The commands below use fresh output directories. A pair of 12-frame 1080p predictions uses about 190 MiB before inputs.

```powershell
.\tools\arena\build.cmd
$live = (Resolve-Path .\build\arena\live.exe).Path
$tests = (Resolve-Path .\tools\diagnostics).Path
python "$tests/test_charts.py" -v
```

## Sampling boundaries

[boundary.py](boundary.py) measures how much Lines 4 changes when the newest history lookup moves by a fraction of a pixel. Point `$live` at the extracted Arena 0.7.0 or 0.8.0 executable. Each clip folder needs at least two consecutive frames in `input.rgba`, tightly packed RGBA8 at 960 × 540 or 1280 × 720. The optional 720p [bridge](../../vulkan/README.md#optional-zerofg-motion) also needs `motion.bin`.

```powershell
python tools/diagnostics/boundary.py $live $clip 540 --detail
python tools/diagnostics/boundary.py $live $gale 720 --bridge --axis x
```

The probe copies the executable, shaders, model and clip into a temporary directory. For each axis it runs D3D11 twice, moving only the historical lookup by −0.002 and +0.002 input pixels. The first frame has no history and must match exactly. Later frames can carry earlier changes forward. Each position counts once per threshold, using the largest absolute channel difference.

Compare the [Lee results](boundary-lee.json) with the [roof detail](../../docs/progress/history/README.md#sampling-across-a-roof-edge). The probe measures stability. Judging the color also requires an independent reference image.

## Occlusion

[Background recovery](OCCLUSION.md) measures the first three frames after a moving object uncovers the background. Run `python tools/diagnostics/occlusion_check.py $live --case 1` to get per-frame counts with independent motion. The [Gale replay](../../docs/progress/gale/README.md) shows a separate leaf-edge example from OpenMW.

## Color boundaries

On the red and green test, the two sides differ by less than 0.1 luma level even though their RGB values differ substantially. [edge_chart.py](edge_chart.py) integrates the exact fraction of each output pixel on either side of a straight projected edge. A large error means at least one channel differs from this target by more than 48 levels.

```powershell
$clip = Join-Path $env:TEMP ("edge-" + [guid]::NewGuid())
python "$tests/edge_chart.py" render bank 720 2 $clip
& $live --sr-lab $clip 720 lines3 ZeroSR15.z15
& $live --sr-lab $clip 720 lines4 ZeroSR15.z15
python "$tests/edge_chart.py" score bank 720 2 $clip "$clip/lines3/ZeroSR15.rgba" "$clip/lines4/ZeroSR15.rgba"
```

The table compares **Lines 2 → Lines 3** over 12 configurations (three camera paths, two input sizes, one or two samples per axis). Position measures error along the edge normal in chart pixels. Jitter measures the RMS change in that error between frames. Both depend on the colors as well as the location of the boundary.

| Boundary | RGB error /255 | Large | Position | Jitter |
|---|---:|---:|---:|---:|
| Gray | 4.295 → 4.800 | 0.99% → 0.92% | .183 → .179 | .237 → .229 |
| Equal brightness | 3.661 → 4.016 | 3.23% → 3.78% | .235 → .283 | .304 → .405 |
| Blue and yellow | 6.447 → 6.025 | 6.39% → 4.93% | .223 → .215 | .285 → .280 |
| Pastel | 1.590 → 1.469 | 0.008% → 0.010% | .218 → .219 | .267 → .271 |

In a separate test, adding only the Lines 4 display correction to Lines 3 reduced the large-error rate on equal-brightness steps from 3.78% to 1.49%. The commands above compare full profiles, which also differ in motion and history.

## Thin lines and gaps

[line_chart.py](line_chart.py) projects continuous wires, pairs of wires, broken lines and dashes. It varies width, contrast and spacing. Each replay contains 12 frames. Frames 4–11 contribute to the scores.

```powershell
$clip = Join-Path $env:TEMP ("wires-" + [guid]::NewGuid())
python "$tests/line_chart.py" render pan 540 1 $clip
& $live --sr-lab $clip 540 lines3 ZeroSR20.z20
& $live --sr-lab $clip 540 lines4 ZeroSR20.z20
python "$tests/line_chart.py" score pan 540 1 $clip "$clip/lines3/ZeroSR20.rgba" "$clip/lines4/ZeroSR20.rgba"
```

Both chart scripts accept `pan`, `bank` or `quick`. For 720p substitute `720`, `ZeroSR15.z15` and `ZeroSR15.rgba`. The number after the height sets input samples per axis. The line reference uses 4 × 4 samples per output pixel by default. Use `--reference 8` when scoring to check sensitivity. The scorer regenerates and verifies the source bytes, so use the same NumPy build as the renderer.

The scorer normalizes luma by the known paper and ink colors. Paper is zero and ink is one, even on a light stroke. Reference contrast determines which sections qualify. The three percentages have different denominators.

* **Weak** counts continuous sections whose peak is below half the target, restricted to reference peaks above 0.36.
* **Filled** counts intentional breaks with peak excess above 0.33. Keep only sections whose reference peak is below 0.05.
* **Joined** counts excessive ink between two lines. Look within one chart unit of the midpoint. The reference valley must be below 0.16 and the peak above 0.52. Count a join when the valley rises by more than 0.33.
* **Wire MAE** averages absolute normalized error on continuous-line sections. **Flicker** is the RMS frame-to-frame change in observed ink area divided by reference area on the same tracked sections. Subtract a 0.02 floor per site and clamp at zero before summing ink. Report all eligible pairs, including misses.

The JSON also gives per-width and polarity groups. Centroid error uses scanline steps. A section retaining less than a tenth of the target mass has no reliable centroid, so read `center_count` and `motion_count` alongside `samples` and `valid`. Missing strokes remain in weak, area and flicker counts. Empty centroid populations give `null`.

Each row gives equal weight to the three paths and both input sizes. These runs used independent motion and Detail off.

| Source | Method | Weak | Filled | Joined | Wire MAE | Flicker |
|---|---|---:|---:|---:|---:|---:|
| Point | FSRCNNX 16 | 19.89% | 4.80% | 6.31% | .1178 | 1.055 |
| Point | Spatial | 20.18% | 4.68% | 6.42% | .0884 | .917 |
| Point | Lines 2 | 11.78% | 1.64% | 4.63% | .0470 | .520 |
| Point | Lines 3 | 11.30% | 1.03% | 4.37% | .0470 | .424 |
| 2 × 2 | FSRCNNX 16 | 3.42% | 2.82% | 8.60% | .0632 | .378 |
| 2 × 2 | Spatial | 4.49% | 2.90% | 13.09% | .0541 | .269 |
| 2 × 2 | Lines 2 | 1.15% | .92% | 7.70% | .0374 | .151 |
| 2 × 2 | Lines 3 | 1.65% | .47% | 8.24% | .0399 | .131 |

Lines 3 fills fewer intentional breaks at both sampling rates. Lines 2 preserves more gaps between parallel wires on multisampled input. Across all 12 configurations the weak share was 6.47% for Lines 3 and 6.44% for Lines 4. On the 720p multisampled `quick` path, changing only the reference from 4 × 4 to 8 × 8 moved the Lines 3 weak share from 0.57% to 0.35%. Small changes in threshold counts need a separate check against real geometry.

## Camera and foreground motion

The [sweep renderer](../arena/sweep.hlsl) creates 38 frames. [layers.py](layers.py) uses the known camera and surface transforms to score the backward vector at each 4 × 4 tile center on frames 4–37. It excludes borders, overlays and the rim of the disc. The recorded vectors come from the estimator before reconstruction.

```powershell
$clip = Join-Path $env:TEMP ("sweep-" + [guid]::NewGuid())
& $live --sr-sweep $clip banks 720 4
& $live --sr-field $clip 720 lines2 ZeroSR15.z15
& $live --sr-field $clip 720 lines3 ZeroSR15.z15
python "$tests/layers.py" banks 720 "$clip/lines2/ZeroSR15.field.f32" "$clip/lines3/ZeroSR15.field.f32"
```

For the sweep command, 1 or 4 denotes total samples per input pixel. Use the same scene name for rendering and scoring. Available scenes are `wings`, `gantry`, `spokes`, `skein`, `wicket`, `banks`, `signs` and `orchard`.

| Scene, 720p | Region | Samples | Lines 2 misses ≥2 px | Lines 3 misses ≥2 px |
|---|---|---:|---:|---:|
| Wings, one sample | Rigid | 1,873,614 | 11,446 | 11,416 |
| Banks, one sample | Wall or mesh | 1,551,340 | 36,279 | 25,980 |
| Banks, one sample | Disc | 31,442 | 17,881 | 20,851 |
| Banks, four samples | Wall or mesh | 1,551,340 | 19,781 | 5,116 |
| Banks, four samples | Disc | 31,442 | 17,364 | 24,395 |

In Banks the mesh and wall can both contribute to a pixel. The scorer uses the smaller of their errors, which can count a match on a hidden surface as correct. The disc has a single target. With four samples Lines 3 reduces the wall or mesh misses by 14,665 but adds 7,031 misses on the disc. The repeating diagonal stripes cause errors that an average over all tiles can obscure.

## Shared motion

The [offline adapter](../../vulkan/README.md#optional-zerofg-motion) supports mode 48
and modes 52–71, up to the producer version used at build time. The turn, roll
and occlusion tools accept the same range. Check the producer first. A mode
number accepted by the scorer can still be newer than the installed producer.
For the latest shared Lines measurements, see the [Thor replay](../../vulkan/README.md#thor-diagonal-coverage-replay-20-december-2026).

[Mode 69 and camera rolls](HISTORY.md#mode-69-and-camera-rolls) covers the timed producer, checks identical endpoint records and replays the same turn with stationary and moving neighbors. Use `roll_check.py` to compare both histories. The results below refer to the named Arena builds.

[Modes 66 to 68](HISTORY.md#modes-66-to-68) compare three camera paths with independent Lines 4 in Arena 0.9.0. The new camera field prevented a reset on grid case 24. All seven upscaled images stayed unchanged. Use the updated adapter for `--modes 67 68`.

[Arena 0.7.0 results](HISTORY.md#mode-65-and-arena-070) compare modes 64 and 65 on two OpenMW routes and five controlled turns. The [earlier tests](HISTORY.md#short-histories-in-arena-060) compare modes 63 and 64. Use `--both-bridges` for two producers, `--coverage` to follow motion vectors and `--case` to select a single route. Add `--regions` to [score each image by available history](HISTORY.md#error-by-available-history), including startup. The [measurements](history.json) include a smooth turn where every visible one-step match passed but the shared result lost 4.31 dB.

The [Neuron+ producer](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/main/bench/resident/adaptive/stack) emits one 7,392-byte motion record per real pair. ZeroSR keeps its own local refinement. The camera and local vectors in the record supply starting estimates.

Across 24 controlled camera rolls, mode 61 flagged 43 of 144 transitions as cuts. Mode 62 supplied a camera estimate on all 144. Lines 3 with shared motion went from 33.793 to 34.282 dB. Independent Lines 3 scored 34.272 dB.

| ZeroSR15, 720p | RGB dB, frames 5–7 | Visible 4×4 sites | Over 2 pixels |
|---|---:|---:|---:|
| Independent Lines 2 | 34.114 | 6,680,124 | 14,175 |
| Lines 2 with mode 62 | 34.265 | 6,680,124 | 2,669 |
| Independent Lines 3 | 34.272 | 6,680,124 | 2,438 |
| Lines 3 with mode 62 | 34.282 | 6,680,124 | 89 |

PSNR averages the final three frames of each seven-frame run. The vector counts cover all six transitions, including sites where the renderer later reduced history weight. Against independent Lines 3, the shared result ranged from −0.070 to +0.192 dB per route.

To reproduce the comparisons, build `build/neuron-motion` under WSL using the [adapter commands](../../vulkan/README.md#optional-zerofg-motion). Run PowerShell in the ZeroSR root. The default runs one route. Add `--all` to process all 24 rolls or `--lines4` to score the new profile alongside them.

```powershell
python "$tests/stack_check.py" $live ./build/neuron-motion --wsl --rolling --method lines --bridge --lines2 --lines3 --fields --modes 61 62
```

Two mode 62 producer revisions yielded identical records for 1,466 pairs (68 controlled rotations × 6 and 46 game replays × 23). The check covers the motion records only. A separate attempt to skip the second camera fit cost 2.392 and 3.181 dB on two diagonal routes, so the retry remains enabled.

The mode 63 adapter keeps the 7,392-byte layout. With Arena 0.4.0 on the first rolling route, all six mode 63 pairs supplied camera guidance. The 95th-percentile error was 0.165 input pixels over 4,704 samples. This desktop check exercises one turn.

```powershell
python "$tests/stack_check.py" $live ./build/neuron-motion --wsl --rolling --method lines --bridge --lines4 --modes 62 63
```

## HUD removal

[paired_overlay.py](paired_overlay.py) prepares two copies of the same 24-frame clip. One adds a counter on a translucent plate, crosshair, caption and rotating marker. During the two four-frame gaps the inputs match. Differences at that point show how earlier artwork affects later output. Compare each result to an independent reference to tell whether a change helped.

Set `$clip` to a directory with an opaque 960 × 540 `input.rgba` and matching 1920 × 1080 `truth.rgba` in presentation order. Both need at least 24 packed RGBA8 frames. Set `$pair` to a new directory path. Run each prediction from a cold start, without sharing motion between the two versions.

```powershell
python "$tests/paired_overlay.py" prepare 540 "$clip/input.rgba" $pair
& $live --sr-lab "$pair/clean" 540 lines4 ZeroSR20.z20
& $live --sr-lab "$pair/overlay" 540 lines4 ZeroSR20.z20
python "$tests/paired_overlay.py" score $pair "$clip/truth.rgba" "$pair/clean/lines4/ZeroSR20.rgba" "$pair/overlay/lines4/ZeroSR20.rgba"
```

For 1280 × 720 inputs change `540` to `720` and `ZeroSR20.z20` to `ZeroSR15.z15`. Use `ZeroSR15.rgba` in the output paths. The scorer checks the paired inputs and expects exactly 24 opaque prediction frames.

**Cleared** counts positions in the eight fully hidden frames where at least one output channel differs by more than 20 levels. Positive changes in mean absolute error indicate worse reconstruction at those positions. On the desktop Lines 4 stroke build with independent motion and Detail off, the 540p Wings test recorded 42,671 such positions with an average error increase of 17.54. Fort at 540p recorded 2,688 with an increase of 2.96. The spatial-only control had zero in both. These tests measure persistence on a controlled HUD. Different methods may affect different pixels.

The [Gust 540p replay](../../docs/progress/gust-overlay.json) uses the released Arena 0.4.0 ZIP. Its clean output matches the [gallery stream](../../docs/progress/measurements.json). Across the eight hidden frames, 2,869 positions crossed the 20-level threshold. At those positions, mean error rose by 21.09 levels. The HUD is procedural and the background comes from OpenMW. A clean input after removal does not guarantee an immediately clean output.

## Color stability

[Results and limitations](../../docs/progress/color/README.md) · [Test inputs](stability.py) · [Vulkan runner](../../vulkan/check_contour.cpp)

The test compares the two center pixels of paired 5 × 5 patches. Each pair differs at one neighbor. For corners, the east and south color steps start at equal length. One channel of the southern neighbor moves one level toward the center. The other tests cover edges, wires, parallel lines, crossings, broken strokes, texture, weak contrast and color. Each runs with normal or Detail display and with stroke repair off or on.

Use NumPy and a working Vulkan loader. Set the output directory and header path as in the Vulkan build. Seed 8431 reproduces the published inputs.

Build the [Vulkan shaders](../../vulkan/README.md) from the version being tested.
From `vulkan/`, with a fresh output file and the same header path as the runner,
use the following commands on Linux.

```sh
c++ -O2 -std=c++17 -I"$VULKAN_INCLUDE" check_contour.cpp -ldl -o "$out/check-contour"
python3 -I ../tools/diagnostics/stability.py "$out/check-contour" "$out/shaders" "$out/jumps.json"
```

On Windows use an x64 developer shell with Vulkan headers available.

```powershell
cl /nologo /std:c++17 /O2 /MD /EHsc /wd4996 check_contour.cpp "/Fo$out/check-contour.obj" "/Fe$out/check-contour.exe"
& $python -X utf8 ../tools/diagnostics/stability.py "$out/check-contour.exe" "$out/shaders" "$out/jumps.json"
```


Add `--symmetry` to the probe command to run the [Arena 0.10.0 comparison](../../docs/progress/steering/README.md#desktop-vulkan-stability) including contrast inversion, reflection, transpose and half turn. The report includes SHA-256 hashes, peak channel changes and counts strictly above each threshold. Compare runs with matching source hashes. The 0.9.0 [corner results](../../docs/progress/color/stability.json) used the same probe with each release's compiled shader. Run `python -m unittest discover -s tools/diagnostics -p test_stability.py` from the repository root for the host checks.
