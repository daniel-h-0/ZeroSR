# Grid and Grid Lite on OpenMW

[**Download the offline viewer**](https://github.com/daniel-h-0/ZeroSR/releases/download/grid-v1/ZeroSR-Grid.html) · [Windows replay kit](../../../tools/grid/README.md) · [Model design and training](../../../networks/GRID.md) · [Measurements](measurements.json)

Grid improved full-frame quality on six of eight inputs against native 1080p. The translucent compass was less accurate on **all eight**. On HUD at 540p, for example, full-frame PSNR rose by 0.244 dB while the error around the compass increased from 21.90 to 23.22 levels.

## Using the viewer

Open the HTML locally in a recent browser. Start on HUD at 540p. Select **Error ×4** to see where the strokes differ from the reference. Try **Stack** on a narrow screen to enlarge the four crops. On Dive, play through the camera turn or drag the slider to frame 10. The sequence starts with little more than sky at 720p. Scenery moves into the same region as the camera turns.

Each group shows the same 256 × 112 pixels from frames 4–15 in source order. Playback runs at six frames per second for inspection. The displayed MAE is mean absolute RGB error in the current crop out of 255, before display amplification. The bottom table uses frames 4–23 and also includes the older Sintel core.

## Full-frame and compass scores

PSNR columns show changes from stock in dB. Positive values mean lower squared error. Native uses a separate 1080p render. The second reference averages 2 × 2 blocks in an independent 4K render. The last three columns give absolute luma error near the lower compass against native 1080p. Lower is better there.

| Route | Input | Grid native | Lite native | Grid 4K | Lite 4K | Stock text | Grid text | Lite text |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| HUD | 540p | +0.244 | +0.235 | +0.216 | +0.189 | 21.90 | 23.22 | 23.17 |
| HUD | 720p | +0.177 | +0.134 | +0.098 | +0.048 | 8.63 | 9.04 | 9.27 |
| Strider | 540p | −0.121 | −0.121 | −0.122 | −0.138 | 16.84 | 17.68 | 17.61 |
| Strider | 720p | +0.093 | +0.049 | +0.032 | −0.013 | 7.24 | 7.62 | 7.62 |
| Dive | 540p | −0.100 | −0.114 | −0.105 | −0.127 | 18.41 | 19.38 | 19.42 |
| Dive | 720p | +0.091 | +0.033 | +0.029 | −0.032 | 8.75 | 9.26 | 9.27 |
| Squall | 540p | +0.005 | −0.043 | −0.012 | −0.056 | 18.47 | 19.36 | 19.28 |
| Squall | 720p | +0.173 | +0.096 | +0.126 | +0.048 | 8.60 | 8.94 | 8.92 |

Average each input equally. Grid gained 0.070 dB against native and 0.033 dB against reduced 4K. Grid Lite gained 0.033 dB against native and lost 0.010 dB against reduced 4K. The stock, Grid and Lite lower compass errors averaged 13.60, 14.31 and 14.32. These short runs include two copies of a moving compass. The [larger desktop study](../../../networks/GRID.md#desktop-results-on-native-renders) covers different scenes, filters and input conditions.

## Measurement procedure

* Windows x64, RTX 5080, [ZeroSR f8688802](https://github.com/daniel-h-0/ZeroSR/tree/f8688802a6378d70278104e85292cbf40f29d9d9). All runs use the Vulkan `lines4 compact` command with the default controller, independent motion, no Detail pass and empty history at frame zero. Each model sees only its low-resolution RGBA8 stream. The release includes the tested executable, shaders and models.
* Four paired OpenMW sequences supply 24 real frames per resolution. The paired capture prototype used the same placement and shifts as `glide-pair` on HUD and Dive and `reverse-pair` on Strider and Squall. The clean and labelled poses matched. The [compass mask](../../../tools/diagnostics/LETTERING.md#translucent-compass) rejected 922 candidate pixels on Strider and 92 on Dive at each input size. It rejected none on the other two routes.
* Pool the squared RGB errors over 20 frames after excluding a four-pixel border. Each mode has 20 × 1912 × 1072 × 3 channel samples. The per-mode PSNR is `10 log10(255² × samples / squared error)`. Compass measurements use the same frames but only the expanded native glyph mask. `jump` compares consecutive signed luma errors from frame 5 onwards.
* HUD and Strider use a fixed crop at (844, 552). Dive and Squall use the region where Grid and stock differ most in summed absolute RGB over the 12 displayed frames. Candidate origins are 16 pixels apart in the band from row 352 through 559 to exclude the test labels. This selection emphasizes visible changes and does not enter the full-frame results.

## Rebuild and check

The [manifest](measurements.json) includes hashes of inputs, outputs, executable, shaders, poses and decoded crops, plus squared error sums. The repository includes only selected lossless regions. To rebuild the offline file with Python 3.11+, Pillow and NumPy, run the following from the root with a fresh output path.

```sh
python -B docs/progress/grid/pack.py ZeroSR-Grid.html
```

The [packer](pack.py) checks each PNG and recalculates crop errors for both references. The [release](https://github.com/daniel-h-0/ZeroSR/releases/tag/grid-v1) lists the hashes of the tested downloads. These are desktop results. The Android arm64 build was compiled without a device run.
