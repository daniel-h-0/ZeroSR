# The offline reconstruction: inside the pipeline

> **This is the offline reconstruction ("Lines"), for recorded frames without jitter. No DroidDeck release runs it.** For the temporal stage on a device read [How ZeroSR adds up frames](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/TEMPORAL.md). This page explains the fixed 1080p runner, starting with the original Lines controller. For arbitrary input and output geometry see [Continuous Grid](../networks/CONTINUOUS.md). [Lines 3](progress/README.md#motion-estimation-and-reconstruction) changes the motion fit and uses a single recurrent filter.

[Reconstruction example](offline-reconstruction.md) · [Comparing new models](comparing-networks.md) · [Source and output hashes](streams.json) · [Run Vulkan](../vulkan/README.md)

For 720p input, `ZeroSR15.z15` selects the 1.5× spatial model. The profile `lines-checked+` combines Lines reconstruction, recorded motion (`-checked`) and the Detail pass (`+`). For 540p input, `ZeroSR20.z20` with `lines+` selects 2× scaling and estimates motion from the images.

![Diagram. The game frame feeds the spatial network and the motion search. The reconstruction joins the spatial estimate, samples of up to four game frames and the previous 1080p picture. The result is kept for the next frame, and separately finished for the display.](figures/pipeline.svg)

The diagram shows dependencies. In [GPU replay](../vulkan/engine.h#L192-L240), spatial work runs before motion. When another processor supplies the spatial result, the engine can estimate motion while it waits. Reconstruction needs both. The Windows arena uses [the same profile names](../tools/arena/profiles.h#L5-L16) and the same reconstruction shaders.

## Spatial correction

| | ZeroSR20 | ZeroSR15 |
|---|---:|---:|
| Input | 960 × 540 | 1280 × 720 |
| Scale to 1920 × 1080 | 2× | 1.5× |
| Grid of 2 × 2 input cells | 480 × 270 | 640 × 360 |
| Output pixels per cell | 4 × 4 | 3 × 3 |
| Learned coefficients | 12,096 | 11,088 |
| Convolution MACs per frame | 1.568 billion | 2.555 billion |

![Diagram. Four brightness values of a 2 × 2 block become four channels, go through six 3 × 3 convolutions and come out as a block of 3 × 3 or 4 × 4 corrections, which are added to the Catmull–Rom picture.](figures/network.svg)

**Pack.** [FoldY](../shaders/live.hlsl#L160-L167) computes luma as `0.2126 R + 0.7152 G + 0.0722 B` in encoded RGB and rounds to 8-bit precision. It packs each 2 × 2 in reading order into four channels. This keeps all four values. Averaging them would erase which corner was dark.

**Predict.** Both files have six 3 × 3 convolution layers. The first maps 4 channels to 16, four more keep 16, and the last emits 16 or 9 signed corrections. Hidden layers use ReLU. Each layer repeats the border and has no bias. Each first-layer filter sums to zero across its 36 coefficients within a small tolerance, so uniform luma produces essentially zero correction. Six overlapping kernels see up to 13 × 13 cells, or 26 × 26 input pixels. Adjacent cells share most of that context.

**Place.** For block side `S` and zero-based output position `(x,y)`, [directOutput](../shaders/live.hlsl#L200-L209) takes channel `(y % S) * S + (x % S)` from cell `(floor(x / S), floor(y / S))`. It adds that number to each channel of the Catmull–Rom RGB estimate and clamps. For 720p the nine positions land directly on the 1080p grid. No 1440p intermediate is required.

**Worked example.** At the [rope pixel](offline-reconstruction.md#rgb-values-at-two-adjacent-pixels) `(1080,584)`, `S = 4`, so the cell is `(270,146)` and the channel is 0. In coordinates where the first input pixel center is zero, the sampling location is `(539.75,291.75)`. In 8-bit units the [CPU reference](../networks/check.py#L40-L74) gives a cubic estimate of `(189.44,205.18,227.80)` and a learned delta of about `+2.85`. Rounded RGB is `(192,208,231)`, the value recorded from the Windows spatial pass. The large change to `(99,108,117)` comes later, with history.

The [model reader](../networks/model.h#L12-L48) checks the header, shape and coefficients. Multiplying the number of coefficients by the grid area gives the dense convolution counts above. They omit packing, RGB sampling, motion, reconstruction, memory traffic and presentation. A MAC is one multiply and accumulate. Counts alone cannot predict frame time.

[Grid and Grid Lite](../networks/GRID.md) keep eight channels at input resolution and apply the scale change in the last layer. Their RGB output feeds the same Lines 4 history. The [viewer](progress/grid/README.md) compares both variants with the stock core.

## Motion estimation

The motion vector points **from the current frame into the previous frame**, in low-resolution pixels. For normalized coordinates `uv` and input size `(W,H)`, sample the old frame at `uv + v / (W,H)`. A feature that moved right by three input pixels needs `v.x = -3`. Using output pixels here would move history by the wrong distance.

1. **Coarse search.** The [independent search](../vulkan/engine.h#L94-L120) builds six grayscale levels. Flow and median passes work from the coarsest back to half resolution. With checked motion the runner skips that search and starts from the recorded pair.
2. **Refine locally.** [HistoryRefine](../shaders/history.hlsl#L165-L200) estimates a vector every four input pixels in each direction. It compares brightness and gradients across a weighted 7 × 7 neighborhood. A clean match in featureless sky says little about the correct displacement, so the shader keeps a separate texture measurement.
3. **Fit the camera.** [Pivot](../shaders/history.hlsl#L257-L463) uses measurements distributed over a 32 × 32 grid to fit how a rotation would move the world. Pivot 2 tests how widely the supporting matches are spread and whether nearby deviations agree. A nearby surface can slide farther than a distant one.
4. **Motion consensus.** [HistoryConsensus](../shaders/history.hlsl#L588-L892) compares local motion to the camera fit and nearby estimates. During a turn, an independently moving object can keep a well-supported local vector. Misalignment and ambiguity reduce the influence of older color. In Lines 4, a sharp foreground can slide along the same axis as the camera at a different speed. The [scrolling test](progress/compass/README.md) checks when to trust that local shift.

### ZeroFG motion records

The [pair format](../shared_motion/motion_pair.h#L1-L33) carries one record per adjacent pair of **real** 1280 × 720 frames. A 32-byte header and 40 × 23 samples of 8 bytes make 7,392 bytes per pair. Grid centers are at `16 + 32i` and `16 + 32j`. Local and camera displacements use signed sixteenths of an input pixel. The header includes the pair index, flags and checksums of both inputs.

A reset record clears the history. On an ordinary pair ZeroSR still refines, fits its own camera, checks agreement and reconstructs. It never uses a generated intermediate as the next game frame. [Recorded replay](../vulkan/README.md#optional-zerofg-motion) tests that interface.

In shared Lines modes the shader checks for [newly revealed surfaces](../shaders/history.hlsl#L1968-L2026)
and estimates [diagonal coverage](../shaders/history.hlsl#L1281-L1291) from the current footprint.
The [Thor comparison](../vulkan/SHARED_HISTORY.md#thor-diagonal-coverage-replay-20-december-2026)
isolates the GPU cost of consuming records. Producer time, transport and display
need separate measurement.

## History buffers

| Stored state | Purpose |
|---|---|
| Four input RGB images | Keep actual observations on their original sample grids. |
| Three refined fields and trust records | Align adjacent frames and limit history where motion is unreliable. |
| Two 1080p buffers | Read the previous reconstruction while writing the current one. Alpha carries internal control information. |

The [engine](../vulkan/engine.h#L7-L48) tracks up to three previous frames. On frame zero or an explicit reset it seeds reconstruction with the spatial result. [HistoryCut](../shaders/history.hlsl#L1089-L1262) also measures pair agreement and large color changes. A low trust score can suppress old evidence even while the buffers still exist.

[historySample](../shaders/history.hlsl#L1420-L1463) reprojects the last 1080p result. [boundHistory](../shaders/history.hlsl#L1628-L1640) limits the effect of implausible old colors. Separately, [phasePatch](../shaders/history.hlsl#L1532-L1592) gathers local brightness samples and their fractional positions. To reach an older frame it samples the next motion field **at the position it just reached**. It stops when history runs out, trust fails or the new position leaves the image. This matters on turns, where motion changes across the screen.

## Learned reconstruction controls

[HistoryResolve](../shaders/history.hlsl#L1897-L2133) combines the current spatial RGB, a bounded difference from older RGB and a brightness correction. Local contrast, agreement, motion and sample positions help determine how much each contributes.

- **Resolve 2, Pivot and Pivot 2** use a [56 → 32 → 16 → 3 network](../shaders/matched_weights.hlsl). Its outputs control old color, a luma adjustment and a blend in approximate linear light. Pivot and Pivot 2 change the motion estimate used to obtain these inputs.
- **Lines** can bring in an [88 → 32 → 16 → 4 network](../shaders/line_weights.hlsl). It also sees prior color and camera cues, statistics of the real samples and [a thin stroke fit](../shaders/lines.hlsl#L75-L159). A fourth output lets old brightness influence the result without bringing along as much old color. The shader checks whether there is support along the stroke and [limits the adjustment](../shaders/lines.hlsl#L160-L187).
- **Lines 3 and Lines 4**, of which Lines 4 is the default, replace both networks by one [84 → 32 → 24 → 12 → 4 filter](../shaders/recurrent_weights.hlsl), and the older ones are compiled out. The drawing below shows what it sees.
- **Choosing between them (before Lines 3).** At a turn score of at least 0.66 the [selection code](../shaders/history.hlsl#L1713-L1733) checks local support. In a transition region it evaluates both controllers and blends their answers. The Lines network alone costs 3,392 MACs per evaluated site. Its feature calculations and sampling are additional work.
- **Screen-fixed color.** During trusted turns a [separate test](../shaders/history.hlsl#L1923-L1939) looks for quiet, saturated marks pinned to the screen. It can mix the spatial answer with bilinear RGB from this frame. The maximum mix is 82% at 540p and 52% at 720p. This heuristic can miss neutral text or mistake a scene feature for interface art.

![Diagram. From one output pixel the filter steps back along the motion through three earlier frames and reads four samples in each. 84 numbers go through layers of 32, 24 and 12. Four answers come out.](figures/history.svg)

**The recurrent filter.** [recurrentModel](../shaders/recurrent.hlsl#L53-L142) scales the brightness of up to 16 real samples, four from each frame, to their own range. It then measures them: averages under windows of different width, slopes and curves. With the sample positions, the current spatial picture, the motion measures and the previous 1080p picture that makes 84 numbers. The four answers correct the fitted brightness, scale it, and say how much of the previous picture's brightness and colour to keep. [recurrentPixel](../shaders/recurrent.hlsl#L224-L320) decides whether to ask it at all. It needs a trusted pair and enough earlier frames. In Lines 4 a shorter history can do on a well-fitted camera turn. Otherwise the pixel gets the spatial estimate, with a small and limited share of the previous picture.

**Lines 4 history clipping.** The learned projection reads the original previous color. A second path limits that color to the range of nearby samples before adding a fraction of the difference to the current frame. Lines 4 now [reads that neighborhood](../shaders/recurrent.hlsl#L257-L269) only when the second path can contribute. A short history can blend both paths, so it still needs the limit. [Output comparisons and timing](../vulkan/README.md#lines-4-history-clipping)

[Presentation](../shaders/history.hlsl#L2311-L2399) reads the saved reconstruction. Contour uses a 5 × 5 neighborhood to judge edge direction. Lines 4 reuses these samples in a [bounded luma adjustment](../shaders/history.hlsl#L2159-L2259). The [stroke filter](../matched/STROKES.md) blends directions near a tie and checks support on both sides of the center. It runs even with Detail off. Shared Lines can also [restore contrast on filtered pans](../vulkan/SHARED_HISTORY.md#default-contrast-on-a-filtered-pan) at the default setting. Adding `+` changes how much contrast the display pass restores. [The engine writes its output separately](../vulkan/engine.h#L208-L225), so that extra contrast never becomes evidence for the next frame.

The experimental [Hexagon path](../vulkan/README.md#android-and-hexagon) targets the spatial correction. Vulkan handles motion, history and display. A model that needs reprojected history before its first layer would change this scheduling opportunity. Measure the time waiting for motion and transferring data along with the network itself.

## Ebonheart replay procedure

The [reconstruction example](offline-reconstruction.md) used the [Windows arena v0.1.0](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.1.0) on an RTX 5080. Its `gust-540` input and the full `lines+` and `pivot2+` output streams matched [the recorded SHA-256 values](streams.json). The `spatial` entry in that manifest names an **FSRCNNX comparison**. The example uses **ZeroSR20** for every row, including spatial.

Store consecutive 960 × 540 frames as tightly packed, top-down RGBA8 in `clip\input.rgba`. From the extracted arena directory run the following. Use fresh output folders. Each 1080p output frame needs 8,294,400 bytes per method.

```powershell
.\live.exe --sr-lab .\clip 540 spatial ZeroSR20.z20
.\live.exe --sr-lab .\clip 540 lines ZeroSR20.z20
.\live.exe --sr-lab .\clip 540 lines+ ZeroSR20.z20
.\live.exe --sr-lab .\clip 540 pivot2+ ZeroSR20.z20
```

For the history test, use the same endpoint in every run. Put the final 1, 2, 3 and 4 inputs through that endpoint in four new folders, in order. Run `lines` on each and compare their last frames with the same frame from uninterrupted playback. Full recordings stay outside this repository.

The Ebonheart example uses frame 21 of a 24-frame stream, indexed from zero. The source crop starts at `(501,283)` and measures 80 × 28. The output crop starts at `(1002,566)` and measures 160 × 56. Compute `sqrt(mean((output - reference)²))` over every RGB channel in that rectangle using floating-point subtraction and [the reduced 4K target](figures/rope-ref.png). Ignore alpha. You can check the published crops directly without the source recording.
