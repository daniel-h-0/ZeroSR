# Repeat a single history resolve

Use this desktop diagnostic if identical replays produce different bytes.
Build the normal [Vulkan shaders](README.md#desktop) in `build/shaders`.
From the repository root, generate the same synthetic clips as
[`cut_recovery`](verify.py) and run the two checks separately.

```sh
c++ -std=c++17 -O2 -I. vulkan/repeat_resolve.cpp -ldl -o build/repeat_resolve
python3 -I - <<'PY'
from pathlib import Path
import runpy

verify = runpy.run_path("vulkan/verify.py")
for h in (540, 720):
    path = Path(f"build/cut{h}")
    path.mkdir()
    turn = verify["yaw_frames"](h, step=.018, skyline=True)
    verify["write_cut_clip"](path / "input.rgba", turn)
PY
build/repeat_resolve build/shaders networks/ZeroSR20.z20 build/cut540 540 300
build/repeat_resolve build/shaders networks/ZeroSR15.z15 build/cut720 720 400
```

Use a fresh pair of clip directories for each build. The final argument
counts batches of seven resolves. After processing frames 0–10,
the test freezes the inputs, resolves frame 10 once as a
reference, then compares every RGBA8 byte of the 1920×1080 history image
before contour processing. Exit 0 means all samples matched, 1 means
the test failed to run and 2 means at least one byte differed.

On one RTX 3080 Laptop GPU with driver 620.85.02 (Vulkan value 2601861248) and ZeroSR `8b989d3`,
this test found differences in 59 of 2,100 Lines resolves at 540p and
11 of 2,800 Lines 4 resolves at 720p. These counts varied across runs.
They describe a single repeated frame on one desktop GPU. They do not
predict gameplay or phone error rates. Keep the full replay and
submission checks strict even when this shorter test passes.

## Independent checks on the same laptop

A separate Vulkan program used no Zero code, images or samplers. It ran
reversible FP32 arithmetic, waited for the queue to idle after each
dispatch and read a single storage buffer. The bitwise check found
nonzero residuals in 7 of 1,500 fixed-input dispatches and 6 of 1,500
varying-input dispatches. All write markers passed.

A later scratch test changed the [Lines 4 workgroup](../shaders/history.hlsl#L1896-L1897)
from 8×8 to 32×12. The checked-in shader still uses 8×8.
A fence wait returned `VK_ERROR_DEVICE_LOST` and the kernel logged
NVIDIA Xid 13 for the test process. The interrupted run is excluded.
The cause is unresolved. This test cannot predict phone error rates.
