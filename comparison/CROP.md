# Training crop size for recurrent models

The two 2× training runs use 48 × 48 and 80 × 80 input crops. Both predict full sequences and score the central 96 × 96 output pixels. The larger crop adds 16 input pixels per side, so more previous-frame samples remain available during camera or object motion.

For clips with measured motion, [export the field from the full replay](README.md#motion-for-training-crops) before selecting patches. The synthetic comparison below uses known trajectories.

## Data

[synthetic.py](synthetic.py) generates two translating layers with edges, spots, textured regions, thin shapes and optional occlusion. Source samples use point, four-sample or area filtering, selected once per sequence. The targets average four finer samples per output pixel. Backward motion comes from the dominant analytic surface at each input location. The two-layer approximation can be wrong at partially covered samples and disocclusions. This is a training stimulus. No game frames, evaluation fonts, scene scripts or teacher weights enter it.

```powershell
& $python synthetic.py --out $newDirectory
```

The default CUDA run writes about 1.7 GiB. For a small check use `--train 8 --val 8 --device cpu`. For each split, `-80.npz` stores the original sequence, `-48.npz` the exact middle crop of that sequence, and `-s.npz` the flattened 48×48 spatial pairs. There are 3,072 training sequences and 128 validation sequences of six frames each. Both spatial widths see all 18,432 training frames. Use independent captures only for evaluation.

| Split | SHA-256, local PyTorch 2.8.0 CUDA run |
|---|---|
| train-80 | `3736be809b520a4a512d405aa8e5c45c9904dea24bc1e28d01239827ac8f630a` |
| train-48 | `229b765986256bf17f00ef69083bcbe763786f51903d4cd10c7e4d19d68ad424` |
| train-s | `687febb2a032fcfea57e64d56a84a4f546fc16a2caa2541eb975e9854656d672` |
| val-80 | `4a7e1f2e67288e7b20266907f7c9bf25297d7bd37fb170229a2c7b5f5a3f7f5f` |
| val-48 | `4ab1b02228c1e0aa93ae144de223042d53e71a15906c89dbf08adcbccb4d506d` |
| val-s | `48fb3a32710e56a31be723636d425491a46b5b89311d32408f5258e9201ea04e` |

A second validation run reproduced all three hashes on the original host. Different devices or libraries can change sampling and compression. The important check across hosts is exact pairing within a run.

## Protocol

Use the external trainers with the same seed, architecture, initialization, sequence order, flips and schedule. This folder contains the stimulus and objective only. The local accelerator adaptation moved the loaded tensors and networks to CUDA, placed warp coordinates on the image device, and copied parameters back to CPU for NPZ export. It used FP32, TF32 disabled, CPU initialization and sampling with seed 1. CUDA gradients through a sampler can differ across runs.

* Fit the 8- and 16-channel spatial networks separately with four mapping layers, batch 32, 20,000 steps and an initial learning rate of 0.001. Use the spatial data above.
* Initialize each temporal network from the corresponding spatial fit with the additional input coefficients zeroed. At step zero the two networks should match. Keep the whole prediction as the next history with gradients through time. For each width use 5,000 steps, batch 16, initial learning rate 0.0005 and temporal weight 0.5. Both stages use Adam and the kit's cosine schedule to 1% of the initial rate.
* Use dense motion for the main 48/80 comparison. Coarse motion is a separate variable. Averaging 48 rows in groups of 20 gives footprints 20, 20 and 8. Interpolating the three results back by nearest neighbor makes three groups of 16. [block_average](center_loss.py) keeps the original boundaries even on the last partial group. For paired 4×4 training, both the crop margin and sizes are divisible by four.
* In the existing temporal trainer replace the reconstruction **and** temporal loss calculation with `center_loss.loss(out, h, f, weight=args.w_temp)`. This uses an absolute spatial error on all six central crops and the change in signed error along valid backward coordinates for five transitions. It normalizes the latter by the surviving samples. Exterior context can affect this loss through reprojection and convolutions.
* For validation, pass the predictions, targets and fields into `center_loss.validation_sums`. Sum each returned field across batches. Compute luma PSNR as `10 log10(pixels / squared)`, temporal error in levels as `255 × change / valid` and coverage as `valid / eligible`. Use the same current center (88×88) and frames (2 through 5) for both metrics. There is no temporal score with zero valid samples.

Crop validation checks whether a previous sample is accessible anywhere in the supplied patch. A larger patch changes that denominator. Full-frame comparisons in [measure.py](measure.py) use the identical independent motion, target, scored area and previous bounds for every candidate. They separate startup, cuts and recovery.
