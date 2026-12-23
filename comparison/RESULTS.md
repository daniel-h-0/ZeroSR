# Spatial model accuracy before and after temporal reconstruction

On ten 540p OpenMW camera paths the 16-channel spatial model gained 0.51 dB over ZeroSR20. After both went through Lines the difference was 0.016 dB, and changed sign against a second reference. Improving the independent prediction helps at startup and cuts. For sustained camera movement there is more to gain by improving reconstruction from the actual samples.

## Models and test conditions

All new fits used [the synthetic sequence bank](CROP.md). These are **local experiments with the external architectures**, independent of any weights trained elsewhere. No captures, fonts, frame generation or game vectors went into training or prediction. The data generator supplied synthetic motion during training. Full-frame inference used only the current and previous presented RGB frames and motion estimated from those frames. The estimates were the independent Windows arena's refined current-to-previous field. Use the [bridge and scorer](README.md) to run alternative checkpoints.

* The external spatial and recurrent models used the training protocol in CROP, with four mapping layers, at the initial kit revision `1f2da296`. The recurrent fits predicted through their own previous results. The paired window experiment used the separate, normalized central loss. The 80-pixel window includes 16 extra pixels of context on each side. Both fits score 48 input pixels across. Training motion for these rows was dense.
* Cell used the updated kit at `5600e502`, width 16 and depth six. Its exported file ran in the viewer unchanged. The spatial and Lines outputs were rendered with the original general Catmull–Rom sampler as in `0e74cb03`. The later [fixed phase correction](../docs/offline-pipeline.md) changes rounding. Rerun all candidates together with the new build.
* The ten development routes are fort, gust, jetty, rush, orchid, skiff, retrace, thicket, keel and pine. Each has 24 poses with a native 960×540 input, a separate native 1920×1080 render and a 3840×2160 render reduced to 1080p. These native inputs were never derived from either reference. The routes informed previous work on Lines. Treat this as development evidence, with only one training seed.
* All Lines comparisons use Detail off, identical processing and no second feedback loop for recurrent outputs. In every replay a spatial ZeroSR20 prediction fed back as RGBA8 gave the same Lines output as the built-in core. Both passes of the experiment matched hashes on common input, motion, reference and prediction streams.
* Skip the first four frames and a four-output-pixel border. Pool RGB squared errors per clip, convert to PSNR and average clips equally. Other columns are mean absolute errors in 8-bit levels against the reduced 4K target. Screen and aligned measure change in signed luma error, respectively at the original pixel and along the same estimated field. Aligned coverage averaged 97.70%. Lower errors are better. Motion can favour a reconstruction made using the same field. Use both measures and inspect details.

| Model and processing | Reduced 4K dB | Native dB | RGB MAE | Screen | Aligned |
|---|---:|---:|---:|---:|---:|
| FSRCNNX 16 | 33.041 | 32.455 | 2.038 | 3.123 | 1.770 |
| ZeroSR20 | 34.584 | 33.713 | 1.868 | 2.822 | 1.589 |
| Cell | 34.900 | 33.899 | 1.800 | 2.712 | 1.447 |
| Spatial 8 | 34.826 | 33.854 | 1.822 | 2.738 | 1.467 |
| Spatial 16 | 35.090 | 34.077 | 1.791 | 2.686 | 1.432 |
| Recurrent 8, window 48 | 35.184 | 34.116 | 1.788 | 2.673 | 1.333 |
| Recurrent 8, window 80 | 35.302 | 34.206 | 1.772 | 2.644 | 1.297 |
| Recurrent 16, window 48 | 35.457 | 34.335 | 1.751 | 2.611 | 1.288 |
| Recurrent 16, window 80 | 35.584 | 34.421 | 1.729 | 2.570 | 1.239 |
| FSRCNNX 16 + Lines | 35.951 | 34.775 | 1.692 | 2.467 | 1.120 |
| ZeroSR20 + Lines | 36.581 | 35.275 | 1.651 | 2.403 | 1.080 |
| Cell + Lines | 36.585 | 35.243 | 1.644 | 2.395 | 1.050 |
| Spatial 8 + Lines | 36.541 | 35.215 | 1.669 | 2.425 | 1.069 |
| Spatial 16 + Lines | 36.597 | 35.265 | 1.664 | 2.418 | 1.066 |

