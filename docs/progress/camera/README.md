# Fast camera turns in Lines 4

[**Download the offline comparison**](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.7.0/ZeroSR-Lines.html) · [Frame and model hashes](measurements.json) · [Motion diagnostics](../../../vulkan/README.md#motion-diagnostics) · [Earlier comparisons](../README.md)

The viewer shows the same frame in Arena 0.6.0 and 0.7.0. Drag the divider or select a version to see the full crop. **Δ ×8** amplifies the absolute difference between the two outputs. Black means they match. Select **Reference** to see what each version missed.

## Cliff texture

Lee at 720p, frame 16, (4, 376). The previous output has a blue pattern across the rock near the left edge. The newer output is closer in color to the reference. Both versions soften the cliff outline.

0.6.0 · 2.2934 | 0.7.0 · 0.7734 | Reduced 4K
:---:|:---:|:---:
<img src="lee-720-gain-16-060.png" width="300" alt="Lee cliff, Arena 0.6.0"> | <img src="lee-720-gain-16-070.png" width="300" alt="Lee cliff, Arena 0.7.0"> | <img src="lee-720-gain-16-truth.png" width="300" alt="Lee cliff, reference">

## Rigging and rails

Lee at 540p, frame 21, (1508, 188). The ropes have fewer abrupt changes in width. Compare the gaps with the reference. The thinnest details are still soft.

0.6.0 · 4.5025 | 0.7.0 · 3.1802 | Reduced 4K
:---:|:---:|:---:
<img src="lee-540-gain-21-060.png" width="300" alt="Lee ropes, Arena 0.6.0"> | <img src="lee-540-gain-21-070.png" width="300" alt="Lee ropes, Arena 0.7.0"> | <img src="lee-540-gain-21-truth.png" width="300" alt="Lee ropes, reference">

At (800, 404) in the same frame, the fence got worse. The bright gaps between rails are wider in the 4K reference than in either output. The average for the clip hides this local loss.

0.6.0 · 3.6936 | 0.7.0 · 4.1982 | Reduced 4K
:---:|:---:|:---:
<img src="lee-540-loss-21-060.png" width="300" alt="Lee fence, Arena 0.6.0"> | <img src="lee-540-loss-21-070.png" width="300" alt="Lee fence, Arena 0.7.0"> | <img src="lee-540-loss-21-truth.png" width="300" alt="Lee fence, reference">

## Dive regression

Dive at 540p, frame 21, (396, 860). The crop includes a lamp beside a sloping wall. The change is small at this scale. In the viewer, select **Δ ×8** and step through frames 20–22. Both the crop error and the full-clip error increased.

0.6.0 · 2.0762 | 0.7.0 · 2.2404 | Reduced 4K
:---:|:---:|:---:
<img src="dive-540-loss-21-060.png" width="300" alt="Dive lantern, Arena 0.6.0"> | <img src="dive-540-loss-21-070.png" width="300" alt="Dive lantern, Arena 0.7.0"> | <img src="dive-540-loss-21-truth.png" width="300" alt="Dive lantern, reference">

## Full-clip scores

D3D11 desktop replay on an RTX 5080 with the released Windows executables. Both used stock Lines 4, independent motion, one sample per input pixel and Detail off. The OpenMW camera moves through a paused world. Neither build receives the camera pose or the reference frames. The scores are RGB PSNR in dB. Higher is better.

| Route | 0.6.0 vs reduced 4K | 0.7.0 vs reduced 4K | Change | 0.6.0 vs native | 0.7.0 vs native |
|---|---:|---:|---:|---:|---:|
| Lee-720 | 40.0606 | 40.3060 | +0.2454 | 37.1901 | 37.3431 |
| Lee-540 | 37.6760 | 37.9686 | +0.2925 | 35.6058 | 35.8180 |
| Heel-720 | 36.4969 | 36.5516 | +0.0547 | 37.3958 | 37.4705 |
| Dive-540 | 41.4873 | 41.4256 | -0.0617 | 41.0931 | 41.0303 |
| Dive-720 | 39.7400 | 39.7275 | -0.0125 | 39.5274 | 39.5139 |
| Drum-720 | 39.6070 | 39.6065 | -0.0005 | 36.6438 | 36.6442 |
| Wheel-720 | 38.7529 | 38.7623 | +0.0093 | 36.1222 | 36.1278 |

There are seven replays of five routes. Against reduced 4K, Lee improved at both sizes, Heel and Wheel improved at 720p, Dive regressed at both sizes and Drum lost less than 0.001 dB. This set emphasizes fast turns. It does not estimate the frequency of these cases in gameplay.

* **Full clip.** Each run starts with a fresh history and 24 input frames. Omit frames 0–3 and a four-pixel border. Pool squared RGB differences over the remaining 20 frames. The first reference averages 2 × 2 display RGB pixels from a separate 3840 × 2160 render. The second is a native 1920 × 1080 render.
* **Crops.** Each 192 × 96 crop uses mean absolute RGB error on the 0–255 scale. Lower is better. On a four-pixel grid within the same border we selected large decreases and increases in crop error among frames 5–22. The viewer includes both adjacent frames at the same coordinates. These are selected examples.
* **Rebuild.** From the repository root use `python docs/progress/pack.py --camera turns.html`. The command without `--camera` still builds the earlier short-history viewer. Neither viewer needs a network connection.

## Camera fit

The [Lines 4 camera pass](../../../shaders/turn.hlsl) starts with a geometric estimate. For a pure roll it adjusts only the angle. For a supported mixed turn, substantial roll or curvature can trigger two passes over 1,024 locations. Each pass samples within the same grid cells at different positions, with a tighter tolerance for brightness disagreement on the second pass. The [refinement](../../../shaders/recurrent_camera.hlsl) uses the two real images already available to the renderer. It does not jitter the game camera.

This is a global correction. It can improve a distant surface and hurt a nearer surface at the same time. The linked [Vulkan field example](../../../vulkan/README.md#sampling-boundary-on-lee) shows how even a tiny coordinate change can select a different group of four input pixels.
