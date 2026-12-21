# ZeroSR Upscaler Arena

**Extract the whole ZIP into a writable folder and open `live.exe`.** The first launch compiles the shaders; subsequent launches reuse the local cache.

This Windows x64 preview uses Direct3D 11.1, Windows Media Foundation, and the system shader compiler. RC1 bundles **Stock**, **Sintel**, **Grid**, and **Grid Lite** at both scales. No SDK, Python, game files, or handheld are needed for the built-in scenes.

## Current baseline: RC1 (`Lines 4`)

The window opens with **Stock** on the left and **Grid** on the right. **F7** restores that view; **F8** switches to **Grid Lite**; **F6** compares **Stock** with **Sintel**. Both sides run `Lines 4` with separate histories, and **R** selects the matching 1.5× (720p) or 2× (540p) model on both sides. Check translucent text, filtered video, and fine HUD lines before choosing a model.

The Direct3D shader shares its convolution and phase layout with Vulkan, using float arithmetic and RGBA16F intermediate layers. Use the [Vulkan runner](../../vulkan/README.md) to compare compact `float16` results. Historical release notes (`0.6.0`–`0.11.0`) and viewers live in [`docs/progress/`](../../docs/progress/README.md) and [`docs/gallery.md`](../../docs/gallery.md).

## Launchers

| Launcher | Function |
|---|---|
| `live.exe` | Stock on the left and Grid on the right (720p, `Lines 4`, Detail off). |
| `Capture.cmd` | Saves the fast turn at 540p and 720p into a new folder under `shots` (retains the original `Lines 2` and `Lines 3` reference views). |
| `Benchmark.cmd` | Times isolated `Pivot 2`, `Lines`, `Lines 2`, `Lines 3`, and `Lines 4` GPU work with Detail off at both sizes without writing raw frames. |

## Comparison controls

Press **V** to change the scene (fence, moving sign, overhead wires). Drag the divider, hold the right mouse button and scroll to magnify. Press **F** to freeze, hold **Q** to blink B, and **F12** to save screenshots beside the program in `shots`. Drop a video, image, or folder of images onto the window to inspect your own media (dropped video paths are saved in `videos.txt`).

| Key | Action |
|---|---|
| **F7**, **F8** | **Current:** Stock vs Grid (**F7**) or Grid Lite (**F8**) in `Lines 4`. |
| **F6** | Stock vs Sintel in `Lines 4` (Detail off). **R** switches both models between 720p and 540p; **F7** restores the default pair. |
| **P** | `Lines 3` vs `Lines 4` (Detail off; stroke filter affects displayed `Lines 4` only). |
| **E** | Legacy: `Lines 2` vs `Lines 3` (Detail off). |
| **S**, **H**, **G**, **W**, **Y** | Historical comparisons back to the original `Resolve` and `Pivot` baselines. |
| **R**, **A** | Switch 720p / 540p; toggle 4× MSAA input in the test world. |
| **D**, **B**, **M** | Toggle Detail (display only), camera fitting, or temporal processing. |
| **Tab**, **Q**, **L** | Toggle split, hold to blink, toggle loupe. |
| **1**–**4**, **T** | Native, bilinear, Catmull–Rom, Mitchell, reference (**Shift** sets B; **T** uses 64-sample render). |
| **V**, **Shift+V** | Next or previous scene (including dropped videos). |
| **U**, **C** | Toggle HUD or moving objects. |
| **Space**, **.**, **F** | Pause, step, freeze. |
| **[**, **]**, arrows | Speed; arrows seek video or move the free camera. |
| **I**, **F1**, **F11** | Labels, controls, fullscreen. |
| **Backspace**, **Esc** | Leave dropped pictures, close help/fullscreen, exit. |

Direct models require 1080p output (**F11** scales to the screen). If **O** changes output size, press it again to return. Let history settle for a few frames after switching modes. Use `--benchmark` for isolated timing (interactive split shares motion work).

## Automated checks and benchmarks

Run in a fresh output directory from the extracted folder:

```powershell
.\live.exe --help
.\live.exe --check
.\live.exe --window-shots .\turn --size 540 --scene 2
.\live.exe --window-shots .\movie --size 720 --video "D:\Clips\turn.mp4" --at 3
.\live.exe --benchmark
```

`--check` validates the built-in comparison pairs at both sizes (E, P, F6, model selection, history, frozen Detail, blink, return to 720p). `--window-shots` compares presented RGB against side A; use raw input for frame-exact repeats. `--benchmark` measures 32-frame turns after warm-up (excludes scene render, CPU waits, and presentation; desktop D3D11 only).

## Raw RGBA8 replay

Place consecutive raw, tightly packed, top-down RGBA8 frames in `clip\input.rgba` (960 × 540 for `*20`, 1280 × 720 for `*15`). Model arguments are bare filenames. Copy `Sintel20.z20` or `Sintel15.z15` into `clip\cores\` when comparing Sintel.

```powershell
.\live.exe --sr-bench .\clip720 720 lines4 ZeroSR15.z15
.\live.exe --sr-lab .\clip540 540 lines4 ZeroSR20.z20 Sintel20.z20
.\live.exe --sr-lab .\clip720 720 lines4 ZeroSR15.z15 Sintel15.z15
```

`--sr-bench` requires at least six frames and writes no stream. `--sr-lab` writes `clip\profile\model.rgba` (8,294,400 bytes per 1080p frame) and refuses to overwrite existing files. Append `+` for Detail. Matching 720p motion records work with `lines4-bridge` or legacy `lines-checked+`. Sintel can soften fine text even when full-frame PSNR improves — check glyphs and cut recovery with **Q**. See [Sintel details](https://github.com/daniel-h-0/ZeroSR/blob/arena-v0.5.0/direct15/SINTEL.md) and keep `NOTICE.txt` with the models.

## Motion diagnostics

Arena 0.5.0+ includes `--sr-sweep` for 38-frame synthetic inputs with known motion. See the [diagnostic guide](https://github.com/daniel-h-0/ZeroSR/tree/main/tools/diagnostics) for sweep generation, `--sr-field` exports, and scorers.

## Optional comparison files

Add only trusted local files beside `live.exe`, then reopen the viewer:

| Files beside `live.exe` | Adds |
|---|---|
| `ffx_a.h`, `ffx_fsr1.h` | FSR 1 and RCAS on **5** |
| `sgsr1.h` with the lab's `sgsr1` entry point | Snapdragon GSR on **6** and **7** |
| `SMAA.hlsl`, `area.rg`, `search.r` | SMAA on **0** |
| `artcnn_quant_540.txt`, `artcnn_quant_720.txt` | Quantized ArtCNN on **8** |
| `nets\nets.txt` and matching CNN1 files | **9**, **N**, and compatible history pairs |

Use the [CNN1 converter](../arena/cnn_export.py) for local ArtCNN or FSRCNNX files (**Z** compares C4F16 vs FSRCNNX 16; **Shift+X** compares ArtCNN vs the matching direct model). Third-party weights, SDKs, proprietary DLLs, and vendor-specific DLSS/FSR 4/HelixSR integrations are excluded. If an optional shader fails to compile, remove that pack and relaunch.
