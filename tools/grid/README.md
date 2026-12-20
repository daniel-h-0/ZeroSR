# ZeroSR Grid on Windows

[Download the x64 replay kit](https://github.com/daniel-h-0/ZeroSR/releases/download/grid-v1/ZeroSR-Grid-Windows-x64.zip) · [Offline comparison](https://github.com/daniel-h-0/ZeroSR/releases/download/grid-v1/ZeroSR-Grid.html) · [Model details](https://github.com/daniel-h-0/ZeroSR/blob/grid-v1/direct15/GRID.md)

This is the headless Vulkan replay tool for local RGBA8 sequences. The separate [Arena 0.11.0](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.11.0) window predates the Grid selector. For a live stock versus Grid split, use [RC1 Arena](../../distribution/windows.md).

## Replay a sequence

Use Windows x64 with a Vulkan driver supporting `shaderFloat16` and the Microsoft Visual C++ x64 runtime. Extract the entire archive and open PowerShell in the folder with `zsr.exe`. The command line assumes one subfolder called `clip` containing `input.rgba`. Supply your own tightly packed, top-down, opaque RGBA8 frames, one after another. Keep the frame size constant.

| Size | Bytes per input frame | Stock | Sintel | Grid | Grid Lite |
|---|---:|---|---|---|---|
| 960 × 540 | 2,073,600 | ZeroSR20.z20 | Sintel20.z20 | Grid20.g20 | Grid20Lite.g20 |
| 1280 × 720 | 3,686,400 | ZeroSR15.z15 | Sintel15.z15 | Grid15.g15 | Grid15Lite.g15 |

For **720p input**, run each model separately on the same frames. The suffix selects the scale. Each run starts with empty history.

```powershell
.\zsr.exe shaders models\ZeroSR15.z15 clip lines4 compact stock.rgba 1
.\zsr.exe shaders models\Grid15.g15 clip lines4 compact grid.rgba 1
.\zsr.exe shaders models\Grid15Lite.g15 clip lines4 compact lite.rgba 1
```

For **540p input**, substitute the corresponding 20-series filenames. Each output contains one 1920 × 1080 RGBA8 frame per input frame. At 24 frames that takes about 190 MiB per output. Use a fresh output name each time. Replace `lines4` with `spatial` to isolate single-frame scaling.

To look at one output, tell a raw-video player the size, pixel format and original frame rate. This example uses FFplay at 60 fps.

```powershell
ffplay -f rawvideo -pixel_format rgba -video_size 1920x1080 -framerate 60 grid.rgba
```

## Verify the package

`SHA256SUMS.txt` covers the executable, shaders, eight weight files, notices and this guide. In PowerShell, the following check prints the name of any mismatched file.

```powershell
Get-Content -LiteralPath .\SHA256SUMS.txt | ForEach-Object {
    $expected, $path = $_ -split '  ', 2
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $path -ErrorAction Stop).Hash -ne $expected) {
        Write-Output $path
    }
}
```

The [release notes](https://github.com/daniel-h-0/ZeroSR/releases/tag/grid-v1) include the archive hash. The [Vulkan build guide](https://github.com/daniel-h-0/ZeroSR/blob/grid-v1/vulkan/README.md) describes how to compile the runner and shaders. See `models/NOTICE.txt` for model credits. No recordings, SDKs, drivers or media players are bundled.
