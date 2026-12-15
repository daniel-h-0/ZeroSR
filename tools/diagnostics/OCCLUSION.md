# Background recovery after occlusion

[Diagnostics](README.md) · [Scorer](occlusion_check.py) · [Per-frame counts and hashes](occlusion-1.json) · [OpenMW foliage](../../docs/progress/gale/README.md)

When a moving object disappears, ZeroSR can have several recent views of the object and none of the surface behind it. This test tracks the exposed background separately from the visible object, its outline and incoming scenery at the screen edge.

## Arena 0.8.0

The [eight sharp cases](occlusion-080.csv) compare Arena 0.7.0 with 0.8.0 (research revision `e0590124`) on an RTX 5080 using D3D11, 720p input and stock ZeroSR15. Each run starts with an empty history. The clean replay uses the same camera without the moving objects. Each replay estimates its own motion.

Across all seven frames of each case, 8,092,619 positions fell within the first three frames after exposure. Each cell counts positions with a difference greater than 16 levels in any RGB channel, from 0.7.0 to 0.8.0.

| Motion | Compared with clean replay | Compared with 1080p reference |
|---|---:|---:|
| Independent | 78,030 → 76,501 | 259,026 → 259,403 |
| Neuron+ mode 64 | 91,204 → 89,511 | 279,514 → 279,412 |

Independent motion brought the output closer to the clean replay, yet **377 more positions** exceeded the reference threshold. The clean replay has errors of its own. Total squared RGB error against the reference fell by 0.14% with independent motion and 0.13% with mode 64. In the separate band around moving edges the reductions were 0.79% and 0.97% respectively.

## First visible frame in Arena 0.7.0

On sharp case 1, adding Neuron+ mode 65 increased the number of errors on newly exposed background from 16,518 to 18,095. **1,280 of the 1,577 extra errors occurred on frame 5**, when every test object disappeared at once. Both shared modes made 4,618 errors on that frame against 3,338 with independent motion. Switching from mode 64 to 65 removed only nine errors across all first exposures.

Each entry counts output pixels whose red, green or blue value differs from the reference by **more than 16 levels** out of 255. Counts include all seven frames. Each row has its own denominator.

| Region | Pixels scored | Independent | Mode 64 | Mode 65 |
|---|---:|---:|---:|---:|
| Object interiors | 558,720 | 125 | 129 | 129 |
| Object edges | 187,308 | 12,612 | 12,852 | 12,885 |
| First visible frame | 517,666 | 16,518 | 18,104 | 18,095 |
| Second visible frame | 341,715 | 10,129 | 9,705 | 9,734 |
| Third visible frame | 276,146 | 5,739 | 5,931 | 5,971 |

The second visible frame favors shared motion. The third favors independent motion. A single error count for the entire image would hide that change. These are synthetic opaque objects on an analytic camera turn. Translucent overlays and animated characters need separate tests.

## Test procedure

1. Render seven 720p views of the background. Run Lines 4 with an empty history.
2. Repeat with independently moving signs and poles on frames 0–4. Remove them on frames 5 and 6. Reset the history and compute fresh motion records from this input.
3. Render the reference directly at 1080p. For scoring, project each visible background pixel into the preceding three views. Label it by the most recent time an object covered it. Stop tracing when a projection leaves the screen.
4. Reserve a band three output pixels wide on each side of every current edge. The narrowest poles fall entirely in this band. Exclude all other background from the regional totals.

In the JSON, `over16` compares the output with the reference. `clean_over16` instead compares the two predictions at exposed pixels. On first exposure, 5,051 positions changed by more than 16 levels with independent motion, compared with 6,865 under mode 65. That difference can come from motion estimation or history. It cannot by itself identify a trail. To recover RGB mean squared error, divide the sum of `rgb_sse` by three times the total pixel count. Omit empty regions.

## Run the test

Use NumPy, the extracted [Windows tools](../README.md) and, for shared motion, the [720p adapter](../../vulkan/README.md#optional-zerofg-motion). From the repository root, set `$live` to the full path to `live.exe` and `$producer` to the adapter path as seen from WSL.

```powershell
python tools/diagnostics/occlusion_check.py $live --case 1
python tools/diagnostics/occlusion_check.py $live --case 1 --producer $producer --wsl --mode 64
python tools/diagnostics/occlusion_check.py $live --case 1 --producer $producer --wsl --mode 65
```

Use `--all` in place of `--case 1` for eight cameras, `--smooth` to remove sharp background detail and `--detail` to enable the display filter. Each case writes one JSON line. The two renderings have separate input hashes. With shared motion the JSON also contains the motion hashes and flags for all six pairs. On this case both shared modes reported camera and local motion on the first four pairs with objects, then camera alone.

The table uses [Arena 0.7.0](https://github.com/daniel-h-0/ZeroSR/releases/tag/arena-v0.7.0), Windows D3D11 on an RTX 5080, stock ZeroSR15, Detail off and the host adapter built with GCC `-O3` against [Neuron+ mode 65](https://github.com/daniel-h-0/zerofg-neuron-plus/tree/mode-65-gallery). The scorer comes from research revision `9e2ddde2`. These tests measure reconstruction quality on the desktop.
