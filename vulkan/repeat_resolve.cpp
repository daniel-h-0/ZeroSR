// Desktop Vulkan determinism control. Repeat just the high-resolution history
// resolve of frame 10. A single differing byte fails the entire comparison.
#include "vulkan/engine.h"
#include <charconv>
#include <cstring>

using namespace zsr;
namespace {
unsigned parse(const char *s) {
    unsigned value{};
    const auto end = s + std::strlen(s);
    const auto r = std::from_chars(s, end, value);
    require(r.ec == std::errc{} && r.ptr == end, "invalid unsigned number");
    return value;
}
int run(int argc, char **argv) {
    require(argc == 6, "usage: repeat_resolve <shaders> <model> <clip> 540|720 <batches>");
    const unsigned h = parse(argv[4]), batches = parse(argv[5]);
    require(h == 540 || h == 720, "expected 540 or 720");
    require(batches >= 1 && batches <= 20000, "expected 1 to 20000 batches");
    constexpr unsigned t = 10, batchSize = 7, pixels = X * Y, bytes = 4 * pixels;
    Engine e{Scale(h)};
    e.init(argv[1], nullptr, false);
    e.configure(h == 540 ? "lines" : "lines4", Controller::Full);
    e.model(argv[2], "16");
    auto readback = [&] { return e.buffer(bytes, VK_BUFFER_USAGE_TRANSFER_DST_BIT); };
    auto seed = readback();
    std::array<Buf, batchSize> taps{};
    for (auto &tap : taps) tap = readback();
    std::ifstream input(fs::path(argv[3]) / "input.rgba", std::ios::binary);
    for (unsigned j = 0; j <= t; ++j) {
        require(bool(input.read(reinterpret_cast<char *>(e.upload->map), e.inputBytes * 4)), "short clip");
        e.startFrame(j == 0);
        e.transfer(e.record(j, false), seed, false);
        e.finish(seed);
    }
    require(e.age == 3, "missing established history");
    auto resolve = [&](Buf tap) {
        e.combine(t, t % 2);
        e.transfer(e.high[t % 2], tap, false);
        e.barrier();
    };
    e.startFrame(false);
    resolve(seed);
    e.finish(seed);
    std::vector<uint8_t> reference(seed->map, seed->map + bytes);
    unsigned changed = 0, peak = 0;
    uint64_t points = 0;
    for (unsigned j = 0; j < batches; ++j) {
        e.startFrame(false);
        for (auto tap : taps) resolve(tap);
        e.finish(taps[0]); // Global transfer-to-host barrier, then the batch fence.
        for (auto tap : taps) {
            if (!std::memcmp(reference.data(), tap->map, bytes)) continue;
            ++changed;
            for (unsigned i = 0; i < bytes; i += 4) {
                if (!std::memcmp(reference.data() + i, tap->map + i, 4)) continue;
                if (!points) std::fprintf(stderr, "first changed pixel %u,%u\n", i / 4 % X, i / 4 / X);
                ++points;
                for (unsigned c = i; c < i + 4; ++c)
                    peak = std::max(peak, unsigned(std::abs(int(reference[c]) - int(tap->map[c]))));
            }
        }
    }
    require(!std::memcmp(reference.data(), seed->map, bytes), "host reference changed");
    std::printf("%s changed %u/%u pixels %llu peak %u\n", e.resolveKey.c_str(), changed,
                batches * batchSize, static_cast<unsigned long long>(points), peak);
    return changed ? 2 : 0;
}
} // namespace

int main(int argc, char **argv) {
    try {
        return run(argc, argv);
    } catch (const std::exception &e) {
        std::fprintf(stderr, "error: %s\n", e.what());
        return 1;
    }
}
