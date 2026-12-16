# Paired text measurements

[Viewer and results](../../docs/progress/lettering/README.md) · [Scorer](lettering.py) · [Image verification](check_lettering.py) · [Tests](test_lettering.py)

To check the shipped examples, run `python tools/diagnostics/check_lettering.py` from the repository root. It reads the six RGB sheets for each region, verifies their hashes, unpacks the 24 frames in row order and recomputes the native-reference scores. Each sheet has six rows of four frames. The full-stream scorer requires Python 3.11 and NumPy. Checking the PNGs also requires Pillow.

## Input contract for a new replay

Use the layout below only for captures with the same text placement and timing. Change [BOX](lettering.py) and the visibility checks for other layouts. For an arbitrary background, use the [synthetic overlay test](README.md#hud-removal).

1. Render the same camera path with and without the test strings. Keep the original HUD, scene, camera poses, sample count and engine settings fixed. Draw text independently at each resolution, with fixed character origins.
2. Prepare two directories, `on` and `off`. Each needs `capture.json`, `input.rgba` and either `native.rgba` or `truth.rgba`. Each binary file holds 24 tightly packed RGBA8 frames in top-to-bottom order. The input is 960 × 540 or 1280 × 720. Native is an independent 1920 × 1080 render. Truth is a separate 3840 × 2160 render averaged in 2 × 2 blocks to 1920 × 1080.
3. Set `route` to the same scene identifier, `frames` to 24 and `poses_sha256` to the lowercase SHA-256 of the same canonical camera readbacks in both metadata files. Set `labels` to `glide`, `reverse`, `glide-pair` or `reverse-pair` in the first directory and `none` in the second. Omit `msaa` in both for single sampling, or set it to 4 for four-sample inputs. The scorer checks the declared identity. The capture process must establish that the readbacks actually match.
4. Render `input.rgba` from each directory separately with identical backend, model, motion and Detail settings. Keep the reference images outside the renderer. Supply the two 1920 × 1080 RGBA8 outputs to the scorer.

```sh
python tools/diagnostics/lettering.py on off on-output.rgba --control off-output.rgba
python tools/diagnostics/lettering.py on off on-output.rgba --control off-output.rgba --reference truth
```

The control prediction is optional. Without it, the scorer omits the two on/off difference metrics. It still needs both independent references. Save the input and build hashes separately with any new output. The CLI hashes the references and predictions.

## Regions and visibility

Coordinates use a logical 960 × 540 screen. Double them for the 1080p output. The test strings are drawn with the engine font. A changing count updates every third frame. The caption disappears on frames 8–11 and 20–23. The moving compass either slides left three logical units per tick or changes speed and reverses direction.

| Region | Logical x, y | Width × height |
|---|---|---|
| `north` | 285, 15 | 390 × 27 |
| `small` | 42, 138 | 204 × 30 |
| `dark` | 24, 42 | 306 × 24 |
| `faint` | 636, 336 | 282 × 30 |
| `tally` | 654, 78 | 240 × 30 |
| `caption` | 354, 444 | 366 × 42 |

The native or reduced 4K reference pair defines the strokes. The largest RGB difference must exceed nine levels. For the three stationary labels a site also needs support in more than half the frames. This excludes brief scene differences such as a swinging sign. The scorer rejects missing text, a changed blank caption interval, a region more than half covered and strokes touching its two-pixel border. Inspect the crops for other drift.

## Output fields

* `mae` averages absolute luma error on the current strokes and their two-pixel neighborhood during frames 4–23. `frame_mae` is null during warm-up or without visible support. The summary weights the six regions equally.
* `jump` measures the absolute change of signed luma error at the same screen pixels between consecutive frames, ending on frames 5–23. It includes newly arriving strokes. It can respond to spatial reconstruction errors as well as flicker.
* `vacated` counts sites that had a stroke in the preceding frame and are now outside the current two-pixel neighborhood. `vacated_mae` measures luma error there in the first exposed frame.
* `vacated_delta` averages the largest absolute RGB channel difference between the two predictions at those sites. `vacated_over20` counts positions strictly above 20 levels. A large difference can also come from different camera estimates or background motion.

## Translucent compass

[Results and crops](../../docs/progress/grid/README.md) · [Paired mask tests](test_lettering.py)

For `glide-pair` or `reverse-pair`, draw the upper compass again over scenery. Keep the font, horizontal position and movement identical. The second copy has opacity 0.87 at y = 300 logical units. The opaque original is at y = 24. Each logical unit spans two output pixels. The scorer adds a seventh region, `street`, and includes it in the mean only for these paired runs. Compare the same regions across methods.

The two windows start at (570, 30) and (570, 582) in the 1080p render and each covers 780 × 54 pixels. Align the upper copy across all 24 reference frames using its known horizontal motion. A position needs a difference greater than two in any channel on at least three frames. The lower copy must also differ from its clean render by more than nine. `excluded` counts lower differences rejected by the upper mask before expansion. A moving lamp in Strider accounts for many of these. The mask never uses model output.

The positions are padded across the sweep so that a stroke leaving one edge cannot reappear on the other. The scorer expands accepted strokes by two pixels and measures the same errors as for the upper compass. If the upper lettering stays hidden for most of the sweep, the mask can miss real lower strokes. Background motion and opacity both vary between the two copies.
