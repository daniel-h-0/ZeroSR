# OpenMW reconstruction quality

[**Merlin and jitter on a handheld GPU**](thor/README.md), 1–2 January 2027. Measured in replays and games on the device, not on the OpenMW crops below.

[87 game cases with Grid](rc1/README.md) · [Historical image gallery](../gallery.md) · [Thor shared-motion replay](../../vulkan/SHARED_HISTORY.md#thor-diagonal-coverage-replay-20-december-2026)

[**Grid and Grid Lite**](grid/README.md) · [Interactive comparison](https://github.com/daniel-h-0/ZeroSR/releases/download/grid-v1/ZeroSR-Grid.html) · [Vulkan replay kit](../../tools/grid/README.md)

Inspect the lower compass over moving scenery on HUD and Strider. Switch to Dive and Squall for background detail. Each sequence includes the native 1080p render and a separate 4K reference reduced to 1080p.

[**Arena 0.11.0 compass motion**](compass/README.md) · [Compare the two shaders offline](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Compass.html) · [Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Tools-Windows-x64.zip)

[**Moving text and exposed background**](lettering/README.md) · [Download the text viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/lettering-v1/ZeroSR-Lettering.html) · [Recompute the scores](../../tools/diagnostics/LETTERING.md)

[**Arena 0.10.0 fine lines**](steering/README.md) · [Arena 0.9.0 color correction](color/README.md) · [Arena 0.8.0 short histories](history/README.md) · [Download the line comparison](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.10.0/ZeroSR-Lines.html) · [Arena 0.7.0 fast camera turns](camera/README.md)

[Gale foliage comparison](gale/README.md) shows frames 6–8 with independent and shared motion. [Background recovery](../../tools/diagnostics/OCCLUSION.md) measures errors after moving objects disappear.

## Arena 0.6.0 and earlier

[ZeroSR](../../README.md) · **[Download the 0.6.0 comparison](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.6.0/ZeroSR-Lines.html)** · [Measurements and stream hashes](measurements.json)

[Arena 0.6.0](#lines-4-at-entering-edges) · [0.5.0 models](#stock-and-sintel) · [Lines 4 results](#lines-4-results) · [Original crop comparisons](#openmw-crops) · [Fast rotations](#fast-camera-rotations)

Each comparison covers a 192 × 96 crop from an OpenMW render of *Morrowind*. The reference averages 2 × 2 blocks of an independent 3840 × 2160 render in display RGB. Scores under the crops give mean absolute RGB error on a 0–255 scale. Lower is better. Coordinates are relative to the upper left. Frame numbers start at zero.

The offline viewer includes the previous and next frames for each crop. Open the downloaded file in a browser or use [index.html](index.html) with the PNGs in this directory.

## Lines 4 at entering edges

[Download the comparison](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.6.0/ZeroSR-Lines.html) and start with **0.5 vs 0.6 · stock**. The first two scenes show different parts of the same turn. Use the frame buttons to inspect each location over time. Choose **0.5 vs 0.6 · Sintel** to repeat the comparison with the other spatial model.

### Railing edges

Jetty-720 · frame 9 · (36, 428). The outer edges of the posts are cleaner in 0.6.0. Fine texture is still missing from the timber.

0.5.0 · 3.8867 | 0.6.0 · 3.5489 | Reference
:---:|:---:|:---:
<img src="jetty-win-9-lines4.png" width="300" alt="Railing edges, Arena 0.5.0"> | <img src="jetty-win-9-lines4-060.png" width="300" alt="Railing edges, Arena 0.6.0"> | <img src="jetty-win-9-truth.png" width="300" alt="Railing edges, reduced 4K render">

### Diagonal beam

Jetty-720 · frame 19 · (4, 548). The absolute error increased here. Compare the soft edge of the beam with the sharp edge in the reference. The error on the full clip fell.

0.5.0 · 1.9852 | 0.6.0 · 2.1003 | Reference
:---:|:---:|:---:
<img src="jetty-loss-19-lines4.png" width="300" alt="Diagonal beam, Arena 0.5.0"> | <img src="jetty-loss-19-lines4-060.png" width="300" alt="Diagonal beam, Arena 0.6.0"> | <img src="jetty-loss-19-truth.png" width="300" alt="Diagonal beam, reduced 4K render">

### Wall texture

Gust-540 · frame 10 · (44, 508). The horizontal joint in the wall is better defined. The missing stone texture accounts for some of the remaining difference.

0.5.0 · 4.9888 | 0.6.0 · 4.6027 | Reference
:---:|:---:|:---:
<img src="gust-win-10-lines4.png" width="300" alt="Wall texture, Arena 0.5.0"> | <img src="gust-win-10-lines4-060.png" width="300" alt="Wall texture, Arena 0.6.0"> | <img src="gust-win-10-truth.png" width="300" alt="Wall texture, reduced 4K render">

### Measurement method

The three examples above show the largest drop in mean absolute RGB error on Gust and Jetty, and the largest increase on Jetty. We searched 192 × 96 windows on a four-pixel grid, excluding the four-pixel border. The search covered frames 5–22 so that each selection had a previous and a following frame. The other six locations keep their earlier coordinates. The crops illustrate local changes. They are unsuitable for estimating the average gain.

On a Windows desktop with an RTX 5080, we replayed the same 24 frames through **both released D3D11 executables** with independent motion and Detail off. The first four frames warm up the history. Pool squared RGB errors on the remaining 20 frames, excluding four pixels at each edge, and convert to PSNR in dB. Higher values are better. The first four columns use reduced 4K as the reference. The final column measures the stock change against a separate native 1080p render.

| Route | Stock 0.5 → 0.6 | Δ dB | Sintel 0.5 → 0.6 | Δ dB | Native Δ dB |
|---|---:|---:|---:|---:|---:|
| Gust-540 | 37.1022 → 37.1693 | +0.0672 | 37.1891 → 37.2480 | +0.0589 | +0.0470 |
| Rush-540 | 41.9266 → 41.9281 | +0.0015 | 42.0086 → 42.0045 | -0.0040 | +0.0042 |
| Skiff-720 | 40.6135 → 40.6250 | +0.0115 | 40.6837 → 40.6935 | +0.0098 | +0.0075 |
| Thicket-720 | 41.3706 → 41.3746 | +0.0039 | 41.4520 → 41.4557 | +0.0037 | +0.0055 |
| Jetty-720 | 41.2463 → 41.3202 | +0.0739 | 41.3112 → 41.3738 | +0.0626 | +0.0464 |

Stock improved against reduced 4K on all five clips. Rush gained very little with stock and regressed with Sintel. Each row represents one camera path in a paused world. These tests do not measure handheld timing or predict how well the change will handle a moving character.

The [JSON](measurements.json) records the hashes, error sums and crop coordinates. The first four entries in each crop come from Arena 0.5.0 in the order Lines 2, Lines 3, Lines 4 stock and Lines 4 Sintel. The next two come from Lines 4 stock and Sintel in 0.6.0. The last file is the reference. [Motion diagnostics](../../tools/diagnostics/HISTORY.md#short-histories-in-arena-060) cover the separate Neuron+ integration.

## Stock and Sintel

**F6** in [Arena 0.5.0](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.5.0) changes only the spatial model between the two sides. Both use Lines 4, independent motion and Detail off. The [Sintel models](../../networks/SINTEL.md) learn a correction to the current frame from luma patches. The temporal stage then sees a different starting image in each history.

The release executable reproduced all five stock Lines 4 streams from 0.4.0 byte for byte on an RTX 5080 using D3D11. The Sintel models increased the full-frame score on each clip against both references. Changes are small. The crops show where the average misses a local loss.

| Route and input | Stock vs reduced 4K | Sintel vs reduced 4K | Change | Stock vs native | Sintel vs native |
|---|---:|---:|---:|---:|---:|
| Gust-540 | 37.102 | 37.189 | +0.087 | 35.301 | 35.352 |
| Rush-540 | 41.927 | 42.009 | +0.082 | 41.459 | 41.529 |
| Skiff-720 | 40.613 | 40.684 | +0.070 | 37.219 | 37.273 |
| Thicket-720 | 41.371 | 41.452 | +0.081 | 41.421 | 41.519 |
| Jetty-720 | 41.246 | 41.311 | +0.065 | 37.585 | 37.637 |

Values are RGB PSNR in dB, higher is better. Each clip has 24 frames. Skip the first four frames and four pixels at each edge, then pool squared RGB errors before converting to dB. The native reference is a separate 1080p render. The [measurements](measurements.json) include the executable, model and stream hashes and the error sums for both references.

### Selected crops

In the 0.5.0 stock vs Sintel comparison, mean absolute RGB error decreased in 11 of the 18 original crops and increased in seven. The Jetty rail improved in all three frames. Skiff and Gust regressed in all three. Switch between frames in the viewer to check whether a change persists.

| Crop | Stock | Sintel | Reduced 4K |
|---|---|---|---|
| Jetty · frame 7 | ![Jetty stock](jetty-lines4.png) 3.9038 | ![Jetty Sintel](jetty-sintel.png) 3.8334 | ![Jetty reference](jetty-truth.png) |
| Skiff · frame 11 | ![Skiff stock](skiff-lines4.png) 3.1092 | ![Skiff Sintel](skiff-sintel.png) 3.1967 | ![Skiff reference](skiff-truth.png) |

The [model report](../../networks/SINTEL.md#evidence-and-failure-cases) covers a wider set of scenes, including moving letters, cuts and multisampled input. The 540p model reduced median GPU time in a separate desktop Vulkan test. The 720p difference fell within run variation. Neither comparison measures handheld performance.

## Lines 4 results

The Lines 4 images come from the [Arena 0.4.0 Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.4.0), with independent motion and Detail off on an RTX 5080. The [earlier viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.3.0/ZeroSR-Lines.html) predates both the register optimization and the stroke filter.

The [0.4.0 viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.4.0/ZeroSR-Lines.html) switches between Lines 2 vs 3 and Lines 3 vs 4 without moving the selected frame. The same six crops and their neighboring frames are used for both pairs. Replaying the original inputs with the new Windows build reproduced all five Lines 3 stream hashes.

Each value links to the original 192 × 96 PNG. The scores are mean absolute RGB error in that crop, out of 255. Lower is better.

| Route, input height · frame | Lines 3 | Lines 4 | Reduced 4K |
|---|---:|---:|---|
| Gust-540 · 16 | [2.2607](gust-lines3.png) | [2.1426](gust-lines4.png) | [Reference](gust-truth.png) |
| Rush-540 · 7 | [1.2736](rush-lines3.png) | [1.2052](rush-lines4.png) | [Reference](rush-truth.png) |
| Skiff-720 · 11 | [3.3650](skiff-lines3.png) | [3.1092](skiff-lines4.png) | [Reference](skiff-truth.png) |
| Thicket-720 · 15 | [2.8605](thicket-lines3.png) | [3.2129](thicket-lines4.png) | [Reference](thicket-truth.png) |
| Jetty-720 · 7 | [4.2544](jetty-lines3.png) | [3.9038](jetty-lines4.png) | [Reference](jetty-truth.png) |
| Rush-540 · 9 | [2.0728](wood-lines3.png) | [2.0352](wood-lines4.png) | [Reference](wood-truth.png) |

Lines 4 reduced error in 14 of 18 crops compared with Lines 3. All three Jetty frames improved. All three Thicket frames got worse, as did frame 8 of the wood crop. We kept the positions from the Lines 2 vs 3 comparison. The sample is too small and too selective to estimate average game quality.

### Motion selection and color edges

1. When local motion differs from the camera estimate, [consensus](../../shaders/history.hlsl) favors one of the two vectors. A vector between them can land on a third surface.
2. [Reconstruction](../../shaders/recurrent.hlsl) checks the variance within each earlier 2 × 2 footprint for evidence of a thin line. It also checks the current screen-space edge map at the previous sample positions to reduce HUD copies. Both steps affect history.
3. The display pass estimates color coverage in a 5 × 5 neighborhood where luma alone provides little contrast. This correction stays out of the next frame’s history.
4. A [learned filter](../../shaders/stroke_weights.hlsl) uses those same 25 brightness samples to adjust narrow strokes before display. It makes no change to saved history, the spatial model, recurrent weights or the 720p motion format.

### Thin lines and gaps

On the [12-case chart](../../tools/diagnostics/README.md#thin-lines-and-gaps), the share of weak line sections was 6.47% for Lines 3, 6.44% for the initial Lines 4 and 5.25% with the filter. These desktop development measurements used independent motion and Detail off.

| 540p OpenMW test | Initial Lines 4 | Lines 4 with filter |
|---|---:|---:|
| Jetty rigging below half contrast | 2.23% | 0.34% |
| Gust gaps below half contrast | 2.25% | 2.70% |

Gust’s rigging error fell from 4.77 to 4.24 luma levels while more gaps lost contrast. The filter can strengthen a rope and also make two neighboring ropes harder to distinguish. The Jetty test here uses a separate 540p render. The gallery uses 720p.

Across ten single-sample OpenMW development routes at 540p, the filter build differed from Lines 3 by −0.002 dB against reduced 4K and +0.070 dB against native 1080p. The average absolute error in frame-to-frame change fell from 2.392 to 2.368 levels. [Training and validation setup](../comparing-networks.md#thin-stroke-training-data)

### Initial Lines 4 measurements

The following color and full-frame results predate the learned stroke filter. On the [equal-brightness test](../../tools/diagnostics/README.md#color-boundaries), applying the new display correction alone to Lines 3 reduced the share of large errors from 3.78% to 1.49%.

#### Full-frame comparisons

The first three rows use OpenMW. The last three are procedural controls. Each change is the warm RGB PSNR difference in dB with independent motion and Detail off. Positive values favor Lines 4.

| Case | Input | Change from Lines 3 |
|---|---|---:|
| Jetty | 540p, single sample | +0.009 dB |
| Dive | 540p, single sample | +0.070 dB |
| Gust | 720p, MSAA | −0.004 dB |
| Wings | 720p, single sample | +0.233 dB |
| Banks | 720p, four samples | +0.206 dB |
| Terrace | 720p, four samples | −0.007 dB |

On an RTX 5080, 14 comparisons across Jetty, Skiff and Gust measured a maximum difference of 0.0040 dB between D3D11 and the compact Vulkan path across three controller precisions. The largest individual channel difference between packed and half controllers was 19 out of 255. These results cover desktop replay only.

In the Windows arena, press **P** to compare the two profiles. For a raw replay run these commands alongside `live.exe` with a fresh 720p folder containing `input.rgba`.

```powershell
.\live.exe --sr-lab .\clip 720 lines3 ZeroSR15.z15
.\live.exe --sr-lab .\clip 720 lines4 ZeroSR15.z15
```

For 540p use `540` and `ZeroSR20.z20`. The 720p `lines4-bridge` profile requires [matching pair records](../../vulkan/README.md#optional-zerofg-motion).

## OpenMW crops

Lines 3 reduces the gaps in the Ebonheart rigging and the duplicate outline around the Balmora crosshair. It also introduces bright specks in shadow and distorts part of the rail at the left edge of the Jetty frame.

### Rope separation

**Ebonheart · ropes** · Gust · 540p → 1080p · frame 16 · (788, 368)

Lines 2 leaves dark specks between the two ropes. Lines 3 preserves more of the gap. Both versions lose fine branches on the left.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="gust-lines2.png" alt="Ebonheart · ropes, Lines 2"> | <img width="288" src="gust-lines3.png" alt="Ebonheart · ropes, Lines 3"> | <img width="288" src="gust-truth.png" alt="Ebonheart · ropes, Reference">
3.13 | 2.26 | target

### Crosshair ghosting

**Balmora · crosshair** · Rush · 540p → 1080p · frame 7 · (860, 484)

Lines 3 removes the faint duplicate outline to the left of the crosshair. A few bright pixels remain along the wall.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="rush-lines2.png" alt="Balmora · crosshair, Lines 2"> | <img width="288" src="rush-lines3.png" alt="Balmora · crosshair, Lines 3"> | <img width="288" src="rush-truth.png" alt="Balmora · crosshair, Reference">
1.72 | 1.27 | target

### Rail alignment

**Dagon Fel · deck** · Skiff · 720p → 1080p · frame 11 · (136, 424)

Lines 3 straightens the lower rail at the middle post. The top of the post remains softer than the reference.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="skiff-lines2.png" alt="Dagon Fel · deck, Lines 2"> | <img width="288" src="skiff-lines3.png" alt="Dagon Fel · deck, Lines 3"> | <img width="288" src="skiff-truth.png" alt="Dagon Fel · deck, Reference">
3.79 | 3.37 | target

### Foliage detail

**Suran · leaves** · Thicket · 720p → 1080p · frame 15 · (680, 400)

Both versions lose fine branches against the sky, even though Lines 3 reduces the average error in this crop.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="thicket-lines2.png" alt="Suran · leaves, Lines 2"> | <img width="288" src="thicket-lines3.png" alt="Suran · leaves, Lines 3"> | <img width="288" src="thicket-truth.png" alt="Suran · leaves, Reference">
3.19 | 2.86 | target

### Rail distortion at the frame edge

**Dagon Fel · edge** · Jetty · 720p → 1080p · frame 7 · (4, 420)

Lines 3 introduces a notch and uneven thickness at the left end of the lower rail. Error increases in this crop despite lower error across the route.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="jetty-lines2.png" alt="Dagon Fel · edge, Lines 2"> | <img width="288" src="jetty-lines3.png" alt="Dagon Fel · edge, Lines 3"> | <img width="288" src="jetty-truth.png" alt="Dagon Fel · edge, Reference">
3.86 | 4.25 | target

### Bright specks in shadow

**Balmora · wood** · Rush · 540p → 1080p · frame 9 · (1584, 892)

Lines 3 adds bright specks to the dark wood below the trim, just left of the gold border.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="wood-lines2.png" alt="Balmora · wood, Lines 2"> | <img width="288" src="wood-lines3.png" alt="Balmora · wood, Lines 3"> | <img width="288" src="wood-truth.png" alt="Balmora · wood, Reference">
1.80 | 2.07 | target

## Motion estimation and reconstruction

A nearby rail can move faster across the image than the background. Relying on the camera fit alone can bend the rail. Giving noisy local estimates too much weight can break it into segments.

On Skiff at 720p, replacing the Lines 2 filter alone reduced PSNR by 0.093 dB. Replacing both the filter and the motion estimator increased PSNR by 0.557 dB relative to Lines 2.

1. [Camera fit](../../shaders/recurrent_camera.hlsl). A weak fit triggers four additional alignment steps at 1,024 sites. A reliable rotation estimate or a pure roll can skip this step.
2. [Local motion](../../shaders/history.hlsl). ZeroSR subtracts the camera displacement and groups the 1,024 sites into 64 regions. Random errors tend to cancel within each region. Consistent residual motion increases the weight of the local estimate.
3. [Color reconstruction](../../shaders/recurrent.hlsl). With full history, the network uses four samples from each of four real frames. It processes 84 features in groups of four through hidden layers of 32, 24 and 12 units. The four outputs set a brightness estimate, its strength and the fractions of previous brightness and color to retain. A local fit recovers color. Cuts, repeated frames, flat areas and screen-fixed graphics have separate checks.
4. [History update](../../shaders/live.hlsl). Partial history limits the blend. ZeroSR stores the reconstruction before the optional Detail pass, so sharpening affects only the displayed frame.

The [fixed controller weights](../../shaders/recurrent_weights.hlsl) came from seven-step training on procedural data. The direct 1.5× and 2× models still make the initial image. The separate [external network experiments](../../comparison/RESULTS.md) test other spatial and recurrent models.

## OpenMW results

The table reports D3D11 replays at 1080p on an RTX 5080. Each sequence has 24 rendered poses. We discarded frames 0–3, pooled squared RGB error over the central 1912 × 1072 pixels, then converted to PSNR. Higher PSNR indicates a closer match. The last column repeats the change against a second, native 1080p render. All methods used independent motion and Detail off.

| Route and input | Lines | Lines 2 | Lines 3 | 3 − 2 vs reduced 4K | 3 − 2 vs native |
|---|---:|---:|---:|---:|---:|
| gust-540 | 36.495 | 36.503 | 37.087 | +0.584 | +0.417 |
| rush-540 | 41.782 | 41.749 | 41.876 | +0.126 | +0.161 |
| skiff-720 | 39.938 | 39.959 | 40.516 | +0.557 | +0.210 |
| thicket-720 | 41.143 | 41.296 | 41.464 | +0.168 | +0.178 |
| jetty-720 | 40.532 | 40.496 | 41.097 | +0.600 | +0.236 |

Crop selection used a four-pixel grid of 192 × 96 windows inside the scored region. The examples show the largest increases and decreases in squared error on the five routes. Crop labels report absolute error, which gives less weight to outliers.

### Original 35 runs

Lines 3 improved PSNR in 32 of 35 runs. Giving each run equal weight yields +0.220 dB against reduced 4K and +0.141 dB against native. The worst change against reduced 4K was −0.069 dB. These runs revisit nine camera paths with different sampling and input resolutions. They informed development.

### Temporal stability on the original routes

Along the same estimated motion field, frame-to-frame change in signed brightness error improved by only 0.003 levels on average and worsened on 17 runs. On Gust at 540p the measured rope center jitter fell from 0.115 to 0.091 output pixels. On Jetty at 540p it rose from 0.122 to 0.173.

### Fast camera rotations

Five more OpenMW routes add 15 runs. Each row averages the 540p and 720p single-sample runs and a 720p MSAA run. The columns report RGB PSNR in dB. Higher is better. Lee and Heel use the same location with different camera roll.

| Route | Reduced 4K, Lines 2 | Reduced 4K, Lines 3 | Native 1080p, Lines 2 | Native 1080p, Lines 3 |
|---|---:|---:|---:|---:|
| Lee | 39.484 | 39.578 | 36.538 | 36.636 |
| Heel | 36.145 | 36.208 | 36.628 | 36.747 |
| Drum | 38.327 | 38.880 | 35.654 | 35.954 |
| Dive | 39.602 | 39.680 | 39.339 | 39.422 |
| Wheel | 37.499 | 37.952 | 35.076 | 35.397 |

Lines 3 improved PSNR on 14 of the 15 runs against each reference. In Heel frame 18 a flare changes the reduced 4K reference. Dropping that frame from scoring raises the mean gain on Heel from 0.063 to 0.174 dB against reduced 4K. The gain against native 1080p changes from 0.119 to 0.120 dB.

Across **all 50 runs**, Lines 3 gained **0.229 dB** over Lines 2 against reduced 4K (46 wins) and **0.154 dB** against native 1080p (45 wins). Each run has equal weight, so routes with more sampling settings contribute more. These are development results.

The temporal check follows camera rays between frames 3→4 and 22→23, inclusive. It excludes Dive because the HUD stays fixed. The table gives the change in signed luma error in 8-bit levels, averaged over 12 runs. Lower is better. The last column counts Lines 3 wins.

| Reference and selection | Coverage | FSRCNNX 16 | Spatial | Lines 2 | Lines 3 | Wins vs Lines 2 |
|---|---:|---:|---:|---:|---:|---:|
| Reduced 4K, consistent | 85.45% | .975 | .930 | .772 | .765 | 8/12 |
| Reduced 4K, edges | 1.91% | 10.239 | 8.748 | 5.348 | 4.680 | 12/12 |
| Native, consistent | 85.15% | .922 | .880 | .731 | .727 | 8/12 |
| Native, edges | 1.79% | 10.020 | 8.632 | 5.572 | 4.922 | 12/12 |

High-contrast edges account for less than 2% of the image. Lines 3 reduced their error in all 12 runs. The difference over the full set of reference-consistent pixels was much smaller. The [diagnostics](../../tools/diagnostics/README.md) separate camera motion, foreground motion and thin geometry.

### OpenArena results

Lines 3 had higher PSNR than both single-frame baselines against both references in all 36 OpenArena runs. The runs cover 12 short excerpts from a single demo with the overlay disabled, at several resolutions and sampling settings.

| Method | Reduced 4K, dB ↑ | Native, dB ↑ | Screen error change ↓ | Motion-aligned error change ↓ |
|---|---:|---:|---:|---:|
| Spatial ZeroSR | 37.272 | 36.198 | 2.491 | 1.768 |
| Lines 2 | 37.409 | 36.293 | 2.502 | 1.641 |
| Lines 3 | 37.581 | 36.456 | 2.427 | 1.673 |

The last two columns track changes in brightness error between frames. Keeping the screen coordinates fixed favors Lines 3. Following a moving object with one common motion field favors Lines 2.

### Perceptual scores

On all 18 OpenArena runs at 540p, CGVQM-2 ranked Lines 2 higher and CGVQM-5 ranked Lines 3 higher. At 720p both models ranked Lines 3 higher on all 18. These comparisons use the mean over patches. They measure model scores, with no human preference test.

| Set | Method | CGVQM-2 mean / worst | CGVQM-5 mean / worst |
|---|---|---:|---:|
| OpenArena 540p, 18 | FSRCNNX 16 | 87.60 / 77.70 | 76.82 / 62.52 |
| | Spatial | 87.66 / 77.78 | 79.53 / 66.95 |
| | Lines 2 | 88.71 / 79.94 | 79.27 / 65.93 |
| | Lines 3 | 88.27 / 78.94 | 80.30 / 67.88 |
| OpenArena 720p, 18 | FSRCNNX 16 | 93.50 / 87.45 | 88.39 / 79.08 |
| | Spatial | 93.46 / 87.28 | 89.70 / 81.24 |
| | Lines 2 | 93.43 / 87.64 | 88.83 / 79.71 |
| | Lines 3 | 93.72 / 87.81 | 90.16 / 81.66 |
| | Lines 3 Bridge, mode 62 | 93.71 / 87.80 | 90.16 / 81.64 |
| OpenMW subset, 8 | FSRCNNX 16 | 88.39 / 72.02 | 81.07 / 61.64 |
| | Spatial | 88.79 / 72.62 | 82.58 / 64.22 |
| | Lines 2 | 91.34 / 77.18 | 86.12 / 69.44 |
| | Lines 3 | 91.24 / 77.28 | 86.05 / 70.13 |

Each clip uses all 24 frames, including startup, against reduced 4K. Each entry averages the clip means and the clip minima across 16 patches of 480 × 270 pixels. Higher scores are better. The OpenMW subset covers Gust, Skiff, Jetty and Pine at 540p and 720p. Gust and Skiff use MSAA at 720p. Both models favored Lines 2 on five of those eight clips.

Evaluation used Intel revision `38d8467`, one unpadded window, SDR, float32 and TF32 disabled on an RTX 5080. The window size of 24 is independent of game frame rate.

## Replay commands

In the [arena](../../tools/arena/README.md), **E** compares Lines 2 and 3. Press **R** to switch input size, **F** to freeze and **Q** to blink. For repeatable input put 24 consecutive real frames in `clip/input.rgba`, top down and tightly packed. Run these commands beside `live.exe`.

```powershell
.\live.exe --sr-lab .\clip 720 lines2 ZeroSR15.z15
.\live.exe --sr-lab .\clip 720 lines3 ZeroSR15.z15
```

At 540p use `540` and `ZeroSR20.z20` instead. Each output is raw 1920 × 1080 RGBA8. Use a fresh directory. For comparable results, keep the same direct model, reset boundary and source sampling. The independent reference enters scoring only. Full game assets and recordings stay outside the repo.

The [Vulkan replay](../../vulkan/README.md) also accepts `lines3`. For shared 720p motion see [the pair adapter](../../vulkan/README.md#optional-zerofg-motion). Rebuild the standalone viewer from the repository root with `python docs/progress/pack.py ZeroSR-Lines.html`. The script embeds the original PNG files unchanged.

These are desktop replays of the offline reconstruction. No DroidDeck release runs it.

## Additional OpenMW camera paths

The capture plan at `7c4c97c7` adds six paths for testing turns with the world paused. These paths are separate from the five scored clips above. The table gives the pose at frame 12, the field of view setting in degrees and the subsequent motion in radians. For frame index `i` use `t = i − 12`, from −12 to 11. Add the listed yaw change to the initial yaw. Multiply pitch and roll rates by `t`. Roll is zero at frame 12.

| Route and location | Position | Yaw, pitch | FOV | Yaw change | Pitch rate | Roll rate |
|---|---|---:|---:|---:|---:|---:|
| Brake · Caldera | -12288, 20440, 1705 | -2.3, -0.09 | 62° | 0.007t + 0.0048t² | 0.004 | 0.035 |
| Gale · Fort Frostmoth | -176128, 143348, 1117 | -0.83, -0.05 | 67° | 0.088t | 0.006 | 0.0 |
| Cinder · Ghostgate | 20480, 36852, 1126 | 0.19, -0.04 | 74° | 0.072t | -0.008 | 0.064 |
| Vault · Vivec, Foreign Quarter Plaza | -1473, 97, 414 | 1.58, -0.14 | 55° | -0.012t − 0.0038t² | 0.0029 | -0.012 |
| Swoop · Gnisis | -77824, 94196, 1830 | 1.42, -0.12 | 68° | -0.09t | -0.002 | -0.027 |
| Squall · Sadrith Mora | 151555, 36829, 1368 | 0.01, -0.13 | 75° | 0.095t | 0.004 | 0.02 |

Brake and Vault reverse yaw during the roll. Swoop adds 2.75 × t to X in world units, so pure-rotation scoring does not apply. Squall leaves the HUD visible. Exclude it when measuring world motion. None of the paths exercise an animated foreground.

The [six-route replay](gale/README.md#six-openmw-routes) used OpenMW 0.52 RC2 and the capture timing at `9f787005`. Hold each pose for twelve render ticks. Request Cinder on tick 10 and the other five on tick 2, including the reference captures and 4× MSAA inputs. At tick 2, Cinder’s repeated final pose had matching camera logs but differed by over 11 RGB levels on average at every resolution. At tick 10 the repeats matched. The capture scripts and game files stay outside this repository.
