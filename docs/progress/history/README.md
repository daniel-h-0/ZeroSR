# Short histories in Arena 0.8.0

[**Download the offline viewer**](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.8.0/ZeroSR-Lines.html) · [Windows tools](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.8.0/ZeroSR-Tools-Windows-x64.zip) · [Crop measurements](measurements.json) · [75 replay scores](routes.csv)

## Foliage on Gale

A dark leaf near the center turns bright for one frame in Arena 0.7.0. Compare the center of these 32 × 20 crops, magnified eight times. Both versions use the **same Neuron+ mode 64 motion records**. Only the ZeroSR reconstruction changed.

Arena 0.7.0 | Arena 0.8.0 | Reduced 4K
:---:|:---:|:---:
<img width="260" src="leaf-070.png" alt="Gale leaf edge in Arena 0.7.0"> | <img width="260" src="leaf-080.png" alt="Gale leaf edge in Arena 0.8.0"> | <img width="260" src="leaf-truth.png" alt="Gale frame 7, reduced 4K render">

The green channel at (1689, 613) changed from 189 to 45 in frame 7. The reference is 42. In the offline viewer, select **4× zoom** to see all three channels at that pixel. Switch between frames 6, 7 and 8. The marker stays at the same screen position. The numbers below the divider always score the entire 192 × 96 crop.

| Motion and input sampling | Green in 0.7.0 | Green in 0.8.0 | Crop error in 0.7.0 | Crop error in 0.8.0 |
|---|---:|---:|---:|---:|
| Mode 64, one sample | 189 | 45 | 8.3952 | 8.2938 |
| Mode 65, one sample | 41 | 39 | 8.3850 | 8.2955 |
| Independent, one sample | 42 | 40 | 8.3770 | 8.2752 |
| Mode 64, 4× MSAA | 189 | 45 | 8.3474 | 8.2610 |

Independent motion and mode 65 moved slightly farther from the reference at this pixel while their crop averages improved. Across both Gale inputs, changing the motion provider between modes 64 and 65 changed 2,202 output positions by more than 16 levels in any channel, down from 2,890 in 0.7.0. One difference still reached 101 levels. See the [earlier motion comparison](../gale/README.md).

## Fence and wires on Lee

At 540p, compare the openings between the rails in frame 13. In the highlighted part of the offline viewer, the previous version carried sky into a dark rail. The newer one darkens it too much. Lower mean absolute RGB error is better.

0.7.0 · 5.3717 | 0.8.0 · 4.8876 | Reduced 4K
:---:|:---:|:---:
<img width="260" src="lee-540-gain-13-070.png" alt="Arena 0.7.0"> | <img width="260" src="lee-540-gain-13-080.png" alt="Arena 0.8.0"> | <img width="260" src="lee-540-gain-13-truth.png" alt="Reduced 4K render">

The wires in frame 5 are a local regression on the same route. The point highlighted by **4× zoom** in the viewer is too bright in both versions. Its green value rose from 106 to 133 against a target of 44.

0.7.0 · 2.0062 | 0.8.0 · 2.0691 | Reduced 4K
:---:|:---:|:---:
<img width="260" src="lee-540-loss-5-070.png" alt="Arena 0.7.0"> | <img width="260" src="lee-540-loss-5-080.png" alt="Arena 0.8.0"> | <img width="260" src="lee-540-loss-5-truth.png" alt="Reduced 4K render">

## Sampling across a roof edge

For a pixel with only two or three useful views, the old shader compared two 2 × 2 averages. Crossing a texel boundary replaces an entire column or row in the older square. A sample with very little influence on the projected color could therefore change the decision to trust history.

[The new shader](../../../shaders/recurrent.hlsl) interpolates the older brightness residual at the projected point. As a column leaves the footprint, its weight falls to zero. After two trusted frame pairs, it accepts a brightness within the current patch’s range, subject to checks for poor motion and color disagreement. At startup or after a cut, it uses the mean and a stricter color check. An occupied buffer can still contain part of the last shot.

