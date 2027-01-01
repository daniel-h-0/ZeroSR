# Spatial and recurrent model comparisons

The bridge accepts the external **ZeroSRNet** kit (`zsr_model.py`) and its plain `weights.npz` files. It writes ordinary RGBA8 prediction streams for the Windows arena. The [scorer](measure.py) also works with arbitrary predictions, independently of that kit. The kit and its weights are separate inputs, and a Python model file runs as code. Use a trusted local checkout. Tested with model source SHA-256 `8f2cd98ee4f791f847cc664908e043f97c3dd49660d5dcba71002394de2e2ce0` and PyTorch 2.8.0.

See the [native-render comparison](RESULTS.md) for the paired window experiment, cut recovery and a feedback failure on static graphics.

Use aligned low-resolution, native and supersampled renders. [Arena setup](../tools/arena/README.md) · [Experiment guide](../docs/comparing-networks.md)

[Reconstruction under motion](reconstruction/README.md) compares Merlin, Kestrel, Lark, Balanced and Lab 13 Full. The offline report shows 28 camera paths and both sides of 48 full-size skip and acceleration pairs. It isolates the network from the phase decision and tracks errors after the initial vote.

## ZeroSRCell export

The kit's `ZeroSRCell` (tested at `5600e502`, model source SHA-256 `6ef746ade121c7a10953bb083c033c2d0cc1ccb3262cfba0ab01fdac99b9805e`) exports a ready-to-run spatial core. Train with `zsr_train.py --arch cell --depth 6 --width 16` and the same spatial pairs as [the context experiment](CROP.md). Supply `--train`, `--val` and `--out`. Use the text file `model.z20` as written. The kit's `weights.npz` contains the unfolded first layer. The exporter subtracts each filter's mean across 36 taps so the correction for a flat input stays zero. No runtime model conversion is needed.

The checks below are independent. The first runs on a machine with PyTorch and the kit. The second requires NumPy and the built test runners. Use a **trusted** kit, since Python imports its code. The GPU check also accepts a direct 1.5× `.z15` with no kit. It creates a temporary clip and never changes the viewer defaults.

```powershell
& $python cell.py "$fit/model.z20" --kit $kit --weights "$fit/weights.npz"
& $python cell.py "$fit/model.z20" --d3d $exe --vulkan $replay --shaders $shaders `
    --backend 32 --backend 16 --backend compact --backend fast

# A fresh arena directory already contains input.rgba.
New-Item -ItemType Directory -Path "$clip/cores"
Copy-Item -LiteralPath "$fit/model.z20" -Destination "$clip/cores/trial.z20"
& $exe --sr-lab $clip 540 spatial ZeroSR20.z20 trial.z20
& $exe --sr-lab $clip 540 lines ZeroSR20.z20 trial.z20
```

Use a distinct filename because built-in names are resolved beside the executable. Compare `spatial/trial.rgba` and `lines/trial.rgba` with their corresponding baselines using the scorer below. To compare against other networks, use the same clip, refined motion, references, cut list and warmup for every method. The original `ZeroSRNet` models still use the prediction stream bridge.

One locally trained model (SHA-256 `5d6a6d0d5d32bb9fd3f7bebadd5d1097a4055c46a45cd1e42d5ff9f12a88485b`, 20,000 steps on train-s, CUDA placement as in CROP) matched the independent NumPy reference within 0.00011 levels out of 255 on flat, corner impulse, checkerboard and random luma. On eight 540p frames, Windows Direct3D and desktop Vulkan preserved alpha and four flat colours exactly. Each backend passed the [independent corner and interior checks](../networks/check.py). Across all output RGB bytes, Vulkan 32, 16, compact and fast differed from Direct3D by 0.000003, 0.00622, 0.02909 and 0.02909 levels on average, respectively. Maximum difference was one level. This checks the format and runtime math on an RTX 5080. It says nothing about mobile speed or which weights look best.

## Matched 2× replay

See [the training context experiment](CROP.md) for a reproducible synthetic input set and loss functions. Existing predictions can go straight to the scorer.

Start with a fresh scratch directory containing only `input.rgba` (960×540, top row first, real presented frames, tightly packed). Keep the 1920×1080 reference elsewhere. The two files need the same frame count and poses. A native second render and a reduced 4K render answer different questions. Score them separately.

Run the example in PowerShell from this folder. Supply the interpreter with NumPy and PyTorch, the built viewer, clip directory, trusted kit directory and three NPZ paths. Python can run in WSL if you translate paths. Omit `--device cuda` for CPU. The clip uses the independent motion estimator and **Detail off**.

```powershell
& $python check.py --kit $kit
& $exe --sr-field $clip 540 lines ZeroSR20.z20
& $exe --sr-trust $clip 540 lines ZeroSR20.z20
& $exe --sr-lab $clip 540 spatial ZeroSR20.z20
$field = "$clip/lines/ZeroSR20.field.f32"
& $python predict.py --kit $kit --input "$clip/input.rgba" --field $field `
    --trust "$clip/lines/ZeroSR20.trust.f32" `
    --net "s8=$small" --net "s16=$large" --net "t16=$temporal" `
    --ablate --out "$clip/cores" --device cuda
Copy-Item -LiteralPath "$clip/spatial/ZeroSR20.rgba" -Destination "$clip/cores/copy.rgba"
& $exe --sr-lab $clip 540 lines ZeroSR20.z20 copy.rgba s8.rgba s16.rgba
if ((Get-FileHash "$clip/lines/ZeroSR20.rgba").Hash -ne (Get-FileHash "$clip/lines/copy.rgba").Hash) {
    throw "external path differs"
}
& $python measure.py --truth $reference --field $field --height 540 --device cuda `
    --candidate "direct=$clip/spatial/ZeroSR20.rgba" --candidate "lines=$clip/lines/ZeroSR20.rgba" `
    --candidate "s8=$clip/cores/s8.rgba" --candidate "s8_lines=$clip/lines/s8.rgba" `
    --candidate "s16=$clip/cores/s16.rgba" --candidate "s16_lines=$clip/lines/s16.rgba" `
    --candidate "t16=$clip/cores/t16.rgba" --candidate "cold=$clip/cores/t16_cold.rgba" `
    --out "$clip/results.json"
