# Lines 4 stroke filter

[Reconstruction pipeline](../docs/pipeline.md) · [Training set](../docs/experiments.md#thin-stroke-training-data) · [OpenMW results](../docs/progress/README.md#thin-lines-and-gaps)

## Inputs and output

The [display pass](../history.hlsl#L1735-L1808) already has 25 brightness samples around each pixel. A line and a narrow gap can have the same local contrast. The filter uses the samples along the estimated tangent to check whether the center belongs to a continuous stroke. It normalizes brightness around the local midrange, uses a six-level floor for contrast and gives the less common side positive polarity.

The [32 → 12 → 8 → 1 network](../stroke_weights.hlsl) receives 12 opposite-pair averages, 12 absolute differences, four measurements along the stroke, center brightness, range and two display controls. The output adjusts brightness by at most 45% of the normalized span. The shader also limits overshoot to 5% of that span beyond the neighborhood extrema. It scales the correction according to local contrast and motion reliability.

The filter reads the current reconstruction and writes the displayed result. A stronger line this frame cannot reinforce itself through saved history. Changes to the current frame can still cause flicker or close a narrow gap.

## Training and validation

The procedural fit used 2,994,176 individual samples and 592,128 temporal pairs from 76 configurations. Static training examples distinguish lost ink, filled gaps and extended endpoints. Paired examples compare the signed brightness error at the current point with the errors of four neighbors in the preceding frame, aligned with known motion. Only training uses this correspondence.

The original fit used PyTorch 2.8.0+cu128 on an RTX 5080 with seed 5289. A repeat produced the same parameter archive. Its SHA-256 was `de3485992d57a107388921ebf2f195fffe7d65c6fa2e058614660ceaa5f59d25`. The portable package includes the shader coefficients. The training archive and collector stay outside the package.

Across 16 eligible validation cases, mean absolute brightness error on selected samples fell from 12.05 to 11.67 levels with equal case weights. This test applied only the 45% prediction limit. The [complete display pass](../docs/progress/README.md#thin-lines-and-gaps) includes the overshoot and blending rules and affects only eligible pixels.