The [boundary probe](../../../tools/diagnostics/README.md#sampling-boundaries) moves only the newest historical lookup by ±0.002 input pixels. This test uses **Detail on**. The viewer uses Detail off. The table below shows frame 10 of Lee at 540p, centered on (296, 522). Each crop repeats every output pixel eight times.

Version | −0.002 in X | +0.002 in X | Reduced 4K
---|:---:|:---:|:---:
0.7.0 | <img width="260" src="lee-edge-070-minus.png" alt="Old negative offset"> | <img width="260" src="lee-edge-070-plus.png" alt="Old positive offset"> | <img width="260" src="lee-edge-truth.png" alt="Lee edge reference">
0.8.0 | <img width="260" src="lee-edge-080-minus.png" alt="New negative offset"> | <img width="260" src="lee-edge-080-plus.png" alt="New positive offset"> | <img width="260" src="lee-edge-truth.png" alt="Lee edge reference">

The green value used to jump from 84 to 165. It now moves from 172 to 176. The reference is 215. The sample is steadier but still too dark. The peak in the table below covers **all** pixels in frames 1–23, so it can occur elsewhere.

| Offset axis | Peak channel change | Positions over 15 | Positions over 30 | Sum of largest channel changes |
|---|---:|---:|---:|---:|
| X | 81 → 22 | 56 → 13 | 15 → 0 | 375,793 → 375,623 |
| Y | 56 → 30 | 49 → 11 | 16 → 0 | 389,823 → 389,236 |

Each axis covers 47,692,800 positions. [The measured streams](../../../tools/diagnostics/boundary-lee.json) show a reduction in the largest jumps and little change in the total. This test measures sensitivity to a small offset. The unmodified replays below measure accuracy.

## Fifteen OpenMW routes

The desktop study compared the fast-turn shader in 0.7.0 with the short-history revision `e0590124` in 0.8.0. Each row averages the change in warm RGB PSNR across 15 routes. Higher is better. A positive change of any size counts as a win against the reduced 4K reference.

| Input | Motion | Change vs reduced 4K | Change vs native 1080p | Wins |
|---|---|---:|---:|---:|
| 540p, one sample | Independent | +0.00827 dB | +0.00845 dB | 10 |
| 720p, one sample | Independent | +0.01010 dB | +0.01053 dB | 14 |
| 720p, 4× MSAA | Independent | +0.00169 dB | +0.00233 dB | 13 |
| 720p, one sample | Mode 64 | +0.01039 dB | +0.01059 dB | 13 |
| 720p, 4× MSAA | Mode 64 | +0.00171 dB | +0.00238 dB | 14 |

Of 75 comparisons, 64 improved, ten regressed and Fort at 540p matched byte for byte. The biggest gain was Lee at 720p with mode 64 (+0.0510 dB). The biggest loss was Dive at 540p (−0.00092 dB). These routes emphasize camera turns in a paused world. For independent object motion, see the [occlusion tests](../../../tools/diagnostics/OCCLUSION.md#arena-080).

## Reproduction

* Use the stock ZeroSR20 at 540p or ZeroSR15 at 720p, D3D11 and Detail off. Start a fresh history for each 24-frame sequence. For the [shared path](../../../vulkan/README.md#optional-zerofg-motion), give both runs the same 720p motion stream.
* Keep every real input, including the known reference discrepancy on Heel. Use the [settled Cinder capture](../README.md#additional-openmw-camera-paths). Omit frames 0–3 and a four-pixel border. Pool squared RGB errors over the other 20 frames before computing PSNR. The two references are a 2 × 2 average from 4K and an independent native 1080p render.
* The [route CSV](routes.csv) comes from the research runs. We recomputed all 75 comparisons from per-frame squared errors. We also replayed eight independent inputs with the two extracted Windows packages on an RTX 5080 and matched the full output hashes. The Gale comparison separately checks modes 64 and 65 at both sampling rates.
* The viewer contains 12 selected examples and the two adjacent frames for each. The four matching Gale positions and the Lee roof use fixed coordinates. The other examples use large gains or losses in 192 × 96 crops on a four-pixel grid over frames 5–22. In those examples the marker selects the largest change in any channel in the middle frame. All positions are zero-based.
* Build the viewer from the repo root with `python docs/progress/pack.py --history ZeroSR-Lines.html`. Choose a fresh output name. The [earlier camera comparison](../camera/README.md) still builds with `--camera`. The viewer embeds the measured PNGs and works offline.

[Desktop Vulkan tests and offline compiler results](../../../vulkan/README.md#short-histories-in-arena-080) cover the shader variants. These measurements do not establish performance on the handheld.
