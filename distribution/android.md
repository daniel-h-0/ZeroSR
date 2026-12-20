# ZeroSR RC1 · Android arm64

This private command-line kit targets arm64 Android API 33. It contains
eight scale-specific models, 73 compiled shaders and two Vulkan loader
choices. Extract it into a writable directory that permits execution.
There is no APK to install or system driver to change. Cross-compilation
alone does not establish performance or compatibility on your device.

## Verify the kit

From the extracted directory, verify the original files before adding a
driver. Restore the executable bits if the extractor dropped them.

```sh
sha256sum -c SHA256SUMS.txt
chmod 700 zsr zsr-turnip
```

For the system driver, put tightly packed 1280 × 720 RGBA8 frames in
`clip/input.rgba`. Choose a new output filename and run

```sh
./zsr shaders Grid15.g15 clip lines4 compact system.rgba 1
```

## Turnip

For the same input with Turnip, supply your compatible `libvulkan_freedreno.so` beside both hook libraries in `loader/`. Keep the hooks together. From the extracted directory, with an existing `clip/input.rgba` and a new output name, run

```sh
./zsr-turnip shaders Grid15.g15 clip lines4 compact out.rgba 1 "$PWD/loader/libvulkan_freedreno.so"
```

Check for the verified driver name and version. The absolute driver argument is essential. Omitting it selects the system driver. The separate `zsr` binary also uses the system loader. Record the reported driver for each result. Use the same clip and model on both runs.

## Inputs

Use 1280×720 for names containing 15, 960×540 for 20. Both produce 1920×1080. The files contain consecutive opaque RGBA8 images. Use `Grid15Lite.g15` or `Grid20Lite.g20` for fewer layers. Stock `ZeroSR15.z15` or `ZeroSR20.z20` can preserve translucent text better. `compact` requires shaderFloat16. For a 540p binary stream with independent motion, run

```sh
./zsr-turnip --stream shaders Grid20.g20 lines4 "$PWD/loader/libvulkan_freedreno.so" < input.rgba > result.rgba
```

Each input yields one output. Use a fresh destination. Discard partial output after errors. The process transfers images between CPU and GPU. Ordinary GPU timestamps exclude those transfers, host waits and display time. No Hexagon service or Neuron+ library is required.
