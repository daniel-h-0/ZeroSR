# ZeroSR RC1 · Windows x64

Extract the entire ZIP to a writable folder. **Open live.exe** for a split view. First launch compiles the Direct3D 11 shaders. Both sides start with Lines 4, Detail off, and independent histories. Stock is on the left, Grid on the right. Drop a recording on the window or use the built-in scenes.

| Key | Comparison |
| --- | --- |
| F7 | Stock and Grid |
| F8 | Stock and Grid Lite |
| F6 | Stock and Sintel |
| R | Switch 720p and 540p input |
| F, Q, F12 | Freeze, hold to blink, save the pair |
| F1 | All controls |

Try Grid on geometry and foliage. Inspect translucent lettering on stock before choosing a model. Lite reduces the number of layers. Its speed depends on the GPU. See `Arena.md` for the older comparisons and capture controls.

## Reconstruct video

`zsr.exe` runs Vulkan with compact float16 shaders, independently of Arena. Start with **Grid15.g15** at 1280×720 or **Grid20.g20** at 960×540. Output is 1920×1080. For a 720p clip with constant 60 fps, use your own FFmpeg on PATH in **Command Prompt** in the extracted folder.

```bat
ffmpeg -v error -i clip.mp4 -an -pix_fmt rgba -f rawvideo - | zsr.exe --stream shaders Grid15.g15 | ffmpeg -v error -n -f rawvideo -pixel_format rgba -video_size 1920x1080 -framerate 60 -i - -c:v libx264 -pix_fmt yuv420p output.mp4
```

Use a fresh destination. Adjust the output rate to match the source. For a 60 fps source, 60 complete input frames must produce 60 reconstructed frames. This example omits audio. The binary pipes carry opaque, tightly packed RGBA8 with no dimensions or timestamps. A mismatched input size can still divide evenly into the wrong frame size. Check the output count. A shell pipeline can hide a failure upstream.

For a raw 960 × 540 sequence or a replay folder containing `input.rgba`, use new output names. Redirection with `>` can truncate an existing file.

```bat
zsr.exe --stream shaders Grid20Lite.g20 lines4 < input.rgba > lite.rgba
zsr.exe shaders ZeroSR20.z20 clip lines4 compact stock.rgba 1
```

`lines4` is the default for streams. `lines4+` adds Detail. `spatial` disables history. Run one stream per timeline, discard output on failure and use file replay for checked motion records. The Vulkan and Direct3D implementations use different arithmetic. The results can differ, especially near temporal decisions. This preview includes no game files, driver or external video tools. See `NOTICE.txt` for the model sources and `SHA256SUMS.txt` for file hashes.
