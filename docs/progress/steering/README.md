# Lines 4 stroke direction in Arena 0.10.0

[Compare 30 crops offline](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.10.0/ZeroSR-Lines.html) · [Windows build](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.10.0) · [Filter and training](../../../matched/STROKES.md) · [Scores, RGB values and hashes](measurements.json)

The previous filter sometimes switched its choice of foreground or direction after a one-level change in a neighbor. The new filter blends directions and handles a bright line and its dark inverse with the same weights. It changes only what gets displayed.

## Gale foliage

Frame 8, 720p with 4× MSAA. At (951, 394) the green channel moved from 157 to 110, closer to 98. The mean absolute RGB error in the surrounding 192 × 96 pixels rose from 11.6300 to 11.6364.

Arena 0.9.0 | Arena 0.10.0 | Reduced 4K
:---:|:---:|:---:
<img width="300" src="gale-720x4-site-8-090.png" alt="Gale leaf at frame 8 before the change"> | <img width="300" src="gale-720x4-site-8-0100.png" alt="Gale leaf after the change"> | <img width="300" src="gale-720x4-site-8-truth.png" alt="Gale reference">

## Gust wire spacing

Frame 8, 540p. At (902, 373) green moved from 102 to 95, further from the reference value of 162. The gap is still too dark. The crop improved from 1.7777 to 1.7641.

Arena 0.9.0 | Arena 0.10.0 | Reduced 4K
:---:|:---:|:---:
<img width="300" src="gust-540-site-8-090.png" alt="Gust wire gap in 0.9.0"> | <img width="300" src="gust-540-site-8-0100.png" alt="Gust wire gap in 0.10.0"> | <img width="300" src="gust-540-site-8-truth.png" alt="Gust reference">

Select **4× zoom** to see the exact pixel in each image and step through adjacent frames at the same coordinates. The other eight examples show large gains or losses selected on a four-pixel grid. The crops illustrate local behavior. The table uses the full sequences.

## Desktop D3D11 replays

Windows, RTX 5080, stock Lines 4, independent motion and Detail off. Each extracted Arena version saw the same 24 OpenMW inputs per replay. The first four frames initialize history. For each clip we computed RGB PSNR from the total squared error on frames 4–23, excluding a four-pixel border on the 1080p output. Higher is better. The first reference averages each 2 × 2 block from a 4K render. The second is a separate native 1080p render.

| Input | 0.9.0 dB | 0.10.0 dB | Change vs reduced 4K | Change vs native |
|---|---:|---:|---:|---:|
| Dive 540p | 41.42477 | 41.43125 | +0.00649 | +0.00558 |
| Dive 720p | 39.72866 | 39.73182 | +0.00316 | +0.00072 |
| Dive 720p 4× MSAA | 37.94600 | 37.94595 | -0.00005 | +0.00113 |
| Drum 720p | 39.60684 | 39.60991 | +0.00307 | +0.00421 |
| Gale 720p | 25.79681 | 25.79301 | -0.00381 | +0.00039 |
| Gale 720p 4× MSAA | 25.81659 | 25.81264 | -0.00395 | +0.00100 |
| Gust 540p | 37.16893 | 37.19293 | +0.02400 | +0.01625 |
| Lee 540p | 38.00546 | 38.03026 | +0.02481 | +0.01536 |
| Lee 720p | 40.35102 | 40.37939 | +0.02837 | +0.02005 |
| Lee 720p 4× MSAA | 41.79843 | 41.80876 | +0.01033 | +0.05352 |

The mean change across ten equally weighted comparisons was +0.00924 dB against reduced 4K and +0.01182 dB against native. The first improved in seven comparisons and the second in all ten. Some clips repeat the same route at different settings.

## Desktop Vulkan stability

[Run the probe](../../../tools/diagnostics/README.md#color-stability) with `--symmetry`. The [raw results](stability.json) include seed 8431, input and output hashes, per-pattern counts and shader digests. The table reports the largest absolute change in any center RGB channel out of 255 on the RTX 5080. Each one-level test pairs 41,472 patches with a neighbor changed and the center held fixed. The transform tests compare matching centers and undo a contrast inversion before scoring.

| Test | 0.9.0 | 0.10.0 |
|---|---:|---:|
| Green neighbor ±1, Detail off | 71 | 6 |
| Green neighbor ±1, Detail on | 70 | 5 |
| RGB neighbor ±1, Detail off | 71 | 8 |
| RGB neighbor ±1, Detail on | 70 | 8 |
| Contrast inversion | 70 | 1 |
| Horizontal reflection | 71 | 0 |
| Transpose | 48 | 0 |
| Half turn | 48 | 0 |
| Color corners | 2 | 2 |

These peaks describe the fixed tests. They do not bound the error on other inputs or measure flicker in gameplay. The [offline compiler report](../../../vulkan/README.md#stroke-direction-in-arena-0100) covers shader cost. We have no new handheld timing.

## Offline viewer

From the repository root run `python docs/progress/pack.py --steering ZeroSR-Lines.html` with a new output filename. The page embeds all 90 PNGs. No game files are required.
