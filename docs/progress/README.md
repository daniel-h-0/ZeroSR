# Lines 3 in motion

[ZeroSR](../../README.md) · **[Download the offline comparison](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.2.0/ZeroSR-Compare.html)** · [Measurements and stream hashes](measurements.json)

Start with the ropes. Can you follow the sliver of sky all the way up? Then check the wall beside the crosshair and the edge of the wooden panel. A better average can hide an occasional bright pixel.

The six details below come from actual OpenMW renders of *Morrowind*. Each row shows the **same 192 × 96 output pixels**. The last image is a separate 3840 × 2160 render reduced to 1080p by averaging each 2 × 2 square in display RGB. The number beneath a crop is the average absolute channel error out of 255. Lower is closer. Coordinates start at the top left and frames start at zero.

Open the downloaded HTML in a browser to drag the divider or switch to the reference. The frame buttons step through the same patch one instant earlier and later. It carries the pictures inside it. With a checkout, [index.html](index.html) uses the adjacent PNGs. On phones that preview HTML as text, the table below works directly on GitHub.

### Two ropes against the sky

**Ebonheart · ropes** · Gust · 540p → 1080p · frame 16 · (788, 368)

Follow the light gap between the dark strands. Lines 2 leaves a dotted seam. Lines 3 keeps most of the gap open, but the distant tree at left is still missing fine branches.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="gust-lines2.png" alt="Ebonheart · ropes, Lines 2"> | <img width="288" src="gust-lines3.png" alt="Ebonheart · ropes, Lines 3"> | <img width="288" src="gust-truth.png" alt="Ebonheart · ropes, Reference">
3.13 | 2.26 | target

### A sight that stays put

**Balmora · crosshair** · Rush · 540p → 1080p · frame 7 · (860, 484)

Look just left of the crosshair. The faint second outline disappears. A few bright pixels still trace the wall where it meets the sky.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="rush-lines2.png" alt="Balmora · crosshair, Lines 2"> | <img width="288" src="rush-lines3.png" alt="Balmora · crosshair, Lines 3"> | <img width="288" src="rush-truth.png" alt="Balmora · crosshair, Reference">
1.72 | 1.27 | target

### The rail straightens

**Dagon Fel · deck** · Skiff · 720p → 1080p · frame 11 · (136, 424)

Follow the lower beam through the middle post. The new estimate takes out a kink. The top of the post stays softer than the reference.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="skiff-lines2.png" alt="Dagon Fel · deck, Lines 2"> | <img width="288" src="skiff-lines3.png" alt="Dagon Fel · deck, Lines 3"> | <img width="288" src="skiff-truth.png" alt="Dagon Fel · deck, Reference">
3.79 | 3.37 | target

### The gap that remains

**Suran · leaves** · Thicket · 720p → 1080p · frame 15 · (680, 400)

Look past the dark foreground leaves. Both versions blend much of the fine foliage into the sky. The route score improves more than the impression of sharpness here.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="thicket-lines2.png" alt="Suran · leaves, Lines 2"> | <img width="288" src="thicket-lines3.png" alt="Suran · leaves, Lines 3"> | <img width="288" src="thicket-truth.png" alt="Suran · leaves, Reference">
3.19 | 2.86 | target

### Where the rail gets worse

**Dagon Fel · edge** · Jetty · 720p → 1080p · frame 7 · (4, 420)

Check the left end of the lower beam against the sky. Lines 3 changes its thickness and leaves a notch. The score for this crop moves opposite to the route average.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="jetty-lines2.png" alt="Dagon Fel · edge, Lines 2"> | <img width="288" src="jetty-lines3.png" alt="Dagon Fel · edge, Lines 3"> | <img width="288" src="jetty-truth.png" alt="Dagon Fel · edge, Reference">
3.86 | 4.25 | target

### Bright flecks on the panel

**Balmora · wood** · Rush · 540p → 1080p · frame 9 · (1584, 892)

Look beneath the horizontal trim, beside the gold frame. The newer reconstruction catches bright specks in the shadow. Switch to the reference to see how dark the grain should be.

Lines 2 | Lines 3 | Reference
:---:|:---:|:---:
<img width="288" src="wood-lines2.png" alt="Balmora · wood, Lines 2"> | <img width="288" src="wood-lines3.png" alt="Balmora · wood, Lines 3"> | <img width="288" src="wood-truth.png" alt="Balmora · wood, Reference">
1.80 | 2.07 | target

## Why the motion change matters

A camera turn moves almost everything together. A nearby rail can cross the image faster than the background. Trust every local displacement and noise tears up the rail. Force the whole picture to follow the camera and the rail bends.

In the Skiff experiment, changing **only the filter** lost 0.093 dB against Lines 2 at 720p. Changing motion and the filter together gained 0.557 dB. The controller has to see the right samples before it can do anything useful with them.

