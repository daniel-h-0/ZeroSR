# Merlin and jitter on a handheld GPU, 1–2 January 2027

[ZeroSR](../../../README.md) · [Numbers as JSON](measurements.json) · [Merlin on the desktop](../../../comparison/reconstruction/README.md#merlin-native-trial) · [Earlier NPU timings](../../../networks/CONTINUOUS.md#continuous-htp-borders-20-december-2026)

[Merlin](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/2a5b5c460c86a871d2de82557eecde1dde7d6aea/integration/droiddeck-dev/zerosr/measurements/MERLIN.md) was only measured on desktop GPUs, and its page left the cost on a handheld open. We ran it on an AYN Thor (Snapdragon 8 Gen 2: Adreno 740 GPU, Hexagon v73 NPU).

* **Full Merlin is too slow there.** One 720p → 1080p picture takes 16.10 ms in motion, almost a whole 60 fps frame. On Qualcomm's own driver its display shader does not compile at all.
* **Merlin's clock is cheap.** Put in front of the older R8 display it takes **3.44 ms**, 4.7 times less, and runs on both drivers. We call this combination `r8_merlin_clock`.
* **It keeps the clock, not the detail.** It recognises three skipped pictures at once, as Merlin does. Merlin's extra contrast comes from the display network, which this combination leaves out.

**`r8_merlin_clock` and the HDR check below are not in Zero 13 or the published Neuron+ source yet; the OpenGL `VK_EXT_multi_draw` fix is in the Neuron+ source on `main`, not in Zero 13.** This page records what the development code did on one device.

## GPU time by method

An offscreen replay of the compositor's effects chain, 1920 × 1080 output, no game running. Times are medians in milliseconds for one picture in the 1280 × 720 or 960 × 540 pan. *Turnip* is the open driver (a corrected DD-Turnip 1.9.0), *stock* is Qualcomm's. **Votes** are the clock's decisions on frames 18 to 25 of a pan that loses three pictures before frame 20. The right answer is 3 from frame 20 on.

| Method | Turnip 720p | Turnip 540p | Stock 720p | Votes, frames 18–25 |
|---|---:|---:|---:|---|
| `r8_spatial`, one picture at a time | 1.80 † | 1.29 † | 4.78 | none |
| `r8_jitter`, R8 clock and display | 3.60 † | 2.83 † | 7.57 | 0 0 **0 0** 3 3 3 3 |
| **`r8_merlin_clock`**, Merlin clock, R8 display | **3.44** | **2.89** † | **7.79** | 0 0 3 3 3 3 3 3 |
| `lark` | 10.05 | 3.97 | failed | 0 0 3 3 3 3 3 3 |
| `kestrel` | 14.94 | 5.34 | failed | 0 0 3 3 3 3 3 3 |
| `merlin_clock`, Merlin clock, Kestrel display | 14.98 | 5.35 | failed | 0 0 3 3 3 3 3 3 |
| `merlin_display`, Kestrel clock, Merlin display | 16.07 | 5.36 | failed | 0 0 3 3 3 3 3 3 |
| `merlin` | 16.10 | 5.36 | failed | 0 0 3 3 3 3 3 3 |

† The GPU clock read 615 MHz after these runs instead of its usual maximum of 692. Compare them with care: **`r8_merlin_clock` is not faster than `r8_jitter`.** At 692 MHz `r8_jitter` takes 3.22 ms (measured on the skip sequence), so Merlin's clock adds about **0.22 ms**. Stock gives the same difference, 7.57 → 7.79 ms. The clock rose from 615 to 692 MHz during the 3.44 ms run, whose separate passes match those at 692.

### Where the time goes

| Turnip, 720p, 692 MHz | Clock, passes 12 and 13 | Display, pass 16 |
|---|---:|---:|
| `r8_merlin_clock` | 0.26 ms | 1.36 ms |
| `lark` | 0.08 ms | 8.16 ms |
| `kestrel` | 0.22 ms | 12.91 ms |
| `merlin` | 0.26 ms | 14.03 ms |

The networks in the display pass run for every output pixel that moves. That is the whole difference. Two things soften it: on a picture that stands still `merlin` takes 6.57 ms, and from 540p it takes 5.36 ms in motion.

### The stock driver

Every Lark, Kestrel and Merlin build loses its display pass on stock. The chain goes on with 16 passes instead of 17. We kept the driver's log for `lark` and `merlin`: `vkCreateGraphicsPipelines` returns -13 for the display shader of arbitrary ratios. The JSON keeps those runs and marks them `invalid`. **Their 1.8 ms is the time of a chain without its display pass, not a fast result,** and their votes are wrong too. `r8_jitter` and `r8_merlin_clock` run all 17 passes without an error. We do not know yet which part of the shader the driver refuses.

The first start with an empty shader cache takes 1.9 s for `r8_jitter` and 3.3 s for `merlin` on Turnip, 1.5 and 3.3 s on stock.

### What the replay does not show

* **No picture scores for `r8_merlin_clock`.** We measured its time and its votes. In the desktop tests at 720p reverse the display network alone gives Merlin's whole result, and the clock alone gives Kestrel's. So expect R8's sharpness here.
* **One skip, one pan.** Merlin's 40 correct pairs out of 48 come from the [desktop suite](../../../comparison/reconstruction/README.md#merlin-native-trial). That suite has not been repeated with the R8 display or on this GPU.

## GPU and NPU at the same time

ZeroSR runs on the GPU while [Neuron+](https://github.com/daniel-h-0/zerofg-neuron-plus) makes the frames between on the NPU. Both use the same memory, so each could slow the other. We ran them together: a development build of Neuron+ (`cove_anchor`, 1080p) against three GPU loads. All 5,520 generated results matched their references.

| Neuron+ at 1080p, mean (late / all) | GPU idle | `r8_merlin_clock` in a loop | `merlin` in a loop, GPU about 97% busy |
|---|---:|---:|---:|
| 60 fps × 2 | 13.02 ms (1 / 192) | 12.97 ms (1 / 192) | 12.83 ms (0 / 192) |
| 40 fps × 3 | 14.49 ms (0 / 128) | 14.38 ms (0 / 128) | 14.29 ms (0 / 128) |
| 30 fps × 4 | 16.81 ms (0 / 96) | 16.74 ms (0 / 96) | 16.62 ms (0 / 96) |

**A busy GPU did not slow the NPU.** It ran 0.14 to 0.20 ms faster in the clips at 30 fps and above. A higher memory clock under load would explain that, but we did not record memory clocks, and the three loads always ran in the same order.

In the other direction `r8_spatial` stayed at 1.80 ms with Neuron+ running, both at 615 MHz. `r8_merlin_clock` took 3.47 ms at 692 MHz. Its partner run without Neuron+ was at 615 MHz (3.83 ms), so the pair gives no clean difference. Against the two other readings near 692 MHz, 3.42 ms (moving pictures only) and 3.44 ms, the cost is **about 0.03 to 0.05 ms**. That is too small to separate from the spread between runs.

These are synthetic loads with no game.

## Live in Skyrim

DroidDeck 0.9.2 (`922b6a9c`) with a development compositor, one outdoor save, 1280 × 720 → 1920 × 1080. Each row is one short run. *Clock* is the share of pictures on which the history was in use.

| Display driver | Frame rate | ZeroSR | Clock | Shown | GPU | NPU mean (max) |
|---|---|---|---:|---:|---:|---:|
| Turnip | 40 × 3 | `r8_spatial` | none | 120.0 fps | 86% at 692 MHz | 8.58 ms (9.82) |
| Turnip | 40 × 3 | `r8_merlin_clock` | 100% | 120.0 fps | 95% at 692 MHz | 5.14 ms (9.91) |
| Turnip | 30 × 4 | `r8_merlin_clock` | 100% | 120.0 fps | 78% at 608 MHz | 5.63 ms (10.60) |
| Stock | 30 × 4 | `r8_merlin_clock` | 100% | 119.0 fps | 87% at 692 MHz | 5.75 ms (11.49) |

* **40 × 3 fits, with little to spare.** The game alone needs about 20.3 of its 25 ms on the GPU. At 30 × 4 there is room.
* **Stock was not tried at 40 × 3.** Its upscaling takes more than twice as long, so the Turnip row says nothing about it.
* **The NPU took 40% less time with the history on,** 8.58 → 5.14 ms on average. The likely reason is that the history removes the jitter's small shifts before Neuron+ searches for motion. This is one run of each, the scene was not replayed exactly, and the slowest frame did not get faster. Treat it as something to test again.
* **One setup hung.** With the stock display driver and an unpatched Turnip 2.0.0 inside the game's container the GPU hung, even before frame generation was on. That points to the drivers. Until it is settled, this pairing is not for normal play.

"Clock 100%" means that the labels were accepted. It is no judgement of the picture.

## Which draws the jitter reaches

The [jitter layer](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/measurements/JITTER_REACH.md) shifts what a game draws by a part of a pixel. The December table was mostly title screens. This one is play, except where noted, with DroidDeck 0.9.2 and DD-Turnip 2.0.0, about nine seconds with the shift on and nine with it off.

| Game | Drawn with | Draws shifted | fps, on / off |
|---|---|---:|---:|
| SPRAWL | DXVK | 58.4% | 43.60 / 43.68 |
| Thymesia, scene behind the start prompt | vkd3d, Direct3D 12 | 58.6% | 33.52 / 33.56 |
| System Shock Remake | DXVK | 48.8% | 35.80 / 35.88 |
| Skyrim Special Edition | DXVK | 69.8% | 40.00 / 39.98, at the 40 fps limit |
| Queen's Domain, title screen | DXVK | 25.4% | 40.00 / 39.98, at the 40 fps limit |
| Ion Fury, before the fix | OpenGL through Zink | **0%** | 40.0, at the 40 fps limit |
| Ion Fury, after the fix | OpenGL through Zink | **100%**, 57,128 of 57,128 | 40.0, at the 40 fps limit |

* **The shift costs next to nothing.** In the three games that filled the GPU the difference is at most 0.08 fps, from one pair of windows each. In System Shock and Skyrim 1 to 2% of the draws in the *off* window were still shifted from the change-over.
* **More is not always better.** Shadow maps and text should stay where they are. At 100% nothing in Ion Fury is left out, so its text and status bar would move too. Thymesia has its own TAA, and in December its finished picture did not follow the shift.

### Why Ion Fury dropped to zero

In December it reached 100%. The newer Turnip offers `VK_EXT_multi_draw`, and Zink then draws with `vkCmdDrawMultiEXT` and `vkCmdDrawMultiIndexedEXT`. The layer did not watch these two calls, so it saw passes without a single draw. It now prepares each batch once and hands the original list on unchanged. Any OpenGL game on such a driver is affected until a build with the fix is out.

## NPU upscaling

The spatial networks can also run on the NPU's tensor unit (HTP). These are means from the self-check of the installed package, **a handful of frames each**, so they show that the path works and its rough cost. The [December series](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/measurements/HTP.md) has 120 samples per size.

| Network | Input → 1920 × 1080 | HTP mean | December median |
|---|---|---:|---:|
| Stock (`ZeroSR15`) | 1280 × 720 | 0.99 to 1.09 ms in three sessions | 0.95 ms |
| Grid Lite features | 1440 × 810 | 2.01 ms | 2.02 ms |
| Shared knots, any ratio | 1365 × 767 | 2.23 ms | not measured |
| Stock, with Neuron+ on the same NPU | 1280 × 720 | 1.30 to 1.35 ms | 1.32 ms, in another test |

In the last row Neuron+ took another 5.1 ms or so for its frame. HTP time is the network alone. Copies, the GPU part and the display come on top.

## HDR and 10-bit pictures

Reading the code showed two gaps. Neither was tried with an HDR game.

1. **The networks know only 8-bit SDR.** They were trained on it, and the shaders have no step for PQ brightness or BT.2020 colours. In the development compositor an HDR picture could still reach them. The new standalone GPU library accepts only SDR in `VK_FORMAT_R8G8B8A8_UNORM`, returns every other picture untouched and starts its history again. That is strict: it also turns away 10-bit SDR, the swapchain format of SPRAWL, Thymesia and System Shock in the table above.
2. **The debug recorder assumes four bytes per pixel.** [`jsr_dump_buffers_ensure` and `jsr_record_dump`](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/2a5b5c460c86a871d2de82557eecde1dde7d6aea/integration/droiddeck-dev/zerosr/compositor/jitter_sr_hook.h#L1814-L1834) size their buffers that way. A 16-bit float picture has eight, so copying one would run past the end. This concerns only people who switch frame dumps on. **Do not record dumps of HDR or FP16 pictures** with the published source.

## About these numbers

* One device, two days. The GPU replay, the shared load and the table of games ended without a new GPU fault. The hang above is from the live runs.
* The replay ran on DD-Turnip 1.9.0, the games themselves on 2.0.0.
* [measurements.json](measurements.json) has every replay run with its clock speeds, the 95th percentiles and the raw draw counts. It is condensed from the lab records, whose SHA-256 are listed at its top. The recordings, drivers, vendor libraries and development builds are not in the repository, so these runs cannot be repeated from here alone.

Still open: picture scores for `r8_merlin_clock`, the full skip suite on this GPU, stock at 40 × 3, and power use.
