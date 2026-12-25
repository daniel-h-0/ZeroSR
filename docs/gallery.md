# Windows Arena gallery

[ZeroSR today](../README.md) · [Comparison methods and results](progress/README.md) · [Arena controls](../tools/arena/README.md)

These comparisons use the Windows builds named in each section and OpenMW renders of
*The Elder Scrolls III: Morrowind*. The download links and keyboard controls belong to those
releases. For the stock versus Grid split, use [RC1](../distribution/windows.md).

## Compass motion in Arena 0.11.0

[Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Tools-Windows-x64.zip) · [Offline comparison](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Compass.html) · [All ten runs and regressions](progress/compass/README.md)

In 0.11.0, Lines 4 can follow a moving row of letters even when the camera moves in the same direction at a different speed. On five OpenMW routes at two input sizes, mean brightness error near the compass fell from 13.54 to 11.74 levels out of 255. These were development cases.

Dial, frame 6, 720p input reconstructed to 1080p

**Previous shader**

![Dial compass before the change](progress/compass/dial-before.png)

**Arena 0.11.0**

![Dial compass with local motion retained](progress/compass/dial-after.png)

**Native 1080p**

![Dial compass in the native reference](progress/compass/dial-native-frame.png)

## Older versions

Each viewer is one HTML file that works offline. The results pages show the same crops with their scores, gains and regressions.

| Arena | What changed | Compare frames | Tools | Results |
|---|---|---|---|---|
| Text study | Moving text, with and without the letters | [Viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/lettering-v1/ZeroSR-Lettering.html) | [Release](https://github.com/daniel-h-0/ZeroSR/releases/tag/lettering-v1) | [Moving text](progress/lettering/README.md) |
| 0.10.0 | Fine lines keep their direction near a tie | [Viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.10.0/ZeroSR-Lines.html) | [Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.10.0/ZeroSR-Tools-Windows-x64.zip) | [Lines](progress/steering/README.md) |
| 0.9.0 | Color where two edges meet | [Viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.9.0/ZeroSR-Lines.html) | [Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.9.0/ZeroSR-Tools-Windows-x64.zip) | [Color](progress/color/README.md) |
| 0.8.0 | Older samples at the projected position | [Viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.8.0/ZeroSR-Lines.html) | [Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.8.0/ZeroSR-Tools-Windows-x64.zip) | [Short histories](progress/history/README.md) |
| 0.7.0 | Fast camera turns checked against both images | [Viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.7.0/ZeroSR-Lines.html) | [Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.7.0/ZeroSR-Tools-Windows-x64.zip) | [Turns](progress/camera/README.md) |
| 0.6.0 | Edges that enter the screen | [Viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.6.0/ZeroSR-Lines.html) | [Release](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.6.0) | [Entering edges](progress/README.md#lines-4-at-entering-edges) |

The same results page covers the [stock and Sintel models](progress/README.md#stock-and-sintel) in 0.5.0, the [Lines 4 preview](progress/README.md#lines-4-results) in 0.4.0 and [Lines 2 against Lines 3](progress/README.md#openmw-crops).

## Pivot 2 vs. Lines with Detail enabled

The [seven-page PDF](ZeroSR.pdf) covers the original Pivot 2 and Lines profiles. Both used the Detail pass.

Ebonheart, frame 21. The 160 × 56 crop shows a diagonal rope at the same camera pose in all three images. Scores give root mean square RGB error against the reduced 4K reference. [Effect of history length](offline-reconstruction.md#effect-of-history-length)

**Pivot 2 + Detail** · 15.33

<img src="figures/rope-pc20.png" width="480" alt="A diagonal rope breaks into short dashes near the figure." />

**Lines + Detail** · 13.00

<img src="figures/rope-ly49.png" width="480" alt="More of the diagonal is connected, with a few gaps remaining." />

**Reference** · 4K reduced to 1080p

<img src="figures/rope-ref.png" width="480" alt="A finer, continuous diagonal reaches the figure." />

In frame 16 of the same clip Lines did worse: it put speckles [between two ropes](offline-reconstruction.md#rope-separation-frame-16). The [measurements](offline-results.md) cover all nine paths.

<details>
<summary><b>Balmora HUD</b> · reconstruction error and temporal stability</summary>

Frame 23 shows the fist icon and gold borders. The scores cover frames 4–23.

**FSRCNNX 16** · single frame · 23.82

<img src="figures/hud-fsr0.png" width="468" alt="Single-frame result with bright jagged gold outlines." />

**Pivot 2** · 16.64

<img src="figures/hud-pc20.png" width="468" alt="Pivot 2 result with dark outlines on the equipment slot." />

**Lines** · 10.63

<img src="figures/hud-ly49.png" width="468" alt="Lines result with a smoother outline around the fist." />

**Reference**

<img src="figures/hud-ref.png" width="468" alt="Reference view of three bars and the equipment slots." />

Lines reduced average reconstruction error, but the mean absolute change in signed RGB error rose from 0.72 to 0.95 levels per frame.

</details>
