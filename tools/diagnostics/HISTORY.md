# Shared motion and history visibility

[Diagnostics](README.md#shared-motion) · [Measurements and hashes](history.json) · [Adapter build](../../vulkan/README.md#optional-zerofg-motion) · [Neuron+ camera tests](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/mode-64-gallery/bench/resident/adaptive/stack/README.md#rotation-tests)

The upscaler can start its search with a motion field from Neuron+. The producer sees two real frames and sends one 7,392-byte record at 720p. The record maps **current pixels to previous pixels**. The renderer still refines the search, decides which samples to trust and handles resets. Intermediate frames never enter the history.

## Mode 69 and camera rolls

[Neuron+ mode 69](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/mode-69-clock/docs/algorithm.md#mode-69-source-timing) can move an intermediate image when the camera accelerates. The motion between two real inputs stays the same. Advance the clock once in the producer. Only real endpoints enter ZeroSR history.

[The host test](../../shared_motion/check_neuron_pair.cpp) compares six diagonal steps spaced 16.0 to 17.0 ms apart. It compares complete records from fresh estimates and timed renders reusing the preceding input. It redraws with the correction disabled to verify a difference in generated pixels. Build the adapter and this check with the matching [Neuron+ headers](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/mode-69-clock/bench/resident/adaptive). With older headers the clock test is skipped and the exporter rejects modes beyond the compiled range.

### Fixed camera rolls

[Rotation scorer](roll_check.py) · [Shared procedural inputs](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/mode-69-clock/bench/resident/adaptive/stack/rolls.py)

In `single`, the other views repeat the central two poses. In `arc`, six successive rotations use 0.12, 0.23, 0.51, 1, 0.68 and 0.29 times the central angle. Frames 3 and 4 are identical across histories. Reset decisions in other pairs can change the result.

The two cases below were selected because sharing motion had previously hurt image quality. The Windows rerun used Arena 0.10.0, D3D11, Lines 4 at 720p to 1080p with Detail off and a GCC 13 WSL producer. The values are mean RGB PSNR over frames 4–6 in dB. Mode 68 and 69 gave matching SHA-256 for the six-record streams and all seven bridged output frames on each row.

| Case | Other pairs | Independent | Mode 68 and 69 | Change |
|---|---|---:|---:|---:|
| grid 421 | single | 48.7464 | 48.6480 | -0.0984 |
| grid 421 | arc | 49.2010 | 48.3597 | -0.8413 |
| random 303 | single | 42.1244 | 42.1547 | +0.0303 |
| random 303 | arc | 43.0528 | 42.0222 | -1.0306 |

Run from the repository root with NumPy, the extracted Windows tools and a [built producer](../../vulkan/README.md#motion-diagnostics). Use a sibling checkout named `zerofg-neuron-plus` or set `ZEROFG_ROOT` to its root. In PowerShell set `$live` to the Windows executable and `$producer` to the absolute WSL executable path.

```powershell
python tools/diagnostics/roll_check.py $live $producer --wsl --suite grid --case 421 --modes 68 69 --coverage
python tools/diagnostics/roll_check.py $live $producer --wsl --suite random --case 303 --modes 68 69 --coverage
```

The output includes hashes of the real inputs, reference, records and predictions. Check those before comparing runs. NumPy on different platforms can rasterize slightly different images.

## Modes 66 to 68

[Scores and hashes](motion-68.json) · [Motion adapter](../../shared_motion/neuron_motion.cpp) · [Camera fixtures](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/main/bench/resident/adaptive/stack)

A more accurate camera estimate can have little effect on the upscaled image. In grid case 24, the camera rolls 32.66° between frames 3 and 4. Mode 66 asked ZeroSR to reset. Modes 67 and 68 supplied a camera field. All four Lines 4 runs, including independent motion, produced identical RGB bytes over seven frames. In Neuron+ itself the error of the generated midpoint fell from 47.43 to 6.16 levels per RGB channel. ZeroSR consumes the motion record and real inputs only.

| Desktop D3D11, RGB PSNR in dB | Independent | Mode 66 | Mode 67 | Mode 68 |
|---|---:|---:|---:|---:|
| Rolling 22 | 34.60027 | 34.67489 | 34.67489 | 34.67489 |
| Grid 24 | 32.86661 | 32.86661 | 32.86661 | 32.86661 |
| Random 32 | 35.22669 | 35.25187 | 35.25179 | 35.25179 |

In random case 32, mode 67 lost 0.00008 dB against mode 66. The largest channel change was five levels. On rolling 22 all six motion records matched between modes. A comparison against independent motion alone would attribute an existing benefit to the new estimator.

These three controlled cases use the [Arena 0.9.0 executable](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.9.0), ZeroSR15 and Lines 4 with Detail off. The table averages per-frame PSNR over frames 4–6, including the full 1920 × 1080 image. Each process starts at frame 0. Grid and random have one moving pair between two stationary views. They were selected to examine a recovered cut and a small regression in Neuron+. The separate rolling sequence has motion throughout. This test measures image quality on desktop. It provides no live transfer time or device result.

### Replay commands for modes 67 and 68

Build [the adapter](../../vulkan/README.md#optional-zerofg-motion) with the Neuron+ headers for modes 67 and 68. The producer rejects modes above the header's `latest_mode`. Its default is still 52. `--modes` now also accepts 66. The record layout is unchanged. From the ZeroSR root in PowerShell, point `$live` to the extracted `live.exe` and `$producer` to the absolute Linux path of the new executable.

```powershell
python tools/diagnostics/stack_check.py $live $producer --wsl --rolling --case 22 --method lines --lines4 --both-bridges --modes 66 67 --regions
python tools/diagnostics/stack_check.py $live $producer --wsl --rolling --case 22 --method lines --lines4 --both-bridges --modes 67 68 --regions
```

For the isolated rolls, use [rolls.py](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/bench/resident/adaptive/stack/rolls.py) with the NumPy build listed in the JSON. In Linux, add its directory and `tools/diagnostics` to `PYTHONPATH`. Run this once for each case in a separate empty directory. Change `"grid", 24` to `"random", 32` for the second case.

```python
from pathlib import Path
import rolls
import stack_check as sc

_, path, wires = rolls.sample(sc, "grid", 24)
Path("input.rgba").write_bytes(sc.render(path, wires).tobytes())
Path("reference.gray").write_bytes(sc.render(path, wires, reference=True).tobytes())
```

Use `sc.export_motion([producer], raw, mode)` on the bytes of `input.rgba` with the Linux executable. On Windows use `sc.replay(live, raw, stream, "lines4-bridge")` for each stream and `sc.replay(live, raw, None, "lines4")` for independent motion. Compare RGB to the single-channel reference expanded across all three channels. Keep the same input and reference files on both systems. Small differences in fixture generation can change the hashes. All six moving records reproduced the corresponding Clang profiler hashes after changing only the frame index from 4 to 1 for the isolated pair comparison.

## Mode 65 turns and OpenMW

[OpenMW crops](../../docs/progress/gale/README.md) · [Occlusion test](OCCLUSION.md) · [Per-frame scores and hashes](motion-65.json) · [Neuron+ turn survey](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/bench/resident/adaptive/stack/README.md#mode-65-rotation-results)

Modes 64 and 65 changed the shared record on eight of 68 fixed camera paths. On those eight, the mean of the per-clip 95th percentile motion errors fell from 0.136 to 0.132 input pixels. The upscaled image got slightly worse on average. Only 19 output positions changed by more than 16 levels in any channel across the 56 frames.

| Lines 4, mean full-frame RGB PSNR in dB | Independent | Mode 64 | Mode 65 |
|---|---:|---:|---:|
| Frames 0–6 | 34.53655 | 34.54165 | 34.54133 |
| Frames 4–6 | 35.09817 | 35.10477 | 35.10450 |

The desktop D3D11 run at `03c93ef1` used ZeroSR15, Detail off and the fast-turn shaders at `0e1f85d4`. It used diagonal 0, wide 8, 18, 22, 23, 30 and rolling 2, 12 with equal case weights. Linux supplied the input and monochrome reference. All input, reference and shared stream hashes match the [separate software Vulkan replay](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/bench/resident/adaptive/stack/replay-65.csv). The two renderers used different shader revisions.

For this comparison the host adapter used Clang 18 with `-O3 -march=native -ffp-contract=on -std=c++17`. Windows and Linux can round generated inputs differently. A generic `-O3` build also changed one byte of mode 65 on rolling case 2 and 51 bytes per mode on changing case 7. Keep compiler options and frame hashes together when comparing results. The next section uses the released Windows replay and its own inputs.

## Mode 65 and Arena 0.7.0

[Measurements, per-frame errors and hashes](history-070.json) · [Neuron+ interpolation on the same clips](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/mode-65-gallery/docs/progress/README.md#mode-65-on-openmw) · [Vulkan field export](../../vulkan/README.md#motion-diagnostics)

These desktop runs used the Windows Arena 0.7.0 executable on an RTX 5080 with D3D11, Lines 4, stock ZeroSR15, Detail off and 720p inputs. The host adapter supplied recorded motion to the two shared runs. All scores are RGB PSNR in dB. Higher is better. The test excludes live transfer and device timing.

### OpenMW endpoints

| Route | Independent | Mode 64 | Mode 65 | Changed records |
|---|---:|---:|---:|---:|
| Heel | 38.6072 | 38.9622 | 39.0143 | 2 of 5 |
| Dive | 39.4767 | 39.6563 | 39.6563 | 0 of 5 |

On Heel the records changed for frames 4 → 8 and 8 → 12. The reconstructed image still differed at frame 20, even though the last two motion records matched. Mode 65 gained 0.0521 dB over mode 64. On Dive the two versions of Neuron+ drew different intermediate frames but sent identical motion records. Every output byte from ZeroSR matched.

We took real frames 0, 4, 8, 12, 16 and 20 from each of the same 24-frame OpenMW inputs used for ×4 interpolation. ZeroSR reconstructed the six real frames in order. We excluded the first output and a four-pixel border, then pooled squared RGB errors over the other five outputs against the corresponding 4K frames reduced to 1080p. The [Arena version comparison](../../docs/progress/camera/README.md) instead uses all 24 consecutive inputs, with four warmup frames. Its scores cover a different motion interval.

### Controlled turns

The host adapter produced identical records for modes 64 and 65 on all 24 pairs in the first four rows. The fifth row isolates a small regression. Shared motion beat independent motion on four turns and lost 0.4871 dB on the changing turn. On the first roll, switching from Arena 0.6.0 to 0.7.0 with independent motion raised the score from 47.0470 to 48.1920 dB. That improvement came from the upscaler.

| Route options | Independent | Mode 64 | Mode 65 |
|---|---:|---:|---:|
| `--rolling --smooth --case 18` | 48.1920 | 48.2218 | 48.2218 |
| `--changing --case 7` | 34.3080 | 33.8210 | 33.8210 |
| `--rolling --case 22` | 34.5832 | 34.6403 | 34.6403 |
| `--smooth --case 2` | 48.5842 | 49.2436 | 49.2436 |
| `--rolling --case 2` | 38.3383 | 38.3603 | 38.3583 |

On rolling case 2, records 3 and 6 changed. The first difference appears on frame 3, before the scoring window. That frame fell from 38.1056 to 38.0925 dB. At (1663, 732) the reference was 162, mode 64 returned 151 and mode 65 returned 124. Across all six pairs the 95th percentile error in the refined field rose from 0.0844 to 0.0899 input pixels. The last three frames lost 0.0021 dB on average.

Append one row of options to the [stack_check.py](stack_check.py) command with `--method lines --lines4 --both-bridges --modes 64 65 --coverage --regions`. Each route has seven views. Average the three full-frame PSNR scores for frames 4 through 6. In the JSON, `lines4_bridge_old` uses mode 64 and `lines4_bridge` uses mode 65.

## Short histories in Arena 0.6.0

On a smooth camera turn, the previous version followed 41,557 paths outside the visible scene and treated them as complete. At an entering edge, a clamped lookup can return a plausible border pixel even when the camera points outside the frame. A small one-step error can therefore hide a bad history.

[Download Arena 0.6.0](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.6.0) · [Measured turn scores](history-060.json) · [OpenMW comparisons](../../docs/progress/README.md#lines-4-at-entering-edges)

### Edge handling

1. If the local match is disputed and a well-supported camera projects offscreen, keep the offscreen coordinate. The next lookup then stops. At a textured edge the shader first checks a 7 × 7 neighborhood. Five good matches moving much more slowly than the camera protect a possible foreground object.
2. If a sharp moving image has only two or three usable views, the projection can still run. In newest-first order, two views fill the four input slots as A B A B and three fill them as A B C C. Each sample keeps its original phase. The validity flags still describe the actual views.
3. A stationary edge or a poor registration with a brightness change reduces the contribution of that projection. With an incomplete history, the fallback can also give a good camera fit more weight. An incorrect fit can amplify a mistake.

### Desktop results

These are D3D11 tests on an RTX 5080, using the extracted 0.6.0 executable, ZeroSR15 and Detail off. The input consists of seven 720p views of a static test scene. Each value is the mean of the RGB PSNR scores on output frames 4–6, in dB. Higher is better.

| Route | Independent | Mode 63 | Mode 64 |
|---|---:|---:|---:|
| Smooth horizontal 2 | 48.5842 | 49.2336 | 49.2336 |
| Sharp horizontal 2 | 32.5131 | 33.6215 | 33.6215 |
| Rolling 22 | 34.5571 | 34.6113 | 34.6095 |
| Reversal 7 | 34.2643 | 33.8179 | 33.8179 |

* **Smooth horizontal 2.** Shared motion went from 44.2705 to 49.2336 dB. The false full paths fell to zero and all 7,184 true full paths survived. Thirteen of the shorter paths still had the wrong length. On frames 4–6, the number of output pixels off by more than 16 levels in any RGB channel fell from 600 to zero. Independent motion already had zero on this test.
* **Sharp horizontal 2.** Adding silhouettes and cables left 177,320 large errors with mode 63, down from 240,445 in the earlier development sweep. The change is sensitive to scene content.
* **Rolling 22.** Only the sixth motion record differed between modes. On the last frame 15 pixels differed by more than 16 levels. At (130, 781), brightness went from 164 to 112 against a reference of 168. Denser sampling at that point gave 156.18. Mode 64 did slightly worse than mode 63 on this turn.
* **Reversal 7.** The camera brakes, then turns back. Both producers signaled a reset on the final pair. The renderer honored the reset and lost about 0.45 dB against independent motion. The field check skips that link. The image score includes it.

The [earlier measurements](history.json) and the diagram below use Arena 0.5.0. In a separate development sweep, independent motion lost 0.683 dB on a smooth 24° roll when a faulty camera fit received more weight. That sweep preceded the final shader register optimization. It is a reason to check rolls alongside horizontal turns.

## Arena 0.5.0 baseline

These replays used [Arena 0.5.0](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.5.0) on an RTX 5080 with D3D11, ZeroSR15, Lines 4 and Detail off. The adapter used the Neuron+ worker from research revision `7ba9e61e`. Both producers use the same bridge. The independent run gets no shared motion. The two routes are diagnostic cases selected for a known failure and a change of camera fit.

| Route | Search | RGB PSNR, dB | One-step misses | False three-step paths | Lost three-step paths |
|---|---|---:|---:|---:|---:|
| Smooth horizontal 2 | Independent | 48.5842 | 229,632 | 221,779 | 1,776 |
| Smooth horizontal 2 | Mode 63 | 44.2705 | 0 | 41,557 | 0 |
| Smooth horizontal 2 | Mode 64 | 44.2705 | 0 | 41,557 | 0 |
| Rolling 22 | Independent | 34.3746 | 336 | 67,667 | 18 |
| Rolling 22 | Mode 63 | 34.3589 | 5 | 9,589 | 21 |
| Rolling 22 | Mode 64 | 34.3568 | 6 | 9,604 | 22 |

PSNR averages the last three frame scores. A one-step miss exceeds two input pixels of error where both real frames show the same point. The scorer uses six pairs. It counts three-step paths across four windows, starting with the first complete history. A false path appears to stay in view for all three steps after the true point has left. A lost path is the reverse.

### Smooth horizontal turn

Here is the breakdown for mode 64 at displacement 406 and curvature 45. Mode 63 gave the same counts. Rows show how far the true point remains visible. Columns show how far the estimated path stays inside the picture.

| Actual earlier frames | Reached 0 | Reached 1 | Reached 2 | Reached 3 |
|---|---:|---:|---:|---:|
| 0 | 46,331 | 19,550 | 7,765 | 3,770 |
| 1 | 8 | 43,814 | 18,549 | 9,517 |
| 2 | 0 | 0 | 45,642 | 28,270 |
| 3 | 0 | 0 | 0 | 7,184 |

The top three cells in the last column sum to 41,557. The 7,184 valid paths survived and their 95th-percentile endpoint error was 0.030 input pixels. A position that leaves the picture stops counting even if a later step returns.

These counts measure geometric access **before** sample rejection. Independent motion produced many more false paths but a better image. An inactive vector can point to the same pixel and pass the bounds check even when the renderer gives history no weight. The counts alone cannot explain the image loss or justify a new rejection rule.

### Error by available history

On the same smooth turn, **529 of 600** large errors occurred on points visible in exactly two preceding views. This band accounts for about 32% of the output pixels. None of the large errors fell in the thin strip visible in all three prior views. Independent motion had no errors above the threshold on these frames.

![Position of RGB errors over 16 in frames 4 through 6, colored by the number of earlier views](history-regions.svg)

Gold dots mark positions where at least one RGB channel differs from the reference by **more than 16** levels out of 255. One position exceeded the threshold twice. The diagram uses the mode 64 replay. The region scores matched mode 63 in all seven frames.

| Earlier views | Pixel samples, frames 4–6 | Independent PSNR, dB | Mode 64 PSNR, dB | Mode 64 errors over 16 |
|---|---:|---:|---:|---:|
| 0 | 2,099,538 | 48.57 | 47.85 | 2 |
| 1 | 1,928,694 | 48.54 | 45.95 | 69 |
| 2 | 2,005,068 | 48.68 | 41.45 | 529 |
| 3 | 187,500 | 48.28 | 45.15 | 0 |

In frames 0–3, the mode 64 replay had 112 large errors, all in frame 3. Independent motion had none. Startup and later frames have different amounts of available history.

The scorer projects each 1080p pixel center into earlier 720p views using the known camera rotation. It stops on the first exit from the input pixel centers or the first point behind the camera. The first frame can only have zero earlier views. The next frame has at most one. This geometric test is the same for every search method, including after a reset.

These counts measure **which history could exist**. The [vector test above](#smooth-horizontal-turn) measures which paths the search found. Neither reveals how much history the renderer actually blended. The concentration of errors identifies a region to inspect before changing the blending rules.

### Rolling turn

Only the last of the six exported records changed between modes 63 and 64 on rolling case 22. The first six frame errors matched. The change on the final frame lowered the three-frame mean by 0.0021 dB. This is a small regression on one selected path. The [separate software Vulkan replay](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/mode-64-gallery/bench/resident/adaptive/stack/README.md#rotation-tests) reports final-frame scores.

The [region counts](history.json) also isolate the last-frame difference on D3D11. In frames 4–6, mode 63 had 128,116 errors over 16 and mode 64 had 128,138. The final frame accounts for the entire change. The largest increase was in the three-view region, where the count rose by 37.

### Vulkan replay on the same GPU

The [Neuron+ rotation test](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/mode-64-gallery/bench/resident/adaptive/stack/README.md#rotation-tests) exports the replay for rolling case 22. This table uses its input and motion hashes with the [Arena 0.5.0 Vulkan source](https://github.com/daniel-h-0/ZeroSR/tree/arena-v0.5.0/vulkan), Windows, RTX 5080 and backend `32`. Scores use only the **last frame** against `ref.y`, replicated over RGB. The first six RGB outputs matched byte for byte between modes 63 and 64 for each profile.

| Profile | Independent dB | Mode 63 dB | Mode 64 dB | Change, dB | Peak channel difference |
|---|---:|---:|---:|---:|---:|
| Lines 2 | 34.73055 | 34.98310 | 34.98012 | -0.00298 | 27 |
| Lines 3 | 34.60569 | 34.63199 | 34.62644 | -0.00555 | 42 |
| Lines 4 | 34.59574 | 34.58969 | 34.58280 | -0.00689 | 52 |

The largest single-channel change between the two Lines 4 pictures was 52 levels out of 255. The mean absolute change was 0.057. Compare modes within the same backend. Software Vulkan and the desktop GPU produced different absolute scores. The [replay data](history.json) also includes mode 62, all seven per-frame PSNR values and the output hashes.

## Run the tests

Build the adapter with the [matching Neuron+ headers](../../vulkan/README.md#optional-zerofg-motion). In PowerShell at the ZeroSR root, set `$live` to the extracted `live.exe`. The examples assume the adapter was built in WSL. With a Windows adapter, omit `--wsl` and supply its executable path.

```powershell
$test = './tools/diagnostics/stack_check.py'
python ./tools/diagnostics/test_stack.py
python ./tools/diagnostics/test_short_history.py
python $test $live ./build/neuron-motion --wsl --method lines --modes 63 64 --lines4 --both-bridges --coverage --regions --smooth --case 2
python $test $live ./build/neuron-motion --wsl --method lines --modes 63 64 --lines4 --both-bridges --coverage --regions --rolling --case 22
python $test $live ./build/neuron-motion --wsl --method lines --modes 63 64 --lines4 --both-bridges --coverage --regions --case 2
python $test $live ./build/neuron-motion --wsl --method lines --modes 63 64 --lines4 --both-bridges --coverage --regions --changing --case 7
```

* `--case` takes a zero-based index within the chosen set. Omit it for the first route or use `--all` for the full set. Choose horizontal by default or specify `--diagonal`, `--wide`, `--rolling` or `--changing`. The last set has 24 paths that vary speed, direction or roll.
* `--both-bridges` preserves each producer's own reset flags. Read `lines4` for independent motion, `lines4_bridge_old` for the first estimator and `lines4_bridge` for the second. In the full command output, `mode63` and `mode64` use the separate checked path. The published JSON keeps the Lines 4 profiles. Read `changed_pairs` to find different producer records and `lines4_bridge_changes` for RGB differences at each output frame.
* `--coverage` includes `--fields`. It follows a 320 × 180 grid by bilinear sampling. Motion diagnostics skip explicit resets and image scoring continues. The camera geometry and withheld samples remain with the scorer.

### Reading the region scores

Add `--regions` with or without `--coverage`. The scorer returns seven rows in `lines4_regions`, `lines4_bridge_old_regions` and `lines4_bridge_regions`, including startup. The [saved results](history.json) group each profile’s rows under `regions`. The four columns represent zero through three earlier views.

* `pixels` sums to 2,073,600 in each frame. A column with no pixels has no defined mean error.
* `rgb_sse` sums the squared errors over the three channels. For the regional PSNR table, pool each column across frames 4–6. Divide by three times the matching pixel count for MSE, then compute `10 × log10(255² / MSE)`.
* `over16` counts pixel samples above the channel threshold. For the standard full-frame PSNR, sum all columns **within each frame**, convert each frame's error to dB and average frames 4–6. Keep frames 0–3 separate.

## Earlier desktop measurements

The following D3D11 runs used Lines 4 at ZeroSR revision `b8eb60d3` and the Neuron+ headers from `372929f0` with the mode 63 adapter. ZeroSR15 ran with Detail off. The first four rows use sharp silhouettes and cables. The other rows remove them. Each route contributes equally to average PSNR.

| Scene | Routes | Independent dB | Mode 62 dB | Mode 63 dB | Independent misses | Mode 63 misses | Visible sites |
|---|---:|---:|---:|---:|---:|---:|---:|
| Horizontal | 4 | 33.061 | 33.181 | 33.181 | 448,251 | 1 | 992,628 |
| Diagonal | 8 | 35.077 | 35.084 | 35.084 | 89 | 5 | 2,196,432 |
| Wide | 32 | 33.415 | 33.474 | 33.474 | 540 | 29 | 7,714,404 |
| Roll | 24 | 34.169 | 34.159 | 34.159 | 18,963 | 32 | 6,680,124 |
| Smooth horizontal | 4 | 46.257 | 45.040 | 45.040 | 448,188 | 0 | 992,628 |
| Smooth diagonal | 8 | 48.378 | 49.024 | 49.024 | 16 | 0 | 2,196,432 |
| Smooth wide | 32 | 45.641 | 47.139 | 47.139 | 177 | 182,698 | 7,714,404 |
| Smooth roll | 24 | 48.240 | 48.661 | 48.661 | 198 | 1 | 6,680,124 |

Modes 62 and 63 changed 240 of 816 records, all on rolls. Their miss counts matched. The two smooth wide turns at (350, 85, 25°) and (410, 31, −31°) account for all 182,698 shared misses in that group. The first lost two camera guides and the second supplied four inaccurate ones. Despite this, the mean picture score for the group rose by 1.498 dB over independent motion.

### Game replays

Each clip used 24 real 720p frames. Exclude four startup frames and a four-pixel border. Pool RGB squared error per clip before averaging PSNR across clips. The main reference is a separate 4K render reduced to 1080p. The native reference is a separate 1080p render. The [Sintel15](../../networks/SINTEL.md) runs replace only the spatial model.

| Set and model | Independent dB | Mode 62 dB | Mode 63 dB | Native independent dB | Native mode 63 dB |
|---|---:|---:|---:|---:|---:|
| OpenMW ZeroSR15 | 38.935 | 38.937 | 38.940 | 37.186 | 37.172 |
| OpenMW Sintel15 | 38.997 | 38.999 | 39.002 | 37.248 | 37.233 |
| OpenArena ZeroSR15 | 38.752 | 38.736 | 38.736 | 37.428 | 37.415 |
| OpenArena Sintel15 | 38.915 | 38.899 | 38.899 | 37.582 | 37.568 |

In 28 OpenMW clips, mode 63 changed 168 of 644 records relative to mode 62. With ZeroSR15, Jetty gained 0.107 dB over independent motion, while Keel with MSAA lost 0.320 dB. Both estimators supplied identical records on Keel. In 18 OpenArena clips all 414 records matched between the estimators. Neither producer flagged a cut.

On a separate group of 14 OpenMW replays, both estimators supplied the same 322 records. Shared motion improved 12 clips over independent motion, averaging +0.048 dB with ZeroSR15 and +0.041 dB against native renders. These comparisons do not measure concurrent execution or handheld throughput.
