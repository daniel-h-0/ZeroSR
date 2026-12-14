// Standalone conversion and layout checks. No Vulkan loader or device required.
#include "coefficients.h"
#include <cmath>
#include <cstdio>

static void check(bool success) {
    if (!success)
        throw std::runtime_error("unexpected packed coefficient");
}

static float positive(unsigned raw) {
    int exp = int(raw >> 10);
    return exp ? std::ldexp(float(1024 + (raw & 1023)), exp - 25) : std::ldexp(float(raw), -24);
}

int main() {
    using zsr::halfWeight;
    for (unsigned sign : {0u, 0x8000u}) {
        const float s = sign ? -1.f : 1.f;
        // Exact finite values, every midpoint and its two adjacent binary32 values.
        for (unsigned i = 0; i < 0x7c00; ++i) {
            float a = positive(i), b = positive(i + 1), mid = (a + b) * .5f;
            check(halfWeight(s * a) == sign + i);
            check(halfWeight(s * std::nextafter(mid, a)) == sign + i);
            if (i != 0x7bff) {
                check(halfWeight(s * std::nextafter(mid, b)) == sign + i + 1);
                check(halfWeight(s * mid) == sign + i + (i & 1));
            }
        }
        using F = std::numeric_limits<float>;
        for (float bad : {65520.f, 65536.f, F::max(), F::infinity(), F::quiet_NaN()}) {
            bool failed = false;
            try {
                halfWeight(s * bad);
            } catch (const std::runtime_error &) {
                failed = true;
            }
            check(failed);
        }
    }
    const auto packed = zsr::packedWeights({0.f, -0.f, 1.f, -1.f, 2.f, 4.f, -2.f, -4.f, .5f, .25f, 0.f, 1.f});
    check(packed == std::vector<uint32_t>({0x80000000u, 0xbc003c00u, 0x44004000u, 0xc400c000u,
                                           0x34003800u, 0x3c000000u, 0, 0}));
    std::puts("binary16 rounding, padding and pair order passed");
}
