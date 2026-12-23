# Compass motion in Arena 0.11.0

[**Download the offline comparison**](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Compass.html) · [Windows x64 ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Tools-Windows-x64.zip) · [Scores and hashes](measurements.json) · [Original controls](../lettering/README.md)

The compass and scenery can move in the same direction at different speeds. If a character inherits the camera motion, its earlier strokes can reappear in a gap. Start with **Dial, frame 6** in the viewer. The first two rows use identical 720p inputs. Native 1080p provides a separate reference. On Marker, choose **Change ×4** to compare each output with the matching replay without test text.

## OpenMW results

OpenMW drew the test text at each input size. Separate runs at native 1080p and 4K supplied the targets. The desktop test reused the [same input streams and camera poses](../lettering/measurements.json) with both shaders. The viewer includes one 24-frame example per route. Frames 0–3 warm up history. The table covers both input heights on all five routes.

The first four columns report mean absolute luma error out of 255 on native strokes and their two-pixel neighborhoods. The last two count newly exposed positions where the text-on and text-off predictions differ by more than 20 in any RGB channel, summed over both heights.

| Route | 540p before | 540p after | 720p before | 720p after | Above 20 before | Above 20 after |
|---|---:|---:|---:|---:|---:|---:|
| Dial | 20.03 | 15.86 | 11.56 | 7.24 | 35 | 0 |
| Dashui | 15.70 | 15.52 | 10.00 | 7.03 | 0 | 0 |
| Marker | 19.56 | 17.49 | 8.75 | 7.16 | 113 | 54 |
| Rush | 18.02 | 16.97 | 8.25 | 6.91 | 131 | 90 |
| Lean | 16.42 | 16.32 | 7.09 | 6.92 | 1 | 0 |

Giving each run equal weight, mean compass error fell from **13.54 to 11.74**. The mean change in signed error between frames fell from 16.60 to 14.16. Against 4K reduced to 1080p, mean compass error fell from 16.04 to 14.17. For each of the other five labels the average error changed by less than 0.001.

The count above 20 fell from 280 to 144. Rush at 720p went from 0 to 2. A changed motion estimate or a difference in scene animation can also alter the exposed background. These routes informed development. The lab's stock spatial model alone averaged 11.39 on the native compass, a little better than the new temporal result.

## Motion selection

[HistoryConsensus](../../../shaders/history.hlsl#L588-L892) already sees local matches, camera estimates and 49 neighboring votes. Lines 4 gives extra weight to a reliable local match in two cases.

* During a well-supported turn, the filter checks how much the camera and local estimates disagree along the direction of travel. It also checks for image gradients in that direction. Along a straight rail several positions can look alike.
* With no rotation weight, a sharp translation close to an integer can get pulled off course by the neighborhood average. The filter blends back toward the local subpixel estimate. It skips this correction during partial turns.

No pass, texture sample or history buffer was added. Only `Line4HistoryConsensus.spv` changed among 69 compiled modules. The same rule applies after independent search and shared-motion refinement.

## Desktop Vulkan check

A synthetic row moved left while the background turned. A site passed when both components of its 4 × 4 cell's backward vector were within 0.35 input pixels of the expected translation. The [verification suite](../../../vulkan/verify.py) requires at least 48% of the sites to pass. [Exact counts, shaders and field hashes](field.json)

| Input | Expected motion | Previous shader | Arena 0.11.0 shader |
|---|---|---:|---:|
| 540p | (+3, 0) | 606 / 1,832 (33.1%) | 1,173 / 1,832 (64.0%) |
| 720p | (+4, 0) | 88 / 1,832 (4.8%) | 1,785 / 1,832 (97.4%) |

These percentages measure individual cells under the marks. The reconstruction also interpolates between cells. The table describes the controlled Vulkan scene, while the OpenMW scores above come from D3D11.

## Other effects

In the separate lab controls, the largest whole-clip RGB PSNR change stayed below 0.0008 dB across 45 independent replays and 30 shared-motion replays with mode 64 records. Individual patches changed more. On Gust at 720p with four samples, RGB RMSE in the 32 × 32 patch at (896, 352) in frame 21 rose from 8.61 to 9.01 against reduced 4K. Mean absolute RGB error on the twelve color line charts rose from 2.9756 to 2.9763. Across six overlay pairs the severe count on cleared pixels rose from 20,311 to 20,319.

Offline Turnip compilation for Adreno 740 increased the instruction count from 1,705 to 1,831 with the same 13 registers and 14 waves. There are no new device timings.

## Reproduction

* **OpenMW** — Windows D3D11 on RTX 5080, stock ZeroSR20 at 540p and ZeroSR15 at 720p, independent Lines 4 motion, Detail off. The previous shader is [b5b8361](https://github.com/daniel-h-0/ZeroSR/tree/b5b8361159140ec5de92dd7efe02ed60da2991f2) from the original text study. That build already includes the later history-clipping change relative to the Arena 0.10.0 ZIP. Every previous output hash was checked again. The new results use the extracted Arena 0.11.0 package.
* **Vulkan** — RTX 5080, 16-bit spatial model and full controller. The lab shader and control results come from revision `8fda2ac20a93331b19a9552c1d56f8d9a56e4c5d`. For both desktop tests the only shader source change from the previous text study was `history.hlsl`.
* **Downloads** — ZIP SHA-256 `913377a81ceec117a15eb49270185995bbbbd73c7dcbf59f65a5e065325c289a`. Offline HTML SHA-256 `f7b4f8d227eab4ac34418da19a9a5af10c10c67278731d59c6bcd5a7eb57d831`.

From the repository root, use Python 3.11 or newer, NumPy and Pillow. The first command verifies PNG hashes and recomputes the native scores for all five displayed examples. The second builds the offline viewer at a new path.

```sh
python tools/diagnostics/check_lettering.py --compass
python docs/progress/pack.py --compass ZeroSR-Compass.html
```
