#pragma once
#include "coefficients.h"
#include "commands.h"
#include "direct15/grid.h"
#include "direct15/model.h"

namespace zsr {
constexpr unsigned X = 1920, Y = 1080;

// One fixed geometry per stream, including the external graph and byte records.
// Never infer a scale from the byte count. Both scales can divide the same file.
struct Scale {
    const uint32_t W, H, side, inputBytes;
    explicit Scale(unsigned height)
        : W(height * 16 / 9), H(height), side(height == 540 ? 4 : 3), inputBytes(W * H) {
        require(height == 540 || height == 720, "input height must be 540 or 720");
    }
    uint32_t correctionsTag() const { return side == 4 ? 0x3252535a : 0x3152535a; }
    uint32_t traceTag() const { return side == 4 ? 0x3254535a : 0x3154535a; }
};
constexpr VkFormat rgba = VK_FORMAT_R8G8B8A8_UNORM;

struct Spatial : Commands, Scale {
    explicit Spatial(const Scale &g) : Scale(g) {}
    struct Pass {
        string shader;
        Im source, dest, skip;
        Buf coeff;
        Constants constants;
    };
    std::vector<Pass> net;
    Im luma = nullptr, mid = nullptr;
    bool direct = false;
    bool sourceGrid = false;
    string precision;
    string convolution;
    unsigned w = 0, h = 0;

