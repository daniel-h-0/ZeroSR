# ZeroSR Upscaler Arena

**Extract the whole ZIP into a writable folder and open `live.exe`.** The first launch compiles the shaders. Keep the window open while the console shows progress. Subsequent launches reuse the local cache.

This Windows x64 preview uses a Direct3D 11.1 GPU, Windows Media Foundation and the system shader compiler. The portable download includes the stock, Sintel, Grid and Grid Lite models at both scales. No SDK, Python, game files or connected handheld are needed to play the built-in scenes.

## Grid comparison in RC1

The window starts with stock on the left and Grid on the right. **F7** restores this view. **F8** switches to Grid Lite. Both sides use Lines 4 with separate histories. **R** selects the matching 1.5× or 2× model on both sides. Grid is stronger on many native game renders. Check translucent text, filtered video and fine HUD lines before picking a model.

The Direct3D shader shares its convolution and phase layout with Vulkan. It uses float arithmetic and stores intermediate layers in RGBA16F. Use the Vulkan runner for comparisons with the compact float16 results. Capture.cmd retains its original Lines 2 and 3 reference views.

## Moving text in Arena 0.11.0

Lines 4 keeps the local translation of a sliding foreground when its match is strong and the camera moves at a different speed. In the [offline comparison](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Compass.html), select Dial to see a steadily moving compass and Marker to see it reverse. The change can also affect scenery. See the [measurements and regressions](https://github.com/daniel-h-0/ZeroSR/blob/arena-v0.11.0/docs/progress/compass/README.md).

## Lines 4 in Arena 0.10.0

Press **P** for Lines 3 and 4. Press **V** to cycle through scenes, then **F** to pause on a fine wire or a diagonal edge. Hold the right mouse button to magnify it. Lines 4 now blends possible stroke directions where the evidence is close. The change affects the displayed image only.

Use the [offline comparison](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.10.0/ZeroSR-Lines.html) for a direct comparison with 0.9.0. On Gust select **4× zoom** and step through frames 7–9 to see a gap the new version still darkens. On Gale compare the marked edge in frame 8. Extract each Arena release into its own folder to keep the matching weights and shaders together.

## Lines 4 in Arena 0.9.0

At a corner, two neighbors can compete to set the color of a pixel. Lines 4 now uses both directions and reduces the correction when the directions disagree. This affects the displayed picture only. Press **P** for Lines 3 and 4, then **F** to pause. Hold the right mouse button to magnify a color boundary.

Use the [offline viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.9.0/ZeroSR-Lines.html) to compare the same OpenMW frames in 0.8.0 and 0.9.0. Select **4× zoom** to inspect individual pixels. Keep the extracted releases in separate folders.

## Lines 4 in Arena 0.8.0

Press **P** to compare Lines 3 with Lines 4. Use **F** to freeze a frame and hold the right mouse button to inspect a moving edge. Lines 4 now gives less weight to older samples as they leave the sampling area. After a scene cut it waits for two trusted motion estimates before using the wider brightness range.

To compare Lines 4 in 0.7.0 and 0.8.0 directly, open the [offline viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.8.0/ZeroSR-Lines.html). Keep the extracted versions in separate folders. The change is in `recurrent.hlsl`.

## Lines 4 in Arena 0.7.0

Press **P** for Lines 3 and Lines 4, then **V** to switch camera paths. Lines 4 now checks the camera fit against both input images during fast turns. On a pure roll it adjusts the angle alone. Use the [offline viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.7.0/ZeroSR-Lines.html) to compare the same Lines 4 model in two releases. Extract each version separately so the executable loads its own shaders.

## Short histories in Arena 0.6.0

Press **P** to compare Lines 3 with Lines 4, then **V** to switch turns. Look at the edge that comes into view during the turn and at the moving sign. When only two or three frames cover a pixel, Lines 4 can use them earlier. A mistaken camera fit can still pull a foreground edge in the wrong direction. For a direct comparison of Lines 4 in 0.5.0 and 0.6.0, see the [measured crops](https://github.com/daniel-h-0/ZeroSR/blob/arena-v0.6.0/docs/progress/README.md).

## Launchers

| Launcher | Function |
|---|---|
| `live.exe` | Inspect stock on the left and Grid on the right. Both start on the same 720p input with Detail off. |
| `Capture.cmd` | Save the fast turn at 540p and 720p to a new folder under `shots`. Each size includes the input, a split, loupe, controls, a clean A/B pair and the plain presentation check. |
| `Benchmark.cmd` | Compare isolated Pivot 2, Lines, Lines 2, Lines 3 and Lines 4 GPU times with Detail off at both input sizes without writing raw frames. |

## Comparison controls

Press **V** to change the camera path. The fence, moving sign and overhead wires provide stationary and moving edges for comparison. Drag the divider, hold the right mouse button, and roll the wheel to magnify. Press **F** to freeze the view, hold **Q** to see B, then release it to return. **F12** saves the window and the visible outputs beside the program in `shots`. Keep split view enabled to save both clean images.

Drop a video, image or folder of pictures onto the window. The viewer reads pictures in filename order. A dropped video becomes a local scene and its path is saved in `videos.txt`. Delete that file with the viewer closed to clear the list. Video support depends on the installed decoders.

| Key | Action |
|---|---|
| **E** | Lines 2 vs Lines 3, Detail off. The two sides share a motion search and maintain separate camera fits and history. |
| **F6** | Compare stock on the left with Sintel on the right. Both use Lines 4 with Detail off. **R** changes both models to match the input size. **F7** restores the default comparison. |
| **F7**, **F8** | Compare stock with Grid or Grid Lite in Lines 4. |
| **P** | Lines 3 vs Lines 4, Detail off. Version 0.4.0 adds a learned filter for narrow strokes to the displayed Lines 4 image. It leaves the next frame’s history unchanged. Press **F7** to return to the default pair. |
| **S** | Pivot 2 vs Lines, Detail on (original comparison) |
| **H**, **G**, **W**, **Y** | Step back through Pivot vs Pivot 2, Resolve 2 vs Pivot, Contour vs Resolve 2, Resolve vs Contour |
| **R**, **A** | Switch 720p / 540p and toggle four-sample input AA in the test world |
| **D**, **B**, **M** | Toggle Detail, camera fitting or temporal processing |
| **Tab**, **Q**, **L** | Toggle split, hold to blink, toggle the loupe |
| **1**–**4**, **T** | Native, bilinear, Catmull–Rom, Mitchell, reference. Shift sets B. T uses a 64-sample render in the test world. |
| **V**, **Shift+V** | Next or previous scene, including videos |
| **U**, **C** | Toggle the HUD or moving objects |
| **Space**, **.**, **F** | Pause motion, step from pause, freeze the current result |
| **[**, **]**, arrows | Adjust speed. Use arrows to seek video or drive the free camera. |
| **I**, **F1**, **F11** | Labels, controls, fullscreen |
| **Backspace**, **Esc** | Leave dropped pictures, close help or fullscreen, exit |

Direct models require 1080p output. **F11** scales that picture to the screen. If **O** switches to a different output size, press it again to return. After a change, allow several frames for history to settle. The interactive GPU readouts share motion work. Use the benchmark for separate timing.

## Automated checks and benchmarks

Open a shell in the extracted folder. Choose fresh output directories.

```powershell
.\live.exe --help
.\live.exe --check
.\live.exe --window-shots .\turn --size 540 --scene 2
.\live.exe --window-shots .\movie --size 720 --video "D:\Clips\turn.mp4" --at 3
.\live.exe --benchmark
```

`--check` drives the eight built-in comparison pairs at both sizes in a hidden window. It compares both the E, P and F6 outputs against independent runs on the seventh frame and checks model selection, history, frozen Detail, blink and return to 720p. `--window-shots` also checks the plain 1:1 presented RGB result against side A. The per-size stills share one frozen frame. Video seeking and capture depend on the decoder. Use raw input for frame-exact repeats. `--shots DIR` is a separate sweep of individual baseline methods and any local comparison packs.

The benchmark renders a 32-frame turn at a fixed simulation step with HUD and moving objects. Each method owns its motion search. After one warm-up pass the order alternates across four measured passes. It drops the first four frames of each pass and reports up to 112 valid GPU measurements per method and size. The intervals include motion and upscaling. Scene rendering, CPU waits and presentation are excluded. These desktop D3D11 times do not estimate handheld performance.

## Raw RGBA8 replay

Use the same input layout as the Vulkan runner. Each directory needs `input.rgba` containing consecutive raw, tightly packed, top-down RGBA8 frames. Use 960 × 540 with ZeroSR20 or 1280 × 720 with ZeroSR15. The model argument is a bare filename.

```powershell
.\live.exe --sr-bench .\clip720 720 lines3 ZeroSR15.z15
.\live.exe --sr-lab .\clip540 540 lines2 ZeroSR20.z20
.\live.exe --sr-lab .\clip540 540 lines3 ZeroSR20.z20
```

`--sr-bench` requires at least six frames and saves no stream. `--sr-lab` writes to a profile subfolder such as `clip540\lines3\ZeroSR20.rgba` and refuses to replace an existing result. Budget 8,294,400 bytes per 1080p frame per method. A trailing plus sign enables Detail for profiles that support it. Matching 720p motion records also work with `lines-checked+`.

### Optional Sintel models

Press **F6** to try the models on a dropped video or one of the built-in scenes. Use **Q** to blink between results. Check thin lettering and recovery after cuts. The Sintel fits can soften text even when the average image score improves.

For raw replay, copy the matching Sintel file from beside `live.exe` into a `cores` subfolder in the input folder. Use a fresh output path for each run.

```powershell
New-Item -ItemType Directory -Force .\clip540\cores, .\clip720\cores | Out-Null
Copy-Item .\Sintel20.z20 .\clip540\cores
Copy-Item .\Sintel15.z15 .\clip720\cores
.\live.exe --sr-lab .\clip540 540 lines4 ZeroSR20.z20 Sintel20.z20
.\live.exe --sr-lab .\clip720 720 lines4 ZeroSR15.z15 Sintel15.z15
```

See the [measurements and training recipe](https://github.com/daniel-h-0/ZeroSR/blob/arena-v0.5.0/direct15/SINTEL.md). Keep `NOTICE.txt` with the models.

## Motion diagnostics

Version 0.5.0 includes `--sr-sweep` for generating 38-frame inputs with known motion. The [diagnostic guide](https://github.com/daniel-h-0/ZeroSR/tree/main/tools/diagnostics) covers the sweep renderer, `--sr-field` exports and the separate scorers. The original v0.2.0 ZIP predates the sweep renderer.

## Optional comparison files

The default pack runs offline. For extra comparisons add only trusted local files, then reopen the viewer.

| Files beside `live.exe` | Adds |
|---|---|
| `ffx_a.h`, `ffx_fsr1.h` | FSR 1 and RCAS on **5** |
| `sgsr1.h` with the lab's `sgsr1` entry point | Snapdragon GSR on **6** and **7** |
| `SMAA.hlsl`, `area.rg`, `search.r` | SMAA on **0** |
| `artcnn_quant_540.txt`, `artcnn_quant_720.txt` | Quantized ArtCNN on **8** |
| `nets\nets.txt` and matching CNN1 files | **9**, **N**, and compatible history pairs |

The [source repository](https://github.com/daniel-h-0/ZeroSR/tree/main/tools) includes a converter for compatible ArtCNN and FSRCNNX files. With C4F16 and FSRCNNX 16 installed, **Z** compares the two and **Shift+X** compares ArtCNN with the matching direct model. Third-party weights, SDKs, proprietary DLLs and the vendor-specific DLSS, FSR 4 and HelixSR integrations are outside this edition. If an optional shader fails compilation, move that pack out and relaunch.

Keep the included model notice with the models. Local cache, captures, video paths and any crash dumps belong to the machine running the test. Share selected images or results instead of your entire working folder.
