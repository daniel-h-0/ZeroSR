# Comparing your own network

> For controlled comparisons, [export the cut decisions and test an external model](../comparison/README.md). To compare the history filters, run `lines3` and `lines4` with Detail off and keep the spatial model fixed. Use `lines2` to reproduce the earlier baseline.

[Reconstruction example](offline-reconstruction.md) · [Pipeline](offline-pipeline.md) · [Measurements](offline-results.md) · [Windows arena](../tools/arena/README.md)

Run the candidate model on a held-out clip in its own framework. The Windows arena can replay the predictions through ZeroSR’s motion and history code without a shader port.

## Models and training methods

| Topic | Implementation and results |
|---|---|
| Optional FSRCNNX comparison | The [portable build](../tools/arena/package.ps1#L14-L25) contains the ZeroSR, Sintel, Grid and Grid Lite models. FSRCNNX appears as an optional comparison, including the `spatial` rows in [streams.json](streams.json). |
| Direct model training | We fitted the two compact networks to [ArtCNN predictions and supersampled synthetic targets](../networks/NOTICE.txt). Training used synthetic scenes and procedural patches. The 2× fit also targeted gradients and consistency under a one-pixel shift. These are single-frame networks. |
| Temporal training | The temporal controllers learn from synthetic histories. The Lines fit used saved Pivot reconstructions, motion and real sample positions from the renderer. Its training examples predict one update with a supplied history. At runtime, each reconstruction affects the next frame. |
| Training through successive predictions | Training through a sequence lets the loss reflect how a prediction influences later predictions. It tests a different idea from fitting one update against fixed histories. Compare repeated inference over long clips to expose drift. |
| Spatial and temporal accuracy | The controller learned the error patterns of the direct cores. A different spatial model can change which details it should keep. Compare single frames, then apply the same controller, then consider adapting it. |

An earlier development test illustrates the last point. With **six held-out OpenMW camera routes at 540p**, ZeroSR20 with Resolve 2 and Detail led spatial FSRCNNX 16 by **1.820 dB**. Giving FSRCNNX the same Resolve 2 and Detail reduced the lead to **0.448 dB**. At 720p with 4× MSAA the matched difference was just **0.030 dB**. These are mean RGB PSNR differences against reduced 4K, omitting frames 0–3. The world was paused while the camera moved. These earlier results describe that specific controller and test set. They do not rank a new model.

## Spatial model evaluation

The numbers 8 and 16 in descriptions such as *width 16* count feature channels in a hidden layer. Depth is the number of successive layers. Record both, along with the input grid size, when comparing model costs.

Start at **540p → 1080p** for a 2× network. At 720p that network outputs 1440p. Reducing it to 1080p adds a filter and a cost that the direct 1.5× model avoids. Report that experiment separately.

1. Put consecutive 960 × 540 game frames in `clip\input.rgba`. Keep the high-resolution reference separate.
2. Run the candidate once per frame, in order. Write `clip\cores\candidate.rgba` with one 1920 × 1080 prediction for each input. Both files are headerless, top-down, tightly packed RGBA8 with opaque alpha. Each frame uses 2,073,600 input bytes or 8,294,400 prediction bytes.
3. If the candidate outputs only luma, fix the color conversion for all comparisons. For example, take Catmull–Rom RGB, subtract its Rec. 709 luma from all three channels, add the predicted luma and clamp. Use the same range, pixel centers and rounding. Record whether the model outputs absolute luma or a residual.
4. From the [extracted Windows tools](../tools/README.md), run the following once per fresh clip directory.

```powershell
.\live.exe --sr-lab .\clip 540 spatial ZeroSR20.z20
.\live.exe --sr-lab .\clip 540 lines ZeroSR20.z20 candidate.rgba
```

Compare `spatial\ZeroSR20.rgba` with `cores\candidate.rgba` for single-frame quality. Then compare `lines\ZeroSR20.rgba` with `lines\candidate.rgba` for the effect of the same temporal pipeline on each. All four paths are under `clip`. Use a unique filename stem per candidate. The [reader](../tools/arena/core_lab.h#L164-L197) takes a bare filename and checks size. Verify frame order separately.

**Sanity check.** Copy the spatial ZeroSR20 stream to `cores\candidate.rgba` before the second command. On the 24-frame `gust-540` replay, the in-process and [external prediction](../tools/arena/core_lab.h#L246-L258) routes through Lines returned identical 199,065,600-byte streams. Both had SHA-256 `e6c9e4f2c873e919302f56e341a29b9e2dac5a564f871764c8763c8cd14dfc6f`. This validates the comparison path on that run. File replay excludes the candidate's inference cost, and `--sr-bench` requires an in-process model.

## Recurrent model evaluation

If the model reads its own previous output, first compare its **finished sequence** directly with Lines, Detail off. Running that sequence through Lines as well introduces a second feedback loop. Label that as a separate experiment.

Keep a spatial checkpoint and its recurrent counterpart. Measure both with the same input range, channel conversion and targets. Where supported, compare the recurrent model with history reset each frame against the same model with history enabled. That isolates the contribution of state after training. Include the first frame after each cut in a separate reset check.

### Motion export from the arena

The [field export](../tools/arena/core_lab.h#L275-L302) can supply a second motion source alongside any offline optical flow used for training. For a continuous 540p clip run

```powershell
.\live.exe --sr-field .\clip 540 lines ZeroSR20.z20
```

`clip\lines\ZeroSR20.field.f32` contains one record per adjacent pair, starting with frame 1 looking into frame 0. Each record has 16 little-endian float32 camera values followed by a row-major grid of four float32 values per 4 × 4 input cell. At 540p that's 240 × 135 cells and 518,464 bytes per pair. [The shader](../shaders/history.hlsl#L889-L892) stores backward X and Y in input pixels, a local matching error and the squared length of the final vector. The last two values are diagnostics. Neither is an occlusion mask.

For a 2× prediction, interpolate the field at the corresponding pixel centers and double both displacement components before sampling the previous 1080p prediction. Test a known horizontal shift to check sign and units. This is the **refined ZeroSR field**. The optional [coarse ZeroFG records](offline-pipeline.md#zerofg-motion-records) have a different layout and resolution.

### Training crop size and motion coverage

The [motion crop exporter](../comparison/README.md#motion-for-training-crops) preserves full-frame sampling positions and history resets. Its [replay measurements](../comparison/README.md#full-frame-comparison) isolate the error from rounding a crop origin. The test below measures how much of the previous image the trainer can reach.

A fixed training window can discard matches that remain on screen during a camera turn. The full frame can still contain the matching sample. We checked the 23 exported fields from `gust-540`. For each 48 × 48 input crop we asked whether a sample's previous location falls inside the same crop. Then we allowed extra context on each side while keeping the scored center fixed.

| Available previous image | In bounds out of 662,400 | Share |
|---|---:|---:|
| Same 48 × 48 window | 456,625 | 68.93% |
| 8 extra pixels per side | 579,456 | 87.48% |
| 16 extra pixels per side | 635,599 | 95.95% |
| 24 extra pixels per side | 646,176 | 97.55% |
| Whole 960 × 540 frame | 646,567 | 97.61% |

For reproduction, tile the upper 960 × 480 with 48 × 48 squares starting at the origin. Use one center `(4i + 2, 4j + 2)` per motion cell. Add its X and Y displacement. Count the result if it lies between the first and last pixel centers of both the expanded window and the real image, inclusive. The 240 × 120 centers over 23 pairs give the denominator above. In the 16-pixel case, read an 80 × 80 region but score the same central 48 × 48.

This test measures geometric access to a previous sample on one turn, one frame back, with one motion field source. It does not establish motion accuracy, visibility or image quality. A separate test can train with wider context, score the center and evaluate long full-frame sequences.

## Reporting requirements

- **Data.** Keep entire games or routes aside. Identify native low-resolution renders, filtered reductions and video-derived pairs separately. Record frame range, hashes, input antialiasing and reference construction.
- **Quality.** Use the same target, crop, color space and warm-up for every method. Report luma and RGB scores separately. Keep startup and cut recovery visible alongside steady-state scores.
- **Stability.** State whether the metric follows motion or uses fixed screen coordinates. For a masked, motion-aligned score, sum the weighted errors and divide by the sum of valid weights. Report valid coverage too. A zero-weight region supplies no evidence. The [screen-space HUD metric](offline-results.md#crop-coordinates-and-references) uses fixed coordinates.
- **Failure cases.** Check thin wires against the sky, gaps between parallel wires, disappearing subtitles, moving foregrounds, sudden stops and newly visible backgrounds. Save examples of both gains and regressions.
- **Cost.** Count motion, inference, conversion, synchronization and the finish. Separate resident GPU timings from end-to-end time. A recurrent first layer may have to wait for motion that the current spatial pass can overlap.

The [CNN1 converter](../tools/arena/cnn_export.py#L1-L15) describes a single-luma-input network with four output phases. A training checkpoint with additional history and confidence inputs needs its own runtime binding. The raw prediction test measures image quality before runtime integration.

## Thin-stroke training data

A separate training experiment collects 5 × 5 luma neighborhoods before the Lines 4 display pass. It pairs current observations with four neighbors from the preceding frame using known camera motion. The target comes from a separate render. Arena 0.4.0 introduced the fitted [stroke filter](../matched/STROKES.md) for the displayed image only, and Arena 0.10.0 fitted it anew. The published [Lines 4 profile](progress/README.md#lines-4-results) still uses the existing recurrent weights.

The collection plan covers 19 procedural scenes at two input sizes with one or four samples per pixel, for 76 configurations. Each sequence contains 38 frames. Collection starts at frame 4, retaining up to 2,048 individual neighborhoods and 768 aligned pairs per eligible frame. Only unambiguous rigid regions contribute pairs.

The presentation fit reserves `curve_spokes`, `curve_wicket`, `vine`, `brass` and `lichen` for validation. Some scenes informed the earlier recurrent controller. Full game replays and the [gap and color charts](../tools/diagnostics/README.md) remain separate checks. Selected neighborhoods omit inactive pixels and the final display blend, so a lower training loss alone cannot establish an improvement on complete frames. The training collector and raw data stay outside the portable tools.
