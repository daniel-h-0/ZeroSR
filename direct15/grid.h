// Source-resolution Grid models. No GPU or training dependencies.
#pragma once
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
