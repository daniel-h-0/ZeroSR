# ZeroSR RC1 · Android arm64

This private test kit contains an Android 13 Vulkan runner, eight scale-specific models, 73 compiled shaders and two loader choices. There is no installation step or global driver change. The binaries have been cross-compiled. Device performance and compatibility for this build are unverified.

## Turnip

Use a private, writable execution directory on a configured target. Supply your compatible `libvulkan_freedreno.so` beside both hook libraries in `loader/`. Keep the hooks together. From the extracted directory, with an existing `clip/input.rgba` and a new output name, run

```sh
./zsr-turnip shaders Grid15.g15 clip lines4 compact out.rgba 1 "$PWD/loader/libvulkan_freedreno.so"
```

Check for the verified driver name and version. The absolute driver argument is essential. Omitting it selects the system driver. The separate `zsr` binary also uses the system loader. Do not compare the two as if they shared a driver. Check file modes after extraction. Verify with `sha256sum -c SHA256SUMS.txt` before adding the driver.

## Inputs

Use 1280×720 for names containing 15, 960×540 for 20. Both produce 1920×1080. The files contain consecutive opaque RGBA8 images. Use `Grid15Lite.g15` or `Grid20Lite.g20` for fewer layers. Stock `ZeroSR15.z15` or `ZeroSR20.z20` can preserve translucent text better. `compact` requires shaderFloat16. For a 540p binary stream with independent motion, run

```sh
./zsr-turnip --stream shaders Grid20.g20 lines4 "$PWD/loader/libvulkan_freedreno.so" < input.rgba > result.rgba
```

Each input yields one output. Use a fresh destination. Discard partial output after errors. The runner includes CPU transfers. Its timings do not measure presentation latency. No Hexagon service or Neuron+ library is required.