    // HWIO padded to four channels. The first float4s are the bias terms.
    void add(Im input, Im output, Im skip, unsigned act, const direct15::Layer &l,
             const std::vector<float> &bias) {
        unsigned i = input->layers * 4, o = output->layers * 4;
        require(i >= unsigned(l.inputs) && o >= unsigned(l.outputs) && bias.size() == size_t(l.outputs),
                "unsupported layer");
        std::vector<float> data((1 + 9 * i) * o);
        std::copy(bias.begin(), bias.end(), data.begin());
        for (int t = 0; t < 9; ++t)
            for (int c = 0; c < l.inputs; ++c)
                std::copy_n(l.weights.data() + (t * l.inputs + c) * l.outputs, l.outputs,
                            data.data() + (1 + t * i + c) * o);
        const string &format = i > 4 ? convolution : precision;
        auto key = "Cell" + std::to_string(i / 4) + std::to_string(o / 4) + "_" + format;
        Buf weights;
        if (format == "compact") {
            auto words = packedWeights(data);
            weights = buffer(words.size() * sizeof(uint32_t), VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT, words.data());
        } else {
            weights = buffer(data.size() * sizeof(float), VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT, data.data());
        }
        net.push_back({key, input, output, skip, weights, Constants(act, direct)});
    }
    // The optional CNN1 comparison accepts only the exact C4F16 graph.
    static void expect(std::istream &in, std::initializer_list<uint32_t> header) {
        for (auto value : header) {
            uint32_t actual = 0;
            require(in.read(reinterpret_cast<char *>(&actual), 4) && actual == value,
                    "expected ArtCNN C4F16 CNN1");
        }
    }
    static void floats(std::istream &in, std::vector<float> &a) {
        require(bool(in.read(reinterpret_cast<char *>(a.data()), a.size() * 4)), "short CNN1 filter");
        for (float v : a) require(std::isfinite(v), "bad CNN1 coefficient");
    }
    // One invocation computes all eight channels or all final phases.
    // The cubic RGB base is reconstructed in the output shader. The
    // intermediate ping-pong pair stays at the original input size.
    void loadGrid(std::istream &in, VkFormat fmt) {
        auto layers = direct15::readGrid(in, side);
        Im pair[2]{};
        Im prev = nullptr;
        for (size_t i = 0; i < layers.size(); ++i) {
            const auto &layer = layers[i];
            const bool last = i + 1 == layers.size();
            const unsigned padded = (layer.outputs + 3) / 4 * 4;
            auto data = layer.slopes;
            const size_t start = data.size();
            const size_t rows = layer.weights.size() / layer.outputs;
            data.resize(start + rows * padded);
            for (size_t t = 0; t < rows; ++t)
                std::copy_n(layer.weights.data() + t * layer.outputs, layer.outputs,
                            data.data() + start + t * padded);
            auto words = packedWeights(data);
            Buf weights = buffer(words.size() * sizeof(uint32_t), VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT, words.data());
            if (!last && !pair[i % 2]) pair[i % 2] = image(W, H, fmt, 2);
            Im target = last ? mid : pair[i % 2];
            string kernel = !i ? "GridFirst" : !last ? "GridHidden" : side == 3 ? "Grid15" : "Grid20";
            net.push_back({kernel + "_compact", prev, target, nullptr, weights, Constants()});
            prev = target;
        }
    }
    void model(const fs::path &path, const string &format) {
        const bool fast = format == "fast" || format == "compact";
        require(format == "16" || format == "32" || fast, "precision should be 16, 32, fast or compact");
        require(!fast || halfEnabled, format + " needs shaderFloat16");
        convolution = format;
        precision = fast ? "16" : format;
        VkFormat fmt = precision == "16" ? VK_FORMAT_R16G16B16A16_SFLOAT : VK_FORMAT_R32G32B32A32_SFLOAT;
        std::ifstream in(path, std::ios::binary);
        require(bool(in), "cannot read model");
        direct = path.extension() == ".z15" || path.extension() == ".z20";
        if (direct)
            require(path.extension() == (side == 4 ? ".z20" : ".z15"), "model and input scale differ");
        w = direct ? W / 2 : W;
        h = direct ? H / 2 : H;
        mid = image(X, Y, rgba);
        sourceGrid = path.extension() == ".g15" || path.extension() == ".g20";
        if (sourceGrid) {
            require(path.extension() == (side == 4 ? ".g20" : ".g15"), "model and input scale differ");
            require(format == "compact", "Grid requires compact");
            loadGrid(in, fmt);
            return;
        }
        luma = image(w, h, fmt, 1);
        Im pair[2] = {image(w, h, fmt, 4), image(w, h, fmt, 4)};
        Im prev = luma;
        if (direct) {
            auto layers = direct15::read(in, side);
            require(layers.front().outputs == 16, "Vulkan runner requires width 16");
            for (size_t i = 0; i < layers.size(); ++i) {
                auto &l = layers[i];
                bool last = i + 1 == layers.size();
                Im out = last ? image(w, h, fmt, side) : pair[i % 2];
                add(prev, out, prev, !last, l, std::vector<float>(l.outputs));
                prev = out;
            }
        } else {
            expect(in, {0x314e4e43, 8, 7});
            Im first = image(w, h, fmt, 4);
            for (uint32_t i = 0; i < 7; ++i) {
                bool last = i == 6, relu = i > 0 && i < 5;
                if (last) expect(in, {2, 6, 1});
                unsigned ci = i ? 16 : 1, co = last ? 4 : 16;
                expect(in, {1, last ? 7 : i, 3, ci, co, relu, 0});
                direct15::Layer l{int(ci), int(co), std::vector<float>(9 * ci * co)};
                std::vector<float> bias(co);
                floats(in, l.weights);
                floats(in, bias);
                Im out = last ? image(w, h, fmt, 1) : i ? pair[i % 2] : first;
                add(prev, out, i == 5 ? first : prev, last ? 3 : i == 5 ? 2 : unsigned(relu), l, bias);
                prev = out;
            }
            require(in.peek() == std::char_traits<char>::eof() && !in.bad(), "trailing CNN1 bytes");
        }
    }
    void spatial(Im input) {
        if (sourceGrid) {
            for (auto &p : net) {
                const bool last = p.dest == mid;
                const unsigned stride = last && side == 3 ? 2 : 1;
                dispatch(p.shader, W / stride, H / stride,
                         {{0, input}, {13, p.source}, {last ? 32u : 38u, p.dest}}, p.constants, p.coeff);
            }
            return;
        }
        dispatch((direct ? "FoldY" : "LumaY") + precision, w, h, {{0, input}, {38, luma}});
        for (auto &p : net)
            dispatch(p.shader, w / 2, h, {{13, p.source}, {14, p.skip}, {38, p.dest}}, p.constants, p.coeff);
        dispatch(direct ? (side == 4 ? "DirectY20" : "DirectY") : "NnLast", X, Y, {{0, input}, {8, net.back().dest}, {32, mid}});
    }
};
} // namespace zsr