```

Stop after any failed command. Include `FSRCNNX_x2_16-0-4-1.cnn` in both `--sr-lab` calls for a local comparison if that network is installed. Add its corresponding paths as candidates. The 720p scorer accepts 1280×720 input motion and 1080p outputs. The external model bridge deliberately runs the native 2× case only.

## Motion for training crops

A training patch can start between cells of the motion grid. For example, at input X = 37 the previous cell boundary is X = 36. Moving the crop back one pixel changes every motion lookup. [crop_motion.py](crop_motion.py) keeps the original sampling position and the neighboring motion cells needed at the edges. It reads motion measured on the whole frame.

### Export

Use Python 3.11 or newer and NumPy. Run from this directory. The script works with the [Arena 0.4.0 ZIP](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.4.0). Set `$exe` to the extracted `live.exe`, `$python` to the interpreter and `$clip` to a new directory containing `input.rgba`. This example needs at least eight 960 × 540 RGBA8 frames.

```powershell
& $exe --sr-field $clip 540 lines4 ZeroSR20.z20
& $exe --sr-trust $clip 540 lines4 ZeroSR20.z20
$field = "$clip/lines4/ZeroSR20.field.f32"
$trust = "$clip/lines4/ZeroSR20.trust.f32"
'[[0,37,112],[2,560,243]]' | Set-Content -Encoding ascii "$clip/windows.json"
& $python crop_motion.py "$clip/input.rgba" $field $trust "$clip/windows.json" "$clip/crops.npz"
```

Each triple gives the zero-based first frame, left and top in input pixels. The defaults are `--length 6` and `--extent 80`. For 1280 × 720, use `720` and `ZeroSR15.z15` in both arena commands, `ZeroSR15` in the two output paths and `--height 720` in the Python command. Use even origins such as `[[0,38,112],[2,560,244]]` so the 1.5× output starts on a pixel. The default output crop is then 120 × 120, compared with 160 × 160 at 540p.

The exporter validates both streams through their last record, prints the three input SHA-256 values and refuses to replace an existing archive. The raw field carries no source ID. Use the same frame order, profile and motion source for both exports and check the hashes against your replay. The archive contains motion and metadata only. Sample the input and training target separately at the recorded positions.

### History and sampling

The first frame in each window starts with zero motion and zero trust. A later zero trust value marks a reset. The archive keeps the vector at that frame so the motion data can be inspected. Discard prior history at the reset or split the window. Mask any sample that falls outside the available previous crop, even when it would be inside the full image.

For 80 × 80 inputs, each set of XY vectors uses 22 × 22 cells in float32, or 3,872 bytes. A dense 80 × 80 float16 XY field uses 25,600 bytes. The archive stores `cells` in window, frame, XY, row, column order. `offset` gives the crop origin in input pixels relative to its padded grid.

To expand up to 16 uninterrupted windows in PyTorch, run this from the comparison directory with `archive` set to the path of `crops.npz`.

```python
import numpy as np
import torch
from crop_motion import expand_cells

with np.load(archive, allow_pickle=False) as data:
    batch = np.flatnonzero((data["trust"][:, 1:] > 0).all(axis=1))[:16]
    if not len(batch):
        raise ValueError("no uninterrupted windows")
    grids = torch.from_numpy(data["cells"][batch])
    offset = torch.from_numpy(data["offset"][batch])
    height = int(data["height"])
    output_xy = expand_cells(grids, offset, height)
    input_xy = expand_cells(grids, offset, height, output=False)
