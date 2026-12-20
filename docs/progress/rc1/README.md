# Grid quality and runtime checks

[Per-case scores](grid-scores.csv) · [Compass regression](../grid/README.md) · [Windows controls](../../../distribution/windows.md)

## Rendered game sequences

The research replay set contains 87 input cases from OpenMW and OpenArena, with 30 additional comparisons using shared motion on the same material. The suffix of a case name gives input height and antialiasing setting. Each run uses 24 pictures. The first four warm the history. RGB PSNR is computed from the sum of squared channel errors across the remaining pictures. The means below weight each case equally. A positive change favors Grid.

| Reconstruction | Grid wins against native 1080p | Mean gain | Grid wins against reduced 2160p | Mean gain |
| --- | ---: | ---: | ---: | ---: |
| Lines 4 | 87 / 87 | 0.108 dB | 84 / 87 | 0.121 dB |
| Lines 4 with Detail | 87 / 87 | 0.188 dB | 87 / 87 | 0.212 dB |
| Lines 4 with shared motion | 30 / 30 | 0.072 dB | 27 / 30 | 0.071 dB |

The 720p 4× MSAA cases Fort, Jetty and Lee lost up to 0.015 dB against the reduced reference. Grid Lite beat stock on 57 of 87 native-reference comparisons with ordinary Lines 4. These are whole-image scores. In a separate targeted check, Grid increased the lower compass error on all eight inputs. Keep stock available for UI-heavy content. Filtered recordings can behave differently.

## Desktop timings

Two clips per size, eight paired rounds per clip, rotated and reversed order. The research Vulkan build used the packed controller on an RTX 5080. Each difference below is the median of paired differences after excluding the first pass and four warm-up frames per pass. The stock, Grid and Lite model hashes match the files in this tree.

| Input | Grid saving vs stock | Lite saving vs stock | Extra Grid allocation |
| --- | ---: | ---: | ---: |
| 540p | 0.076 ms | 0.112 ms | 0.45 MiB |
| 720p | 0.032 ms | 0.119 ms | 7.48 MiB |

Both variants were faster in 16 of 16 rounds at each size. This measures the recorded GPU pipeline. The table does not include desktop video decoding, pipe transfers or handheld presentation. The candidate stream keeps the full controller.

## Candidate checks

The packaged Windows Vulkan runner reproduced the saved 24-frame OpenMW HUD hashes for all four model families at each input size. On the same content, Arena and Vulkan differed by at most one channel level in the spatial pass. History can magnify a rounding difference. With Lines 4 enabled the largest channel differences were 36 at 540p and 18 at 720p. The mean absolute channel difference stayed below 0.0014 levels for all four Grid runs.

The interactive split and a separate Direct3D replay agreed for both sides at each scale. The Windows binary stream matched file replay for stock, Grid and Grid Lite in spatial, Lines 4 and Lines 4 with Detail. The Android executables were built for arm64 API 33. This check covered compilation of the RC1 Android kit. The later [Thor shared-motion replay](../../../vulkan/SHARED_HISTORY.md#thor-diagonal-coverage-replay-20-december-2026) used development shaders and the Turnip loader.
