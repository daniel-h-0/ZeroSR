# ZeroSR tools

[RC1](../distribution/README.md) combines the Windows viewer and Vulkan runner. **F7** selects stock and Grid, **F8** selects stock and Grid Lite. The earlier 0.11.0 download below has the older shortcuts.

[Windows Vulkan replay kit](grid/README.md) includes Grid and Grid Lite at both scales, the stock and Sintel cores and compiled shaders. Use it on raw RGBA8 sequences.

## Arena 0.11.0

**[Download Arena 0.11.0 for Windows x64](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Tools-Windows-x64.zip)** · [Release and checksum](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.11.0) · [Arena controls](arena/README.md)

ZIP SHA-256 for v0.11.0 is `913377a81ceec117a15eb49270185995bbbbd73c7dcbf59f65a5e065325c289a`.

Extract the complete ZIP to a writable folder, then double-click **live.exe**. The first run compiles shaders. Drag the divider to compare Lines 2 and Lines 3. **F6** compares the [stock and Sintel models](../networks/SINTEL.md) in Lines 4, **P** compares Lines 3 and 4, **E** restores the default pair, **S** shows Pivot 2 and Lines, **R** changes input size, **F1** shows controls. The built-in scenes work offline. You can also drop a video or a folder of pictures on the window.

## Tools by task

| Task | Tool or guide |
|---|---|
| Measure moving text and the background after it clears | [Paired scorer](diagnostics/LETTERING.md) or [offline viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/lettering-v1/ZeroSR-Lettering.html) |
| Check line direction, contrast reversals and color corners | [Vulkan presentation test](diagnostics/README.md#color-stability) |
| Measure sensitivity to a 0.004-pixel shift | [Sampling boundary test](diagnostics/README.md#sampling-boundaries) |
| Measure foreground edges and the first three frames of exposed scenery | [Occlusion test](diagnostics/OCCLUSION.md) |
| Measure thin lines, color boundaries and motion errors | [Diagnostic scripts and replay commands](diagnostics/README.md) |
| Compare a moving compass | [Before and after](../docs/progress/compass/README.md) or [download the offline viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Compass.html) |
| Compare thin lines | [OpenMW comparisons](../docs/progress/steering/README.md) or [save the offline viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.10.0/ZeroSR-Lines.html) |
| Frame reconstruction | [OpenMW camera turn](../docs/offline-reconstruction.md) |
| Extract training windows | [Crop full-frame motion and keep reset decisions](../comparison/README.md#motion-for-training-crops) with NumPy |
| Test model predictions | [Replay a 1080p prediction stream](../docs/comparing-networks.md#spatial-model-evaluation) or [export measured motion](../docs/comparing-networks.md#motion-export-from-the-arena) |
| Inspect a moving edge | [Upscaler Arena](arena/README.md#comparison-controls) · freeze with **F**, blink with **Q**, magnify with the right mouse button |
| Save the same frame from both methods | **F12** in split view, or **Capture.cmd** for both standard resolutions |
| Measure local GPU time | **Benchmark.cmd** runs a fast camera turn with a moving sign and HUD |
| Compare the same raw input repeatedly | [Desktop replay and timing](arena/README.md#raw-rgba8-replay) |
| Import compatible spatial networks | [CNN1 converter](arena/cnn_export.py) and [optional controls](arena/README.md#optional-comparison-files) |
| Check what survives a disappearing HUD | [Paired overlay test](diagnostics/README.md#hud-removal) |
| Test Vulkan, Android or checked motion | [Portable replay](../vulkan/README.md) and [measurement notes](../docs/offline-results.md) |

## Build from source

Use Windows x64 with Visual Studio C++ desktop tools and a Windows SDK. From the repository root in PowerShell run

```powershell
.\tools\arena\build.cmd
.\build\arena\live.exe --check
.\build\arena\live.exe
```

To rebuild a portable archive, choose a new destination. The script builds from source and selects the executable, two launchers, guide, model notice, eight model files and required shaders. It excludes local add-ons, cache, screenshots, dumps, video paths and recordings.

```powershell
.\tools\arena\package.ps1 -Destination .\build\ZeroSR-Tools-Windows-x64.zip
```

To add compatible ArtCNN or FSRCNNX networks you already have, put their original `.glsl` or `.onnx` files in one folder. Use Python 3.10+ with NumPy and choose a fresh output directory. For example, after building the arena run

```powershell
python -I .\tools\arena\cnn_export.py "D:\Models\Inputs" .\build\arena\nets
```

The converter writes CNN1 weights and `nets.txt`. Restart the arena after adding files. Leave the source files and exported weights out of Git. For a downloaded copy, the `nets` directory goes next to `live.exe`.

## Scope

Arena uses Direct3D 11. The separate [Vulkan runner](../vulkan/README.md) is available from source and in the [RC1 kits](../distribution/README.md). The Windows bundle runs the ZeroSR comparisons without external model downloads. DLSS, FSR 4 and HelixSR integrations from the development workstation are excluded. See [optional files](arena/README.md#optional-comparison-files) for locally supported alternatives.
