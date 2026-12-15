# Compare spatial and recurrent cores

The bridge accepts the external **ZeroSRNet** kit (`zsr_model.py`) and its plain `weights.npz` files. It writes ordinary RGBA8 prediction streams for the Windows arena. The [scorer](measure.py) also works with arbitrary predictions, independently of that kit. The kit and its weights are separate inputs, and a Python model file runs as code. Use a trusted local checkout. Tested with model source SHA-256 `8f2cd98ee4f791f847cc664908e043f97c3dd49660d5dcba71002394de2e2ce0` and PyTorch 2.8.0.

See the [native-render comparison](RESULTS.md) for the paired window experiment, cut recovery and a feedback failure on static graphics.

Supply aligned low-resolution, native and supersampled renders of your own. Start with [the arena](../tools/arena/README.md) and the [experiment guide](../docs/experiments.md).

## A directly loadable cell model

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

One locally trained model (SHA-256 `5d6a6d0d5d32bb9fd3f7bebadd5d1097a4055c46a45cd1e42d5ff9f12a88485b`, 20,000 steps on train-s, CUDA placement as in CROP) matched the independent NumPy reference within 0.00011 levels out of 255 on flat, corner impulse, checkerboard and random luma. On eight 540p frames, Windows Direct3D and desktop Vulkan preserved alpha and four flat colours exactly. Each backend passed the [independent corner and interior checks](../direct15/check.py). Across all output RGB bytes, Vulkan 32, 16, compact and fast differed from Direct3D by 0.000003, 0.00622, 0.02909 and 0.02909 levels on average, respectively. Maximum difference was one level. This checks the format and runtime math on an RTX 5080. It says nothing about mobile speed or which weights look best.

## A matched 2× run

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

## Keep the tests independent

* **Single frame.** Both external widths get the same rounded Rec. 709 luma. Restore colour by replacing luma in the same Catmull-Rom interpolation of the current RGB. Clip to display range and round to bytes. The external route checks what happens when each spatial prediction is given to the same [Lines](../docs/pipeline.md) controller.
* **Recurrent.** Score the direct recurrent output against Lines. It already has its own feedback loop. Carry its unrounded, unclipped luma between real frames, with no reference images, scoring annotations, game vectors or generated frames. At startup use the kit's zero-confidence initialization. `--ablate` adds a copy with history reset on every frame. `--reset never` retains state after startup. The manifest records all resets.
* **Cuts.** With `--reset auto` and `--trust`, the recurrent model resets on an exact zero from [HistoryCut](../history.hlsl). It does not use Lines' partial blend weights. Without the file, the bridge retains the original 16×16 photometric and mean colour test in float for reproducing earlier studies. That approximation lacks the motion and contrast checks and can differ at hardware filtering thresholds. Always identify the policy in a comparison.
* **Trust records.** Export `--sr-field` and `--sr-trust` with identical inputs, frame order, profiles and builds into a fresh directory. From frame 1 each trust record has six little-endian 32-bit floats in order of history trust, slow-motion allowance, alias guard, signed detail ratio, presentation bit and smoothed slope measure. Only the first drives recurrent resets. File lengths and value checks catch malformed records. The streams lack frame IDs, so compare the input, field and trust hashes across runs. Both diagnostics force a GPU readback and are unsuitable for timing.
* **Optional feedback guard.** For a second recurrent run use `--feedback hold` and a new output directory. It fades feedback at very low estimated motion and reuses the previous prediction for exactly repeated RGB neighborhoods. With `--ablate`, the every-frame reset control stays independent of that setting. The default is `--feedback stock`. Always compare the same net and the same field, and confirm identical reset indices and cold hashes between runs.
* **Motion.** For each current frame from index 1, the arena writes 16 little-endian camera floats and then four floats per 4×4 input cell in row-major order. At 540p this is 518,464 bytes per pair. Only the first two cell values are displacement, in input pixels, current to previous. Interpolate directly to output pixel centers and scale both components. The last two values are matching error and squared length. Inference uses the valid fraction of the four output samples per input pixel as confidence. A valid coordinate can still be occluded. The [coarse pair format](../vulkan/README.md#optional-zerofg-motion) is different. For a 720p checked comparison, regenerate the refined field with `lines-checked` and the matching `motion.bin`, split discontinuous captures at resets and keep an independent replay.
* **Verification.** Both tools record hashes while streaming. Compare the field, outputs and inputs with the run manifest. Byte counts and vector length checks catch many layout errors but cannot identify a different same-sized clip. Always regenerate the field from the clip being scored.

## Read the results

The default border is four **output** pixels. `--warmup 4` separates the initial frames from steady state. Pass each known cut as `--cut 16` to the scorer only, using the first frame index of the new shot. The scorer separates the cut frame and recovery ages 1–3. A transition belongs to its current frame, including age 3 to 4. No transition crosses a cut. Each row retains its shot age and the sums needed to pool clips.

For the same current points and times, compute RGB and luma PSNR from pooled squared errors, mean absolute error in byte levels, and two absolute changes in **signed luma error**. One compares the same screen coordinate. The other bilinearly samples the previous signed error at the estimated previous location, excluding samples outside the trusted previous crop. Divide by the actual number of valid samples. `coverage` is this count over all eligible current pixels on transitions. A missing denominator or an infinite PSNR appears as JSON null. Check MSE for a perfect match.

Read both temporal measures beside coverage and individual pixels. Using the same flow to reconstruct and score can favour mistakes consistent with that flow. Screen error is especially useful on labels. A lower temporal error alone can also reward a softer prediction. These are offline quality measurements. They include no end-to-end mobile timing.
