# Lines 2 and Lines 3 reconstruction quality

[ZeroSR](../../README.md) · **[Download the offline comparison](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.2.0/ZeroSR-Lines.html)** · [Measurements and stream hashes](measurements.json)

Lines 3 reduces the gaps in the Ebonheart rigging and the duplicate outline around the Balmora crosshair. It also introduces bright specks in shadow and distorts part of the rail at the left edge of the Jetty frame.

Each comparison covers a 192 × 96 crop from an OpenMW render of *Morrowind*. The reference averages 2 × 2 blocks of an independent 3840 × 2160 render in display RGB. Scores under the crops give mean absolute RGB error on a 0–255 scale. Lower is better. Coordinates are relative to the upper left. Frame numbers start at zero.

The offline viewer includes the previous and next frames for each crop. Open the downloaded file in a browser or use [index.html](index.html) with the PNGs in this directory.

## OpenMW crops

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

1. [Camera fit](../../recurrent_camera.hlsl). A weak fit triggers four additional alignment steps at 1,024 sites. A reliable rotation estimate or a pure roll can skip this step.
2. [Local motion](../../history.hlsl). ZeroSR subtracts the camera displacement and groups the 1,024 sites into 64 regions. Random errors tend to cancel within each region. Consistent residual motion increases the weight of the local estimate.
3. [Color reconstruction](../../recurrent.hlsl). With full history, the network uses four samples from each of four real frames. It processes 84 features in groups of four through hidden layers of 32, 24 and 12 units. The four outputs set a brightness estimate, its strength and the fractions of previous brightness and color to retain. A local fit recovers color. Cuts, repeated frames, flat areas and screen-fixed graphics have separate checks.
4. [History update](../../live.hlsl). Partial history limits the blend. ZeroSR stores the reconstruction before the optional Detail pass, so sharpening affects only the displayed frame.

The [fixed controller weights](../../recurrent_weights.hlsl) came from seven-step training on procedural data. The direct 1.5× and 2× models still make the initial image. The separate [external network experiments](../../comparison/RESULTS.md) test other spatial and recurrent models.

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

### Full development set

Lines 3 improved PSNR in 32 of 35 runs. Giving each run equal weight yields +0.220 dB against reduced 4K and +0.141 dB against native. The worst change against reduced 4K was −0.069 dB. These runs revisit nine camera paths with different sampling and input resolutions. They informed development.

### Temporal stability

Along the same estimated motion field, frame-to-frame change in signed brightness error improved by only 0.003 levels on average and worsened on 17 runs. On Gust at 540p the measured rope center jitter fell from 0.115 to 0.091 output pixels. On Jetty at 540p it rose from 0.122 to 0.173.

### OpenArena results

Lines 3 had higher PSNR than both single-frame baselines against both references in all 36 OpenArena runs. The runs cover 12 short excerpts from a single demo with the overlay disabled, at several resolutions and sampling settings.

| Method | Reduced 4K, dB ↑ | Native, dB ↑ | Screen error change ↓ | Motion-aligned error change ↓ |
|---|---:|---:|---:|---:|
| Spatial ZeroSR | 37.272 | 36.198 | 2.491 | 1.768 |
| Lines 2 | 37.409 | 36.293 | 2.502 | 1.641 |
| Lines 3 | 37.581 | 36.456 | 2.427 | 1.673 |

The last two columns track changes in brightness error between frames. Keeping the screen coordinates fixed favors Lines 3. Following a moving object with one common motion field favors Lines 2.

## Replay commands

In the [arena](../../tools/arena/README.md), **E** compares Lines 2 and 3. Press **R** to switch input size, **F** to freeze and **Q** to blink. For repeatable input put 24 consecutive real frames in `clip/input.rgba`, top down and tightly packed. Run these commands beside `live.exe`.

```powershell
.\live.exe --sr-lab .\clip 720 lines2 ZeroSR15.z15
.\live.exe --sr-lab .\clip 720 lines3 ZeroSR15.z15
```

At 540p use `540` and `ZeroSR20.z20` instead. Each output is raw 1920 × 1080 RGBA8. Use a fresh directory. For comparable results, keep the same direct model, reset boundary and source sampling. The independent reference enters scoring only. Full game assets and recordings stay outside the repo.

The [Vulkan replay](../../vulkan/README.md) also accepts `lines3`. For shared 720p motion see [the pair adapter](../../vulkan/README.md#optional-zerofg-motion). Rebuild the standalone viewer from the repository root with `python docs/progress/pack.py ZeroSR-Lines.html`. The script embeds the original PNG files unchanged.

The measurements cover desktop replay only. Live integration with ZeroFG still needs timing and image quality tests.
