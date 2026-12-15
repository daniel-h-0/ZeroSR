# Foliage during a camera turn

[ZeroSR](../../../README.md) · [OpenMW camera paths](../README.md#additional-openmw-camera-paths) · [Scores and hashes](../../../tools/diagnostics/motion-65.json) · [Occlusion test](../../../tools/diagnostics/OCCLUSION.md)

This page compares motion providers in **Arena 0.7.0**. The [0.8.0 comparison](../history/README.md#foliage-on-gale) holds motion fixed and changes the upscaler.

On the Gale route in OpenMW, a gap in the leaves flickers for one frame. Compare the **center of the middle row**. Mode 64 brings bright sky into the foliage. Mode 65 keeps the leaf dark. Both versions lose fine detail along the edges.

## Frames 6 to 8

Each image magnifies 32 × 20 output pixels eight times by repeating pixels. The crop starts at (1673, 603). The columns show how two versions of Neuron+ affect the **same ZeroSR upscaler**. Neither column contains interpolated frames.

Frame | Mode 64 | Mode 65 | Reduced 4K
---:|:---:|:---:|:---:
6 | <img src="gale-0-6-64.png" width="256" alt="Frame 6, mode 64"> | <img src="gale-0-6-65.png" width="256" alt="Frame 6, mode 65"> | <img src="gale-0-6-truth.png" width="256" alt="Frame 6, reduced 4K">
7 | <img src="gale-0-7-64.png" width="256" alt="Frame 7, mode 64"> | <img src="gale-0-7-65.png" width="256" alt="Frame 7, mode 65"> | <img src="gale-0-7-truth.png" width="256" alt="Frame 7, reduced 4K">
8 | <img src="gale-0-8-64.png" width="256" alt="Frame 8, mode 64"> | <img src="gale-0-8-65.png" width="256" alt="Frame 8, mode 65"> | <img src="gale-0-8-truth.png" width="256" alt="Frame 8, reduced 4K">

[Wider view of the reference](context.png) · The test pixel is (1689, 613) in the 1920 × 1080 output. Coordinates and frames start at zero.

| Green level at that pixel | Independent | Mode 64 | Mode 65 | Reduced 4K | Native 1080p |
|---|---:|---:|---:|---:|---:|
| Frame 6 | 71 | 71 | 71 | 71 | 70 |
| Frame 7 | 42 | 189 | 41 | 42 | 54 |
| Frame 8 | 37 | 37 | 37 | 45 | 49 |

At frame 7 the refined horizontal motion changed from 94.135 to 94.283 input pixels. That small shift moved the 2 × 2 sampling footprint across a column boundary. The renderer then rejected the bright history sample. In the wider 128 × 80 crop, mean absolute RGB error fell only from 9.7110 to 9.6849. The independent estimate scored 9.6841.

## Effect of input antialiasing

These crops show frame 7 at the same location. Each row uses its own 720p input and motion records. The reference is the same as above.

Input | Independent | Mode 64 | Mode 65
---|:---:|:---:|:---:
1 sample | <img src="gale-0-7-0.png" width="256" alt="Frame 7, independent"> | <img src="gale-0-7-64.png" width="256" alt="Frame 7, mode 64"> | <img src="gale-0-7-65.png" width="256" alt="Frame 7, mode 65">
4× MSAA | <img src="gale-4-7-0.png" width="256" alt="Frame 7, independent"> | <img src="gale-4-7-64.png" width="256" alt="Frame 7, mode 64"> | <img src="gale-4-7-65.png" width="256" alt="Frame 7, mode 65">

At 4× MSAA the independent green value rose to 132. Modes 64 and 65 returned 189 and 41. The blue channel changed by 163 levels between the two shared runs.

## Six OpenMW routes

The research run used the fast-turn Lines 4 shaders from `0e1f85d4`, stock ZeroSR15 and Detail off. Neuron+ `f951ff63` supplied motion from 720p frames on the host with GCC at `-O3`. Each of six routes ran at one sample and 4× MSAA. Out of 276 real-frame pairs, **nine records changed** between modes 64 and 65. Of 2,895 output positions that changed by more than 16 levels in any channel, 2,890 came from Gale.

| Reference | Independent | Mode 64 | Mode 65 |
|---|---:|---:|---:|
| Reduced 4K | 35.85141 | 35.84812 | 35.84815 |
| Native 1080p | 34.63946 | 34.64000 | 34.63998 |

These are mean full-frame RGB PSNR scores in dB. Higher is better. Each replay starts with a fresh history. Average frames 4–23, then weight the twelve runs equally. Both shared modes trailed independent motion against reduced 4K. Their order against native 1080p reversed. The differences are too small to select a default.

On the single-sample inputs, mode 65 lost 0.0434 dB on Cinder and gained 0.0238 dB on Swoop relative to independent motion. Modes 64 and 65 sent identical records on both runs. Those differences measure the effect of sharing motion.

We replayed both Gale inputs through [Arena 0.7.0](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.7.0) on Windows D3D11 with an RTX 5080. The SHA-256 hashes of all six 24-frame output streams matched the research run at `03c93ef1`. The screenshots above use those replays. See the [turn measurements](../../../tools/diagnostics/HISTORY.md#mode-65-turns-and-openmw) for a separate test against known geometry. The measurements exclude device costs and live transfer.
