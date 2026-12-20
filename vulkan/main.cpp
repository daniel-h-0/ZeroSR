// Headless 540p or 720p to 1080p replay. No window, compositor, game or device service.
#include "handoff.h"
#include "stats.h"
#include "replay_cache.h"
#include <memory>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

namespace zsr {
static constexpr const char *usage =
    "usage: zsr [--input 540|720] [--half-controller|--packed-controller] [--sr-camera|--sr-field]\n"
#ifdef ZSR_REPLAY_CACHE
    "           [--pipeline-cache DIR]\n"
#endif
    "           SHADERS MODEL CLIP MODE BACKEND OUTPUT|- PASSES [ABSOLUTE_DRIVER]\n"
    "       zsr --stream SHADERS MODEL [lines4|lines4+|spatial] [ABSOLUTE_DRIVER]\n"
    "       zsr --shader-stats SHADERS [--driver ABSOLUTE_DRIVER] KERNEL [KERNEL ...]\n"
    "default: 540 for .z20 and .g20 files, 720 otherwise. Specify 540 for 2x CNN1, replay or HTP.\n"
    "mode: spatial, resolve, contour, resolve2, pivot, pivot2, lines (append -checked for 720p pair records or + for Detail or both)\n"
    "       lines-wide uses an independent wide search at either scale, with optional +\n"
    "       lines-bridge checks 720p motion pairs on two grids, with optional +\n"
    "       lines2 and lines2-bridge add the experimental camera and reconstruction, also with +\n"
    "       lines3 and lines3-bridge add the recurrent filter and parallax estimate, also with +\n"
    "       lines4 and lines4-bridge add stroke recovery and color coverage, also with +\n"
    "--sr-camera or --sr-field writes the fitted camera or the camera and field per pair instead of RGBA\n"
    "--half-controller uses shaderFloat16 for the resolve2, pivot, pivot2 or lines networks\n"
    "--packed-controller uses shaderFloat16 for the lines3 or lines4 network and selected measurements\n"
    "Grid .g15/.g20 models require compact or wall-compact.\n"
    "backend: 16, 32, fast, compact (GPU timestamps). Prefix with wall- for resident wall clock.\n"
    "         replay (correction stream), copy, copy-serial, dma, dma-serial (Android HTP context)";
// One RGBA8 frame in, one out. Independent real-frame motion, bounded
// storage and no intermediate files. Leave stdout entirely to the pixels.
static void stream(int argc, char **argv) {
    require(argc >= 4 && argc <= 6, usage);
    const auto ext = fs::path(argv[3]).extension();
    require(ext == ".g15" || ext == ".g20" || ext == ".z15" || ext == ".z20",
            "stream requires a scale-specific Grid or direct model");
    const string mode = argc >= 5 ? argv[4] : "lines4";
    require(mode == "lines4" || mode == "lines4+" || mode == "spatial", usage);
#ifdef _WIN32
    require(_setmode(_fileno(stdin), _O_BINARY) != -1 && _setmode(_fileno(stdout), _O_BINARY) != -1,
            "cannot open binary pipes");
#endif
    const Scale scale(ext == ".g20" || ext == ".z20" ? 540 : 720);
    Engine e(scale);
    e.diagnostics = stderr;
    e.init(argv[2], argc == 6 ? argv[5] : nullptr, false);
    e.configure(mode, Controller::Full);
    e.model(argv[3], "compact");
    Buf out = e.buffer(X * Y * 4, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
    const size_t bytes = scale.inputBytes * 4;
    unsigned t = 0;
    for (;;) {
        size_t got = std::fread(e.upload->map, 1, bytes, stdin);
        if (!got && std::feof(stdin) && !std::ferror(stdin)) break;
        require(got == bytes, "incomplete input frame or read failure");
        require(t < 1000000, "split streams longer than one million frames");
        e.startFrame(t == 0);
        e.transfer(e.record(t, false), out, false);
        e.finish(out);
        require(std::fwrite(out->map, 1, X * Y * 4, stdout) == X * Y * 4 && !std::fflush(stdout),
                "output write failed");
        ++t;
    }
    require(t != 0, "empty input");
}

static void replay(int argc, char **argv) {
    if (argc >= 2 && string(argv[1]) == "--stream") {
        stream(argc, argv);
        return;
    }
    if (argc == 2 && string(argv[1]) == "--help") {
        std::puts(usage);
        return;
    }
    if (argc >= 2 && string(argv[1]) == "--shader-stats") {
        shaderStats(argc, argv, usage);
        return;
    }
    enum class Capture { Pixels, Camera, Field };
    Capture capture = Capture::Pixels;
    unsigned height = 0;
    Controller controller = Controller::Full;
#ifdef ZSR_REPLAY_CACHE
    const char *cacheDir = nullptr;
#endif
    while (argc >= 2) {
#ifdef ZSR_REPLAY_CACHE
        if (string(argv[1]) == "--pipeline-cache") {
            require(!cacheDir && argc >= 3 && *argv[2], usage);
            cacheDir = argv[2];
            argv += 2;
            argc -= 2;
            continue;
        }
#endif
        if (string(argv[1]) == "--input") {
            require(!height && argc >= 3, usage);
            require(string(argv[2]) == "540" || string(argv[2]) == "720", "input height must be 540 or 720");
            height = unsigned(std::stoul(argv[2]));
            argv += 2;
            argc -= 2;
        } else if (string(argv[1]) == "--sr-camera" || string(argv[1]) == "--sr-field") {
            require(capture == Capture::Pixels, "select only one motion diagnostic");
            capture = string(argv[1]) == "--sr-camera" ? Capture::Camera : Capture::Field;
            ++argv;
            --argc;
        } else if (string(argv[1]) == "--half-controller" || string(argv[1]) == "--packed-controller") {
            require(controller == Controller::Full, usage);
            controller = string(argv[1]) == "--half-controller" ? Controller::Half : Controller::Packed;
            ++argv;
            --argc;
        } else {
            break;
        }
    }
    require(argc == 8 || argc == 9, usage);
    const auto extension = fs::path(argv[2]).extension();
    const Scale scale(height ? height : (extension == ".z20" || extension == ".g20") ? 540 : 720);
    fs::path clip = argv[3];
    auto path = clip / "input.rgba";
    const size_t bytes = scale.inputBytes * 4;
    auto length = fs::file_size(path);
    require(length && !(length % bytes) && length / bytes <= 1000000, "expected whole RGBA8 frames at input resolution");
    unsigned count = unsigned(length / bytes);
    string n = argv[7];
    require(!n.empty() && n.size() <= 4 && n.find_first_not_of("0123456789") == string::npos,
            "invalid pass count");
    unsigned passes = unsigned(std::stoul(n));
    bool save = string(argv[6]) != "-";
    require(passes && (!save || passes == 1), "use 1 pass for output, or '-' for timing");
    const bool motion = capture != Capture::Pixels;
    if (motion) require(save && count >= 2, "motion diagnostics need a new output file and at least two frames");
    std::ifstream input(path, std::ios::binary), pairs;
    require(bool(input), "cannot open input");
    Handoff pipeline(scale);
    auto &e = pipeline.e;
    pipeline.open(argv[1], argv[2], argc == 9 ? argv[8] : nullptr, argv[4], argv[5], count, controller);
    if (motion) require(e.temporal, "motion diagnostics need a temporal profile");
    if (e.checked) {
        auto p = clip / "motion.bin";
        require(count >= 2 && fs::file_size(p) == (count - 1) * sizeof(mp::Record),
                "expected one motion record per pair");
        pairs.open(p, std::ios::binary);
        require(bool(pairs), "cannot open motion.bin");
    }
#ifdef ZSR_REPLAY_CACHE
    ReplayCache cache(e);
    if (cacheDir) cache.open(cacheDir);
#endif
    auto close = [](FILE *f) { std::fclose(f); };
    std::unique_ptr<FILE, decltype(close)> file(nullptr, close);
    std::unique_ptr<FILE, decltype(close)> trace(nullptr, close);
    Buf download = nullptr, vectors = nullptr;
    if (save) require(!fs::exists(argv[6]), "create failed, use a new output path");
    if (const char *tracePath = std::getenv("ZSR_TRACE")) {
        require(!motion, "trace and motion diagnostics need separate runs");
        require(save && (pipeline.device || pipeline.replay), "trace requires saved external output");
        require(fs::path(tracePath).lexically_normal() != fs::path(argv[6]).lexically_normal(),
                "trace and output must differ");
        trace.reset(std::fopen(tracePath, "wbx"));
        require(bool(trace), "expected new trace path");
    }
    if (save) {
        download = e.buffer(motion ? 16 * sizeof(float) : X * Y * 4, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
        if (capture == Capture::Field)
            vectors = e.buffer((scale.W / 4) * (scale.H / 4) * 4 * sizeof(float), VK_BUFFER_USAGE_TRANSFER_DST_BIT);
        file.reset(std::fopen(argv[6], "wbx"));
        require(bool(file), "create failed, use a new output path");
    }
    // The same mapped, coherent buffers serve the resident and split
    // submissions. finish() covers all preceding transfer writes before
    // the host reads either buffer. Pair t ends at real frame t.
    auto readback = [&](Im result, unsigned t) {
        if (!motion)
            e.transfer(result, download, false);
        else if (t) {
            e.transfer(e.camera, download, false);
            if (vectors) e.transfer(e.refined[t % 3], vectors, false);
        }
    };
    auto saveBuffer = [&](Buf data) {
        size_t bytes = size_t(data->size);
        require(std::fwrite(data->map, 1, bytes, file.get()) == bytes, "output write failed");
    };
    std::printf("vulkan_allocated_bytes %llu\n", static_cast<unsigned long long>(e.allocated));
    if (motion)
        std::puts("motion diagnostics exclude startup and timings");
    else if (pipeline.active)
        std::puts("pass frame pack_ms motion_ms input_copy_ms htp_ms output_copy_ms merge_ms wall_ms");
    else
        std::puts("pass frame spatial_ms search_ms reconstruct_ms finish_ms total_ms");
    // Mapped upload memory can be write-combined and very slow to read.
    // Check the original CPU bytes once, then write to it sequentially.
    std::vector<uint8_t> source((e.checked || pipeline.replay || trace) ? bytes : 0);
    for (unsigned p = 0; p < passes; ++p) {
        input.seekg(0);
        if (e.checked) pairs.seekg(0);
        uint32_t previous = 0;
        for (unsigned t = 0; t < count; ++t) {
            auto *data = source.empty() ? e.upload->map : source.data();
            require(bool(input.read(reinterpret_cast<char *>(data), bytes)), "short input");
            uint32_t sum = 0;
            if (!source.empty()) {
                sum = Handoff::digest(data, bytes);
                if (pipeline.replay) pipeline.load(t, sum);
                std::memcpy(e.upload->map, data, bytes);
            }
            bool reset = false;
            if (e.checked) {
                if (t) {
                    mp::Record r;
                    require(pairs.read(reinterpret_cast<char *>(&r), sizeof(r)) && r.matches(t, previous, sum),
                            "motion.bin does not match input pair at frame " + std::to_string(t));
                    reset = (r.flags & mp::reset) != 0;
                    require(!reset || !motion, "split motion diagnostics into uninterrupted clips at resets");
                    if (!reset) e.prepareHints(r);
                }
                previous = sum;
            }
            std::vector<double> times;
            if (pipeline.active) {
                Im result = pipeline.run(!p && !t, t, reset);
                auto &s = pipeline.s;
                if (!motion)
                    std::printf("%u %u %.6f %.6f %.6f %.6f %.6f %.6f %.6f\n", p, t, s.pack, s.motion, s.transferIn,
                                s.npu, s.transferOut, s.reconstruction, s.wall);
                if (trace) pipeline.trace(trace.get(), t, sum);
                if (download) {
                    e.startFrame(false);
                    readback(result, t);
                    e.finish(download);
                }
            } else {
                e.startFrame(!p && !t);
                Im result = e.record(t, reset);
                if (download) readback(result, t);
                times = e.finish(download);
            }
            if (download && (!motion || t)) {
                saveBuffer(download);
                if (vectors) saveBuffer(vectors);
            }
            if (!motion && !times.empty()) {
                times.resize(4);
                std::printf("%u %u %.6f %.6f %.6f %.6f %.6f\n", p, t, times[0], times[1], times[2], times[3],
                            times[0] + times[1] + times[2] + times[3]);
            }
        }
    }
    if (trace) require(std::fclose(trace.release()) == 0, "cannot close trace");
    if (file) require(std::fclose(file.release()) == 0, "cannot close output");
#ifdef ZSR_REPLAY_CACHE
    if (cacheDir) cache.save();
#endif
    std::printf("completed %u passes, %u frames per pass\n", passes, count);
}
} // namespace zsr

int main(int argc, char **argv) {
    try {
        zsr::replay(argc, argv);
        return 0;
    } catch (const std::exception &e) {
        std::fprintf(stderr, "zsr: %s\n", e.what());
        return 1;
    }
}
