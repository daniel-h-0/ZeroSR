// Source-resolution Grid models. No GPU or training dependencies.
#pragma once
#include <algorithm>
#include <cmath>
#include <istream>
#include <locale>
#include <stdexcept>
#include <string>
#include <vector>

namespace direct15 {

struct GridLayer {
    unsigned inputs, outputs, span;
    std::vector<float> weights;  // HWIO
    std::vector<float> slopes;   // empty on the linear output layer
};

// Shared D3D and Vulkan layout. Slopes first, then one padded output
// vector per input channel and kernel position. The 3x3 head uses 12 lanes.
inline std::vector<float> gridConstants(const GridLayer &layer) {
    const unsigned padded = (layer.outputs + 3) / 4 * 4;
    const size_t start = layer.slopes.size();
    const size_t rows = layer.weights.size() / layer.outputs;
    std::vector<float> data(start + rows * padded);
    std::copy(layer.slopes.begin(), layer.slopes.end(), data.begin());
    for (size_t t = 0; t < rows; ++t)
        std::copy_n(layer.weights.data() + t * layer.outputs, layer.outputs,
                    data.data() + start + t * padded);
    return data;
}

inline std::vector<GridLayer> readGrid(std::istream &input, unsigned side) {
    input.imbue(std::locale::classic());
    std::string magic;
    int depth, width;
    if ((side != 3 && side != 4) || !(input >> magic >> depth >> width) ||
        magic != (side == 3 ? "ZSG15v1" : "ZSG20v1") || width != 8 || depth < 2 || depth > 8)
        throw std::runtime_error("invalid Grid model architecture or scale");

    auto coefficients = [&](unsigned count) {
        std::vector<float> v(count);
        for (float &x : v)
            if (!(input >> x) || !std::isfinite(x) || std::abs(x) > 16)
                throw std::runtime_error("missing or invalid Grid coefficient");
        return v;
    };

    std::vector<GridLayer> layers;
    layers.reserve(depth);
    for (int i = 0; i < depth; ++i) {
        const bool last = i + 1 == depth;
        const unsigned in = i ? 8 : 1;
        const unsigned out = last ? (side == 3 ? 9 : 4) : 8;
        const unsigned span = last && side == 3 ? 4 : 3;
        layers.push_back({in, out, span, coefficients(span * span * in * out), coefficients(last ? 0 : 8)});
        if (!i) {
            for (unsigned c = 0; c < out; ++c) {
                double sum = 0;
                for (unsigned j = 0; j < 9; ++j) sum += layers[0].weights[j * out + c];
                if (std::abs(sum) > 1e-5)
                    throw std::runtime_error("Grid filter has a nonzero DC response");
            }
        }
    }
    input >> std::ws;
    if (!input.eof() || input.bad()) throw std::runtime_error("trailing data in Grid model");
    return layers;
}

}  // namespace direct15
