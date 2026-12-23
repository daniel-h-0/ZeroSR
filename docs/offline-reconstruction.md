# The offline reconstruction: a worked example

> **This is the offline reconstruction ("Lines"), for recorded frames without jitter. No DroidDeck release runs it.** For the temporal stage on a device read [How ZeroSR adds up frames](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/main/integration/droiddeck-dev/zerosr/TEMPORAL.md). The images and hashes use [arena v0.1.0](https://github.com/daniel-h-0/ZeroSR/tree/76642c3). [Lines 2 and Lines 3 results](progress/README.md) use v0.2.0.

[Overview](../README.md) · [Inside the pipeline](offline-pipeline.md) · [Comparing new models](comparing-networks.md) · [Arena](../tools/arena/README.md)

The diagonal rope in this OpenMW scene is narrower than a pixel in parts of the 540p input. As the camera turns, some sample positions fall on the rope and others on the sky. The input shows a series of dots along the diagonal.

**Input** · 80 × 28 crop from a 960 × 540 frame

<img src="figures/rope-input.png" width="480" alt="The top diagonal to the figure breaks into dots in the low-resolution input." />

**Reference** · independent 4K render reduced to 1080p

<img src="figures/rope-ref.png" width="480" alt="The same diagonal forms a thin, almost continuous rope against the sky." />

ZeroSR uses the current and earlier color frames, with optional motion estimates from ZeroFG. It needs no future frame, depth buffer, camera angles or changes to the game’s sampling pattern. Only the scoring step uses the reference.

## Single-frame reconstruction

**Spatial only** · ZeroSR20 · 18.47 RGB error

<img src="figures/rope-spatial.png" width="480" alt="The single-frame upscale resolves the figure but leaves the rope in segments." />

The Catmull–Rom filter interpolates red, green and blue between neighboring pixels. A small network predicts a brightness correction from the input and adds it to all three channels.

This spatial correction can refine an edge. A single frame may give too little information to distinguish a continuous rope from separate dots.

## Motion compensation

If the rope moves half an input pixel to the right, its previous position is half a pixel to the left. Aligning the frames places older samples between the current sample positions. Repeated identical frames add no new sample positions.

![Diagram. The samples of this frame miss a thin rope. The samples of the last frame, moved along with the picture, lie between them, and one of them hits the rope.](figures/samples.svg)

ZeroSR estimates local motion and fits a camera rotation across many patches. Where they disagree, the local estimate can account for an independently moving character. As the character moves away, ZeroSR limits how much of its color carries over to the newly visible background. The HUD can stay fixed throughout the turn.

ZeroSR stores two forms of history.

- **Game frames.** Lines retains the original sample positions and reads four nearby brightness samples from each of up to four frames, including the current one.
- **Previous reconstruction.** ZeroSR aligns the previous 1080p image, bounds the color change and selects a blend weight at each pixel. An incorrect estimate can persist through this feedback.

## Effect of history length

Each run ends on frame 21 of the Ebonheart turn. Only the starting frame changes. The model, target pose and crop are fixed, with Detail off.

**Two real frames** · 20–21 · 15.04 RGB error

<img src="figures/rope-two.png" width="480" alt="With one earlier view the gaps shrink, but the top rope still breaks near the figure." />

**Four real frames** · 18–21 · 13.30 RGB error

<img src="figures/rope-four.png" width="480" alt="After three earlier views the diagonal extends farther down to the figure." />

**Played from the start** · 0–21 · 12.60 RGB error

<img src="figures/rope-warm.png" width="480" alt="The long replay connects more of the diagonal, leaving uneven thickness." />

| First frame | Frames through 21 | RGB error ↓ |
|---|---:|---:|
| 21 | 1 | 18.47 |
| 20 | 2 | 15.04 |
| 19 | 3 | 14.72 |
| 18 | 4 | 13.30 |
| 0 | 22 | 12.60 |

On the first frame, Lines matched the spatial model across the image. The last two runs share the same four most recent inputs, yet their errors differ. Earlier frames still affect the previous reconstruction and other stored state. Restarting the replay resets all of that state together.

The score is root mean square RGB error in the crop, on a 0–255 scale. Lower is better. The crop was selected for a large local difference. [Replay procedure](offline-pipeline.md#ebonheart-replay-procedure) · [Full results](offline-results.md)

## RGB values at two adjacent pixels

At output coordinate **(1080, 584)** the spatial estimate is close to the color of the sky. The reference pixel lies on the rope.

| Step | Red | Green | Blue |
|---|---:|---:|---:|
| Spatial only | 192 | 208 | 231 |
| Lines, played from the start | 99 | 108 | 117 |
| Lines with Detail | 95 | 104 | 113 |
| Reference | 98 | 96 | 91 |

At **(1079, 583)**, one pixel diagonally above and to the left, the reference green value is **86**. The spatial estimate is **78**. Lines darkens it too far, to **51**.

**Lines with Detail** · same frame · 13.00

<img src="figures/rope-ly49.png" width="480" alt="The optional finish emphasizes local contrast along the rope and the figure." />

The `+` in `lines+` enables Detail. The pass increases local contrast and slightly increases error in this crop. ZeroSR saves the reconstruction before this pass for the next frame.

## Rope separation, frame 16

The two ropes are closer together in frame 16. Lines fills part of the gap with dark flecks.

**Pivot 2 with Detail** · 6.35

<img src="figures/pair-pc20.png" width="480" alt="Two sloping cables with a clear band of pale sky between them." />

**Lines with Detail** · 9.78

<img src="figures/pair-ly49.png" width="480" alt="Dark flecks appear in the narrow gap between the cables." />

**Reference**

<img src="figures/pair-ref.png" width="480" alt="Two thin parallel ropes remain separate." />

The [Balmora HUD comparison](gallery.md#pivot-2-vs-lines-with-detail-enabled) measures both reconstruction error and changes in that error between frames.

## Arena controls

1. Open [live.exe](../tools/README.md), press **S** for Pivot 2 and Lines, then **R** for 540p. The built-in world has its own fence and wires. The OpenMW recordings stay outside the download.
2. Press **V** to select a turn. Allow several frames for history to accumulate, then check for gaps in the wires and stray pixels beside them.
3. Press **F** to freeze the result. Hold **Q** to display side B. Toggle **D** to compare the same frame with and without Detail.
4. Resume with **F**. Toggle **B** for camera fitting or **M** for temporal processing. Change one setting at a time and allow the history to rebuild.

[Raw replay](../tools/arena/README.md#raw-rgba8-replay) · [Spatial correction](offline-pipeline.md#spatial-correction)
