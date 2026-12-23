# Lines 4 stroke filter

[Reconstruction pipeline](../docs/offline-pipeline.md) · [Training set](../docs/comparing-networks.md#thin-stroke-training-data) · [Arena 0.10.0 results](../docs/progress/steering/README.md)

## Direction and contrast

A thin wire and the gap between two wires can look alike within a few pixels. In Arena 0.9.0 a small change could make the filter switch its decision about which direction to follow or which side was foreground. In 0.10.0 the [display pass](../shaders/history.hlsl#L2159-L2259) gives the [stroke filter](../shaders/stroke_weights.hlsl) the gradient tensor and all 25 brightness samples. The filter can use both directions when the measurements are close.

1. Subtract the midpoint of the brightest and darkest samples. Normalize by half the local range with a six-level floor on the full range.
2. Form 12 pairs of neighbors across the center. Compute their means and absolute differences before blending the horizontal and vertical responses and the two diagonal responses. Compare the peaks and sums on the two arms of each line. When only one arm has a strong peak, the stroke may end here.
3. Split the 32 inputs into 16 values that change sign when black and white switch places and 16 that stay fixed. Two 12-channel projections produce a signed signal and context that controls its strength. Two eight-channel projections process the result. The final projection subtracts responses to opposite signs so a bright line and its dark inverse get opposite corrections.

The 604 parameters produce one brightness correction. The prediction is limited to 45% of the local span and the result can extend up to 5% beyond the local extrema. The separate gap correction fades in between 0.015 and 0.043 normalized contrast. The display pass reads the saved reconstruction and leaves it untouched. The filter runs even with Detail off.

## Training and validation

Both fits used 2,994,176 samples and 592,128 temporal pairs from 76 procedural configurations, seed 5289 and PyTorch 2.8.0+cu128 on an RTX 5080. The paired loss compares signed brightness errors against four motion-aligned neighbors from the preceding frame. Only training uses the reference and known motion.

Each repeat produced the same parameter archive as its original run. The repository ships the shader coefficients. The digests below identify the training archives.

Fit | Parameters | SHA-256
---|---:|---
Arena 0.9.0 | 509 | `de3485992d57a107388921ebf2f195fffe7d65c6fa2e058614660ceaa5f59d25`
Arena 0.10.0 | 604 | `7311305b5c3e2145c71f40950bc9ffff99c5771403a9a1ca9d0e308c30c1c0f3`

Across 16 eligible validation cases with equal weight, mean absolute brightness error on selected samples was 12.05 before correction, 11.67 with the original fit and 11.63 with the new fit. This test used only the prediction limit. The full display pass also limits overshoot and varies the blend with contrast and motion reliability.