1. [Fit the turn](../../recurrent_camera.hlsl). A weak candidate gets four more alignment steps at 1,024 sites. A good rotation or a pure roll can skip that extra work.
2. [Find a second surface](../../history.hlsl). Group the sites into 64 regions and subtract the camera displacement. Scattered guesses tend to cancel out. Nearby points that still move together give the local search more say.
3. [Reconstruct the color](../../recurrent.hlsl). At a pixel with enough history, take four samples from each of four real frames. Combine their positions, contrast, motion and agreement with the last reconstructed pixel. A small network reads 84 values in groups of four, with hidden widths 32, 24 and 12. Its four answers propose brightness, scale that correction and decide how much earlier brightness and color to retain. A local fit recovers color from the samples. Cuts, repeats, flat areas and screen-fixed graphics keep separate checks.
4. [Carry the result forward](../../live.hlsl). A partial history limits the blend. Detail is a display finish. Enabling it leaves the stored reconstruction unsharpened.

The [fixed controller weights](../../recurrent_weights.hlsl) came from seven-step training on procedural data. The direct 1.5× and 2× models still make the initial image. The separate [external network experiments](../../comparison/RESULTS.md) test other spatial and recurrent models.

## What the numbers say

These are fresh D3D11 replays at 1080p on an RTX 5080. Each sequence has 24 rendered poses. We discarded frames 0–3, pooled squared RGB error over the central 1912 × 1072 pixels, then converted to PSNR. **Higher is better here.** The last column repeats the change against a second, native 1080p render. All methods used independent motion and Detail off.

| Route and input | Lines | Lines 2 | Lines 3 | 3 − 2 vs reduced 4K | 3 − 2 vs native |
|---|---:|---:|---:|---:|---:|
| gust-540 | 36.495 | 36.503 | 37.087 | +0.584 | +0.417 |
| rush-540 | 41.782 | 41.749 | 41.876 | +0.126 | +0.161 |
| skiff-720 | 39.938 | 39.959 | 40.516 | +0.557 | +0.210 |
| thicket-720 | 41.143 | 41.296 | 41.464 | +0.168 | +0.178 |
| jetty-720 | 40.532 | 40.496 | 41.097 | +0.600 | +0.236 |

We picked these five routes to illustrate particular problems. For each we searched 192 × 96 windows on a four-pixel grid inside the scored region for the biggest decrease or increase in squared error. The pictures show extremes. The crop labels use absolute error so a single outlier has less influence.

**Across the wider development set**, 32 of 35 runs improved. Giving each run equal weight yields +0.220 dB against reduced 4K and +0.141 dB against native. The worst change against reduced 4K was −0.069 dB. These runs revisit nine camera paths with different sampling and input resolutions. They informed development.

**Temporal stability is less clear.** Along the same estimated motion field, frame-to-frame change in signed brightness error improved by only 0.003 levels on average and worsened on 17 runs. On Gust at 540p the measured rope center jitter fell from 0.115 to 0.091 output pixels. On Jetty at 540p it rose from 0.122 to 0.173. A still image misses this difference.

### Does this carry over to another game?

On **OpenArena**, Lines 3 beat both single-frame baselines on both references in all 36 runs. Those runs cover 12 short windows of one demo with the overlay off. Repeating resolutions and sampling settings gives useful controls, but limited variety.

| Method | Reduced 4K, dB ↑ | Native, dB ↑ | Screen error change ↓ | Motion-aligned error change ↓ |
|---|---:|---:|---:|---:|
| Spatial ZeroSR | 37.272 | 36.198 | 2.491 | 1.768 |
| Lines 2 | 37.409 | 36.293 | 2.502 | 1.641 |
| Lines 3 | 37.581 | 36.456 | 2.427 | 1.673 |

The last two columns track changes in brightness error between frames. Keeping the screen coordinates fixed favors Lines 3. Following a moving object with one common motion field favors Lines 2. This is a reason to inspect an edge in motion before choosing a default.

## Try another clip

In the [arena](../../tools/arena/README.md), **E** compares Lines 2 and 3. Press **R** to switch input size, **F** to freeze and **Q** to blink. For repeatable input put 24 consecutive real frames in `clip/input.rgba`, top down and tightly packed. Run these commands beside `live.exe`.

```powershell
.\live.exe --sr-lab .\clip 720 lines2 ZeroSR15.z15
.\live.exe --sr-lab .\clip 720 lines3 ZeroSR15.z15
```

At 540p use `540` and `ZeroSR20.z20` instead. Each output is raw 1920 × 1080 RGBA8. Use a fresh directory. For a fair run keep the same direct model, reset boundary and source sampling. The independent reference enters scoring only. Full game assets and recordings stay outside the repo.

The [Vulkan replay](../../vulkan/README.md) also accepts `lines3`. For shared 720p motion see [the pair adapter](../../vulkan/README.md#optional-zerofg-motion). Rebuild the standalone viewer from the repository root with `python docs/progress/pack.py ZeroSR-Compare.html`. The script embeds the original PNG files unchanged.

These pictures measure desktop reconstruction. A live combined pipeline still needs its own timing and image checks.
