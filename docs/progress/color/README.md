# Arena 0.9.0 color correction

[Offline viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.9.0/ZeroSR-Lines.html) · [Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.9.0/ZeroSR-Tools-Windows-x64.zip) · [18 full replays](routes.csv) · [Crop scores and hashes](measurements.json) · [Vulkan measurements](stability.json)

## Lee, frame 22

Select **4× zoom** in the viewer. At (1439, 36), Arena 0.8.0 gave RGB (130, 161, 202), Arena 0.9.0 gave (144, 160, 167) and the reduced 4K reference gave (144, 165, 188). Red moved closer. Blue overshot. The mean error over the crop fell slightly.

0.8.0 · 2.2586 | 0.9.0 · 2.2583 | Reduced 4K
:---:|:---:|:---:
![Arena 0.8.0](lee-720-site-22-080.png) | ![Arena 0.9.0](lee-720-site-22-090.png) | ![Reduced 4K reference](lee-720-site-22-truth.png)

## Dive, frame 7

In the lower left of the 720p replay, the displayed color moved farther from the reference.

0.8.0 · 6.0862 | 0.9.0 · 6.0911 | Reduced 4K
:---:|:---:|:---:
![Arena 0.8.0](dive-720-loss-7-080.png) | ![Arena 0.9.0](dive-720-loss-7-090.png) | ![Reduced 4K reference](dive-720-loss-7-truth.png)

These Windows D3D11 captures use the two unpacked Arena releases on an RTX 5080. Both used the stock Lines 4 weights, independent motion and Detail off. The viewer has ten locations, three frames each. Apart from the fixed Lee location, we scanned 192 × 96 crops at four-pixel intervals in frames 5–22 and selected examples of lower and higher mean absolute RGB error. The marker follows the largest channel change in the middle frame at a fixed position across the three views. Scores use all pixels in the crop on a 0–255 scale.

## Full images

Across 18 OpenMW replays, mean RGB PSNR changed by **+0.00010 dB** against reduced 4K and **+0.00008 dB** against a separate native 1080p render. The largest drop was 0.00023 dB on Dive at 720p. The 18 cases cover seven scenes at both 540p and 720p with one sample, plus four 720p cases with 4× MSAA. Each score pools RGB squared errors on frames 4–23, excluding four pixels per side. The averages give each replay equal weight. All six inputs in the viewer reproduced the corresponding output hashes for both versions.

The desktop color chart also had a small regression. Averaged over 12 runs, mean RGB error went from 3.0020 to 2.9840 overall, but from 2.6787 to 2.6788 on equal-brightness colors.

## Sensitivity to one neighbor

The [presentation shader](../../../shaders/history.hlsl) used the largest color step to choose a correction direction. Two steps at a corner could swap order after a one-level change. The new shader estimates the direction from both horizontal and vertical RGB gradients. It reduces the correction when they disagree. This affects displayed color only. It leaves the history and the network weights alone.

The [Vulkan test](../../../tools/diagnostics/README.md#color-stability) holds the center fixed and changes one neighbor by one level. In 41,472 constructed corners on the RTX 5080, the largest channel jump fell from **91 to 2**. The number above 15 fell from **6,924 to zero**. The separate RGB stroke test with repair enabled still reached 71 in normal mode.

A second test used 1,976,409 deliberately selected neighborhoods from game reconstructions where a one-level change could switch the strongest direction. With fixed confidence and repair off, the peak fell from 43 to 2. The number above seven fell from 97 to zero. These tests measure sensitivity. They cannot tell us how often a player would see a flash. Neither test measures Android or Hexagon performance.

## Offline file

From the repository root, use `python docs/progress/pack.py --color ZeroSR-Lines.html` with a fresh destination. Open the file in a browser. The comparison embeds the measured PNGs and works offline.
