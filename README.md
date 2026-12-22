# ZeroSR

ZeroSR reconstructs one higher-resolution image for each game frame.
A spatial model predicts detail from the current image. Temporal modes can also
align and reuse earlier frames. Frame generation is a separate step.

| Goal | Where to start | Geometry |
| --- | --- | --- |
| Scale a game on Android | [DroidDeck Zero 04](https://github.com/daniel-h-0/zerofg-neuron-plus/releases/tag/dd-zero-04) (no-root APK + rooted Lab 02 ZIP) · [Scaling controls](direct15/CONTINUOUS.md) | Actual scene to active output |
| Compare fractional scales offline | [Continuous Grid image renderer](direct15/CONTINUOUS.md#render-an-image-on-cpu) | RGB image to any size that keeps or increases each axis |
| Compare reconstructions on Windows | [RC1 Arena](distribution/windows.md) | 960 × 540 or 1280 × 720 to 1920 × 1080 |
| Replay raw frames or stream video | [Vulkan build and tests](vulkan/README.md) · [Android runner](distribution/android.md) | Same two fixed input sizes and 1080p output |

## Android and fractional scaling

**75% applies to both axes.** A 2048 × 1152 output requests 1536 × 864 input.
Check the actual scene and output in the live summary. A game can choose a different
resolution. The [model and measurements](direct15/CONTINUOUS.md) describe rounding,
training limits, GPU and NPU execution, and results on the Thor. The Android
compositor and worker live in the [Neuron+ integration](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/main/integration/droiddeck-dev).

**Temporal reconstruction in DroidDeck is different.** It does not run the
Lines reconstruction in this repository. Its temporal stage is part of that
compositor and works on jittered game frames. The Zero 04 release has a
four-phase resolve followed by a TSR pass. Since 21 December 2026 one
jitter-aware accumulator replaces both in the Neuron+ sources, built for
DroidDeck `0525a46`. No release contains it. **[How ZeroSR adds up frames](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/thor-npu/ideas/jitter_trial/TEMPORAL.md)**
explains it with drawings and pictures.

For the private [Zero 04 phone & Lab checks](https://github.com/daniel-h-0/zerofg-neuron-plus/releases/tag/dd-zero-04)
(discussion in [issue #1](https://github.com/daniel-h-0/zerofg-neuron-plus/issues/1#issuecomment-7878419750)),
install `DroidDeck-Zero-04-arm64.apk` without root alongside regular DroidDeck
(or use `Zero-Lab-02-8283f43.zip` on a rooted DroidDeck `8283f43` installation).
Open **Zero Lab → Checks** without a game. Run the individual NPU/GPU checks and
**Test NPU SR + Neuron+** on supported devices. Copy the report before retrying.
The paired check always uses 720p to 1080p. It cannot verify a custom game scale.
[Matching Zero 04 app source](https://github.com/daniel-h-0/zerofg-neuron-plus/releases/download/dd-zero-04/DroidDeck-Zero-04-source.zip) · [Zero 03 archive](https://github.com/daniel-h-0/zerofg-neuron-plus/releases/tag/dd-zero-03)

## Standalone release candidate

The [private RC1 kits](distribution/README.md) run without a phone service or
frame generator. You build them from source; no GitHub release carries them. On Windows, open **live.exe** to compare stock and Grid with the
same Lines 4 reconstruction. **F7** restores that view and **F8** selects Grid Lite.
For video, see [raw streaming and FFmpeg](distribution/windows.md#reconstruct-video).
The standalone Android kit is a command-line runner. Zero Lab is part of DroidDeck.

## Grid and Grid Lite

All four spatial models work with Lines 4. Use `+` for optional Detail
at display time. Choose a model based on the scene and device.

| Model | Files | When to try it | Measured tradeoff |
| --- | --- | --- | --- |
| **Grid** | `Grid20.g20` / `Grid15.g15` | Scenery and fine textures | Beat stock on [87/87 native 1080p comparisons](docs/progress/rc1/README.md), averaging +0.108 dB PSNR. |
| **Grid Lite** | `Grid20Lite.g20` / `Grid15Lite.g15` | Lower GPU cost | Beat stock on 57/87. Fastest of the three [desktop builds tested](docs/progress/rc1/README.md#desktop-timings) at both sizes. |
| **Stock** | `ZeroSR20.z20` / `ZeroSR15.z15` | Translucent text or GPUs without `shaderFloat16` | Lowest error near the lower compass in the [eight-input comparison](docs/progress/grid/README.md). |
| **Sintel** | `Sintel20.z20` / `Sintel15.z15` | A smaller 540p model | Saves [597 million multiply-adds](direct15/SINTEL.md) per 540p frame over stock. Grid won [50/87 comparisons](direct15/GRID.md) against Sintel with a reduced 4K reference. |

The 87 cases used OpenMW and OpenArena with Detail off. In the separate
compass test, Grid increased error on translucent lettering in all eight
inputs. Check menus and subtitles as well as scenery.

[Fixed models and training](direct15/GRID.md) · [Frame reconstruction](docs/how-it-works.md) · [Pipeline](docs/pipeline.md) · [Compare your own model](comparison/README.md)

## Shared motion

Independent Lines 4 is the default. The [720p adapter](vulkan/README.md#optional-zerofg-motion)
can reuse Neuron+ motion between real frames. In a
[49-clip Adreno replay](vulkan/README.md#shared-motion-results), Bridge
and Checked both reduced whole-frame RGB error on all 49 clips. On
newly exposed pixels, both improved RGB error on 48 and temporal error
on 37. Independent motion still won 12 whole-frame comparisons against
Bridge and 23 against Checked in 48 harder clips.

These tests used Grid15Lite at 720p → 1080p with Detail off. Compare
[Detail separately](vulkan/SHARED_HISTORY.md#adreno-740-shared-motion-at-9c16216)
on moving edges. DroidDeck’s continuous scaler uses a separate path.

## Tools

[Build from source](tools/README.md) · [Diagnostic tests](tools/diagnostics/README.md) · [Earlier Arena builds and image gallery](docs/gallery.md) · [OpenMW comparisons](docs/progress/README.md) · [Original illustrated PDF](docs/ZeroSR.pdf)

Training data, full game recordings, drivers and vendor SDKs are separate.
Keep the [model notice](direct15/NOTICE.txt) with the weights.

## License

The project's own source is under [Apache-2.0 OR GPL-2.0-or-later](LICENSE.md), the dual license that ZeroFG and ZeroFG Neuron+ use. The model weights, the pictures, the PDF and the release downloads are outside that license.
