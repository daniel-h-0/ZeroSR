# How ZeroSR rebuilds one frame

> These examples and stream hashes belong to [the original arena](https://github.com/daniel-h-0/ZeroSR/tree/76642c3). For the current build, [follow the two ropes in Lines 3](progress/README.md).

[Overview](../README.md) · [Inside the pipeline](pipeline.md) · [Comparing new models](experiments.md) · [Arena](../tools/arena/README.md)

Watch the **upper diagonal** that runs down from the sky to the figure's waist. At 540p the rope is sometimes thinner than the distance between two pixel centers. The game draws a dark dot where a sample hits the rope and pale sky where it misses. These images come from *The Elder Scrolls III: Morrowind* running in OpenMW. A camera turn changes which parts of the rope get sampled.

**What the game gave us** · 80 × 28 pixels from a 960 × 540 frame

<img src="rope-input.png" width="480" alt="The top diagonal to the figure breaks into dots in the low-resolution input." />

**What we want to recover** · the same view rendered separately at 4K and reduced to 1080p

<img src="rope-ref.png" width="480" alt="The same diagonal forms a thin, almost continuous rope against the sky." />

ZeroSR produces **one 1080p picture for the current instant**. The second image is an answer key we use afterwards. The upscaler gets the game's color frames in order. It can also use a motion estimate from ZeroFG. It needs no future frame, depth buffer, camera angles or changes to the game's sampling pattern.

## What one frame can tell us

**Spatial only** · ZeroSR20 · 18.47 RGB error

<img src="rope-spatial.png" width="480" alt="The single-frame upscale resolves the figure but leaves the rope in segments." />

Start by looking at the surrounding pixels to estimate the red, green and blue values between them. ZeroSR uses a cubic filter called **Catmull–Rom**. Beside it, a small neural network reads patterns of brightness in the original image and suggests how much lighter or darker each new pixel should be. Add that correction to all three color channels.

That is the **spatial** part. It can give an edge a better shape. A gap between two dots is harder. From this frame alone the dots might really be separate objects.

## What changes when the camera moves

Suppose the rope moves half an input pixel to the right. To check the same piece of rope in the last frame, look half a pixel to the left. The older pixel centers now fall between the current ones. A dark sample there is evidence for something the current frame missed. Repeating an identical frame gives us no new positions to sample.

The hard part is deciding **where to look, and when to believe the answer**. ZeroSR estimates the movement of small patches, fits a camera turn to many of them, then checks where the two disagree. A moving character can follow its own path. A newly revealed patch of sky should shed the old character's color. A health bar can stay fixed while the whole world turns.

There are two ways to look back.

- **Earlier game frames** preserve the original samples. The Lines profile can inspect four nearby brightness samples in each of up to four real frames, including the current one. It keeps their positions, so a row of dark dots can support a narrow diagonal.
- **The previous reconstruction** carries forward a 1080p estimate. ZeroSR aligns it to the current image, limits how far it can pull the color and decides locally how much to keep. This feedback can preserve useful evidence, or prolong a mistake.

## Same instant, different amounts of history

We restarted the Windows player at different points in the Ebonheart turn. Every picture below ends on **frame 21**. The model, target pose and crop stay fixed. Detail is off.

**Two real frames** · 20–21 · 15.04 RGB error

<img src="rope-two.png" width="480" alt="With one earlier view the gaps shrink, but the top rope still breaks near the figure." />

**Four real frames** · 18–21 · 13.30 RGB error

<img src="rope-four.png" width="480" alt="After three earlier views the diagonal extends farther down to the figure." />

**Played from the start** · 0–21 · 12.60 RGB error

<img src="rope-warm.png" width="480" alt="The long replay connects more of the diagonal, leaving uneven thickness." />

| Where replay began | Frames seen through 21 | RGB error ↓ |
|---|---:|---:|
| 21 | 1 | 18.47 |
| 20 | 2 | 15.04 |
| 19 | 3 | 14.72 |
| 18 | 4 | 13.30 |
| 0 | 22 | 12.60 |

On the first frame, Lines gave the same RGB values as the spatial model across the entire image. The last two runs had **the same four most recent inputs**. Their results still differed. Four frames is the limit on direct access to game images. Earlier frames can still matter through feedback and other saved state. This test changes all of that state together.

The numbers are root mean square RGB error in this crop, in levels out of 255. Lower means closer to the reference. We picked this spot because it shows a large difference. [Reproduce the comparison](pipeline.md#repeat-the-rope-test) or see the [broader measurements](results.md).

## Follow one pixel

At **(1080, 584)** in the output, the current frame gives us mostly sky where the reference shows a dark rope. Here are the measured RGB values.

| Step | Red | Green | Blue |
|---|---:|---:|---:|
| Spatial only | 192 | 208 | 231 |
| Lines, played from the start | 99 | 108 | 117 |
| Lines with Detail | 95 | 104 | 113 |
| Reference | 98 | 96 | 91 |

One diagonal step away, at **(1079, 583)**, the reference green value is **86**. Spatial gets **78**. Lines takes it down to **51**. The same reconstruction that fills a gap can also make the rope too dark.

**Lines with Detail** · same frame · 13.00

<img src="rope-ly49.png" width="480" alt="The optional finish emphasizes local contrast along the rope and the figure." />

The **+** in `lines+` switches on Detail. It changes the picture you see. The next frame receives the reconstruction from **before** the display pass. Here the extra contrast raises the crop error slightly. You can prefer the appearance and still measure a larger difference.

## When two ropes are close together

Five frames earlier, look at the strip of sky *between* the ropes. Preserving that gap matters as much as joining the dots.

**Pivot 2 with Detail** · 6.35

<img src="pair-pc20.png" width="480" alt="Two sloping cables with a clear band of pale sky between them." />

**Lines with Detail** · 9.78

<img src="pair-ly49.png" width="480" alt="Dark flecks appear in the narrow gap between the cables." />

**Reference**

<img src="pair-ref.png" width="480" alt="Two thin parallel ropes remain separate." />

This is why we check both missing detail and extra marks. We also watch moving footage. The [Balmora HUD example](../README.md#a-rope-that-disappears-between-pixels) scores closer in still images even as its error fluctuates more between frames.

## Try it in the arena

1. Open [live.exe](../tools/README.md), press **S** for Pivot 2 and Lines, then **R** for 540p. The built-in world has its own fence and wires. The OpenMW recordings stay outside the download.
2. Press **V** to find a turn. Let it move for several frames. Follow a wire, then switch your attention to the empty space beside it.
3. Press **F** to freeze the result. Hold and release **Q** to blink between sides. Toggle **D** to judge how much of the difference comes from the finish.
4. Resume with **F**. Try **B** to change camera fitting or **M** to toggle temporal processing, one at a time. Allow history to rebuild after each change. Toggle the control back before the next test.

For a repeatable comparison on identical inputs, use [raw replay](../tools/arena/README.md#replay-your-own-raw-input). For the implementation, start with [how one pixel gets its correction](pipeline.md#the-spatial-correction).