```

Both arrays contain current-to-previous motion in **input pixels**. To sample the previous 1080p prediction, add `output_xy * (1080 / height)` to the output coordinates. Use `input_xy` with a trainer that expects its own low-resolution field. Interpolating that field again can smooth motion boundaries.

### Full-frame comparison

We replayed two 24-frame [OpenMW inputs](../docs/progress/README.md#lines-4-results) with Arena 0.4.0, Lines 4, independent motion and Detail off on an RTX 5080. The CPU comparison used PyTorch 2.8.0. We expanded the original full field onto the output grid and took each requested crop. We measured the largest absolute difference from that reference in either vector component, in input pixels.

| Route | Windows | Origin rounded down to a multiple of four | Original origin and neighboring cells |
|---|---:|---:|---:|
| Gust, 540p | 20 | 9.9530 | 0 |
| Jetty, 720p | 8 | 0.1751 | 0.000578 |

The [replay record](crop-replay.json) lists every window, the source and stream hashes, and mean and peak differences for both grids. Use its `windows` array as your JSON input to repeat the selection. It includes all four corners and all supported positions within a cell. Each six-frame window contributes five transitions. All 140 had positive trust. The input-grid results matched exactly at both sizes. The test checks sampling alignment. It does not measure the accuracy of the original motion or the quality of a trained model.

Run `python test_crop_motion.py` for bounds, overlapping windows, resets and damaged records. Run `python check.py` or `python check.py --device cuda` to compare direct expansion with a whole-frame interpolation on both grids.

## Comparison controls

* **Single frame.** Both external widths get the same rounded Rec. 709 luma. Restore colour by replacing luma in the same Catmull-Rom interpolation of the current RGB. Clip to display range and round to bytes. The external route checks what happens when each spatial prediction is given to the same [Lines](../docs/offline-pipeline.md) controller.
* **Recurrent.** Score the direct recurrent output against Lines. It already has its own feedback loop. Carry its unrounded, unclipped luma between real frames, with no reference images, scoring annotations, game vectors or generated frames. At startup use the kit's zero-confidence initialization. `--ablate` adds a copy with history reset on every frame. `--reset never` retains state after startup. The manifest records all resets.
* **Cuts.** With `--reset auto` and `--trust`, the recurrent model resets on an exact zero from [HistoryCut](../shaders/history.hlsl). It does not use Lines' partial blend weights. Without the file, the bridge retains the original 16×16 photometric and mean colour test in float for reproducing earlier studies. That approximation lacks the motion and contrast checks and can differ at hardware filtering thresholds. Always identify the policy in a comparison.
* **Trust records.** Export `--sr-field` and `--sr-trust` with identical inputs, frame order, profiles and builds into a fresh directory. From frame 1 each trust record has six little-endian 32-bit floats in order of history trust, slow-motion allowance, alias guard, signed detail ratio, presentation bit and smoothed slope measure. Only the first drives recurrent resets. File lengths and value checks catch malformed records. The streams lack frame IDs, so compare the input, field and trust hashes across runs. Both diagnostics force a GPU readback and are unsuitable for timing.
* **Optional feedback guard.** For a second recurrent run use `--feedback hold` and a new output directory. It fades feedback at very low estimated motion and reuses the previous prediction for exactly repeated RGB neighborhoods. With `--ablate`, the every-frame reset control stays independent of that setting. The default is `--feedback stock`. Always compare the same net and the same field, and confirm identical reset indices and cold hashes between runs.
* **Motion.** For each current frame from index 1, the arena writes 16 little-endian camera floats and then four floats per 4×4 input cell in row-major order. At 540p this is 518,464 bytes per pair. Only the first two cell values are displacement, in input pixels, current to previous. Interpolate directly to output pixel centers and scale both components. The last two values are matching error and squared length. Inference uses the valid fraction of the four output samples per input pixel as confidence. A valid coordinate can still be occluded. The [coarse pair format](../vulkan/README.md#optional-zerofg-motion) is different. For a 720p checked comparison, regenerate the refined field with `lines-checked` and the matching `motion.bin`, split discontinuous captures at resets and keep an independent replay.
* **Verification.** Both tools record hashes while streaming. Compare the field, outputs and inputs with the run manifest. Byte counts and vector length checks catch many layout errors but cannot identify a different same-sized clip. Always regenerate the field from the clip being scored.

## Scoring and interpretation

The default border is four **output** pixels. `--warmup 4` separates the initial frames from steady state. Pass each known cut as `--cut 16` to the scorer only, using the first frame index of the new shot. The scorer separates the cut frame and recovery ages 1–3. A transition belongs to its current frame, including age 3 to 4. No transition crosses a cut. Each row retains its shot age and the sums needed to pool clips.

For the same current points and times, compute RGB and luma PSNR from pooled squared errors, mean absolute error in byte levels, and two absolute changes in **signed luma error**. One compares the same screen coordinate. The other bilinearly samples the previous signed error at the estimated previous location, excluding samples outside the trusted previous crop. Divide by the actual number of valid samples. `coverage` is this count over all eligible current pixels on transitions. A missing denominator or an infinite PSNR appears as JSON null. Check MSE for a perfect match.

Report both temporal metrics, coverage and per-pixel examples. Using the same flow to reconstruct and score can favour mistakes consistent with that flow. Screen error is especially useful on labels. A lower temporal error alone can also reward a softer prediction. These are offline quality measurements. They include no end-to-end mobile timing.
