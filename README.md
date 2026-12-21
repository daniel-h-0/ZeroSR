# ZeroSR

ZeroSR reconstructs one higher-resolution image for each game frame.
A spatial model predicts detail from the current image. Temporal modes can also
align and reuse earlier frames. Frame generation is a separate step.

| Goal | Where to start | Geometry |
| --- | --- | --- |
| Scale a game on Android | [DroidDeck Zero 03](https://github.com/daniel-h-0/zerofg-neuron-plus/releases/tag/dd-zero-03) · [Scaling controls](direct15/CONTINUOUS.md) | Actual scene to active output |
| Compare fractional scales offline | [Continuous Grid image renderer](direct15/CONTINUOUS.md#render-an-image-on-cpu) | RGB image to any size that keeps or increases each axis |
| Compare reconstructions on Windows | [RC1 Arena](distribution/windows.md) | 960 × 540 or 1280 × 720 to 1920 × 1080 |
| Replay raw frames or stream video | [Vulkan build and tests](vulkan/README.md) · [Android runner](distribution/android.md) | Same two fixed input sizes and 1080p output |

## Android and fractional scaling

**75% applies to both axes.** A 2048 × 1152 output requests 1536 × 864 input.
Check the actual scene and output in the live summary. A game can choose a different
resolution. The [model and measurements](direct15/CONTINUOUS.md) describe rounding,
training limits, GPU and NPU execution, and results on the Thor. The Android
compositor and worker live in the [Neuron+ integration](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/main/integration/droiddeck-dev).

For the private [Zero 03 phone checks](https://github.com/daniel-h-0/zerofg-neuron-plus/issues/1#issuecomment-7878419750),
install over Zero 02 in the primary Android profile. Open **Zero Lab → Checks**
without a game. Run the system GPU test, Turnip when available and
**Test NPU SR + Neuron+** on supported devices. Copy the report before retrying.
The paired check always uses 720p to 1080p. It cannot verify a custom game scale.
[Matching Zero 03 app source](https://github.com/daniel-h-0/zerofg-neuron-plus/releases/download/dd-zero-03/DroidDeck-Zero-03-source.zip)

## Standalone release candidate

The [private RC1 kits](distribution/README.md) run without a phone service or
frame generator. On Windows, open **live.exe** to compare stock and Grid with the
same Lines 4 reconstruction. **F7** restores that view and **F8** selects Grid Lite.
For video, see [raw streaming and FFmpeg](distribution/windows.md#reconstruct-video).
The standalone Android kit is a command-line runner. Zero Lab is part of DroidDeck.

## Grid and Grid Lite

Choose the spatial core by priority (all pair with `Lines 4`; add `+` Detail only as an optional display-only finish):

| Core | Files | Use when | Tradeoff |
| --- | --- | --- | --- |
| **Grid** | `Grid20.g20` / `Grid15.g15` | Best overall native-render PSNR | +0.108 dB vs stock against native 1080p (87/87 in [RC1](docs/progress/rc1/README.md)); regresses translucent lower compass in 8/8 [paired checks](docs/progress/grid/README.md). |
| **Grid Lite** | `Grid20Lite.g20` / `Grid15Lite.g15` | Lowest runtime cost / Android paired default | 57/87 native-reference wins in RC1; same compass tradeoff; fastest Vulkan path. |
| **Stock** | `ZeroSR20.z20` / `ZeroSR15.z15` | UI/text fidelity or non-`shaderFloat16` baseline | Lowest translucent-compass error among these cores; default baseline for comparisons. |
| **Sintel** | `Sintel20.z20` / `Sintel15.z15` | Smaller 540p non-Grid model | −597M MACs at 540p vs stock; trails Grid on 50/87 RC1 clips through Lines 4. |

In [87 OpenMW and OpenArena cases](docs/progress/rc1/README.md) with Lines 4
and Detail off, Grid improved full-frame RGB PSNR over stock on all 87 against
native 1080p (+0.108 dB on average). Grid Lite improved 57. In a separate
[compass comparison](docs/progress/grid/README.md), Grid increased error on
translucent lettering in all eight inputs. Compare menus and subtitles as well
as scenery.

[Fixed models and training](direct15/GRID.md) · [Frame reconstruction](docs/how-it-works.md) · [Pipeline](docs/pipeline.md) · [Compare your own model](comparison/README.md)

## Shared motion

Independent motion is the default. The [720p adapter](vulkan/README.md#optional-zerofg-motion)
can reuse Neuron+ motion between real frames. On 31 generated clips and one
recorded motion replay, both shared profiles beat independent Lines 4 on
newly exposed pixels, covered pixels and whole moving frames on RTX and
llvmpipe. On 18 [additional clips](vulkan/README.md#shared-motion-on-fine-and-soft-edges),
both improved whole-frame error, with five regional losses across the two
profiles. Independent motion remains a useful comparison on grayscale and
softened edges. These tests use fixed Grid15Lite. DroidDeck’s continuous
scaler uses a separate path.

## Tools

[Build from source](tools/README.md) · [Diagnostic tests](tools/diagnostics/README.md) · [Earlier Arena builds and image gallery](docs/gallery.md) · [OpenMW comparisons](docs/progress/README.md) · [Original illustrated PDF](docs/ZeroSR.pdf)

Training data, full game recordings, drivers and vendor SDKs are separate.
Keep the [model notice](direct15/NOTICE.txt) with the weights.

## License

The project's own source is under [Apache-2.0 OR GPL-2.0-or-later](LICENSE.md), the dual license that ZeroFG and ZeroFG Neuron+ use. The model weights, the pictures, the PDF and the release downloads are outside that license.
