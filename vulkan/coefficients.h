#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <vector>

namespace zsr {
// Convert once when loading the model. The Vulkan uniform block stays uint4
// even on devices that lack 16-bit buffer access.
inline uint16_t halfWeight(float value) {
    static_assert(std::numeric_limits<float>::is_iec559 && sizeof(float) == 4, "need binary32");
    uint32_t word;
    std::memcpy(&word, &value, sizeof(word));
    const uint32_t sign = (word >> 16) & 0x8000u, mag = word & 0x7fffffffu;
    // Overflow begins halfway from 65504 to 65536. Values at or below
    // half the smallest subnormal round to signed zero.
    if (mag >= 0x477ff000u)
        throw std::runtime_error("nonfinite or out of range half weight");
    if (mag <= 0x33000000u)
        return uint16_t(sign);
    uint32_t base = mag - 0x38000000u, shift = 13;
    if (mag < 0x38800000u) {
        // Restore the implicit bit, then shift to a fixed exponent of -14.
        base = (mag & 0x007fffffu) | 0x00800000u;
        shift = 126 - (mag >> 23);
    }
    const uint32_t tie = (base >> shift) & 1u;
    return uint16_t(sign | ((base + ((1u << (shift - 1)) - 1u) + tie) >> shift));
}

// Each uint4 holds two half4 vectors, low halves first. Pad the last one
// when the output has three slices (nine phases) or one slice (CNN1).
inline std::vector<uint32_t> packedWeights(const std::vector<float> &weights) {
    std::vector<uint32_t> words((weights.size() + 7) / 8 * 4);
    for (std::size_t i = 0; i < weights.size(); ++i)
        words[i / 2] |= uint32_t(halfWeight(weights[i])) << (16 * (i & 1));
    return words;
}
} // namespace zsr