The 80-pixel window helped nine routes out of ten at each width. Mean gains with 16 channels were 0.127 dB against reduced 4K and 0.086 dB against native. With 8 channels they were 0.118 and 0.090 dB. Resetting the wider 16-channel network on every frame gave up 0.385 and 0.279 dB respectively. Despite that useful temporal gain it lost to ZeroSR20 with Lines on all ten reduced 4K comparisons.

Convolution work alone at 960×540 is 1.57 billion multiply-accumulates for Cell, 1.45 and 5.28 billion for the two spatial widths, and 1.97 and 6.32 billion for the recurrent models. This excludes motion estimation, sampling, rendering, control and traffic. There are no mobile timings for these fits.

### Unmodified spatial trainer baseline

Both spatial models were retrained with the original CPU script at `1f2da296`, with three threads, 20,000 steps, batch 64, seed 1 and the same 18,432 training and 768 validation pairs. Final validation scores were 29.385 dB for width 8 and 29.736 for width 16. The accelerated runs above used batch 32. The CPU runs therefore saw twice as many examples. The experiment checks sensitivity to the complete training recipe and cannot isolate the effect of compute hardware.

The paired comparison used the original replay build. Across all ten OpenMW routes and the four controls, the earlier spatial and Lines output hashes, fields and references matched the first run. The new network predictions were fed back as external RGB images through exactly the same Lines with Detail off. The first four frames are reported separately. All other columns use the warm interval.

| CPU fit | Initial 4K dB | Reduced 4K dB | Native dB | Screen | Aligned |
|---|---:|---:|---:|---:|---:|
| Spatial 8 | 35.069 | 34.895 | 33.910 | 2.726 | 1.462 |
| Spatial 16 | 35.337 | 35.159 | 34.138 | 2.678 | 1.426 |
| Spatial 8 + Lines | 36.034 | 36.563 | 35.231 | 2.421 | 1.070 |
| Spatial 16 + Lines | 36.171 | 36.608 | 35.275 | 2.418 | 1.066 |

The spatial gain over the earlier fits averaged 0.069 dB at each width. Lines kept 0.023 dB at width 8 and 0.010 dB at width 16. Against ZeroSR20 with Lines, the wider fit gained 0.026 dB on the reduced reference and less than 0.001 dB on native. On the stationary synthetic control it gained 0.328 dB. The same swap cost 0.180 dB on the single-sample turn and 0.379 dB on the multisampled turn. The runtime supports interchangeable spatial cores for these comparisons. Weight archive SHA-256 prefixes are `57af1eacb25ffacd` and `1ee0ff91b5e7bc81`.

## History retention on static input

A counterexample was rush. At output pixel (286, 1047) the corresponding low-resolution sample stayed near 168 and the reference was 145. With almost no estimated motion the recurrent result climbed from 186 to 200, 212 and 220 on the first four frames and ended at 234. The lower-left 480×180 region accounted for 84% of the warm excess squared RGB error relative to a reset on every frame. This pixel came from looking for failures. It is diagnostic evidence, not a random sample.

[The optional hold](zsr_guard.py) uses the largest absolute displacement component at each input pixel. Between 0.029 and 0.31 input pixels it smoothly restores the warped prediction in place of the model's bicubic startup input. It scales confidence by the same factor. At an exactly unchanged 3×3 RGB neighborhood it retains the earlier unrounded 2×2 output instead. The example stayed at 186 for all 24 frames. That prevented the drift but left a 41-level spatial error. Cuts always clear the history first.

The table reports selected full-frame results after warm-up for the 16-channel model. The second HUD path and the synthetic controls are additional tests outside the ten-path average. Cold resets on every frame. Fade only suppresses low-motion feedback. Hold combines the fade and the exact local repeat rule.

| Sequence | Cold dB | Stock dB | Fade dB | Hold dB | Aligned stock → hold |
|---|---:|---:|---:|---:|---:|
| Rush | 40.978 | 39.864 | 41.009 | 41.059 | 0.593 → 0.589 |
| HUD | 40.728 | 39.597 | 40.655 | 40.710 | 0.673 → 0.670 |
| Stop | 25.417 | 25.802 | 25.862 | 26.052 | 3.659 → 3.595 |
| Stop, four samples | 27.285 | 27.525 | 27.569 | 27.701 | 2.447 → 2.399 |
| Still camera | 25.492 | 25.298 | 25.508 | 25.509 | 0.289 → 0.282 |
| Walk | 25.592 | 25.957 | 25.987 | 25.981 | 5.255 → 5.289 |
| Cut sequence | 26.764 | 27.333 | 27.385 | 27.383 | 3.952 → 3.948 |

