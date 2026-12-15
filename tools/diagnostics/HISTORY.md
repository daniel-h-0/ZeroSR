# Shared motion and history visibility

[Diagnostics](README.md#shared-motion) · [Measurements and hashes](history.json) · [Adapter build](../../vulkan/README.md#optional-zerofg-motion) · [Neuron+ camera tests](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/mode-64-gallery/bench/resident/adaptive/stack/README.md#rotation-tests)

The upscaler can start its search with a motion field from Neuron+. The producer sees two real frames and sends one 7,392-byte record at 720p. The record maps **current pixels to previous pixels**. The renderer still refines the search, decides which samples to trust and handles resets. Intermediate frames never enter the history.

A good match for the previous frame can still lose detail. On one smooth turn the shared search had no one-step misses at visible sites, but Lines 4 lost **4.31 dB** relative to independent motion. To investigate, the [scorer](stack_check.py) follows the refined vectors back three frames and checks where each point actually leaves the view.

## Two seven-frame replays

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

### Rolling turn

Only the last of the six exported records changed between modes 63 and 64 on rolling case 22. The first six frame errors matched. The change on the final frame lowered the three-frame mean by 0.0021 dB. This is a small regression on one selected path. The [separate software Vulkan replay](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/mode-64-gallery/bench/resident/adaptive/stack/README.md#rotation-tests) reports final-frame scores.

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
python $test $live ./build/neuron-motion --wsl --method lines --modes 63 64 --lines4 --both-bridges --coverage --smooth --case 2
python $test $live ./build/neuron-motion --wsl --method lines --modes 63 64 --lines4 --both-bridges --coverage --rolling --case 22
```

* `--case` takes a zero-based index within the chosen set. Omit it for the first route or use `--all` for the full set. Choose horizontal by default or specify `--diagonal`, `--wide` or `--rolling`.
* `--both-bridges` preserves each producer's own reset flags. Read `lines4` for independent motion, `lines4_bridge_old` for the first estimator and `lines4_bridge` for the second. The `mode63` and `mode64` keys use the separate checked path.
* `--coverage` includes `--fields`. It follows a 320 × 180 grid by bilinear sampling. Motion diagnostics skip explicit resets and image scoring continues. The camera geometry and withheld samples remain with the scorer.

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

Each clip used 24 real 720p frames. Exclude four startup frames and a four-pixel border. Pool RGB squared error per clip before averaging PSNR across clips. The main reference is a separate 4K render reduced to 1080p. The native reference is a separate 1080p render. The [Sintel15](../../direct15/SINTEL.md) runs replace only the spatial model.

| Set and model | Independent dB | Mode 62 dB | Mode 63 dB | Native independent dB | Native mode 63 dB |
|---|---:|---:|---:|---:|---:|
| OpenMW ZeroSR15 | 38.935 | 38.937 | 38.940 | 37.186 | 37.172 |
| OpenMW Sintel15 | 38.997 | 38.999 | 39.002 | 37.248 | 37.233 |
| OpenArena ZeroSR15 | 38.752 | 38.736 | 38.736 | 37.428 | 37.415 |
| OpenArena Sintel15 | 38.915 | 38.899 | 38.899 | 37.582 | 37.568 |

In 28 OpenMW clips, mode 63 changed 168 of 644 records relative to mode 62. With ZeroSR15, Jetty gained 0.107 dB over independent motion, while Keel with MSAA lost 0.320 dB. Both estimators supplied identical records on Keel. In 18 OpenArena clips all 414 records matched between the estimators. Neither producer flagged a cut.

On a separate group of 14 OpenMW replays, both estimators supplied the same 322 records. Shared motion improved 12 clips over independent motion, averaging +0.048 dB with ZeroSR15 and +0.041 dB against native renders. These comparisons do not measure concurrent execution or handheld throughput.
