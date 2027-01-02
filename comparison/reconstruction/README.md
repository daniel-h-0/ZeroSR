# Compare ZeroSR reconstruction under motion

## Merlin native trial

[Build, replay and measurements](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/2a5b5c460c86a871d2de82557eecde1dde7d6aea/integration/droiddeck-dev/zerosr/measurements/MERLIN.md)
are in `zerofg-neuron-plus` at `2a5b5c460c86a871d2de82557eecde1dde7d6aea`.
Use a trusted checkout at that revision next to ZeroSR, Python 3.11 or
later and NumPy. For a different location, supply `--kit` to the command
and set `ZEROFG_KIT` for the tests.

```sh
python3 comparison/reconstruction/merlin.py --html merlin.html
python3 comparison/reconstruction/merlin.py --json
python3 -m unittest discover -s comparison/reconstruction -p test_merlin.py
```

Choose a new filename. The report embeds all scores and runs offline.
The input panels contain no game pictures. The raw records in Neuron+
carry the per-frame metrics, phase sequences, input identities and output
digests. The report checks them before comparing routes.

* **Sharp detail.** On the two target 720p pans, Merlin recovers
  9.83–13.79% more aligned contrast than Balanced across the two paths.
  All four errors fall against Lark. Reverse 702p gains 1.60–1.72%
  aligned contrast against Kestrel, with lower image and motion errors.
  Kestrel still has slightly more contrast on reverse 720p and at 738p.
  Compare the clock and display components in rows 4, 22 and 51.
* **Original six pans.** Pooling sharp inputs, contrast still falls
  4.8–5.0% short of Balanced, even though all four errors fall. Inspect
  the horizontal (+1.25, 0) control on sheet 2. It loses about 20% of
  aligned contrast against Balanced. The vertical half-pixel control
  matches Kestrel exactly.
* **True skips.** The camera follows the same path in both members of
  a pair. Only one actually loses three exposures. On full-size images,
  both are correct immediately in 40/48 pairs with Merlin and 29/48 with
  Kestrel. Both are still correct without a single later miss in 38 and
  27 pairs. Inspect pair 28 after two steps to see a remaining failure.
* **Short tracks.** The separate 144-group panel covers a second burst
  three frames later. At first motion a matched control can submit the
  exact same pixels for a different phase. The next-picture score shows
  when evidence appears. It never replaces the arrival score.
* **Limits.** The large runs use NVIDIA Vulkan. The small runs use
  software Vulkan. The integer worker runs on the host. This reports
  temporal reconstruction and does not qualify a hardware default or
  change single-frame scaling. The shared phase tally now uses 24
  registers instead of 16 in the offline Adreno 740 compiler model.
* **On a handheld.** [Full Merlin took 16.1 ms](../../docs/progress/thor/README.md)
  for a moving 720p → 1080p picture on an Adreno 740 with Turnip, and
  its display shader failed on the stock driver. Its clock with the R8
  display took 3.4 ms. That combination has no picture scores yet.

## Kestrel native trial

[Measurements, source, build and replay](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/d8728021b33c8f45425d4552265eb92a37748969/integration/droiddeck-dev/zerosr/measurements/KESTREL.md)
are in `zerofg-neuron-plus` at `d8728021b33c8f45425d4552265eb92a37748969`.
Put a complete checkout of that revision next to this repository.
Use Python 3.11 or later with NumPy. For another location, use
`--kit /path/to/zerofg-neuron-plus` and set `ZEROFG_KIT` for the tests.

```sh
python3 comparison/reconstruction/tide.py --kestrel --html kestrel.html
python3 comparison/reconstruction/tide.py --kestrel --json
python3 -m unittest discover -s comparison/reconstruction
```

Choose a fresh filename for the first command. Open the resulting
file offline. All eight views use the checked measurements embedded
in that file. No game images or training data are required.

1. **Reconstruction.** Compare the sharp 720p pan in both directions.
   Kestrel exceeds Balanced's target-aligned contrast by 8.1–8.8%
   across nine sheets on software Vulkan. It also reduces image, adjacent,
   four-frame and fine-detail error against Lark on both routes.
   Use the network-off row to isolate the learned contribution.
   Reverse 702p improves overall. Check individual losses under **Scale sweep**.
2. **Single vs jitter.** The centred control has no projection offset
   and uses no history. Kestrel leaves that path unchanged. It trails
   Lab 13 Full on sharp 720p. The assisted runs also include a control
   that gives Full the right phase on every picture.