The nine OpenMW paths other than rush in the initial set all lost a little PSNR with hold (mean −0.0016 dB, worst −0.0108 on retrace). Aligned error increased slightly there. Do not infer from an unchanged neighborhood that an object is necessarily stationary. A plain surface can slide through it. The guard is a switch in the offline predictor, disabled by default. It does not affect Lines or the spatial shaders.

## Cuts and motion controls

The 32-frame cut sequence triggered resets only at frames 0 and 16 on the independent recurrent path. Both stock and hold scored 28.404 dB on the first frame of the new shot, the same as cold. Recovery at ages 1–3 averaged 28.980 dB stock and 29.027 with hold, against 30.431 for ZeroSR20 with Lines. No temporal sample crossed that boundary.

On the turn at one and four samples per input pixel, stock recurrent 16 with the larger window reached 26.079 and 27.701 dB. ZeroSR20 with Lines reached 28.211 and 29.570. The still-camera control favored Cell with Lines (25.539 against 25.114 for ZeroSR20 with Lines). The full images and controls matter here. The camera can be still while objects move.

The initial spatial 8 and 16 NPZ SHA-256 prefixes were `8a629943dc8ad9a` and `a89b43a72338aff`. The recurrent prefixes for widths 8 then 16, window 48 then 80, were `62c9523b46972bc`, `c2db2c1fd355204`, `12b36a7766297b1` and `6c8de39091834a3`. Keep each fit and its manifest with the local experiment. No third-party source, checkpoints or rendered game data are included here.

## Coarse motion during training and inference

In the updated kit at `5600e502`, finer motion in training helped even though every replay used exactly the same estimated 4×4 field. Averaging input flow into 20×20 blocks for training cost the 16-channel network 0.227 dB against reduced 4K, relative to dense training. A 4×4 average cost 0.072 dB. Removing the temporal loss from the 4×4 fit cost 0.172 dB more. These are local fits on the same synthetic data. They do not measure the quality of different motion estimators.

These six runs used the updated trainer's own central objective, the matching spatial initialization and the same GPU adaptation as above. Each saw the full 80×80 inputs with a 16-pixel margin, batch 16, 5,000 steps and seed 1. Both block widths divide 80. The temporal loss weight was 0.5 except where marked. The 20 clips matched across all six runs on input, motion and both available reference hashes.

The first six score columns use the original ten OpenMW routes with equal clip weights. Cold and Hold are reduced 4K dB with a reset every frame or the optional guard. The final column is the change from stock to hold on just Rush and HUD. Rush is in the ten, HUD is additional.

| Width and training motion | Cold | Stock | Native | Screen | Aligned | Hold | Two HUDs Δ dB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 16, dense | 35.199 | 35.584 | 34.421 | 2.570 | 1.239 | 35.702 | +1.154 |
| 16, 4×4 | 35.217 | 35.512 | 34.375 | 2.593 | 1.274 | 35.600 | +0.754 |
| 16, 20×20 | 35.218 | 35.357 | 34.269 | 2.637 | 1.337 | 35.388 | +0.188 |
| 16, 4×4, no temporal loss | 35.125 | 35.340 | 34.271 | 2.625 | 1.361 | 35.391 | +0.332 |
| 8, 4×4 | 34.960 | 35.243 | 34.163 | 2.660 | 1.321 | 35.253 | +0.062 |
| 8, 20×20 | 34.968 | 35.112 | 34.065 | 2.690 | 1.372 | 35.116 | +0.020 |

Coarse training also reduced the size of the benefit from the guard. That can happen when the model relies less on history. The dense 16-channel fit had the largest gain over its own cold output, and the biggest penalty for trusting stale HUD predictions. Qualification of another checkpoint should include both cases. The 8-channel gains from the guard were small.

All six fits reset at frames 0 and 16 on the cut test and only at 0 on the other 19 clips. In each fit the cut frame scored the same with and without the guard and with a cold prediction. Dense 16 reached 28.980 dB over the next three frames, against 28.722 for the 20×20 fit. The NPZ SHA-256 prefixes in row order are `3ab089b99adceb11`, `7ea7118081edecb2`, `dc649f6b70a70f9c`, `d53e186cce87d1ba`, `d7a998d334a784ac` and `6a767bf53667ff06`.
