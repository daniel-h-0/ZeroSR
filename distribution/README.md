# ZeroSR RC1

Keep these builds private. The [source license](../LICENSE.md) excludes weights, derived tables and release downloads. Keep the model notice with the kit.

[Windows Arena and video](windows.md) · [Android and Turnip](android.md) · [Quality and performance](../docs/progress/rc1/README.md) · [Model format](../networks/GRID.md)

Both packagers use the same shader list as [the compiler](../vulkan/make.py). They verify compute entry
points, Float16 requirements and descriptor bindings against the manifest before creating a ZIP. Keep
the compiler’s `shaders.sha256` beside `shaders.txt` to catch substituted modules with identical interfaces.
Regenerate both with `vulkan/make.py` for older builds and after source changes. The kit carries its own
checksums for all payloads.

The Windows kit contains a live Direct3D 11 comparison and a Vulkan runner. Android includes system and custom-driver Vulkan builds. Both kits include stock, Sintel, Grid and Grid Lite at both scales. Motion estimation runs independently by default. Neither needs Neuron+, a separate training environment or a device service.

| Input | General comparison | Fewer layers | Translucent text baseline |
| --- | --- | --- | --- |
| 1280×720 | Grid15.g15 | Grid15Lite.g15 | ZeroSR15.z15 |
| 960×540 | Grid20.g20 | Grid20Lite.g20 | ZeroSR20.z20 |

For normal game renders start with Lines 4, Detail off. The live window compares stock and Grid directly. Inspect menus and subtitles before choosing a spatial model. The wider timing results use a packed controller. Binary streaming uses the full controller.

## Build the Windows kit

Use a Windows x64 MSVC developer shell, Vulkan headers, standalone DXC with SPIR-V support, SPIR-V Tools and Python 3.10+ with NumPy. Start at the repository root. Pick a fresh archive name. The package script selects the runtime files and reopens the ZIP to verify all payloads. Cache files, optional comparison networks and personal recordings are excluded.

```bat
tools\arena\build.cmd
build\arena\live.exe --check
python -I vulkan\make.py . build\shaders --dxc dxc.exe --validator spirv-val.exe
cl /std:c++17 /EHsc /O2 /MT /I. /I"%VULKAN_SDK%\Include" vulkan\main.cpp /Fobuild\zsr.obj /Febuild\zsr.exe
python -I vulkan\verify.py build\zsr.exe build\shaders --fast
python -I vulkan\check_stream.py build\zsr.exe build\shaders
python -I distribution\package.py windows build build\shaders build\ZeroSR-RC1-Windows-x64.zip
```

Extract and rerun `live.exe --check` in a new folder to rule out inherited models or cached shaders. The first run may spend time compiling shaders.

## Build the Android kit

The same validated shader directory works for Android. In Linux or WSL set `ANDROID_NDK_HOME`, `ADRENOTOOLS` and `LOADER` to absolute paths as in the [Vulkan instructions](../vulkan/README.md). The loader build must include both static archives and the two matching shared hooks. Use a fresh output directory.

For a reproducible loader build, one tested source is `app/src/main/cpp/adrenotools` from DroidDeck
`c83d4bcec255bae98a2754b84294507ee485f8cd`, including its bundled `lib/linkernsbypass`.
With NDK 30.0.16248370 and Ninja:

```sh
cmake -S "$ADRENOTOOLS" -B "$LOADER" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_ANDROID_ARCH_ABI=arm64-v8a -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-33 \
  -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake"
cmake --build "$LOADER" --target adrenotools main_hook hook_impl
```

Package the runners and their dependencies:

```sh
bash distribution/android.sh build/android "$ADRENOTOOLS" "$LOADER"
python3 -I distribution/check_shaders.py build/android build/shaders
python3 -I distribution/package.py android build/android build/shaders build/ZeroSR-RC1-Android-arm64.zip
```

Supply the driver on the target. Cross-compilation verifies neither driver loading nor frame time. Test system and Turnip runs separately and record the driver reported by the runner.

## Interoperability

The optional [720p offline adapter](../vulkan/README.md#optional-zerofg-motion) accepts mode 48 and modes 52–71 up to the compiled producer limit. Modes 70 and 71 refine generated images after the endpoint estimate. The shared motion format and record size are unchanged. On Linux, run [`bash check.sh /path/to/zerofg-neuron-plus`](../check.sh) at the ZeroSR root with a C++17 compiler and Vulkan headers before relying on a new producer. Confirm the printed mode limit covers the modes you plan to use.

For an end-to-end stream check on Linux, build [the Vulkan runner and shaders](../vulkan/README.md) first.
Set `FG` to the root of a Neuron+ checkout that supports mode 71 before running these commands.

```sh
c++ -std=c++17 -O2 -pthread -DRESIDENT_HEIGHT=1080 "$FG/examples/footage.cpp" -o build/footage1080
python3 -I vulkan/check_stream.py build/zsr build/shaders --neuron build/footage1080
```

The check reconstructs three real frames from each Grid input size with Lines 4. It sends the resulting
1080p RGBA8 stream to Neuron+ at ×2, checks both generated midpoints against separate phase renders and
verifies the original frames and final hold. Generated images stay out of ZeroSR history. This is an
offline ordering check, with no compositor timing measurement.
