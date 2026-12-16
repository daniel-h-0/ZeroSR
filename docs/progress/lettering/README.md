# Moving text and exposed background

[**Download the offline viewer**](https://github.com/daniel-h-0/ZeroSR/releases/download/lettering-v1/ZeroSR-Lettering.html) · [Scores and hashes](measurements.json) · [Recompute from the images](../../../tools/diagnostics/LETTERING.md)

OpenMW drew the same compass at 540p, 720p and native 1080p. The engine placed each character separately so a difference in glyph width would not move the rest of the line. Each route also ran without the test strings. That second render shows what the upscaler would have drawn behind the moving text.

## Marker, frame 12

The compass accelerates, stops and reverses. At frame 12, 31 newly exposed positions in the 540p result differ by more than 20 levels from the matching text-free run. At 720p the count is zero. In the viewer choose **Change ×4**, check **Outline positions above 20 levels** and zoom in. Switch to **Text on** to judge whether those differences are visible.

**540p input**

![Marker compass at 540p reconstructed to 1080p](marker-12-540.png)

**720p input**

![Marker compass at 720p reconstructed to 1080p](marker-12-720.png)

**Native 1080p**

![Marker compass rendered directly at 1080p](marker-12-native.png)

Across the full Marker sequence, the count is 113 out of 16,305 newly exposed positions at 540p and zero at 720p. The mean brightness error at these positions was 1.57 and 0.34 levels respectively. The on/off comparison uses the largest absolute channel difference. It can reflect changes in motion estimates or incidental scene animation as well as a lingering stroke.

## Compass scores

The table reports D3D11 mean absolute Rec. 709 brightness error in display levels out of 255. Lower is better. The scored area extends two pixels around the native strokes for the first two columns and around the reduced 4K strokes for the next two. Each reference comes from a separate engine render. The last column counts newly exposed positions where at least one RGB channel differs from the control by more than 20 levels. It uses the native reference.

| Route | 540p vs native | 720p vs native | 540p vs reduced 4K | 720p vs reduced 4K | Above 20 at 540p / 720p |
|---|---:|---:|---:|---:|---:|
| Dial | 20.03 | 11.56 | 21.98 | 14.76 | 35 / 0 |
| Dashui | 15.70 | 10.00 | 17.54 | 13.38 | 0 / 0 |
| Marker | 19.56 | 8.75 | 20.44 | 12.13 | 113 / 0 |
| Rush | 18.02 | 8.25 | 19.24 | 12.25 | 131 / 0 |
| Lean | 16.42 | 7.09 | 17.65 | 11.04 | 1 / 0 |

Dial and Dashui move the compass left at constant speed. Marker, Rush and Lean include stops and reversals. Across 71,157 newly exposed compass positions the 540p runs had 280 differences above 20. Almost half occurred on Rush. The 720p runs had none in this set. The two input sizes use different spatial models and different native text rasterizations, so this test cannot isolate the cause.

The caption behaves differently. It disappears entirely at frames 8 and 20. Across all five routes and both input sizes, no newly exposed caption pixel crossed the 20-level threshold. On Dashui, compare frames 7 and 8, then step to 12 to see the replacement text. The chart leaves gaps when no letters are present. The distance counter and the small, dark and translucent labels show other failure cases.

## What ran

The viewer contains seven 24-frame regions drawn from five scripted OpenMW camera routes. The lab added test strings in the engine's HUD layer and kept the original game interface in both captures. It verified matching camera poses at all four resolutions. Only the corresponding low-resolution input reached each reconstruction. Scoring used frames 4–23. The first four warm up history. Native 1080p is the main text reference. Averaging a 4K image down to 1080p changes font coverage.

* **Windows D3D11** on RTX 5080, [Lines 4 shaders at b5b8361](https://github.com/daniel-h-0/ZeroSR/tree/b5b8361159140ec5de92dd7efe02ed60da2991f2), Arena 0.10.0 executable, stock ZeroSR20 for 540p and ZeroSR15 for 720p. Independent motion, Detail off and single-sample inputs. This uses newer resolve shaders than the packaged Arena 0.10.0 ZIP.
* **Desktop Vulkan** on the same GPU, compact spatial pass and full controller. The Marker 540p compass measured 19.56 against native and 20.45 against reduced 4K. The two reduced 4K scores straddle a rounding boundary (20.44466 for D3D11 and 20.44565 for Vulkan). On the native comparison, 112 newly exposed positions exceeded the threshold on Vulkan and 113 on D3D11.
* **Scoring** uses the paired method at lab revision `a82768ae166628c043ec95d9c056463a0481a6ae`. The [measurement file](measurements.json) records input, pose, output, reference, shader and executable hashes. A pixel position may be counted again on another frame. The images show neither real-time playback speed nor handheld performance.

## Verify the viewer

Run these commands from the repository root with Python 3.11 or newer, NumPy and Pillow. Use a new path for the HTML file.

```sh
python tools/diagnostics/check_lettering.py
python docs/progress/pack.py --lettering ZeroSR-Lettering.html
```

The first command recomputes both native scores for every region in the viewer from the included lossless images. The second embeds all frames for offline use. The full game captures and raw replay streams stay outside the repository.
