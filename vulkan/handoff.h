#pragma once
#include "htp.h"

namespace zsr {
// Resident-input comparison, with the same uploads and readbacks outside
// the clock in all arms. "replay" checks numerical integration only.
struct Handoff : Scale {
    Accelerator net;
    Engine e; // destroyed first so the DMA import does not outlive net
    explicit Handoff(const Scale &g) : Scale(g), e(g) {}
    bool active = false, device = false, shared = false, serial = false, replay = false;
    Buf packed = nullptr, correction = nullptr;
    std::ifstream stream;
    std::vector<uint8_t> answer;
    struct Sample {
        double pack = 0, motion = 0, transferIn = 0, npu = 0, transferOut = 0, reconstruction = 0, wall = 0;
    } s;

    void open(const char *shaders, const char *model, const char *driver, const string &mode, const string &kind,
              unsigned count, bool halfController) {
        shared = kind == "dma" || kind == "dma-serial";
        serial = kind == "copy-serial" || kind == "dma-serial";
        device = shared || kind == "copy" || kind == "copy-serial";
        replay = kind == "replay";
        active = device || replay || kind.rfind("wall-", 0) == 0;
        e.init(shaders, driver, shared);
        e.configure(mode, halfController);
        if (!device && !replay) {
            e.model(model, active ? kind.substr(5) : kind);
            return;
        }
        e.mid = e.image(X, Y, rgba);
        if (replay) {
            require(fs::file_size(model) == size_t(count) * (outputBytes + 16),
                    "expected one correction record per frame");
            stream.open(model, std::ios::binary);
            require(bool(stream), "cannot open corrections");
            answer.resize(outputBytes);
        } else
            net.open(model, *this);
#ifdef ZSR_HTP
        if (shared) packed = correction = net.imported(e);
#endif
        if (!shared) {
            packed = e.buffer(inputBytes, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
            correction = e.buffer(outputBytes, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
        }
    }
    static uint32_t digest(const uint8_t *data, size_t bytes = outputBytes) {
        uint32_t hash = 2166136261u;
        for (size_t i = 0; i < bytes; ++i) hash = (hash ^ data[i]) * 16777619u;
        return hash;
    }
    void load(unsigned t, uint32_t hashInput) {
        if (!replay) return;
        if (!t) stream.seekg(0);
        uint32_t header[4]{};
        require(stream.read(reinterpret_cast<char *>(header), sizeof(header)) && header[0] == correctionsTag() &&
                    header[1] == t && header[2] == hashInput &&
                    stream.read(reinterpret_cast<char *>(answer.data()), outputBytes),
                "correction record does not match frame");
        require(digest(answer.data()) == header[3], "wrong correction checksum");
    }
    static double now() {
        return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now().time_since_epoch())
            .count();
    }
    static double measured(const std::vector<double> &v, unsigned i = 0) { return i < v.size() ? v[i] : -1; }
    void runNet() {
        if (replay) {
            std::memcpy(correction->map, answer.data(), answer.size());
            return;
        }
#ifdef ZSR_HTP
        double t0 = now();
        if (!shared) net.write(packed->map);
        double t1 = now();
        net.execute();
        double t2 = now();
        if (!shared) net.read(correction->map);
        s.transferIn = shared ? 0 : t1 - t0;
        s.npu = t2 - t1;
        s.transferOut = shared ? 0 : now() - t2;
#else
        throw std::runtime_error("requires HTP");
#endif
    }
    Im run(bool first, unsigned t, bool reset) {
        e.startFrame(first);
        Im current = e.inputs(t, reset);
        e.finish();
        s = {};
        auto start = now();
        Im result;
        if (!device && !replay) {
            e.startFrame(false);
            e.mark();
            e.spatial(current);
            e.mark();
            e.motion(t, current);
            e.mark();
            result = e.compose(t);
            e.mark();
            auto m = e.finish();
            s.pack = measured(m);
            s.motion = measured(m, 1);
            s.reconstruction = measured(m, 2);
        } else {
            e.startFrame(false);
            e.mark();
            if (shared) ownership(e, packed, true);
            e.dispatch("Pack8", W / 2, H / 2, {{0, current}}, Constants(), packed);
            if (shared) ownership(e, packed, false);
            e.mark();
            s.pack = measured(e.finish(shared ? nullptr : packed));

            if (e.temporal) {
                e.startFrame(false);
                e.mark();
                e.motion(t, current);
                e.mark();
                e.submit();
                // The GPU sees no accelerator tensors while estimating motion.
                if (!serial) runNet();
                s.motion = measured(e.complete());
            }
            if (serial || !e.temporal) runNet();

            e.startFrame(false);
            e.mark();
            if (shared) ownership(e, correction, true);
            e.dispatch("Direct8", X, Y, {{0, current}, {32, e.mid}},
                       Constants(shared ? inputBytes : 0, side, 0, residualScale), correction);
            if (shared) ownership(e, correction, false);
            result = e.compose(t);
            e.mark();
            s.reconstruction = measured(e.finish());
        }
        s.wall = now() - start;
        return result;
    }
    void trace(FILE *f, uint32_t t, uint32_t hashInput) {
        require(shared || packed, "trace requires an 8-bit model");
        auto store = [&](const void *mem, size_t n) {
            require(std::fwrite(mem, 1, n, f) == n, "trace write failed");
        };
        const uint8_t *src = packed->map, *output = correction->map;
#ifdef ZSR_HTP
        std::vector<uint8_t> tmp;
        if (shared) {
            tmp.resize(inputBytes + outputBytes);
            net.sync(DMA_BUF_SYNC_START | DMA_BUF_SYNC_READ);
            std::memcpy(tmp.data(), net.q.block, tmp.size());
            net.sync(DMA_BUF_SYNC_END | DMA_BUF_SYNC_READ);
            src = tmp.data();
            output = src + inputBytes;
        }
#endif
        uint32_t header[] = {traceTag(), t, hashInput, digest(output)};
        store(header, sizeof(header));
        store(src, inputBytes);
        store(output, outputBytes);
    }
};
} // namespace zsr