3. **Scale sweep.** Check neighbouring render sizes and both
   footprints. A group average can hide a weak direction.
4. **Skip recovery.** The camera advances four steps with either
   clock. The sampler advances four ticks on a genuine three-frame
   loss and one tick on the matched speed change. Inspect the
   first vote and whether both clocks stay correct. Some short
   histories cannot distinguish the two explanations yet.
5. **Game and worker.** Compare recorded camera motion, smooth-area
   grain, worker availability and a resize during a pan. Reply timing
   is scripted. The integer path uses a host model of the worker.
6. **Regressions.** Check the eighth-pixel speeds, sharp contrast,
   averaged-input stability and newly lost votes before recommending
   a trial for a device.
7. **Vulkan replay.** Compare software with laptop hardware. On the
   48 held-out pairs the laptop recognises 32 triples on arrival,
   versus 7 for Lark. Both drivers still have two clips ending wrong.
8. **Shader cost.** Compare the shared tally, phase and display passes.
   Compiler statistics and sample counts leave mobile time and power
   open. A later [handheld replay](../../docs/progress/thor/README.md)
   measured 14.9 ms at 720p on Turnip and a failed display shader on
   the stock driver. Keep this experiment opt-in.

## Lark native trial

[Lark measurements, source and replay](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/281064e238bd3cf02ef5082028ff070d92efe829/integration/droiddeck-dev/zerosr/measurements/LARK.md)
cover the combined detail, grain and phase changes. Use Python 3.11+
with NumPy and the complete `zerofg-neuron-plus` checkout at
`281064e238bd3cf02ef5082028ff070d92efe829` beside this repository.
For another location pass `--kit` to the report and set `ZEROFG_KIT`
for the tests. Choose a new file and open it offline.

```sh
python3 comparison/reconstruction/tide.py --lark --html lark.html
python3 comparison/reconstruction/tide.py --lark --json
python3 -m unittest discover -s comparison/reconstruction
```

* **Detail.** Reverse the sharp 1.5× pan on both routes. Lark closes
  2.3–2.4% of Wren’s remaining contrast gap to Balanced forward and
  8.5–9.8% in reverse. All four pooled errors fall. Expand **By picture**
  to see the two forward image regressions in each 12-picture run.
  Change the frame reference to Balanced and try **1248 × 702 · reverse**.
  All four errors still trail Balanced at that size in that direction.
* **Grain.** Switch the comparison to Wren + Smooth to isolate the
  additional changes. Against Wren, Lark improves smooth-area RMS
  and average 3×3 pattern error on all eight main comparisons. The
  pattern tail sometimes rises. The sharp pans also add a little
  unaligned texture. Check both before judging the extra contrast.
* **Recovery.** Start on Two 42. Switch to Three 42, then to the
  matching acceleration. Lark gets all four clips right. Inspect
  **Phase samples** for the change scan and displacement matches.
  Lark requires 37.6% fewer samples within these two searches on
  160 clips. Across 2,676 earlier clips, Lark removes 18 wrong
  phases without introducing a new miss. The genuine three-loss
  cases still tie. Device time remains unknown. On the 128 Doublet and Triplet clips, all three methods
  tie. For three losses, both clocks are correct at onset on only
  8 of 31 eligible pairs.
* **Scope.** All 2,804 clips are integer-worker software replays.
  Motion comparisons also include the GPU path. Both assume on-time
  inputs. The opt-in native build passed route checks. Release
  defaults stay unchanged pending device, timing and visual checks.

Use `--wren` for the original Wren comparison with Finch. The
following sections describe their pinned revisions.

## Wren native trials

[Wren measurements and replay](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/8df571e8ef997b9fdfa50486bf58209b888479f6/integration/droiddeck-dev/zerosr/measurements/WREN.md)
cover the isolated direction check, a rank-two network refit and the
separate Smooth option. To generate a self-contained comparison, use
Python 3.11+ with NumPy. Put the complete `zerofg-neuron-plus` checkout
at revision `8df571e8ef997b9fdfa50486bf58209b888479f6` beside this repository.
For an alternate location, pass `--kit` to the report and set `ZEROFG_KIT`
for the tests. Choose a fresh HTML output path.

```sh
python3 comparison/reconstruction/tide.py --wren --html wren.html
python3 comparison/reconstruction/tide.py --wren --json
python3 -m unittest discover -s comparison/reconstruction
```

