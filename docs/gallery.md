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

## Moving text in OpenMW

[**Download the offline viewer**](https://github.com/daniel-h-0/ZeroSR/releases/download/lettering-v1/ZeroSR-Lettering.html) · [Measurements](progress/lettering/README.md) · [Paired text scorer](../tools/diagnostics/LETTERING.md)

OpenMW drew the same moving compass at three resolutions. A second run omitted the test text. At 540p, 113 of the 16,305 positions exposed behind the Marker compass differed from the control by more than 20 levels. At 720p none crossed that threshold. Try frame 12 with **Change ×4** to locate the differences.

[![Marker compass reconstructed from 540p, frame 12](progress/lettering/marker-12-540.png)](progress/lettering/README.md)

## Fine lines in Arena 0.10.0

[Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.10.0/ZeroSR-Tools-Windows-x64.zip) · [Compare frames offline](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.10.0/ZeroSR-Lines.html) · [Measurements and regressions](progress/steering/README.md)

A one-level change in a neighboring pixel used to make Lines 4 switch the direction of a stroke. The 0.10.0 filter blends directions near a tie. In a fixed green-channel test, the largest change at the center fell from 71 to 6 levels. Across ten OpenMW replays, seven improved against the reduced 4K reference. The mean gain was 0.009 dB.

The gap between the wires on Gust shows a remaining problem. The average error in this crop dropped slightly, but the marked pixel in the viewer got darker and moved further from the reference.

0.9.0 | 0.10.0 | Reduced 4K
:---:|:---:|:---:
<img src="progress/steering/gust-540-site-8-090.png" width="300" alt="Gust wires at frame 8 in 0.9.0"> | <img src="progress/steering/gust-540-site-8-0100.png" width="300" alt="Gust wires at frame 8 in 0.10.0"> | <img src="progress/steering/gust-540-site-8-truth.png" width="300" alt="Gust wires at frame 8 in the reference">

## Lines 4 color correction in Arena 0.9.0

[Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.9.0/ZeroSR-Tools-Windows-x64.zip) · [Pixel comparisons](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.9.0/ZeroSR-Lines.html) · [Measurements and regressions](progress/color/README.md)

At a corner, two nearby edges can compete to set the color of one pixel. In a controlled test, changing one neighbor by one level moved the displayed color by up to 91 levels in 0.8.0 and two in 0.9.0. The average effect in ordinary OpenMW replays was small. Select **4× zoom** in the viewer to check the actual RGB values.

## Short histories in Arena 0.8.0

[**Compare the outputs offline**](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.8.0/ZeroSR-Lines.html) · [Results and regressions](progress/history/README.md) · [Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.8.0/ZeroSR-Tools-Windows-x64.zip) · [Run the boundary test](../tools/diagnostics/README.md#sampling-boundaries)

On Gale, a leaf briefly turns bright during a camera turn. The same Neuron+ mode 64 motion records produced both images below. At the center of frame 7 the green value changed from 189 to 45. The reference is 42.

Arena 0.7.0 | Arena 0.8.0 | Reduced 4K
:---:|:---:|:---:
<img width="260" src="progress/history/leaf-070.png" alt="Gale leaf edge in Arena 0.7.0"> | <img width="260" src="progress/history/leaf-080.png" alt="Gale leaf edge in Arena 0.8.0"> | <img width="260" src="progress/history/leaf-truth.png" alt="Gale frame 7, reduced 4K render">

Select **4× zoom** in the viewer to compare the marked pixel across frames. In 0.8.0, Lines 4 weights the four older samples by their distance from the projected location. It checks the two preceding frame pairs before trusting the wider brightness range after a cut. The change improved 64 of 75 desktop replays. The average gains were small. [Thin wires on Lee](progress/history/README.md#fence-and-wires-on-lee) got worse.

## Fast camera turns in Arena 0.7.0

[**Compare the two versions offline**](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.7.0/ZeroSR-Lines.html) · [Seven OpenMW replays](progress/camera/README.md) · [Vulkan field export](../vulkan/README.md#motion-diagnostics)

Lines 4 now checks a fast turn against both real images. On a pure roll it adjusts only the angle. The 720p Lee replay gained 0.245 dB. The 540p Dive replay [lost 0.062 dB](progress/camera/README.md#dive-regression).

This Lee crop shows the left edge of frame 16. The blue pattern across the cliff is less pronounced in 0.7.0. Mean absolute RGB error is on a 0–255 scale, lower is better.

0.6.0 · 2.2934 | 0.7.0 · 0.7734 | Reduced 4K
:---:|:---:|:---:
<img src="progress/camera/lee-720-gain-16-060.png" width="300" alt="Lee cliff, Arena 0.6.0"> | <img src="progress/camera/lee-720-gain-16-070.png" width="300" alt="Lee cliff, Arena 0.7.0"> | <img src="progress/camera/lee-720-gain-16-truth.png" width="300" alt="Lee cliff, reference">

## Arena 0.6.0

[Compare Arena versions offline](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.6.0/ZeroSR-Lines.html) · [OpenMW results](progress/README.md#lines-4-at-entering-edges) · [Shared motion tests](../tools/diagnostics/HISTORY.md#short-histories-in-arena-060)

During a turn, new scenery first appears at the screen edge. Earlier versions could mistake a sample clamped to the border for a real match. Lines 4 now stops following that path and can reconstruct a sharp edge from just two or three views.

### Railing detail

Jetty-720 · frame 9 · (36, 428). Mean absolute RGB error in this 192 × 96 region fell by 0.338 levels. A [diagonal beam](progress/README.md#diagonal-beam) in the same clip got worse.

0.5.0 · 3.8867 | 0.6.0 · 3.5489 | Reference
:---:|:---:|:---:
<img src="progress/jetty-win-9-lines4.png" width="300" alt="Railing detail, Arena 0.5.0"> | <img src="progress/jetty-win-9-lines4-060.png" width="300" alt="Railing detail, Arena 0.6.0"> | <img src="progress/jetty-win-9-truth.png" width="300" alt="Railing detail, reduced 4K render">

## Lines 4 spatial models

**F6** in the [Windows arena](../tools/arena/README.md) compares the stock model on the left with the [Sintel model](../networks/SINTEL.md) on the right. Both use Lines 4. The 540p model removes two convolution layers. The 720p model keeps the original dimensions. Both are optional.

The [Arena 0.5.0 model comparison](progress/README.md#stock-and-sintel) measured a 0.065–0.087 dB gain for Sintel against reduced 4K. Seven of the 18 original crops got worse. The viewer includes separate stock vs Sintel comparisons for both Arena versions.

## Lines 4 preview

Press **P** in the [Windows arena](../tools/arena/README.md) to compare Lines 3 and 4. **E** returns to Lines 2 and 3.

Lines 4 changes motion selection at object boundaries and checks for screen-fixed edges before reusing earlier samples. A separate display filter handles edges between colors of similar brightness. Arena 0.4.0 adds a learned filter for thin strokes. In the 720p Jetty crop, mean RGB error fell from 4.25 to 3.90 versus Lines 3. In Thicket it rose from 2.86 to 3.21. [Results and replay commands](progress/README.md#lines-4-results) · [Motion and color tests](../tools/diagnostics/README.md) · [Turnip compiler results](../vulkan/README.md#lines-4-register-use)

## Lines 2 vs. Lines 3

In this 540p OpenMW crop, Lines 3 preserves more of the gap between the ropes. The reference is a separate 4K render at the same camera pose, reduced to 1080p. Scores are mean absolute RGB errors out of 255. Lower is better.

Lines 2 · 3.13 | Lines 3 · 2.26 | Reference
:---:|:---:|:---:
<img src="progress/gust-lines2.png" width="310" alt="A dotted gap between two ropes"> | <img src="progress/gust-lines3.png" width="310" alt="Two more continuous ropes"> | <img src="progress/gust-truth.png" width="310" alt="Separate, finer strands in the reduced 4K view">

Lines 3 revises the camera fit and uses a recurrent filter to control how much color carries over from earlier frames. Across 50 OpenMW runs, Lines 3 improved PSNR over Lines 2 in 46 against reduced 4K and 45 against native 1080p. On OpenArena, motion-aligned error fluctuated more on average. [Fast rotations](progress/README.md#fast-camera-rotations) · [Perceptual scores](progress/README.md#perceptual-scores) · [Crop comparisons](progress/README.md) · [Motion and reconstruction tests](progress/README.md#motion-estimation-and-reconstruction)

## Arena 0.8.0 tools

[**Download Arena 0.8.0 for Windows x64**](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.8.0/ZeroSR-Tools-Windows-x64.zip) · [All tools and source builds](../tools/README.md) · [Arena controls](../tools/arena/README.md)

Extract the whole ZIP, then open **live.exe** for a live **Lines 2 vs Lines 3** split. Press **F6** for stock vs Sintel, **P** for Lines 3 vs Lines 4, **E** to restore the original split or **S** for Pivot 2 vs Lines. Drag the divider or drop in a clip. Press **R** to switch 540p and 720p, **Q** to blink, and **F1** for help.

- **Capture.cmd** saves matched inputs, both clean outputs and the comparison view at both sizes.
- **Benchmark.cmd** measures each method separately on your PC without saving raw video.

## Pivot 2 vs. Lines with Detail enabled

The [seven-page PDF](ZeroSR.pdf) covers the original Pivot 2 and Lines profiles. Both used the Detail pass.

Ebonheart, frame 21. The 160 × 56 crop shows a diagonal rope at the same camera pose in all three images. Scores give root mean square RGB error against the reduced 4K reference. [Effect of history length](offline-reconstruction.md#effect-of-history-length)

**Pivot 2 + Detail** · 15.33

<img src="figures/rope-pc20.png" width="480" alt="A diagonal rope breaks into short dashes near the figure." />

**Lines + Detail** · 13.00

<img src="figures/rope-ly49.png" width="480" alt="More of the diagonal is connected, with a few gaps remaining." />

**Reference** · 4K reduced to 1080p

<img src="figures/rope-ref.png" width="480" alt="A finer, continuous diagonal reaches the figure." />

<details>
<summary><b>Rope separation</b> · Ebonheart, frame 16</summary>

Lines introduces speckles between the ropes. Root mean square RGB error rises from 6.35 to 9.78.

**Pivot 2**

<img src="figures/pair-pc20.png" width="480" alt="Two near-parallel dark ropes separated by a light gap." />

**Lines**

<img src="figures/pair-ly49.png" width="480" alt="Two dark ropes with rough pixels between them." />

**Reference**

<img src="figures/pair-ref.png" width="480" alt="Two ropes with a narrow, clean gap." />

</details>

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

## Motion and thin geometry in Lines

Pivot 2 fits camera rotation and local motion. Lines also checks whether real samples from several frames support a thin stroke. It reduces that influence when the foreground moves independently. A separate check keeps saturated, screen-fixed elements closer to the current frame. The optional Detail pass affects the display only.

Across nine OpenMW development paths, Lines gained **0.467 dB at 540p** and **0.236 dB at 720p** over Pivot 2 against reduced 4K. Leaving out the HUD-heavy path reduces those gains to 0.227 and 0.211 dB. Both modes used Detail. The added work cost about 0.4 ms on an RTX 5080 in a separate fast-turn test. [Measurements and caveats](offline-results.md)
