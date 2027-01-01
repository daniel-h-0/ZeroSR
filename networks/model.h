// Post-only spatial cores with 2x2 input cells. No graphics API dependencies.
#pragma once
#include <cmath>
#include <istream>
#include <locale>
#include <stdexcept>
#include <string>
#include <vector>

namespace direct15 {

struct Layer {
    int inputs, outputs;
    std::vector<float> weights;  // [3][3][inputs][outputs], bias-free
};

// Four samples per 2x2 input cell, a 3x3 or 4x4 cell of signed corrections
// and ReLU between layers. Repeat cells at the edges. The first filter
// bank must reject uniform luma so a flat patch stays flat at all phases.
inline std::vector<Layer> read(std::istream &input, int side = 3) {
    input.imbue(std::locale::classic());
    int depth, width;
    std::string magic;
    if ((side != 3 && side != 4) || !(input >> magic >> depth >> width) ||
        magic != (side == 3 ? "ZSR15v1" : "ZSR20v1") ||
        depth < 2 || depth > 8 || width < 4 || width > 32 || width % 4)
        throw std::runtime_error("invalid ZeroSR architecture or scale");
    std::vector<Layer> layers;
    layers.reserve(depth);
    for (int i = 0; i < depth; ++i) {
        const int in = i ? width : 4;
        const int out = i == depth - 1 ? side * side : width;
        layers.push_back({in, out, std::vector<float>(9 * in * out)});
        auto &w = layers.back().weights;
        for (float &value : w)
            if (!(input >> value) || !std::isfinite(value) || std::abs(value) > 16)
                throw std::runtime_error("missing or invalid ZeroSR coefficient");
        if (i == 0) {
            for (int channel = 0; channel < out; ++channel) {
                double sum = 0;
                for (int j = 0; j < 9 * in; ++j) sum += w[j*out+channel];
                if (std::abs(sum) > 1e-5)
                    throw std::runtime_error("ZeroSR filter has a nonzero DC response");
            }
        }
    }
    input >> std::ws;
    if (!input.eof() || input.bad()) throw std::runtime_error("trailing data in ZeroSR model");
    return layers;
}

inline bool fits(int iw, int ih, int ow, int oh, int side = 3) {
    return ow == 1920 && oh == 1080 && ((side == 3 && iw == 1280 && ih == 720) ||
                                       (side == 4 && iw == 960 && ih == 540));
}

}  // namespace direct15
