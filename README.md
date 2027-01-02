# ZeroSR

ZeroSR turns a small, aliased game picture into a large, steady one. For every real frame of a game it makes one picture at the size of the screen, usually
1920 × 1080 from 1280 × 720. It never makes extra frames: that is the job of [Neuron+](https://github.com/daniel-h-0/zerofg-neuron-plus), which can run after it.

**[Get Zero 13 for Android](https://github.com/daniel-h-0/zerofg-neuron-plus/releases/tag/dd-zero-13)** (DroidDeck `cc7a51d`; app without root, or overlay with root) · **[How ZeroSR adds up frames](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/TEMPORAL.md)** (the illustrated guide)

![Diagram. The game, the GPU and the NPU are three lanes. The jitter layer in the game shifts each frame. On the GPU the compositor upscales it with a network from the NPU, accumulates frames and sharpens the result. Neuron+ on the NPU makes the frames between two results.](docs/figures/overview.svg)

**[Compare fractional motion and skipped frames](comparison/reconstruction/README.md)** · Merlin retains more aligned detail than Balanced in both sharp 1.5× test pans. Compare reverse 702p, inspect each skip and acceleration pair, and check the remaining 738p concern.

**[Merlin on a handheld GPU](docs/progress/thor/README.md)** · On an Adreno 740 full Merlin takes 16.1 ms for one 720p → 1080p picture, too slow for play. Its skip detection with the older R8 display takes 3.4 ms and also runs on Qualcomm's own driver, but without Merlin's extra detail. Development code, not in Zero 13.

## Where each part lives

This repository holds the reference networks, their training code and the desktop
laboratory. The Android runtime lives in Neuron+, where both projects build into
DroidDeck together. The [continuous GPU and NPU models](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/main/integration/droiddeck-dev/zerosr/spatial)
and [their training and export tools](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/spatial/TRAINING.md)
live alongside the runtime headers they generate.

For development builds, see [comparisons across render sizes](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/measurements/RATIOS.md)
and [the grid and grain investigation](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/measurements/SURFACES.md).
For desktop tests, start with [matched PC replay](comparison/pc_match/README.md)
and the [surface motion results](comparison/pc_match/SURFACE_MOTION.md).
Keep a full Neuron+ checkout for rebuilding the historical controls. The Zero 13
downloads above are unchanged.

| Stage | What it does | Source |
|---|---|---|
| 1. Jitter | Shifts what the game draws by a part of a pixel, a different way each frame | [`zerosr/layer`](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/main/integration/droiddeck-dev/zerosr/layer) in the Neuron+ repository |
| 2. Spatial | Upscales one frame. A small network corrects the brightness of each output pixel | The networks: [`networks/`](networks) here. The code that runs them on a device: [`zerosr/compositor`](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/main/integration/droiddeck-dev/zerosr/compositor) and [`zerosr/npu_sr`](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/main/integration/droiddeck-dev/zerosr/npu_sr) there |
| 3. Temporal | Follows what moves and adds each frame's samples to those before (the *accumulator*) | [`zerosr/compositor`](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/main/integration/droiddeck-dev/zerosr/compositor), `jsr_acc*` |
| 4. Sharpening | Sharpens the picture shown, not the one that is kept | The same |

The [overview of the device source](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/README.md) has the folders, settings, tests and measurements.

## What is in this repository

| Folder | What it is |
|---|---|
| [`networks/`](networks) | The spatial networks with their weights, training, export to the NPU and tests. [Any ratio](networks/CONTINUOUS.md) · [Grid](networks/GRID.md) · [Sintel](networks/SINTEL.md) |
| [`shaders/`](shaders) | The **offline reconstruction** ("Lines"): another temporal method, for recorded frames without jitter. [How it works](docs/offline-reconstruction.md). **No DroidDeck release runs it** |
| [`vulkan/`](vulkan/README.md) | A command-line runner for networks and offline reconstruction, on Linux, Windows and Android |
| [`tools/`](tools/README.md) | The [Windows Arena](tools/arena/README.md), a viewer to compare methods side by side, and the [diagnostics](tools/diagnostics/README.md) |
| [`comparison/`](comparison/README.md), [`matched/`](matched/STROKES.md) | Scoring other people's networks in the same setup, and a study of thin strokes |
| [`shared_motion/`](shared_motion) | An experiment: the offline reconstruction reusing Neuron+'s motion, 720p only. [Results](vulkan/README.md#shared-motion-results) |
| [`distribution/`](distribution/README.md) | Packages of the standalone tools (RC1). You build them from source, no release carries them |
| [`docs/`](docs/README.md) | Guides to the offline part, and dated results |

## The networks

Every network predicts only a correction of brightness for a plain upscale of the current frame. Colour comes from the frame itself.

| Network | Files | When to use it | Measured |
| --- | --- | --- | --- |
| **Grid Lite** | `Grid20Lite.g20`, `Grid15Lite.g15` | The default on the GPU in DroidDeck. Least GPU time | Closer to the true picture than the stock network in 57 of 87 test clips. Fastest of the three [builds tested on a PC](docs/progress/rc1/README.md#desktop-timings) |
| **Grid** (Full) | `Grid20.g20`, `Grid15.g15` | Scenery and fine texture | Closer than stock in [87 of 87](docs/progress/rc1/README.md), by 0.108 dB on average |
| **Stock**, the original network | `ZeroSR20.z20`, `ZeroSR15.z15` | What the NPU runs for 540p and 720p to 1080p. On a PC also for translucent text | Lowest error around translucent lettering in [eight inputs](docs/progress/grid/README.md) |
| **Sintel** | `Sintel20.z20`, `Sintel15.z15` | Trained on frames of the film *Sintel*. The 540p one is smaller than stock | [597 million multiply-adds](networks/SINTEL.md) fewer per 540p frame |

20 in a name means 2 × (540p to 1080p), 15 means 1.5 × (720p to 1080p). For [other ratios](networks/CONTINUOUS.md) Grid's last layer is computed for the
sizes in use. The 87 clips are from OpenMW and OpenArena and were scored on a PC with the offline reconstruction, not with the accumulator that DroidDeck runs. In a separate
test with a translucent compass, Grid raised the error on its lettering in all eight inputs, so check menus and subtitles as well as scenery.

## Where to start

| You want to | Go to |
|---|---|
| Play with it on Android | [Phone installation](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/app/phone/README.md), or the [overlay for a rooted device](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/app/lab/README.md) |
| Upscale a picture on a PC | [Continuous Grid on the CPU](networks/CONTINUOUS.md#render-an-image-on-cpu) |
| Compare methods on Windows | [RC1 Arena](distribution/windows.md), or the [older ready-made builds](docs/gallery.md) |
| Upscale raw frames or a video | [Vulkan runner](vulkan/README.md), [raw streams and FFmpeg](distribution/windows.md#reconstruct-video) |
| Try your own network | [Comparing networks](docs/comparing-networks.md) |

## Checks

```sh
bash check.sh                      # networks, coefficients, replay cache
bash check.sh NEURON_PLUS_CHECKOUT # and the shared-motion adapter
(for d in networks vulkan tools/diagnostics comparison; do python3 -B -X utf8 -m unittest discover -s $d -p 'test_*.py' || exit 1; done)
```

Training data, full game recordings, drivers and vendor SDKs are not in the repository. Keep the [model notice](networks/NOTICE.txt) with the weights.

## License

The project's own source is under [Apache-2.0 OR GPL-2.0-or-later](LICENSE.md), the dual license that ZeroFG and ZeroFG Neuron+ use. The model weights, the pictures, the PDF and the release downloads are outside that license.
