# The offline reconstruction: first measurements

> **This is the offline reconstruction ("Lines"), for recorded frames without jitter. No DroidDeck release runs it.** For the temporal stage on a device read [How ZeroSR adds up frames](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/TEMPORAL.md). This page and the PDF record [the original arena](https://github.com/daniel-h-0/ZeroSR/tree/76642c3). Later motion and cut handling can change stream hashes even for earlier profiles. For later comparisons see [the Arena series](progress/README.md) and [Grid with Lines 4](progress/rc1/README.md).

[Illustrated walkthrough](offline-reconstruction.md) · [Phone edition](ZeroSR.pdf) · [Source and output hashes](streams.json) · [Vulkan instructions](../vulkan/README.md)

The comparison lab renders the same OpenMW camera path separately at each resolution. The reference called **reduced 4K** averages each 2 × 2 block of a 3840 × 2160 render in display RGB. **Native** is a separate 1920 × 1080 render. Fine geometry can differ between the two. The upscaler receives the low-resolution frames and optional motion estimates. All images here come from *The Elder Scrolls III: Morrowind* in OpenMW.

## Crop coordinates and references

The desktop D3D11 lab supplied the stills. Each source has 24 frames indexed from zero, without multisampling. The Ebonheart comparison searched 160 × 56 windows in frames 4–23 for the largest local decreases and increases in mean squared RGB error. The overview pictures in the PDF are JPEGs for download size. The comparison strips are lossless RGB crops.

| Page | Route and input | Frame | Region in 1080p output |
|---|---|---:|---|
| 1 | Dagon Fel, jetty 720p | 15 | Full Lines frame |
| 2 | Ebonheart, gust 540p | 21 | (1002, 566) · 160 × 56 |
| 3 | Ebonheart, gust 540p | 16 | (698, 375) · 160 × 56 |
| 4 | Balmora, rush 540p | 23 | (20, 970) · 312 × 92 |
| 5 | Suran, thicket 720p | 15 | (0, 240) · 1920 × 672 |

Coordinates start at the top left. Each crop score is the square root of mean squared RGB error over the listed region, out of 255. The HUD score pools all 20 frames after warm-up. For its stability check we take the signed RGB error at each pixel, subtract the previous frame's error, then average absolute values over 19 steps and all channels. Pivot 2 scores 0.72, Lines 0.95. The HUD, map and aim boxes together account for 86% of the reduction in mean squared RGB error on the full 540p rush sequence.

## Development results

Windows D3D11, Lines minus Pivot 2, both with Detail. ZeroSR20 runs at 540p, ZeroSR15 at 720p. The nine paths are jetty, gust, pine, skiff, thicket, orchid, keel, rush and retrace. The 540p 4× MSAA set omits retrace. All rows reuse locations. These paths informed development.

For each path we average frame-by-frame changes in RGB PSNR after dropping the first four frames. We weight each path equally. Positive dB values favor Lines. The last column shows the change in RMS temporal luma error relative to reduced 4K, in levels out of 255. Negative values mean less temporal error.

| Input | Paths | Reduced 4K dB | Native dB | Temporal |
|---|---:|---:|---:|---:|
| 540p | 9 | +0.467 | +0.386 | −0.179 |
| 540p 4× MSAA | 8 | +0.403 | +0.356 | −0.104 |
| 720p | 9 | +0.236 | +0.129 | −0.144 |
| 720p 4× MSAA | 9 | +0.096 | +0.075 | −0.078 |
| 720p checked | 9 | +0.212 | +0.115 | −0.130 |
| 720p checked, 4× MSAA | 9 | +0.093 | +0.073 | −0.076 |

Without rush, the first four reduced-4K gains become +0.227, +0.113, +0.211 and +0.069 dB. Retrace lost 0.005 dB at 720p with 4× MSAA. The checked rows use recorded mode 56 motion for both algorithms. They compare reconstruction choices under the same motion source. The separate mode 58 adapter smoke test on page 7 only checks playback.

## RTX 5080 GPU timings

RTX 5080, Vulkan, compact convolutions, Detail, a 32-frame fast turn. Each row and precision has 672 GPU timestamps after dropping the first pass and frames 0–3 of every measured pass. Four blocks alternate precision and reverse clip order halfway through. All times are milliseconds, median / 95th percentile. The precision label applies to the history networks.

| Mode | FP32 | FP16 |
|---|---:|---:|
| 540p Pivot 2 | 0.983 / 0.993 | 0.960 / 0.970 |
| 540p Lines | 1.370 / 1.384 | 1.231 / 1.243 |
| 720p Pivot 2 | 1.292 / 1.301 | 1.269 / 1.278 |
| 720p Lines | 1.702 / 1.718 | 1.549 / 1.561 |

These intervals cover resident GPU work. They exclude transfers and host waits. They cannot predict end-to-end Android time, battery cost, or the benefit of sharing motion with a running game.

## Replay and build verification

The desktop lab replayed all four sequences. Each of the twelve 24-frame output streams matched its earlier SHA-256. The source hashes in [streams.json](streams.json) identify the input, native and reduced-4K recordings. Keys in the results section name the D3D11 profile. The spatial comparison uses FSRCNNX x2 16-0-4-1. No game data or external comparison model is needed for the standalone regression suite.

A separate Windows Vulkan pass used the included runner, Lines with Detail, backend 16, default FP32 history and the same low-resolution inputs. The table compares it to **D3D11 Lines**, including warm-up. This checks agreement between implementations. Values are absolute RGB channel differences out of 255.

| Path | Mean | Peak | Channels above 2 |
|---|---:|---:|---:|
| gust 540p | 0.019085 | 62 | 16,443 |
| rush 540p | 0.006144 | 34 | 2,817 |
| jetty 720p | 0.004952 | 32 | 724 |
| thicket 720p | 0.003662 | 13 | 354 |

Across 597,196,800 channels the mean is 0.00846. Inspect rare local differences separately. The desktop regression suite passed both sizes with fast kernels enabled. The 49 shader modules passed SPIR-V validation, and the Android arm64 variants compiled with NDK 28.2. No Android execution was part of this export check.

The original headless export came from research revision `060d5184` and entered this repository in `87a15e3`. The [standalone Windows arena](../tools/README.md) followed in `5e699c2`. The [history comparison](offline-reconstruction.md#effect-of-history-length) and [external prediction check](comparing-networks.md#spatial-model-evaluation) use that arena on the original Ebonheart input.
