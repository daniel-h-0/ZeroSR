# ZeroSR tools

**[Download the Windows x64 ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.2.0/ZeroSR-Tools-Windows-x64.zip)** · [Release and checksum](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.2.0) · [Arena controls](arena/README.md)

Extract the complete ZIP to a writable folder, then double-click **live.exe**. The first run compiles shaders. Drag the divider to compare Lines 2 and Lines 3. **E** restores that pair, **S** shows Pivot 2 and Lines, **R** changes input size, **F1** shows controls. The built-in scenes work offline. You can also drop a video or a folder of pictures on the window.

| I want to… | Start here |
|---|---|
| Compare without installing anything | [Open the six scenes](../docs/progress/README.md) or [save the offline viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.2.0/ZeroSR-Compare.html) |
| Understand the difference on screen | [Walk through a real camera turn](../docs/how-it-works.md) |
| Test predictions from my training code | [Replay a 1080p prediction stream](../docs/experiments.md#test-a-spatial-model) or [export measured motion](../docs/experiments.md#use-motion-from-the-actual-replay) |
| Inspect a moving edge | [Upscaler Arena](arena/README.md#first-comparison) · freeze with **F**, blink with **Q**, magnify with the right mouse button |
| Save the same frame from both methods | **F12** in split view, or **Capture.cmd** for both standard resolutions |
| Check the cost on my PC | **Benchmark.cmd** runs a fast camera turn with a moving sign and HUD |
| Compare the same raw input repeatedly | [Desktop replay and timing](arena/README.md#replay-your-own-raw-input) |
| Add my own compatible spatial networks | [CNN1 converter](arena/cnn_export.py) and [optional controls](arena/README.md#optional-comparison-files) |
| Test Vulkan, Android or checked motion | [Portable replay](../vulkan/README.md) and [measurement notes](../docs/results.md) |

ZIP SHA-256 for v0.2.0 is `9fb7053c911fea658e9eb59b0be6370eb49528bfeea23a770d4580b9c51a44fc`.

## Build from source

Use Windows x64 with Visual Studio C++ desktop tools and a Windows SDK. From the repository root in PowerShell run

```powershell
.\tools\arena\build.cmd
.\build\arena\live.exe --check
.\build\arena\live.exe
```

To rebuild a portable archive, choose a new destination. The script builds from source and selects the executable, two launchers, guide, model notice, both models and required shaders. It excludes local add-ons, cache, screenshots, dumps, video paths and recordings.

```powershell
.\tools\arena\package.ps1 -Destination .\build\ZeroSR-Tools-Windows-x64.zip
```

To add compatible ArtCNN or FSRCNNX networks you already have, put their original `.glsl` or `.onnx` files in one folder. Use Python 3.10+ with NumPy and choose a fresh output directory. For example, after building the arena run

```powershell
python -I .\tools\arena\cnn_export.py "D:\Models\Inputs" .\build\arena\nets
```

The converter writes CNN1 weights and `nets.txt`. Restart the arena after adding files. Leave the source files and exported weights out of Git. For a downloaded copy, the `nets` directory goes next to `live.exe`.

## Scope

The Windows tools use Direct3D 11. The [Vulkan runner](../vulkan/README.md) is available from source. The Windows bundle runs the ZeroSR comparisons without external model downloads. DLSS, FSR 4 and HelixSR integrations from the development workstation are excluded. See [optional files](arena/README.md#optional-comparison-files) for locally supported alternatives.
