# Earlier shared motion tests

Start with the [current procedure](README.md#checking-more-than-one-silhouette) and
[comparison](README.md#shared-motion-results). These tests use different
shaders, controls and devices. Compare rows within one test. A positive
result on the desktop does not establish the cost on Thor.
Thor times here are offline replays with the spatial network on the GPU, not DroidDeck.

## Adreno 740 shared motion at 9c16216

Comparing ZeroSR `9951519` with `9c16216` on Turnip `d3833b65ac`,
both shared modes reduced average whole-frame error. **Detail increased
error on many newly exposed pixels.** Keep independent motion available
when comparing moving edges.

The 127 clips include the 49 generated cases, 48 harder cases, a moving
sign and 29 additional variations including the filtered badge. Both
versions used identical inputs, references and motion per clip. All 254
independent controls matched byte for byte, with Detail off and on.
Each cell counts clips with **lower / equal / higher** error in the newer
build. The replay reports MSE to six decimal places and weights clips
equally.

| Shared profile | Whole RGB | Exposed RGB | Covered RGB | Temporal on exposed pixels |
|---|---:|---:|---:|---:|
| Bridge | 85 / 32 / 10 | 42 / 32 / 53 | 66 / 44 / 17 | 82 / 32 / 13 |
| Checked | 85 / 32 / 10 | 41 / 32 / 54 | 67 / 45 / 15 | 82 / 32 / 13 |
| Bridge + Detail | 78 / 32 / 17 | 8 / 32 / 87 | 44 / 51 / 32 | 76 / 32 / 19 |
| Checked + Detail | 78 / 32 / 17 | 9 / 32 / 86 | 37 / 58 / 32 | 76 / 32 / 19 |

With Detail off the largest whole-frame increase was 0.012 MSE or less.
On exposed pixels alone, `wall-00` rose by 24.16 for Bridge and 26.73
for Checked. Across all clips, mean exposed MSE fell by 0.99 and 0.90
respectively. With Detail on it rose by 1.92 and 2.00.

The last filter change alone (`a73d234` → `9c16216`) improved all five
regions for both RGB and temporal error on 16 clips per profile without
Detail. The other 111 outputs matched. Both modes beat independent on
all three RGB checks across the seven `--emblem` clips. A separate
software test still found two shifted badges with higher covered error.
Moving one reference edge inward by 0.18 input pixels reversed both
rankings while leaving input pixels and motion unchanged.

The replay had 1,651 scored launches and 32 timing launches. The timing
runs used Detail off, four launches per version, clip and profile, and
four passes. We excluded the first pass, the first frame of each pass
and the sign's cut frame. These medians exclude game rendering and
process startup.

| GPU time, ms | Bridge, old → new | Checked, old → new |
|---|---:|---:|
| Sign, 96 frames per version and profile | 18.87 → 19.44 | 17.03 → 18.16 |
| Filtered emblem, 60 frames | 28.49 → 30.20 | 22.94 → 25.09 |

### Lines 4 contour scheduling

The follow-up computes the edge correction before stroke repair and
adds it last. Only `Line4HistoryContour.spv` changed. On the same Adreno,
all 60 outputs matched the earlier shader byte for byte across 12 clips
and five settings. These included independent Lines 4, Bridge with and
without Detail, and Bridge with half and packed precision.

For a separate repeat, A used the earlier shader and B used the new one.
Each clip ran in ABBA then BAAB order with five passes per launch.
Bridge used full precision and Detail off. The exclusions above still
apply. Times cover all GPU passes per frame, in milliseconds. Compare
columns within this run, because timing varies between runs.

| Clip | Frames per shader | Median A → B | 95th percentile A → B |
|---|---:|---:|---:|
| Moving sign | 128 | 19.45 → 18.93 | 22.92 → 22.59 |
| Filtered emblem | 80 | 30.19 → 30.09 | 31.05 → 30.87 |
| Filtered badge | 80 | 21.78 → 21.32 | 22.65 → 22.25 |

## First host comparison

On an RTX 3080 Laptop GPU, compact Grid15Lite produced the following
exposed RGB MSE using the host mode 70 publisher. Arrows compare the
initial visibility guard at `c9fbdb6` with the added checks.

| Foreground | Independent Lines 4 | Lines 4 Bridge | Lines Checked |
| --- | ---: | ---: | ---: |
| Left | 84.15 | 91.19 → 65.67 | 87.07 → 63.78 |
| Right | 49.75 | 51.39 → 38.44 | 49.36 → 37.75 |
| Down | 15.13 | 8.45 → 6.12 | 8.22 → 6.21 |
| Smooth oval | 12.28 | 15.62 → 9.22 | 13.33 → 9.43 |
| Striped oval | 15.35 | 19.87 → 14.46 | 19.07 → 15.02 |

These scenes guided the original search. Before the [diagonal fit](#diagonal-coverage-in-shared-motion), independent Lines 4 won on
covered pixels in three of five comparisons with Bridge and on whole
frames for the downward slide (16.07 versus 16.19). On a separate test
with a translating checker pattern behind the smooth oval, exposed error
decreased but whole-frame error increased slightly (56.83 to 56.86
for Bridge, 54.85 to 54.88 for Checked). Keep sharing opt-in.

## Thor shared-motion results, 20 December 2026

These measurements cover the first guard at `080806b`, before the
additional foreground search and edge checks above.

Mode 70 ×2 published 34 complete 720p motion records across six input
sequences on a v73 cDSP. The observer saw every record before the reply,
with no stale, torn or foreign record. After checking input integrity,
the capture harness inserted the two input checksums for file replay.
The original and guarded consumers replayed the same records on Adreno
740 with DD-Turnip 1.7.0 and compact Grid15Lite at 1080p. The stock Vulkan
driver rejected the temporal runner's RGBA32F image requirements. These
results measure replay separately from generation and display.

On the moving sign, RGB MSE uses the reference mask on eight moving frames.
GPU times exclude startup, the cut and one warmup pass. Each comparison
used independent, old, new, new, old, independent order, with 24 timed
frames per leg. Both shared profiles exactly reset on startup and the cut.
The two independent outputs were each unchanged by the patch. Independent
Lines differed from spatial on the cut by 2,325 channels on both revisions.

| Profile | Exposed | Covered | Whole frame | GPU median ms | GPU p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Independent Lines 4 | 24.12 | 235.52 | 17.294 | 18.98 | 40.26 |
| Lines 4 Bridge | 30.50 → 19.90 | 227.09 → 227.44 | 17.433 → 17.348 | 28.93 → 28.83 | 45.71 → 45.36 |
| Independent Lines | 24.16 | 235.11 | 17.050 | 24.79 | 34.60 |
| Lines Checked | 24.12 → 20.12 | 234.57 → 235.01 | 17.141 → 17.165 | 21.03 → 15.77 | 33.48 → 19.78 |

The faster Checked run still exceeded 16.67 ms at p95. With the half
controller it measured 15.79 ms median. With the packed controller, Bridge
slowed from 26.47 to 27.18 ms. Keep both opt-in.

Five further synthetic clips used six frames each with camera pitch,
different foreground velocities and separate 720p and 1080p sampling.
The table reports exposed RGB MSE only. The guard improved both consumers
on every clip. Independent Lines 4 still won four comparisons against
Bridge. Whole-frame error increased for Bridge on both curved objects.

| Foreground | Independent Lines 4 | Bridge | Independent Lines | Checked |
| --- | ---: | ---: | ---: | ---: |
| Rectangle moving left | 83.71 | 103.36 → 90.91 | 78.46 | 89.83 → 85.01 |
| Rectangle moving right | 49.72 | 69.24 → 51.46 | 58.00 | 81.72 → 49.38 |
| Rectangle moving down | 15.41 | 31.46 → 8.46 | 26.37 | 29.29 → 8.26 |
| Smooth oval | 12.43 | 21.29 → 15.72 | 16.49 | 20.50 → 13.36 |
| Textured oval | 15.53 | 20.48 → 19.94 | 20.29 | 22.50 → 19.13 |

## Thor follow-up with foreground search

Replayed the same six scenes with the first guard (`c9fbdb6`) and
the updated search (`8056161`). Each clip used the same mode 70 ×2
records for all consumers. As above, input was 720p, output 1080p
and the backend was compact Grid15Lite on Adreno 740 via DD-Turnip 1.7.0.
The capture saw all 34 records before reply and none stale, torn or
foreign. Both independent controls reproduced their original sign
pixels byte for byte. The table gives RGB MSE on newly exposed pixels.
Lower is better.

| Clip | Independent Lines 4 | Bridge before → after | Independent Lines | Checked before → after |
| --- | ---: | ---: | ---: | ---: |
| Sign | 24.12 | 19.90 → 18.48 | 24.16 | 20.12 → 18.84 |
| Left | 83.71 | 90.91 → 66.05 | 78.46 | 85.01 → 62.69 |
| Right | 49.72 | 51.46 → 38.45 | 58.00 | 49.38 → 37.77 |
| Down | 15.41 | 8.46 → 6.13 | 26.37 | 8.25 → 6.23 |
| Smooth oval | 12.43 | 15.72 → 9.08 | 16.49 | 13.36 → 9.39 |
| Striped oval | 15.53 | 19.94 → 14.48 | 20.29 | 19.13 → 15.04 |

Both updates beat independent Lines 4 on newly exposed pixels across
these six clips. Both also beat spatial on covered pixels. Relative
to independent Lines 4, Bridge won on four covered regions and five
of six clips by mean error across the moving frames.
The smooth and striped ovals still favored independent motion on
covered regions. On downward motion Bridge narrowly lost the
whole-frame comparison (16.183 vs 16.105). Checked beat independent
Lines 4 on covered pixels only for the sign. The color scenes above
were tested on the laptop only.

On the moving sign, Bridge also improved whole-frame MSE from 17.348
to 16.712, against 17.294 for independent Lines 4. Checked changed from
17.165 to 17.170, against 17.050 for independent Lines. Timings pool
48 moving frames per arm in two blocks, excluding the first and cut
frames. They cover the Vulkan runner, separate from the DSP and display.

| Sign path | Median GPU ms | p95 GPU ms |
| --- | ---: | ---: |
| Independent Lines 4 | 18.87 | 41.42 |
| Bridge before → after | 28.78 → 18.49 | 45.23 → 22.50 |
| Independent Lines | 25.32 | 34.88 |
| Checked before → after | 15.74 → 16.28 | 19.76 → 22.24 |

The updated Checked block medians differed (15.57 and 17.51 ms).
The timing improvement for Bridge on this sequence does not imply
a general speedup. Keep both shared modes opt-in.

## Diagonal coverage in shared motion

The first diagonal fit (`b1fe6f0`) handles a shared motion cell that
crosses a silhouette. Estimate the edge normal from the first luma
moment of the existing 3×3 patch. The bright fraction gives a position
within that patch. Project the output pixel onto the normal to estimate
its coverage. Blend up to 65% of the resulting luma into the current
prediction, with less weight on ambiguous edges or a flat previous
patch. The fit uses the existing resolve taps and keeps the motion
record, network, dispatch count and independent path selection unchanged.

On an RTX 3080 Laptop GPU, both shared modes reduced covered and
whole-frame RGB MSE against ZeroSR `27a2385` on all 15 visibility clips
and the moving sign. These are synthetic 720p to 1080p replays with
compact Grid15Lite. Independent Lines 4 pixels matched the old output
byte for byte on the original 12 clips.

| Host measurement | Independent Lines 4 | Bridge before → after | Checked before → after |
| --- | ---: | ---: | ---: |
| Smooth oval, covered | 10.934 | 12.695 → 9.136 | 13.122 → 9.655 |
| Striped oval, covered | 38.378 | 44.744 → 37.285 | 44.994 → 37.375 |
| Down, moving frames | 16.071 | 16.185 → 16.027 | 16.489 → 16.368 |

Both shared modes beat independent Lines 4 on exposed pixels in all
16 clips, though exposure error sometimes rose against the previous
shared build. On the slow color clip Bridge went from 53.70 to 55.02
on exposed pixels, against 90.23 for independent. Whole-frame error
there still favored independent at 1.564 against 1.583 for Bridge and
5.109 for Checked. Independent also had lower whole-frame error on
the fixed-camera and slow striped clips, and lower covered error on
the fast striped clip. Keep sharing opt-in.

In a separate sign replay on that laptop, median Vulkan time for Bridge
changed from 2.322 to 2.336 ms. Checked rose from 1.482 to 1.586 ms.
The NVIDIA driver reported 128 → 168 registers for `LineHistoryResolve`
and 255 for both builds of `Line4HistoryResolve`. Timings cover 96
moving frames per version in four blocks each (ABBA then BAAB), skipping
the first pass, startup and cuts. They exclude motion publication.

## Thor diagonal coverage replay, 20 December 2026

Replayed the moving sign and five original silhouettes on Adreno 740
with DD-Turnip 1.7.0 and the same 720p to 1080p compact Grid15Lite setup.
Each clip reused a single mode 70 motion stream across the shared arms.
The sign used captured DSP output. The other five used the host publisher.
All 36 outputs had opaque alpha and matched spatial on startup and cuts.

| Thor RGB MSE | Independent Lines 4 | Bridge before → after | Checked before → after |
| --- | ---: | ---: | ---: |
| Smooth oval, covered | 10.912 | 12.673 → 9.045 | 13.157 → 9.538 |
| Striped oval, covered | 38.208 | 44.778 → 37.500 | 45.067 → 37.617 |
| Down, moving frames | 16.105 | 16.183 → 16.027 | 16.497 → 16.375 |
| Sign, moving frames | 17.294 | 16.712 → 16.517 | 17.170 → 16.933 |

Bridge beat independent Lines 4 on exposed pixels, covered pixels and
moving frames in all six clips. Checked still trailed independent Lines 4
on covered pixels and moving frames for left, right and down. On the
smooth oval, Bridge exposed error rose from 9.077 to 9.144, below 12.429
for independent Lines 4.

For the sign, Bridge median GPU time rose from 18.455 to 18.555 ms and
p95 from 22.584 to 22.614 ms. Both builds allocated 104,946,432 Vulkan
bytes. This offscreen ABBA test included 48 moving frames per build
after excluding each block’s first pass, startup and cuts. It measures
GPU replay and leaves game performance and display pacing untested.

## Shared motion on pans and moving edges

These results describe `36375d5`. [Color coverage](#color-coverage-on-newly-visible-edges)
supersedes its textured-background results.

A well-supported pan can bypass history before the full neighborhood
fetch. A changed corner has less influence on an otherwise stationary
footprint. A clean diagonal can cross a flat patch, with less
weight at high contrast. The older Thor replay above predates these changes.

On an RTX 3080 Laptop GPU and llvmpipe, Bridge and Checked both beat
independent Lines 4 on all three measures for the 15 standard clips and
the moving sign. Each synthetic 720p to 1080p replay used compact
Grid15Lite and a single mode 70 stream per clip. The sign used captured
DSP records. The other clips used the host worker.

| RTX RGB MSE | Independent Lines 4 | Bridge, `142b609` → `36375d5` | Checked, `142b609` → `36375d5` |
| --- | ---: | ---: | ---: |
| Slow, moving frames | 1.564 | 1.583 → 1.314 | 5.109 → 1.318 |
| Slow striped, moving frames | 2.528 | 2.547 → 2.213 | 6.893 → 2.210 |
| Fixed camera, moving frames | 2.459 | 2.555 → 2.446 | 2.529 → 2.436 |
| Fast striped, covered | 34.356 | 35.545 → 34.192 | 32.154 → 31.237 |
| Left, covered | 195.645 | 175.104 → 174.959 | 209.769 → 175.440 |

Compared with the previous shared build, exposed error sometimes rose,
by up to 0.122 for Bridge and 0.500 for Checked. Independent Lines,
Lines 4 and Pivot 2 Checked matched their earlier RTX output byte for byte.
With `--stress`, both shared modes won on all eight exposed and covered
regions but lost seven whole-frame comparisons each at this revision.

Across two RTX runs, median GPU time on the slow clip fell from
4.31–4.40 to 2.30–2.32 ms for Bridge and 2.60–2.62 to 1.60–1.61 ms
for Checked. On the sign, Bridge fell from 2.41–2.43 to 2.36–2.39 ms
and Checked rose from 1.59–1.60 to 1.66–1.72 ms. Each run used ABBA
then BAAB, dropping warmup passes, startup and cuts. That left 60 slow
and 96 sign frames per arm. Times exclude publication and display.

## Color coverage on newly visible edges

When shared motion loses a surface, `19f771e` estimates coverage from
the stronger red–blue or green–magenta edge in the same 3×3 patch.
It also reduces the pull of changed taps on textured backgrounds.

On the RTX 3080 Laptop GPU and llvmpipe, both shared modes beat independent
Lines 4 on exposed pixels, covered pixels and moving frames in **24/24**
clips. These were the 23 [visibility tests](README.md#checking-more-than-one-silhouette)
and the separate sign replay with captured mode 70 records. All used
compact Grid15Lite from 720p to 1080p.

| RTX moving-frame RGB MSE | Independent Lines 4 | Bridge, `36375d5` → `19f771e` | Checked, `36375d5` → `19f771e` |
| --- | ---: | ---: | ---: |
| Patch | 2.641 | 3.018 → 2.564 | 3.072 → 2.558 |
| Slow triangle | 8.323 | 8.336 → 8.305 | 8.343 → 8.310 |
| Turning panel | 7.585 | 7.617 → 7.446 | 7.732 → 7.487 |

Against `36375d5`, each mode improved 23/24 RTX whole-frame scores.
MSE rose by about 0.0001 on the downward slide. Both modes reduced the
mean squared frame-to-frame change in RGB error on all 24, excluding
pairs touching startup or a cut. Some regions lost quality. Bridge
exposed MSE on the slow oval rose from 50.05 to 52.31, against 90.23
for independent Lines 4. Lines, Lines 4 and Pivot 2 Checked each matched
its own previous output byte for byte on all 24 RTX replays.

Eight extra RTX variants tested grayscale, green edges, channel rotation
and softened inputs. Both modes improved over `36375d5` on all eight
whole-frame scores. Independent Lines 4 still won on both grayscale
clips and against Checked on one softened clip. It won on covered pixels
in both softened clips. At `19f771e`, `--variants --check` reproduced
these nine losses on the RTX. [Fine and soft edges](#shared-motion-on-fine-and-soft-edges)
reports the follow-up.

In two RTX runs with the ABBA then BAAB protocol, median sign time
changed by −0.01 and +0.05 ms for Bridge and rose by 0.06 ms for Checked.
On the slow oval both modes added 0.03–0.04 ms, while independent Lines 4
added 0.07–0.20 ms. In one turning panel run, Bridge rose from 4.18 to
4.39 ms and Checked from 2.25 to 2.33 ms. Keep sharing opt-in.

## Default contrast on a filtered pan

At `a73d234`, shared Lines can restore contrast on softened texture
with Detail off. Cut looks for a strong edge that levels off on one side
and checks for gradients in more than one direction. Two supporting
samples allow half the usual four-neighbor correction and three allow
all of it. A repeat keeps the count and a cut clears it. Only the
display changes. The test adds 1 KiB of group memory and reads six
more taps per candidate edge. Rebuild the host and shaders together.

```sh
python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr build/shaders --emblem --temporal --check
```

The original `--emblem` test added a silhouette over a rotating pattern.
It now also includes a [moving badge](README.md#shared-motion-results).
Only the 720p input is filtered. On the original clip at `a73d234`,
llvmpipe with compact Grid15Lite gave the following result. Whole-frame
RGB MSE fell from **28.59 to 23.03** for Bridge and **30.58 to 25.06** for
Checked against `1f73031`. Independent Lines 4 scored 27.71. Checked
covered MSE rose from 5.65 to 5.66, still below independent at 7.16.

Replace `--check` with `--detail` to compare the Detail modes. Detail is
unchanged on this clip. Checked+ scores 14.10 against independent at
12.64 and Bridge+ at 12.12 on whole frames.

## Color changes at moving edges

At `1f73031`, shared Lines rechecks two-tone edges that change color
during a pan. It compares signed mean changes across RGB in the existing
3×3 patch. Equal shifts in all three channels skip this extra check.

Both shared profiles beat independent Lines 4 on exposed, covered and
whole-frame RGB MSE in all [49 generated clips](README.md#checking-more-than-one-silhouette)
on the RTX 3080 Laptop GPU with Detail off. Each won exposed temporal
MSE in 37. On 48 other synthetic clips with different shapes and textures,
independent still won whole-frame MSE in 21 against Bridge and 31 against
Checked. Arrows compare `241095e` with `1f73031` using compact Grid15Lite
at 720p → 1080p.

| RGB MSE | Independent | Bridge | Checked |
| --- | ---: | ---: | ---: |
| RTX, `soft-roll-triangle` covered | 295.31 | 288.98 → 287.18 | 300.72 → 289.75 |
| RTX, same with Detail | 283.55 | 279.41 → 277.70 | 291.21 → 279.60 |
| RTX, `slow-striped` exposed | 103.00 | 73.75 → 71.82 | 74.81 → 71.97 |
| RTX, grille whole frame | 39.544 | 37.244 → 37.241 | 35.523 → 35.518 |
| llvmpipe, grille whole frame | 39.534 | 37.230 → 37.227 | 35.519 → 35.514 |

On the RTX grille, Bridge exposed and covered MSE rose by 0.39 and 0.90.
Checked lost exposed temporal MSE to independent by 78.56. Its covered
RGB MSE rose by 0.11 on `soft-turning-panel`.

Median RTX time changed by −0.07% to +0.42% across both profiles on
the sign and three triangles (`soft`, `soft-roll`, `gray-slow`). Each run
used ABBA then BAAB, six passes per launch, skipping pass zero and resets.

Build both revisions and use the current script to compare their grille
scores. `--check` tests each profile against independent and spatial.

```sh
for shaders in build/shaders-241095e build/shaders; do
  python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr "$shaders" --saturation --temporal --check
done
```

## Departing foreground

A wrong foreground color can raise temporal error even if the next
frame reveals the right background. At `860e7cc`, shared Lines limits
the pull of a changed corner on a flat foreground. Weak evidence for
a new surface also reduces edge fitting and contour smoothing.

```sh
python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr build/shaders --transitions --check
```

This adds seven clips to the five originals. Both shared profiles must
beat independent Lines 4 on mean exposed temporal MSE across the seven,
weighted equally. On the RTX 3080 Laptop GPU, independent scored 290.43.
From `d473feb` through `860e7cc` to `1f73031`, Bridge scored
300.79 → 283.74 → 283.53 and Checked scored 301.54 → 284.42 → 284.09.
Adding `--detail` passes this comparison but fails the covered RGB check
against plain spatial on both gray triangles in both profiles.

With Detail off, `860e7cc` raised each profile’s exposed temporal wins
over independent from 24 to 37 of the [49 generated clips](README.md#checking-more-than-one-silhouette).
Against `d473feb`, exposed RGB MSE rose in 46 clips. The average increases
over all 49 were 2.91 for Bridge and 3.06 for Checked, easing to 2.85 and
2.97 at `1f73031`. Checked lost covered RGB on `soft-roll-triangle`
at `860e7cc`.

On 48 other synthetic clips, both profiles at `860e7cc` improved exposed
temporal MSE over `d473feb` on 18, tied on 27 and lost on three. These
results use compact Grid15Lite at 720p → 1080p.

## Shared motion on fine and soft edges

`133d58d` keeps contour smoothing when a shared hint loses a surface
outside a fitted turn. It reduces the influence of changed taps on
ambiguous textures and protects smooth pans above half a source pixel.

On an RTX 3080 Laptop GPU and llvmpipe, both profiles passed all 31
[generated clips](README.md#checking-more-than-one-silhouette) and a separate
sign replay using captured mode 70 records. These results use compact
Grid15Lite, 720p → 1080p, without Detail. The commands above generate
host records. Repeating the sign result requires the recorded pairs.

| RTX RGB MSE | Independent Lines 4 | Bridge, `19f771e` → `133d58d` | Checked, `19f771e` → `133d58d` |
| --- | ---: | ---: | ---: |
| Gray patch, whole | 2.426 | 2.565 → 2.363 | 2.582 → 2.346 |
| Gray patch, exposed | 78.50 | 52.49 → 70.36 | 48.66 → 69.16 |
| Gray rising patch, whole | 2.333 | 2.431 → 2.325 | 2.432 → 2.325 |
| Soft fast triangle, whole | 44.226 | 34.209 → 33.836 | 45.188 → 34.223 |
| Soft triangle, covered | 212.43 | 212.72 → 200.70 | 213.03 → 202.46 |

At `133d58d` both modes won whole-frame MSE on the 18 extra clips.
`--transfer --check` reported five losses on both drivers. Both modes
lost exposed pixels on `gray-slow-triangle` and `gray-spin-triangle`.
Checked also lost covered pixels on `soft-roll-triangle`. Against
`19f771e`, exposed MSE rose most on `gray-spin-patch` (+38.04 for Bridge,
+35.70 for Checked on RTX).

Across all 50 RTX clips Bridge improved 44 whole-frame scores over
`19f771e` and Checked improved 45. The rest tied. Both beat independent
Lines 4 on whole-frame temporal error but lost on exposed temporal error
in 25 clips each. With Detail enabled, whole-frame MSE rose over
`19f771e` on six softened clips for Bridge and three for Checked.
The [Detail follow-up](#detail-on-prefiltered-input) addresses those losses.

In two RTX timing runs without Detail, the sign median changed by
+0.01 and −0.01 ms for Bridge and +0.06 and +0.07 ms for Checked.
On the slow oval both changed by at most 0.04 ms. Each run used ABBA
then BAAB, four passes per launch, omitting pass zero and reset frames.

## Thor coverage on fifty clips

On Adreno 740 with DD-Turnip 1.7.0, both profiles at `133d58d` improved
whole-frame error over independent Lines 4 on 49 of 50 clips. The
remaining clip, `gray-roll-patch`, regressed by 0.00062 for Bridge
and 0.00087 for Checked. The gains on exposed pixels were less uniform,
especially from one frame to the next.

| Clips with lower error than independent Lines 4 | Bridge | Checked |
| --- | ---: | ---: |
| RGB, whole frame | 49 | 49 |
| RGB, newly exposed | 48 | 48 |
| RGB, newly covered | 50 | 49 |
| Change in RGB error, whole frame | 50 | 50 |
| Change in RGB error, newly exposed | 26 | 26 |
| Change in RGB error, newly covered | 42 | 45 |

The two gray triangles and the covered region on `soft-roll-triangle`
showed the same spatial losses as on desktop. There were no ties.
Each clip counts once. This
replay used 49 generated clips and a recorded moving sign, compact
Grid15Lite at 720p → 1080p, Detail off. The sign used captured DSP
records and the other clips used host motion. The run covered 1,848
frames in 260 invocations, including controls and timing passes.

## Detail on prefiltered input

At `2a2e82c`, shared Lines keeps the spatial color on protected ramps
during turns and pans. It can apply Detail if a smaller slope extends a
strong edge in the same direction. When strong edges are scarce, Lines
uses the smoothed ramp estimate. Rebuild Cut, Resolve and Contour
together. A second display bit records the filter estimate.

```sh
python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr build/shaders --sampling --detail --temporal --check
```

This adds ten softened clips and four sharp, low-contrast controls to
the five originals. At `2a2e82c` on RTX and llvmpipe, Bridge+ and Checked+
beat independent Lines 4+ on whole-frame MSE in all 19. They won whole-frame
temporal MSE on the ten softened clips but lost exposed temporal MSE on
five. At [`1f73031`](#color-changes-at-moving-edges), both passed `--check`
on RTX. Only `soft-fast-triangle` and `soft-fast-panel` still lost exposed
temporal MSE among the ten.

Against `35bad90`, both shared profiles improved all ten softened RTX
whole-frame scores and tied the other nine. On `soft-triangle`, Bridge+
fell from 32.31 to 15.38 and Checked+ from 32.80 to 15.84. Covered MSE
rose by up to 0.292 on `soft-turning-panel`. With Detail off, both
shared profiles matched their previous output byte for byte on the 49
generated clips and the recorded sign.

Independent Lines 4 occasionally varied on `thin` under concurrent
Vulkan load. One comparison differed by one level in four channels.
Eight isolated RTX runs per build with and without Detail gave one
hash per profile.

On densely textured pans, the background can outvote softened edges.
Shared Lines now accepts shoulders on over a third of steep slopes
when they cover over 2.5% of all sampled directions. To avoid
sharpening an unfiltered texture, this extra path also requires at
least one vote above 60% support among slopes of 0.20 or greater.
This Detail test reuses the same samples and adds 256 bytes of group memory.

```sh
python3 -I vulkan/check_visibility.py "$out/pub/new/test" build/zsr build/shaders --dense --detail --temporal --check
```

`--dense` adds two views of one moving triangle. One filters only the
720p input. The other keeps sharp edges at 80% contrast on both grids.
On llvmpipe with compact Grid15Lite, changing just the filter estimate
from `d473feb` lowered whole-frame temporal MSE on the softened clip
from 58.92 to 30.60 for Bridge+ and from 58.97 to 30.67 for Checked+.
Independent Lines 4+ scored 31.06. Both shared profiles retained their
scores on the sharp control. The earlier shader fails the whole-frame
RGB check on the softened clip.

## Combined Thor replay with Detail

The integrated `d473feb` includes both the Detail change and deferred
color fitting. We compared it with `133d58d` in 122 launches on Adreno
740 with DD-Turnip 1.7.0. Each of the following comparisons used compact
Grid15Lite at 720p → 1080p with the same saved motion on both sides.

* On all ten softened clips, both shared profiles with Detail beat the
  earlier build and independent Lines 4+ on whole-frame RGB and temporal
  error. On the soft triangle, whole-frame MSE fell from 32.44 to 15.44
  for Bridge+ and 32.94 to 15.91 for Checked+.
* Each lost exposed temporal error to Lines 4+ on five of ten. Checked+
  also lost covered RGB error by 6.00 on the rolling soft triangle.
  Against the earlier build, covered RGB error rose on seven clips for
  Bridge+ and six for Checked+, by at most 0.30.
* RGBA bytes matched across revisions for all 14 independent Detail
  controls and both shared profiles on four low-contrast Detail controls
  and six clips with Detail off.
* With Detail off, the sign's median GPU time fell from 20.25 to 18.89 ms
  for Bridge and 18.54 to 17.06 ms for Checked. Each result used 48 warm
  frames per build and profile, excluding resets. The isolated test below
  separates the timing change from the Detail update.

## Thor replay with deferred color fitting, 20 December 2026

The shared resolve now fits two color axes only after it rejects a
motion hint. It revisits the current 3×3 patch in that case. Holds and
accepted histories skip the color fit. Luma fitting stays unchanged.

This test applied the optimization to `133d58d` in isolation, before
the Detail update. The integrated build at `d473feb` includes both
changes and uses different shaders.

On Adreno 740 with DD-Turnip 1.7.0, both shared profiles reproduced
`133d58d` frame for frame on ten synthetic clips, including startup and
the sign cut. We compared RGBA bytes in separate single-pass runs.
The replay used saved 720p motion records, compact Grid15Lite at 1080p,
the default controller and no Detail.

| Clip | Bridge median ms | Bridge p95 ms | Checked median ms | Checked p95 ms |
| --- | ---: | ---: | ---: | ---: |
| Sign | 20.23 → 18.93 | 23.89 → 22.34 | 18.60 → 16.86 | 22.57 → 20.50 |
| Fixed camera | 21.27 → 19.97 | 21.50 → 20.21 | 16.31 → 14.76 | 16.51 → 15.00 |
| Fast panel | 26.50 → 26.88 | 48.15 → 49.35 | 36.65 → 36.87 | 40.94 → 37.19 |

GPU times cover the resident Vulkan passes. Each clip used ABBA for
Bridge and BAAB for Checked, with the original shader as A. Four passes
per launch yielded 48 sign frames per version and profile, 30 on each
other clip, after dropping pass zero and reset frames. Both fast-panel
medians rose slightly. The two original block medians varied by more
than the change in each case. This short replay excludes live motion
generation, display and sustained gameplay.

<details>
<summary>Tested resolve shaders (SHA-256)</summary>

Turnip reported 48 registers, a maximum of four waves per core and
zero private loads and stores in all four executables. Estimated SY
stall cycles fell from 586 to 361 for Bridge and 710 to 475 for
Checked. Those are compiler estimates.

```text
A  Line4HistoryResolve.spv  f96240da5c183f8879ab3ce136c59f0a9adb21bad5fc8c114f1748d8ece95e8a
B  Line4HistoryResolve.spv  e18ef63cf05443c4f62a66daf864d3ba46fa8b6c6e0daa1ded4d7304e395ca60
A  LineHistoryResolve.spv   03fcf3f71575222403c5b2483e622b07e4f00c52f2cd74940189442ce929091b
B  LineHistoryResolve.spv   08d161f0870bcca3e6e869aafa502b442fd5402cbbc29767c13446fb06e1d3b0
```

</details>
