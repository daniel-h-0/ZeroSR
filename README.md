# ZeroSR

**[DroidDeck Zero 02 for Android](https://github.com/daniel-h-0/zerofg-neuron-plus/releases/tag/dd-zero-02)** · [No-root test](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/dd-zero-02/integration/droiddeck/TESTING.md) · [Android source and measurements](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/dd-zero-02/integration/droiddeck)

Use **Lite + GPU** to try Grid Lite with ZeroFG. To isolate upscaling, switch frame generation off. The game integration uses injected sample positions for temporal reconstruction. On supported phones, **Zero Lab → Status** tests NPU upscaling and Neuron+ together before launching a game.

**Development since Zero 02:** [status and known issues](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/README.md) · [faster HTP contexts](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/thor-npu/ideas/jitter_trial/suite/HTP.md) · [resolve tests and shader timings](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/thor-npu/ideas/jitter_trial/resolve_tests/README.md) · [Temporal Detail](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/thor-npu/ideas/jitter_trial/suite/DETAIL.md). No newer build has been released. In that source the game layer switches itself off in at least one DXVK game, so no sample positions reach the temporal resolve there. The status note has the details.

## Standalone release candidate

[**RC1 packages and checks**](distribution/README.md) · [Windows playback and streaming](distribution/windows.md) · [Android and Turnip](distribution/android.md) · [87 game cases](docs/progress/rc1/README.md)

The RC1 window opens with stock and Grid on the same Lines 4 reconstruction. Press **F7** to restore the comparison or **F8** for Grid Lite. The Vulkan runner also reads and writes raw video through pipes. The earlier versioned downloads below keep their original controls.

These are private test kits. The [source license](LICENSE.md) excludes release downloads.

## Overview

**[OpenMW comparisons](docs/progress/README.md)** · [Offline comparison viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Compass.html) · [Windows tools](tools/README.md) · [Vulkan](vulkan/README.md)

ZeroSR upscales 540p and 720p game frames to 1080p. A small network corrects the current image. ZeroSR then aligns samples from up to three earlier frames and reuses part of the previous 1080p reconstruction. Each output corresponds to the current input frame.

[Frame reconstruction](docs/how-it-works.md) · [Pipeline](docs/pipeline.md) · [Model evaluation](docs/experiments.md)

## Grid and Grid Lite

[**Compare the outputs**](https://github.com/daniel-h-0/ZeroSR/releases/download/grid-v1/ZeroSR-Grid.html) · [Windows replay kit](https://github.com/daniel-h-0/ZeroSR/releases/download/grid-v1/ZeroSR-Grid-Windows-x64.zip) · [Run the kit](tools/grid/README.md) · [Measurements](docs/progress/grid/README.md) · [Training](direct15/GRID.md)

These optional Vulkan models keep eight features per input pixel. They replace the spatial correction before Lines 4. On four OpenMW routes at two sizes, Grid improved average full-frame PSNR by 0.070 dB against native 1080p. Error on the lower compass increased on every input. The Windows replay kit lets you run the models on your own frames. Arena 0.11.0 keeps its existing presets.

## Compass motion in Arena 0.11.0

[Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Tools-Windows-x64.zip) · [Offline comparison](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.11.0/ZeroSR-Compass.html) · [All ten runs and regressions](docs/progress/compass/README.md)

Lines 4 can now follow a moving row of letters even when the camera moves in the same direction at a different speed. On five OpenMW routes at two input sizes, mean brightness error near the compass fell from 13.54 to 11.74 levels out of 255. These were development cases.

Dial, frame 6, 720p input reconstructed to 1080p

**Previous shader**

![Dial compass before the change](docs/progress/compass/dial-before.png)

**Arena 0.11.0**

![Dial compass with local motion retained](docs/progress/compass/dial-after.png)

**Native 1080p**

![Dial compass in the native reference](docs/progress/compass/dial-native-frame.png)

## Moving text in OpenMW

[**Download the offline viewer**](https://github.com/daniel-h-0/ZeroSR/releases/download/lettering-v1/ZeroSR-Lettering.html) · [Measurements](docs/progress/lettering/README.md) · [Paired text scorer](tools/diagnostics/LETTERING.md)

OpenMW drew the same moving compass at three resolutions. A second run omitted the test text. At 540p, 113 of the 16,305 positions exposed behind the Marker compass differed from the control by more than 20 levels. At 720p none crossed that threshold. Try frame 12 with **Change ×4** to locate the differences.

[![Marker compass reconstructed from 540p, frame 12](docs/progress/lettering/marker-12-540.png)](docs/progress/lettering/README.md)

## Fine lines in Arena 0.10.0

[Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.10.0/ZeroSR-Tools-Windows-x64.zip) · [Compare frames offline](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.10.0/ZeroSR-Lines.html) · [Measurements and regressions](docs/progress/steering/README.md)

A one-level change in a neighboring pixel used to make Lines 4 switch the direction of a stroke. The new filter blends directions near a tie. In a fixed green-channel test, the largest change at the center fell from 71 to 6 levels. Across ten OpenMW replays, seven improved against the reduced 4K reference. The mean gain was 0.009 dB.

The gap between the wires on Gust shows a remaining problem. The average error in this crop dropped slightly, but the marked pixel in the viewer got darker and moved further from the reference.

0.9.0 | 0.10.0 | Reduced 4K
:---:|:---:|:---:
<img src="docs/progress/steering/gust-540-site-8-090.png" width="300" alt="Gust wires at frame 8 in 0.9.0"> | <img src="docs/progress/steering/gust-540-site-8-0100.png" width="300" alt="Gust wires at frame 8 in 0.10.0"> | <img src="docs/progress/steering/gust-540-site-8-truth.png" width="300" alt="Gust wires at frame 8 in the reference">

## Lines 4 color correction in Arena 0.9.0

[Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.9.0/ZeroSR-Tools-Windows-x64.zip) · [Pixel comparisons](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.9.0/ZeroSR-Lines.html) · [Measurements and regressions](docs/progress/color/README.md)

At a corner, two nearby edges can compete to set the color of one pixel. In a controlled test, changing one neighbor by one level moved the displayed color by up to 91 levels in 0.8.0 and two in 0.9.0. The average effect in ordinary OpenMW replays was small. Select **4× zoom** in the viewer to check the actual RGB values.

## Short histories in Arena 0.8.0

[**Compare the outputs offline**](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.8.0/ZeroSR-Lines.html) · [Results and regressions](docs/progress/history/README.md) · [Windows ZIP](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.8.0/ZeroSR-Tools-Windows-x64.zip) · [Run the boundary test](tools/diagnostics/README.md#sampling-boundaries)

On Gale, a leaf briefly turns bright during a camera turn. The same Neuron+ mode 64 motion records produced both images below. At the center of frame 7 the green value changed from 189 to 45. The reference is 42.

Arena 0.7.0 | Arena 0.8.0 | Reduced 4K
:---:|:---:|:---:
<img width="260" src="docs/progress/history/leaf-070.png" alt="Gale leaf edge in Arena 0.7.0"> | <img width="260" src="docs/progress/history/leaf-080.png" alt="Gale leaf edge in Arena 0.8.0"> | <img width="260" src="docs/progress/history/leaf-truth.png" alt="Gale frame 7, reduced 4K render">

Select **4× zoom** in the viewer to compare the marked pixel across frames. Lines 4 now weights the four older samples by their distance from the projected location. It checks the two preceding frame pairs before trusting the wider brightness range after a cut. The change improved 64 of 75 desktop replays. The average gains were small. [Thin wires on Lee](docs/progress/history/README.md#fence-and-wires-on-lee) got worse.

## Fast camera turns in Arena 0.7.0

[**Compare the two versions offline**](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.7.0/ZeroSR-Lines.html) · [Seven OpenMW replays](docs/progress/camera/README.md) · [Vulkan field export](vulkan/README.md#motion-diagnostics)

Lines 4 now checks a fast turn against both real images. On a pure roll it adjusts only the angle. The 720p Lee replay gained 0.245 dB. The 540p Dive replay [lost 0.062 dB](docs/progress/camera/README.md#dive-regression).

This Lee crop shows the left edge of frame 16. The blue pattern across the cliff is less pronounced in 0.7.0. Mean absolute RGB error is on a 0–255 scale, lower is better.

0.6.0 · 2.2934 | 0.7.0 · 0.7734 | Reduced 4K
:---:|:---:|:---:
<img src="docs/progress/camera/lee-720-gain-16-060.png" width="300" alt="Lee cliff, Arena 0.6.0"> | <img src="docs/progress/camera/lee-720-gain-16-070.png" width="300" alt="Lee cliff, Arena 0.7.0"> | <img src="docs/progress/camera/lee-720-gain-16-truth.png" width="300" alt="Lee cliff, reference">

## Arena 0.6.0

[Compare Arena versions offline](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.6.0/ZeroSR-Lines.html) · [OpenMW results](docs/progress/README.md#lines-4-at-entering-edges) · [Shared motion tests](tools/diagnostics/HISTORY.md#short-histories-in-arena-060)

During a turn, new scenery first appears at the screen edge. Earlier versions could mistake a sample clamped to the border for a real match. Lines 4 now stops following that path and can reconstruct a sharp edge from just two or three views.

### Railing detail

Jetty-720 · frame 9 · (36, 428). Mean absolute RGB error in this 192 × 96 region fell by 0.338 levels. A [diagonal beam](docs/progress/README.md#diagonal-beam) in the same clip got worse.

0.5.0 · 3.8867 | 0.6.0 · 3.5489 | Reference
:---:|:---:|:---:
<img src="docs/progress/jetty-win-9-lines4.png" width="300" alt="Railing detail, Arena 0.5.0"> | <img src="docs/progress/jetty-win-9-lines4-060.png" width="300" alt="Railing detail, Arena 0.6.0"> | <img src="docs/progress/jetty-win-9-truth.png" width="300" alt="Railing detail, reduced 4K render">

## Lines 4 spatial models

**F6** in the [Windows arena](tools/arena/README.md) compares the stock model on the left with the [Sintel model](direct15/SINTEL.md) on the right. Both use Lines 4. The 540p model removes two convolution layers. The 720p model keeps the original dimensions. Both are optional.

The [Arena 0.5.0 model comparison](docs/progress/README.md#stock-and-sintel) measured a 0.065–0.087 dB gain for Sintel against reduced 4K. Seven of the 18 original crops got worse. The viewer includes separate stock vs Sintel comparisons for both Arena versions.

## Lines 4 preview

Press **P** in the [Windows arena](tools/arena/README.md) to compare Lines 3 and 4. **E** returns to Lines 2 and 3.

Lines 4 changes motion selection at object boundaries and checks for screen-fixed edges before reusing earlier samples. A separate display filter handles edges between colors of similar brightness. Arena 0.4.0 adds a learned filter for thin strokes. In the 720p Jetty crop, mean RGB error fell from 4.25 to 3.90 versus Lines 3. In Thicket it rose from 2.86 to 3.21. [Results and replay commands](docs/progress/README.md#lines-4-results) · [Motion and color tests](tools/diagnostics/README.md) · [Turnip compiler results](vulkan/README.md#lines-4-register-use)

## Lines 2 vs. Lines 3

In this 540p OpenMW crop, Lines 3 preserves more of the gap between the ropes. The reference is a separate 4K render at the same camera pose, reduced to 1080p. Scores are mean absolute RGB errors out of 255. Lower is better.

Lines 2 · 3.13 | Lines 3 · 2.26 | Reference
:---:|:---:|:---:
<img src="docs/progress/gust-lines2.png" width="310" alt="A dotted gap between two ropes"> | <img src="docs/progress/gust-lines3.png" width="310" alt="Two more continuous ropes"> | <img src="docs/progress/gust-truth.png" width="310" alt="Separate, finer strands in the reduced 4K view">

Lines 3 revises the camera fit and uses a recurrent filter to control how much color carries over from earlier frames. Across 50 OpenMW runs, Lines 3 improved PSNR over Lines 2 in 46 against reduced 4K and 45 against native 1080p. On OpenArena, motion-aligned error fluctuated more on average. [Fast rotations](docs/progress/README.md#fast-camera-rotations) · [Perceptual scores](docs/progress/README.md#perceptual-scores) · [Crop comparisons](docs/progress/README.md) · [Motion and reconstruction tests](docs/progress/README.md#motion-estimation-and-reconstruction)

## Tools

[**Download the Windows x64 tools**](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.8.0/ZeroSR-Tools-Windows-x64.zip) · [All tools and source builds](tools/README.md) · [Arena controls](tools/arena/README.md)

Extract the whole ZIP, then open **live.exe** for a live **Lines 2 vs Lines 3** split. Press **F6** for stock vs Sintel, **P** for Lines 3 vs Lines 4, **E** to restore the original split or **S** for Pivot 2 vs Lines. Drag the divider or drop in a clip. Press **R** to switch 540p and 720p, **Q** to blink, and **F1** for help.

- **Capture.cmd** saves matched inputs, both clean outputs and the comparison view at both sizes.
- **Benchmark.cmd** measures each method separately on your PC without saving raw video.

## Pivot 2 vs. Lines with Detail enabled

The [seven-page PDF](docs/ZeroSR.pdf) covers the original Pivot 2 and Lines profiles. Both used the Detail pass.

Ebonheart, frame 21. The 160 × 56 crop shows a diagonal rope at the same camera pose in all three images. Scores give root mean square RGB error against the reduced 4K reference. [Effect of history length](docs/how-it-works.md#effect-of-history-length)

**Pivot 2 + Detail** · 15.33

<img src="docs/rope-pc20.png" width="480" alt="A diagonal rope breaks into short dashes near the figure." />

**Lines + Detail** · 13.00

<img src="docs/rope-ly49.png" width="480" alt="More of the diagonal is connected, with a few gaps remaining." />

**Reference** · 4K reduced to 1080p

<img src="docs/rope-ref.png" width="480" alt="A finer, continuous diagonal reaches the figure." />

<details>
<summary><b>Rope separation</b> · Ebonheart, frame 16</summary>

Lines introduces speckles between the ropes. Root mean square RGB error rises from 6.35 to 9.78.

**Pivot 2**

<img src="docs/pair-pc20.png" width="480" alt="Two near-parallel dark ropes separated by a light gap." />

**Lines**

<img src="docs/pair-ly49.png" width="480" alt="Two dark ropes with rough pixels between them." />

**Reference**

<img src="docs/pair-ref.png" width="480" alt="Two ropes with a narrow, clean gap." />

</details>

<details>
<summary><b>Balmora HUD</b> · reconstruction error and temporal stability</summary>

Frame 23 shows the fist icon and gold borders. The scores cover frames 4–23.

**FSRCNNX 16** · single frame · 23.82

<img src="docs/hud-fsr0.png" width="468" alt="Single-frame result with bright jagged gold outlines." />

**Pivot 2** · 16.64

<img src="docs/hud-pc20.png" width="468" alt="Pivot 2 result with dark outlines on the equipment slot." />

**Lines** · 10.63

<img src="docs/hud-ly49.png" width="468" alt="Lines result with a smoother outline around the fist." />

**Reference**

<img src="docs/hud-ref.png" width="468" alt="Reference view of three bars and the equipment slots." />

Lines reduced average reconstruction error, but the mean absolute change in signed RGB error rose from 0.72 to 0.95 levels per frame.

</details>

## Motion and thin geometry in Lines

Pivot 2 fits camera rotation and local motion. Lines also checks whether real samples from several frames support a thin stroke. It reduces that influence when the foreground moves independently. A separate check keeps saturated, screen-fixed elements closer to the current frame. The optional Detail pass affects the display only.

Across nine OpenMW development paths, Lines gained **0.467 dB at 540p** and **0.236 dB at 720p** over Pivot 2 against reduced 4K. Leaving out the HUD-heavy path reduces those gains to 0.227 and 0.211 dB. Both modes used Detail. The added work cost about 0.4 ms on an RTX 5080 in a separate fast-turn test. [Measurements and caveats](docs/results.md)

## Models and runtimes

- [Compare another model](comparison/README.md) using the same motion estimates, resets and reference frames. The optional training kit is a separate input.
- [Build the headless Vulkan runner](vulkan/README.md) and run its regression suite without any game files. Use your own consecutive RGBA8 frames for visual comparisons.
- The direct [1.5×](direct15/ZeroSR15.z15) and [2×](direct15/ZeroSR20.z20) models ship with their [ArtCNN notice](direct15/NOTICE.txt). Each predicts a brightness correction for an RGB reconstruction.
- [Checked motion](vulkan/README.md#optional-zerofg-motion) reuses coarse estimates from [ZeroFG Neuron+](https://github.com/daniel-h-0/zerofg-neuron-plus) at 720p. The default path estimates motion from color alone. In [24 controlled rolls](tools/diagnostics/README.md#shared-motion), mode 62 supplied all 144 camera records without a reset. The adapter accepts modes 63–68. See [Lines 4 results for modes 66–68](tools/diagnostics/HISTORY.md#modes-66-to-68). On [Heel in Arena 0.7.0](tools/diagnostics/HISTORY.md#mode-65-and-arena-070), mode 65 gained 0.052 dB over mode 64. On a smooth camera turn in Arena 0.5.0, [529 of 600 large errors](tools/diagnostics/HISTORY.md#error-by-available-history) occurred where exactly two earlier views were available. Live exchange and its cost remain untested.
- [Android and Hexagon builds](vulkan/README.md#android-and-hexagon). The system, Turnip and Turnip plus HTP builds compiled. The optional [packed controller](vulkan/README.md#packed-controller) reduced register use in the offline Turnip compiler. End-to-end handheld timing is unverified.

The gallery and PDF use OpenMW renders of *The Elder Scrolls III: Morrowind* and measured model outputs. Training data, full game recordings, drivers and vendor SDKs are separate.

## License

The project's own source is under [Apache-2.0 OR GPL-2.0-or-later](LICENSE.md), the dual license that ZeroFG and ZeroFG Neuron+ use. The model weights, the pictures, the PDF and the release downloads are outside that license.