* **Sharp detail.** Switch between GPU and integer and reverse the
  1.5× pan. Wren closes 15–18% of Finch’s remaining contrast gap
  to Balanced forward and 29–34% in reverse. All four errors and
  residual texture drop. Inspect the individual horizontal +1.25
  step as well. Its cycle regression clears at the cost of about
  0.8% contrast. The original six sharp pans improve in aggregate.
* **Grain.** Compare the smooth-area RMS under the motion table.
  Wren slightly increases grain in low-contrast areas even though
  overall residual falls. Wren + Smooth reduces this measure by
  0.20–0.57% against Finch. It has independent motion results only.
* **Recovery.** Held 30 still misses frame 23. Advance 59 clears
  both late misses, leaving two before the event. Channel 55 stays
  clean. Across 242 triple skips, wrong phases fall from 358 to
  329. Matching accelerations improve from 277 to 242. Inspect
  Three 42 and Two 42 together. On the same mosaic, Wren fixes
  frame 25 after three skips and loses it after two. The 32 new
  paths use tiles outside the detail fit.
* **Scope.** Results are software Vulkan replays with on-time
  worker replies. The direction, network and smoothing trials
  built against matched native payloads. Device cost, late replies,
  dynamic resizing and game presentation still need testing.
  The Android release and defaults are unchanged.

Use `--finch` for the preceding comparison. Older reports below
describe their original pinned revisions.

## Finch native trial

[Finch](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/d0fa52468f1d88f4546ccd0113503418ae343e04/integration/droiddeck-dev/zerosr/measurements/FINCH.md)
adds a trained rank-two correction to the picture shown by Cove.
It changes the skip detector separately. The production defaults
stay unchanged. Use Python 3.11+ with NumPy and the complete
`zerofg-neuron-plus` source tree at `../zerofg-neuron-plus`,
revision `d0fa52468f1d88f4546ccd0113503418ae343e04`. With another path, use `--kit` for
the report and set `ZEROFG_KIT` for the tests.

```sh
python3 comparison/reconstruction/tide.py --finch --html finch.html
python3 comparison/reconstruction/tide.py --finch --json
python3 -m unittest discover -s comparison/reconstruction
```

Choose a new output file and open it offline. Use `--cove` for the
preceding comparison.

* **Detail.** Reverse the sharp 1.5× pan on each route. All four
  errors decrease and aligned texture increases by 3.3–3.6%
  over Cove. Residual texture rises as well. Compare Balanced
  and Lab 13 Full, then inspect both neighboring sizes.
* **Stability.** The original six and all nine pans improve on
  average, including the four-frame cycle. The sharp horizontal
  +1.25 step alone has about 0.51% more cycle error. The
  steeper diagonal is unchanged in both directions.
* **Recovery.** Start with Three Cove regressions. Channel 55 is
  clean. Advance 59 loses the two extra errors. Held 30 drops
  from six wrong phases to two. Switch to the paired clock or
  inspect all the genuine triple skips separately from the same
  motion without loss. The phase detector works independently of
  the display network. Channel 55 shares four tiles with the
  detail fit. Sound shares 49 of 384 and Shoal shares none.
  The first-arrival comparison requires both clocks to start
  clean. The full totals include difficult starts.

The report uses software Vulkan and on-time integer replies.
The matched native packages still need device performance, power
and presentation checks. The debug shader has higher register use.

### Check the horizontal regression

