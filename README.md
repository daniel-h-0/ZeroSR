# ZeroSR

**[Six new visual comparisons](docs/progress/README.md)** · [Download the offline slider](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.2.0/ZeroSR-Compare.html) · [Windows tools](tools/README.md) · [Vulkan](vulkan/README.md)

ZeroSR rebuilds each 540p or 720p game frame at 1080p. A small network corrects the current image. During motion, ZeroSR can recover details that landed between pixels by aligning up to three earlier game frames. It also remembers the previous 1080p reconstruction. Each output shows the same instant as its input.

**[How it works in pictures](docs/how-it-works.md)** · [Inside the pipeline](docs/pipeline.md) · [Compare a new model](docs/experiments.md)

## Lines 3 • keeping thin details together

Look at the thin strip of sky between the ropes. Both methods saw the same 540p turn in Ebonheart. The reference is an independent render at the same instant. The small numbers are mean absolute RGB errors out of 255 in this crop. Lower is closer.

Lines 2 · 3.13 | Lines 3 · 2.26 | Reference
:---:|:---:|:---:
<img src="docs/progress/gust-lines2.png" width="310" alt="A dotted gap between two ropes"> | <img src="docs/progress/gust-lines3.png" width="310" alt="Two more continuous ropes"> | <img src="docs/progress/gust-truth.png" width="310" alt="Separate, finer strands in the reduced 4K view">

Lines 3 rechecks the camera fit and learns how much of the previous color to keep. It improved the score on 32 of 35 development runs. Motion stability was mixed. [Inspect the crosshair, leaves and a panel that got worse](docs/progress/README.md) or [read how the two changes interact](docs/progress/README.md#why-the-motion-change-matters).

## Tools

[**Download the Windows x64 tools**](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.2.0/ZeroSR-Tools-Windows-x64.zip) · [All tools and source builds](tools/README.md) · [Arena controls](tools/arena/README.md)

Extract the whole ZIP, then open **live.exe** for a live **Lines 2 vs Lines 3** split. Press **E** to restore it or **S** for Pivot 2 vs Lines. Drag the divider or drop in a clip. Press **R** to switch 540p and 720p, **Q** to blink, and **F1** for help.

- **Capture.cmd** saves matched inputs, both clean outputs and the comparison view at both sizes.
- **Benchmark.cmd** measures each method separately on your PC without saving raw video.

## A rope that disappears between pixels

The [seven-page phone edition](docs/ZeroSR.pdf) and the examples below document the earlier Pivot 2 → Lines step with Detail on. For current output use the [Lines 3 comparison](docs/progress/README.md).

Follow the diagonal coming down to the figure's waist. These are the same 160 × 56 pixels in an OpenMW camera turn at Ebonheart. Each mode saw the same 540p input. The reference comes from a separate 4K render at the same camera pose. [See what changes after one, two and four frames.](docs/how-it-works.md#same-instant-different-amounts-of-history)

**Pivot 2 + Detail** · earlier version · 15.33 RGB error

<img src="docs/rope-pc20.png" width="480" alt="A diagonal rope breaks into short dashes near the figure." />

**Lines + Detail** · revised version · 13.00 RGB error

<img src="docs/rope-ly49.png" width="480" alt="More of the diagonal is connected, with a few gaps remaining." />

**Reference** · 4K reduced to 1080p

<img src="docs/rope-ref.png" width="480" alt="A finer, continuous diagonal reaches the figure." />

<details>
<summary><b>Where it gets worse</b> · five frames earlier on the same boat</summary>

The gap between two nearby ropes becomes speckled. RGB root mean square error rises from 6.35 to 9.78. Lower is better.

**Pivot 2**

<img src="docs/pair-pc20.png" width="480" alt="Two near-parallel dark ropes separated by a light gap." />

**Lines**

<img src="docs/pair-ly49.png" width="480" alt="Two dark ropes with rough pixels between them." />

**Reference**

<img src="docs/pair-ref.png" width="480" alt="Two ropes with a narrow, clean gap." />

</details>

<details>
<summary><b>Balmora HUD</b> · closer to the target with more frame-to-frame fluctuation</summary>

Compare the outline of the fist and the gold borders. Frame 23 is shown. The scores cover frames 4 through 23.

**FSRCNNX 16** · single frame · 23.82

<img src="docs/hud-fsr0.png" width="468" alt="Single-frame result with bright jagged gold outlines." />

**Pivot 2** · 16.64

<img src="docs/hud-pc20.png" width="468" alt="Pivot 2 result with dark outlines on the equipment slot." />

**Lines** · 10.63

<img src="docs/hud-ly49.png" width="468" alt="Lines result with a smoother outline around the fist." />

**Reference**

<img src="docs/hud-ref.png" width="468" alt="Reference view of three bars and the equipment slots." />

Mean absolute change in signed RGB error increased from 0.72 to 0.95 levels per frame. A closer match in a still can coexist with less stable edges.

</details>

## What changed in the first Lines release

Pivot 2 fits camera rotation and local motion. Lines also checks whether real samples from several frames support a thin stroke. It reduces that influence when the foreground moves independently. A separate check keeps saturated, screen-fixed elements closer to the current frame. The optional Detail pass affects the display only.

Across nine OpenMW development paths, Lines gained **0.467 dB at 540p** and **0.236 dB at 720p** over Pivot 2 against reduced 4K. Leaving out the HUD-heavy path reduces those gains to 0.227 and 0.211 dB. Both modes used Detail. The added work cost about 0.4 ms on an RTX 5080 in a separate fast-turn test. [Measurements and caveats](docs/results.md)

## What you can run

- [Compare another model](comparison/README.md) with the motion, reset decisions and references used for your own render. The optional training kit is a separate input.
- [Build the headless Vulkan runner](vulkan/README.md) and run its regression suite without any game files. Use your own consecutive RGBA8 frames for visual comparisons.
- The direct [1.5×](direct15/ZeroSR15.z15) and [2×](direct15/ZeroSR20.z20) models ship with their [ArtCNN notice](direct15/NOTICE.txt). Each predicts a brightness correction for an RGB reconstruction.
- [Try checked motion](vulkan/README.md#optional-zerofg-motion) to reuse coarse estimates from [ZeroFG Neuron+](https://github.com/daniel-h-0/zerofg-neuron-plus) at 720p. The default path estimates motion from color alone. A 24-frame replay completed with 23 records. Live exchange and its cost remain open.
- [Explore Android and Hexagon](vulkan/README.md#android-and-hexagon). The system, Turnip and Turnip plus HTP builds compiled. Measuring the full cost on a handheld is the next step.

This private research snapshot includes the portable Vulkan replay and a standalone Windows edition of the comparison lab. Training data, full game recordings, drivers and vendor SDKs stay outside the repository. The gallery and PDF use actual OpenMW renders or measured outputs from *The Elder Scrolls III: Morrowind*. The PDF can be read offline.
