# Independent spatial models trained on Sintel

These two opt-in models use the existing [direct spatial path](https://github.com/daniel-h-0/ZeroSR/blob/arena-v0.5.0/docs/pipeline.md) from one real input to 1080p. They can replace the spatial stage in [Lines 4](https://github.com/daniel-h-0/ZeroSR/blob/arena-v0.5.0/docs/progress/README.md#lines-4-results). Both start from random weights and learn luma corrections to the cubic RGB base. They use no teacher, previous frames, game data or pretrained weights. Training and inference have no dependency on a private model.

| File | Input | Layers × channels | Coefficients | Convolution MACs per picture |
|---|---|---:|---:|---:|
| [Sintel20.z20](Sintel20.z20) | 960 × 540 | 4 × 16 | 7,488 | 970,444,800 |
| [Sintel15.z15](Sintel15.z15) | 1280 × 720 | 6 × 16 | 11,088 | 2,554,675,200 |

At 540p the new model saves 597,196,800 multiply-adds and two 16-channel passes per frame over ZeroSR20. At 720p it has the same dimensions as ZeroSR15. Model selection stays explicit. The game results favor these fits, especially the smaller one. Hard moving glyphs, synthetic turns and some cuts still favor the existing models. Start a fresh history when changing models.

## Windows comparison

In [Arena 0.5.0](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.5.0), press **F6** to compare the stock model on the left with Sintel on the right. Both use Lines 4 with Detail off and separate histories. **R** changes the input size and loads the corresponding models. **E** returns to the original Lines 2 and 3 comparison.

The [OpenMW viewer](https://github.com/daniel-h-0/ZeroSR/releases/download/arena-v0.5.0/ZeroSR-Lines.html) includes a stock versus Sintel comparison. The original Lines 2, 3 and 4 examples remain available in the same file.

## Replay

From the source checkout’s `direct15` directory, use the Windows replay executable with its normal shader and stock models. Each clip must contain `input.rgba`. Use clean clip output folders. Add a plus sign to the profile name for Detail.

```powershell
New-Item -ItemType Directory -Force -Path "$small\cores","$clip\cores" | Out-Null
Copy-Item -LiteralPath .\Sintel20.z20 -Destination "$small\cores"
Copy-Item -LiteralPath .\Sintel15.z15 -Destination "$clip\cores"
& $live --sr-lab $small 540 lines4 ZeroSR20.z20 Sintel20.z20
& $live --sr-lab $clip 720 lines4 ZeroSR15.z15 Sintel15.z15
& $python -I .\check.py $live --model .\Sintel20.z20
& $python -I .\check.py $live --model .\Sintel15.z15
```

The [Vulkan runner](https://github.com/daniel-h-0/ZeroSR/blob/arena-v0.5.0/vulkan/README.md) takes the path directly. For instance, run `"$exe" --packed-controller "$shaders" Sintel20.z20 "$small" lines4 compact - 7` for timestamps without saving raw output. Retain the [notice](NOTICE.txt) with the weights.

## Evidence and failure cases

These results come from desktop development runs of the two model hashes listed below, with the Lines 4 stroke filter. The release viewer uses separate D3D11 replays of the selected OpenMW crops. A change in a crop can differ from the full-frame result.

Compare each new model with the stock one at that size, using independent motion in both cases. Each OpenMW or OpenArena clip contains 24 frames. Exclude four startup frames and a four-pixel border. Pool RGB squared error per clip before converting to PSNR, then average paired differences in dB, weighting clips equally. The main reference integrates each 2 × 2 block of a 4K render. The native column instead compares the same outputs with the separately rendered 1080p frames. Wins are on the main reference through Lines 4, with Detail off throughout this table.

| Game and split | Input | Spatial only | Lines 4 | Lines 4 native | Wins | Lowest Lines 4 change |
|---|---|---:|---:|---:|---:|---:|
| OpenMW development | 540p | +0.534 | +0.084 | +0.051 | 10/10 | +0.004 |
| OpenMW development | 720p | +0.309 | +0.083 | +0.077 | 10/10 | +0.008 |
| OpenMW development | 720p 4× MSAA | −0.035 | +0.016 | +0.021 | 6/10 | −0.053 |
| OpenMW reserved | 540p | +0.607 | +0.058 | +0.042 | 6/6 | +0.035 |
| OpenMW reserved | 720p | +0.230 | +0.104 | +0.110 | 6/6 | +0.067 |
| OpenMW reserved | 720p 4× MSAA | +0.080 | +0.042 | +0.049 | 5/6 | −0.021 |
| OpenArena | 540p | +0.474 | +0.321 | +0.240 | 6/6 | +0.226 |
| OpenArena | 540p 4× MSAA | +0.155 | +0.069 | +0.022 | 6/6 | +0.010 |
| OpenArena | 720p | +0.320 | +0.256 | +0.235 | 6/6 | +0.199 |
| OpenArena | 720p 4× MSAA | +0.141 | +0.127 | +0.120 | 6/6 | +0.047 |

* Development used Fort, Jetty, Gust, Rush, Skiff, Thicket, Retrace, Keel, Orchid and Pine. The six-layer 540p fit improved the mean by only another 0.006 dB through Lines 4. The four-layer 720p fit lost 0.009 dB against stock on the MSAA group, so retain six layers there.
* The reserved comparison used Apex, Spirewalk, Marker, Strider, Fresco and Shell after choosing depths. These are three pairs of related camera paths. With Detail enabled on both sides, gains were 0.211, 0.137 and 0.054 dB in table order. Against spatial FSRCNNX x2 16-0-4-1 alone, the entire new Lines 4 path with Detail off gained 2.878, 1.229 and 0.583 dB. That comparison includes the benefit of temporal reconstruction.
* OpenArena used the first six world windows with HUD and messages removed. The two games, adjacent frames, multiple resolutions and repeated camera paths are correlated. Neither render is perfect ground truth. A correct 1080p feature can be displaced in the 4K render, especially on thin lines or text.
* On the single-sample procedural turn, warm RGB PSNR fell by 0.161 dB at 540p and 0.221 dB at 720p. On the first three pictures after the 540p cut at frame 16 it fell by 0.155 dB for one sample and 0.686 dB for four. On two changing-letter controls, mean character error increased from 26.75 to 28.71 levels at 540p and from 16.62 to 18.97 at 720p. Keep fonts and cut recovery separate from full-frame metrics.

### Desktop checks

The independent spatial CPU check covers four flat patches and four structured patterns, including borders. The largest observed channel error on D3D11 and Vulkan (32 and compact) was 1/255. On Fort at 540p and both 720p settings, the largest difference in warm PSNR between D3D11 and these Vulkan paths was under 0.0011 dB with Lines 4.

The RTX 5080 comparison used the compact Vulkan path using the packed controller and independent Lines 4 with Detail off. It used Fort without MSAA and eight pairs per height, reversing order in half the pairs. Each run has seven passes. Ignore pass zero and the first four pictures of each remaining pass, leaving 960 timestamps per variant. The table shows pooled median GPU times in milliseconds.

| Input | Stock spatial | New spatial | Stock complete | New complete | Paired change in complete median |
|---|---:|---:|---:|---:|---:|
| 540p | 0.154 | 0.110 | 1.108 | 1.063 | −0.049 to −0.041 |
| 720p | 0.191 | 0.190 | 1.370 | 1.368 | −0.005 to +0.004 |

The 720p time difference is inside run variation. These timestamps cover the GPU work in the runner only. Handheld throughput, game contention, power, pacing and display latency are unmeasured.

## Training recipe

**Sintel © copyright Blender Foundation | www.sintel.org**. [Sharing terms](https://durian.blender.org/sharing/) and [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). [Xiph source PNGs](https://media.xiph.org/sintel/sintel-4k-png/). Only trained coefficients are included. Keep the pictures, sampled patches and intermediate checkpoints outside the source tree.

From the source checkout’s `direct15` directory, use NumPy and Pillow for preparation, plus a CUDA PyTorch build for the fit. The tested training environment was Linux with PyTorch 2.8.0+cu128. Use fresh destination directories. The first command only prints a list. Supply the specified images as eight-digit PNG names in one directory or in `train/w1500/`, `train/w1780/` and the corresponding training and validation subdirectories.

```sh
python -I sintel.py list
python -I sintel.py prepare "$images" "$bank"
python -I train_sintel.py "$bank" "$output/540" --side 4 --depth 4
python -I train_sintel.py "$bank" "$output/720" --side 3 --depth 6
```

1. [Prepare](https://github.com/daniel-h-0/ZeroSR/blob/683286749146cbf85251ee6229505be20d9ede52/direct15/sintel.py) six consecutive 4096 × 1744 RGB8 frames every 280 frames starting at 1500. Training windows start before 15500. The remaining nine windows are for evaluation. Propose up to 96 random 192 × 192 crops per frame. Retain at most 32 with luma standard deviation at least three levels. Round display-space Rec.709 luma to bytes. Check the ordered PNG digests and the exact patch bytes before training. The two sets contain 9,354 and 1,728 patches from 300 and 54 frames. When a mounted drive reports an out-of-memory error while reading a patch file, the [loader](https://github.com/daniel-h-0/ZeroSR/blob/683286749146cbf85251ee6229505be20d9ede52/direct15/sintel.py) seeks to the last confirmed byte and reduces its request from 1 MiB to 64 KiB, then 4 KiB. A further failure stops the read. The [tests](https://github.com/daniel-h-0/ZeroSR/blob/683286749146cbf85251ee6229505be20d9ede52/direct15/test_sintel.py) cover partial reads and the retry limit. File length and digest checks still apply.
2. [Generate](https://github.com/daniel-h-0/ZeroSR/blob/arena-v0.5.0/direct15/train_sintel.py) the target by 2 × 2 area reduction. Make four inputs on the same lattice. On the raw 4 × 4 or 3 × 3 grid, use the central 2 × 2 average or center pixel, mix it equally with the cell average, or take the cell average alone. The fourth filter applies antialiased bicubic reduction to the target before rounding. Relative sampling weights in that order are 6/1/3/2 at 540p and 3/2/4/3 at 720p.
3. Train on 24 × 24 cells of 2 × 2 input samples with random transposition and horizontal and vertical flips. Use mean absolute luma error with a four-output-pixel crop on each edge. The [optimizer](https://github.com/daniel-h-0/ZeroSR/blob/arena-v0.5.0/direct15/sintel_fit.py) runs 28,672 steps of fused AdamW with batch 64, seed 248173 and cosine decay from 0.0018 to a 1.5% floor. The final convolution starts at zero. Deterministic cuDNN selection matters for repeatability.
4. Each output folder contains the serialized model, NumPy weights and a JSON receipt with hashes, configuration and validation scores. Evaluation removes six output pixels per edge. Each score contains pooled luma PSNR, mean absolute luma error and mean absolute luma error on pixels differing from the target's local 3 × 3 mean by more than 0.05 in normalized units. The bicubic comparator uses PyTorch with `align_corners=False`.

| Input | Center | Mixed | Area | Bicubic reduction |
|---|---:|---:|---:|---:|
| 540p bicubic baseline | 29.950 | 31.077 | 31.523 | 31.484 |
| 540p Sintel20 | 30.466 | 31.636 | 32.009 | 31.794 |
| 720p bicubic baseline | 29.987 | 32.238 | 33.363 | 33.485 |
| 720p Sintel15 | 30.952 | 33.071 | 33.999 | 33.992 |

These are validation luma PSNR values in dB on the sampled patches. Repeating both training jobs on the same system reproduced the weights and validation scores. Cross-platform bitwise agreement is untested.

```text
26493df3457fb884f2255b3305d137392341bb3580518f22c8e03dd96d388801  Sintel20.z20
fc4785a27e08e1ee3cd60ab8c7eacfd8673e557a37d3e5146aae72bbc53da37d  Sintel15.z15
```