The native report above includes the +1.25 horizontal cycle cost.
A separate [host replay](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/d0fa52468f1d88f4546ccd0113503418ae343e04/integration/droiddeck-dev/zerosr/measurements/FINCH.md#direction-check-on-the-host)
also requires recent motion across the slower axis. It matches Cove
on the three affected horizontal pans and Finch on the other 25 pans,
including both primary directions and both neighboring sizes. This
removes the cycle cost and gives up about 0.8% extra horizontal
contrast. The Wren follow-up above verifies the matched native comparison.

## Cove native trial

[Cove](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/2b4b9a4ae960a197a1fef4e73d826043e91ed5d9/integration/droiddeck-dev/zerosr/measurements/COVE.md)
changes the motion used to fetch history and checks for three missing
pictures. It retains Reef’s network and the shipping defaults. Use Python
3.11+ with NumPy and the complete `zerofg-neuron-plus` source tree at
`../zerofg-neuron-plus`, revision `2b4b9a4ae960a197a1fef4e73d826043e91ed5d9`. With another path, use
`--kit` for the report and set `ZEROFG_KIT` for the tests.

```sh
python3 comparison/reconstruction/tide.py --cove --html cove.html
python3 comparison/reconstruction/tide.py --cove --json
python3 -m unittest discover -s comparison/reconstruction
```

Choose a new output file. Open it offline. Use `--reef` for the previous
comparison.

* **Sharp motion.** Switch the GPU and integer routes and reverse the
  1.5× pan. All four errors fall and contrast improves a little in
  both directions. Balanced still recovers more texture. The two
  reverse controls improve or return to Wake, as does 1312 × 738 reverse. Inspect the forward
  tradeoff at 1248 × 702 separately.
* **Three missing pictures.** Start at Turn 32 and switch to the matching
  acceleration. Repeat on Channel 6 and 55. Among 146 genuine triple
  skips, wrong phases fell from 304 to 239. On the paired accelerations
  they rose from 158 to 160. Channel uses new paths on reused validation
  patches. Only Channel was reserved for this revision.
* **Controls.** The complete report includes 2,420 disruptions.
  The paired counts require correct tracking before the event on
  both clocks. The clip totals include difficult starts. Check
  the first-arrival losses and new misses before judging a change.

The report uses software Vulkan replay with on-time integer results.
Late replies, resizing during motion, device cost and actual presentation
still need hardware qualification. These are opt-in native experiments.

## Reef native trial

[Reef and Brake](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/fdb7e02412703b12b1bb9b8361a1b0d317ccc581/integration/droiddeck-dev/zerosr/measurements/REEF.md)
use the same network as Wake. Reef changes the phase decision and
where history is sampled. Use Python 3.11+ with NumPy and
`zerofg-neuron-plus` at `../zerofg-neuron-plus`, revision
`fdb7e02412703b12b1bb9b8361a1b0d317ccc581`. To change the path, use `--kit` for the
report and set `ZEROFG_KIT` for the tests.

```sh
python3 comparison/reconstruction/tide.py --reef --html reef.html
python3 comparison/reconstruction/tide.py --reef --json
python3 -m unittest discover -s comparison/reconstruction
```

Open the file offline. Use a fresh filename for each export. Choose
`--wake` for the previous comparison. The new report opens on Cross
43. Switch to its matched skip or select Rotate 43 and do the same.

* **Sharp motion.** Reverse the primary 1.5× pan and switch between
  GPU and integer. Reef improves image, adjacent, cycle and fine
  errors and contrast in both directions. It recovers 0.54–0.64%
  of the forward contrast gap to Balanced and 5.54–5.55% in reverse.
  On sheet 2 in reverse, the extra texture costs cycle stability.
* **Render size.** Brake isolates Wake's early overshoot. Reef gains
  in both neighboring forward pans but loses slightly against Wake
  on the 1312 × 738 reverse. Taper restores that reverse exactly
  with a smaller primary detail gain. Taper has only ten host checks.
* **Recovery.** In each pair only the projection clock changes.
  The paired count requires a clean start, different expected phases
  and correct decisions on both versions. First-arrival filters show
  both clips together. The ordinary summary includes difficult starts.

Reef removes all five wrong phases on both Cross 43 and Rotate 43.
Their real-skip partners remain clean. Across 662 eligible pairs,
correct decisions on both clips at onset rise from 438 to 441.
The 774 real-skip clips reproduce Wake. All 59 removed errors are
on accelerations. On Turn only one of the 18 real triple-loss clips
has a clean recovery with either method.

All quality figures use software Vulkan and on-time host worker
replies. The linked native comparison checks matched payloads.
Phone performance, live scheduling, resizing within one sequence and
the remaining regressions keep these trials opt-in.

## Wake native trial

[Wake](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/2c0d09d388b7ae1fe72659e608dfeff6b4e8c006/integration/droiddeck-dev/zerosr/measurements/WAKE.md)
changes how four-phase history tracks fast motion and recovers after
a sudden speed change. Use Python 3.11+ with NumPy and the matching
`zerofg-neuron-plus` checkout at `../zerofg-neuron-plus`, revision
`2c0d09d388b7ae1fe72659e608dfeff6b4e8c006`. For another path use `--kit`
and set `ZEROFG_KIT` for the tests. From the ZeroSR root, run

```sh
python3 comparison/reconstruction/tide.py --wake --html wake.html
python3 comparison/reconstruction/tide.py --wake --json
python3 -m unittest discover -s comparison/reconstruction
```

Open the new file offline. The report includes the observations and
controls. Use `--surf` for the preceding comparison or omit all
flags for Tide. Each export needs a fresh filename.

1. **Reverse the sharp pan.** Against Surf, Wake recovers about 1%
   of the remaining contrast gap to Balanced forward and 8.2% in
   reverse. Image, adjacent, cycle and fine error fall. Check
   residual texture separately. It rises slightly on the reverse
   integer pan.
2. **Change the render size.** At 1312 × 738 forward Wake gives
   back some of the motion advantage over Balanced. At 1248 × 702
   in reverse both Surf and Wake trail Balanced on all five measures.
   These comparisons keep the 1080p output and the trajectory fixed.
   Brake is a separate host test of the early gain. It removes the
   1312-wide cycle regression on both routes and still loses a little
   integer contrast. Only Wake has the new native trial.
3. **Check both versions.** Wake clears the extra miss at arrival 29
   on Cross 42. Show acceleration to see the same camera move with
   every projection delivered. Wake adds a miss at 30 there. On
   Drift 74 Wake removes misses 30 and 31 but keeps 27.
4. **Check the first arrival.** The summary counts every selected
   clip. For the paired score both methods must start correctly on
   both clips. At each arrival with distinct expected phases a method
   must get both right. The first-arrival filters keep both clips
   together so you can inspect the gains and losses.

Across eight earlier sets Wake recognizes both versions on 361 of
529 first arrivals against Surf’s 329, retaining all 329. On Drift,
Repeat and Cross, missed phases after skips fall from 251 to 228
and misses on acceleration fall from 327 to 307.

On the new Advance and Rotate sets, the same first-arrival score
rises from 47 to 54 out of 88 with no losses. First arrival unresolved
shows the 202 pairs across all ten sets where neither method got both
versions right. Rotate 43 repeats the extra acceleration miss at 30.

These results use software Vulkan with on-time integer replies.
The native trial checks the build separately. Hardware performance,
late deliveries and the shipping settings remain outside this report.

## Surf native trial

[Surf](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/bc3e4b2fa65cabffbea2225af09e70a2441e7c29/integration/droiddeck-dev/zerosr/measurements/SURF.md)
changes how four-phase history tracks fast motion and recovers after
a sudden speed change. Use Python 3.11+ with NumPy and the matching
`zerofg-neuron-plus` checkout at `../zerofg-neuron-plus`, revision
`bc3e4b2fa65cabffbea2225af09e70a2441e7c29`. For another path use `--kit`
and set `ZEROFG_KIT` for the tests. From the ZeroSR root, run

```sh
python3 comparison/reconstruction/tide.py --surf --html surf.html
python3 comparison/reconstruction/tide.py --surf --json
python3 -m unittest discover -s comparison/reconstruction
```

Open the new file offline. The report includes the observations and
controls. Use `--swell` for the preceding comparison or omit both
flags for Tide. Each export needs a fresh filename.

1. **Reverse the sharp pan.** Across both routes Surf closes 12–13%
   of Swell’s remaining contrast gap to Balanced forward and about
   32% in reverse. Image, adjacent, cycle and fine error all fall.
   The forward residual rises about 1.1%. Grain or a grid can still
   look worse even when more texture lines up.
2. **Check both versions.** The report opens on Cross 42. Surf adds
   one wrong phase at arrival 29. Switch to the acceleration clip
   to follow the same camera path without missing pictures. In
   Swell’s extra set, clip 6 gains one mistake at arrival 27 but
   clears the last three.
3. **Read the joint score.** The summary table counts every clip.
   The paired score keeps only pairs that started correctly on both
   methods. It counts correct choices on both versions at arrivals
   where the expected phases differ. Compare the first arrival to
   the full sequence to separate recognition from recovery.

On three fresh sets Surf gets both versions right on 562 of 940
eligible arrivals, up from Swell’s 506. Both get the first arrival
right on 79 of 130 clean-start pairs. Across all 144 accelerations,
wrong phases fall from 390 to 327. Across the corresponding skips
they rise from 248 to 251. Inspect Drift 74 and Cross 42 for the two
skip regressions and Repeat 51 for a false skip during acceleration.

These results use software Vulkan with on-time integer replies.
The native trial checks the build separately. Hardware performance,
late deliveries and the shipping settings remain outside this report.

## Swell native trial

[Swell](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/f86d3ea33918eda1ae9a0df46055d8c65515739b/integration/droiddeck-dev/zerosr/measurements/SWELL.md)
compares a revised four-phase history estimator against Tide. Use
Python 3.11+ with NumPy and put the trusted integration checkout at
`../zerofg-neuron-plus`, or pass its path with `--kit` and set `ZEROFG_KIT` to the same path for tests. The measured
commit is `f86d3ea33918eda1ae9a0df46055d8c65515739b`. From the ZeroSR root, run

```sh
python3 comparison/reconstruction/tide.py --swell --html swell.html
python3 comparison/reconstruction/tide.py --swell --json
python3 -m unittest discover -s comparison/reconstruction
```

Open the new HTML file directly. All data and controls are embedded.
No image server or device is required. Omit `--swell` for the original
Tide comparison. Use a new file name for each export.

- **Sharp detail.** Reverse the pan and switch both routes. Swell
  recovers 8–9% of Tide’s remaining aligned contrast gap to Balanced
  forward and 18–19% in reverse. All four errors fall. At (−1, +0.75)
  cycle error falls more than 7%. On sheet 2 in reverse, aligned
  contrast falls 0.37%.
- **Residual texture.** The last column shows the RMS fine detail left
  after matching the target with a single gain. This diagnostic rises
  about 1% forward and falls 1.1% in reverse. It can include grain,
  ringing and alignment errors. The five ranking measures are unchanged.
- **Recovery.** Start with rapid clip 21 and check which wrong phases
  disappeared. The 552 established clips and two sets of 32 rapid
  clips stay separate. Five more sets use 32 mosaics each, three
  skip patterns and three matching accelerations. Choose **Show acceleration**
  to compare the same camera movement with no lost pictures.
  The last set uses patches held back until the rule was frozen.

Swell reduces wrong phases from 56 to 50 on Tide’s 32 rapid clips.
It clears three more in the pilot. All 192 holdout outputs match Tide,
including 125 misses after skips and 248 on accelerations. The data
support a targeted recovery fix. General recovery remains open.

These are software Vulkan trials with on-time worker replies. They
do not measure scheduling or sustained performance on a device.
The shipping profiles stay unchanged.

## Tide native trial

[Tide](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/a61a611c3a7ae10b929c49a5faf84624f582d7ca/integration/droiddeck-dev/zerosr/measurements/TIDE.md)
keeps Coast Recovery’s release decisions after pauses and improves the
fast diagonal at 720p → 1080p in both directions. The signed comparison
includes Lab 13 Full and Balanced on the same patches. GPU and integer
results are software replays with timely worker replies. Use the existing
shipping profiles for games.

Use Python 3.11+ and NumPy. Put a trusted Neuron+ checkout at
`a61a611c3a7ae10b929c49a5faf84624f582d7ca` next to ZeroSR or pass
`--kit PATH`. The tool imports that checkout’s verifier. From the
ZeroSR root, run

```sh
python3 comparison/reconstruction/tide.py
python3 comparison/reconstruction/tide.py --html tide.html
python3 comparison/reconstruction/tide.py --json
```

Open the new HTML file directly or through a remote preview. It embeds
the scores and phase timelines, with no external resources.

* Select **Sharp · forward** and **Reverse pan**. On both routes the
  contrast gain over Flint closes about 24% of the remaining forward
  gap to Balanced and 16–17% in reverse. Tide also reduces image,
  adjacent, cycle and fine errors against Flint, Balanced and Lab 13
  Full on this pair. The averaged replays match Flint.
* Switch to **Integer worker** and **Sheet 5 · -1, +0.75**. The new
  estimate lowers adjacent error but raises four-frame cycle error
  1.35%. These additional sheets reuse validation material and stay
  separate from the original averages.
* Start with **resume 7**. Eight wrong labels disappear. Across the
  16 original paired rapid clips, misses after the first skip fall
  from 35 to 24. Across all 552 established disruptions the count
  falls from 379 to 364. Only six clips change. The other 32 rapid
  tests still have 56 misses. A lower total does not imply reliable
  recovery on an unfamiliar patch.

The [native comparison](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/a61a611c3a7ae10b929c49a5faf84624f582d7ca/integration/droiddeck-dev/BUILDING.md#coast-native-check)
uses `--tide-trial` and `--coast-recovery` against one reference and
checks both sets of binaries. Live timing, late replies and visual
acceptance are still open. The candidate is unsigned.

## Earlier Coast comparison

**Coast Recovery is the control for Tide.** Its four-phase
output matched Flint in all 40 ordinary 720p replays, including the
opposite diagonal, and all 216 smaller scale checks. On 552 disruptions
it matched combined Coast exactly. Wrong phase labels fell from 92 to
61 after paired pauses, with Flint’s stall result preserved.

In this report **Coast** includes the experimental diagonal correction.
It gains a little contrast on one of the original six sharp pans at
1.5×. On the same patches in reverse it loses more than it gains.
Balanced still preserves more detail. The recovery-only trial uses
Flint’s original motion shaders.

The [matching integration](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/b8924187804b655fb4fe2a19c73e968405a03b90/integration/droiddeck-dev/zerosr/measurements/COAST.md)
contains the replay builders, network coefficients, measurements and
known regressions. This tool reads that checkout's observations and
runs its consistency checks before comparing candidates. No graphics
device, captures or internet access are required for scoring.

## Run

Use Python 3.11 or later with NumPy. Put the two repositories side by
side, or set `--kit` to a trusted Neuron+ repository. The tool imports
Python code from that path. From the ZeroSR root, run

```sh
python3 comparison/reconstruction/compare.py
python3 comparison/reconstruction/compare.py --html coast.html
python3 comparison/reconstruction/compare.py --route worker --sheets
python3 comparison/reconstruction/compare.py --kit ../zerofg-neuron-plus --sheets --json
python3 -m unittest discover -s comparison/reconstruction
```

The integration test uses the adjacent checkout or `ZEROFG_KIT`.
Use integration commit `b8924187804b655fb4fe2a19c73e968405a03b90`
to reproduce these results. The JSON output retains unrounded values,
the four executable digests, static compiler counters and the quality
frontier for each comparison.

Open the generated `coast.html` locally or through a remote file preview.
It embeds the scores and phase streams and makes no network requests.
Start on **Original six** with sharp input and compare Coast with
Flint. Inspect the (+1.25, −0.5) pan, then look at **Opposite directions**
to see how the change depends on input size. Changing the route or
footprint updates that table. Its baseline stays fixed at Flint.

The recovery section opens on **Mixed recovery**. The first
release plays the next queued picture. The second catches up. Blue
bars mark the releases. Try **Release order** to compare each order
on the same patches. Select a phase to see the error on that arrival.

Use **Next example** with Coast vs Flint and **Fewer missed phases**.
There are 11 matches under **Two pauses** and 3 under **Release order**.
Only clips shared by both models are searchable. Totals always cover
the full selected event group. The JSON field `paired` counts clips
that improve, tie or regress for Coast against Flint on phase misses
and image RMS separately.

Use a new filename for each run. The HTML template in this directory
needs the data from the command above.

## Read the tables

Each star marks a candidate on the Pareto frontier **within that table**.
A candidate drops out only if another is at least as good on every
measure and strictly better on one. Exact ties remain. There is no
weighting across measures, timing claim or statistical significance
threshold. Compare raw differences as well as stars.

The main pan tables cover 720p to 1080p with four-phase history.
GPU means the continuous shader and worker means the portable
integer reference. Both ran in software Vulkan. Each footprint has
nine pans, including six original pans and a vertical half-pixel pan
on sheet 8. Each sheet follows a different set of 192 Sintel patches.
The four RMS columns use 8-bit luminance units, lower is better.

| Detail values in output order | What they measure |
|---|---|
| Image | Error against the high-resolution target |
| Adjacent | Error change after registration to the preceding frame |
| Cycle | Error change four frames apart with exact integer alignment |
| Fine | Error in detail relative to four neighbors |
| Contrast | Target-aligned detail amplitude, closest to one wins |

## Results

| Set | GPU contrast | GPU cycle | Integer contrast | Integer cycle |
|---|---:|---:|---:|---:|
| Six sharp · Lab 13 Full | 0.3253 | 2.384 | 0.3253 | 2.384 |
| Six sharp · Balanced | 0.4289 | 2.492 | 0.4460 | 2.481 |
| Six sharp · Arc | 0.3677 | 1.692 | 0.3834 | 1.681 |
| Six sharp · Beam | 0.3763 | 1.684 | 0.3927 | 1.674 |
| Six sharp · Flint | 0.3778 | 1.678 | 0.3945 | 1.668 |
| Six sharp · Coast | 0.3783 | 1.676 | 0.3949 | 1.666 |
| Nine sharp · Lab 13 Full | 0.3925 | 4.521 | 0.3925 | 4.521 |
| Nine sharp · Balanced | 0.4789 | 5.135 | 0.4845 | 5.080 |
| Nine sharp · Arc | 0.4373 | 3.705 | 0.4427 | 3.657 |
| Nine sharp · Beam | 0.4411 | 3.699 | 0.4468 | 3.650 |
| Nine sharp · Flint | 0.4410 | 3.694 | 0.4467 | 3.646 |
| Nine sharp · Coast | 0.4412 | 3.693 | 0.4468 | 3.645 |
| Nine averaged · Lab 13 Full | 0.2888 | 1.848 | 0.2888 | 1.848 |
| Nine averaged · Balanced | 0.3351 | 2.117 | 0.3470 | 2.140 |
| Nine averaged · Arc | 0.3439 | 1.554 | 0.3546 | 1.557 |
| Nine averaged · Beam | 0.3468 | 1.545 | 0.3578 | 1.548 |
| Nine averaged · Flint | 0.3458 | 1.537 | 0.3568 | 1.540 |
| Nine averaged · Coast | 0.3458 | 1.536 | 0.3569 | 1.539 |

Lab 13 Full is the same reference in both columns. Balanced and Coast
form the quality frontier on both sets of sharp pans. Beam and Coast
share the averaged frontier over nine pans. On the original six,
Coast closes 0.88% of Flint’s remaining contrast gap to Balanced on
GPU and 0.86% on the integer route. The other eight pans in the
nine-pan set match Flint, including vertical half-pixel motion.

Coast adjusts estimated displacement by up to 1.6% for fast diagonal
motion when the flow samples are far enough apart. The new reversed
pan uses sheet 4 again. It is separate from the original nine.
At 1280 × 720 sharp input it increases four-frame RMS by 1.51% on
both routes. Pooling both directions on the same sheet increases
image error by 0.309% on GPU and 0.317% on integer. The averaged
reverse also regresses on all five measures. At 768 × 448 input,
sharp integer image error **increases 1.315%** in the original direction
and drops 1.553% in reverse. The small sweeps have tighter sample spacing.
All 216 small displays, stored histories and phase streams match Flint.
That does not establish the result at larger sizes.

### Recovery after a pause

In order, the six recovery values count wrong phases before and after
disruption, clips affected after disruption, image RMS at the first
affected arrival, image RMS throughout recovery and clips ending
wrong. Lower is better. A clip can have multiple wrong labels.

| Event | Clips | Beam | Flint | Coast |
|---|---:|---:|---:|---:|
| Earlier groups combined | 224 | 201 | 208 | 203 |
| Signal stalls | 24 | 30 | 16 | 16 |
| Two pauses, queued | 16 | 8 | 25 | 8 |
| Two pauses, caught up | 16 | 10 | 10 | 10 |
| Two pauses, mixed | 16 | 8 | 22 | 8 |
| Rapid skips | 16 | 35 | 35 | 35 |
| Additional release orders | 32 | — | 9 | 5 |

After two repeats, Coast relaxes the queue threshold when the two motion
predictions separate and measured flow supports a queued picture. It
uses the same two matching costs as Flint. No clip in the 552 gains a
new wrong phase relative to Flint. The older combined test still trails
Beam by two labels, and rapid skips remain unresolved.

The extra 32 clips use eight patch sets and four delivery orders per set.
After each of two pauses a queued picture advances one step and a
catch-up advances three. Mixed takes one then three. Reverse takes
three then one. Both orders share the same prefix up to the first
release. The phase rule was frozen before the test, but only one patch
set is entirely new. The tests assume on-time portable worker replies.

### Android trial

Coast keeps Flint’s 24 registers and four waves on all three fragment
passes in an offline Turnip compile for an emulated Adreno 740. The
phase shader grows from 4,121 to 4,163 instructions. Mobile speed,
energy and quality with late replies still need measurement.

The [native build check](https://github.com/daniel-h-0/zerofg-neuron-plus/blob/b8924187804b655fb4fe2a19c73e968405a03b90/integration/droiddeck-dev/BUILDING.md#coast-native-check)
uses `--coast-recovery` for the control. The combined
experiment remains available through `--coast-trial`. Each build
is compared with a separate reference. The check verifies all four
linked shaders against this replay. The optional matched directory
uses one set of reference workers and contexts for both renderers.
The compositor and GPU probe still travel together. Android profiles
and weights stay unchanged. The trial cannot produce a signed package.

Sintel © Blender Foundation, www.sintel.org, CC BY 3.0. The report
contains measurements only.
