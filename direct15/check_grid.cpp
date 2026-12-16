// Exercise scale, layout, slope order and input rejection without a GPU.
#include "grid.h"
#include <cassert>
#include <sstream>

static bool accepts(const std::string &text, unsigned side) {
    std::istringstream in(text);
    try { direct15::readGrid(in, side); }
    catch (const std::runtime_error &) { return false; }
    return true;
}

int main() {
    for (unsigned side : {3u, 4u}) {
        const std::string magic = side == 3 ? "ZSG15v1" : "ZSG20v1";
        const std::string header = magic + " 3 8\n";
        const unsigned head = side == 3 ? 4*4*8*9 : 3*3*8*4;
        const unsigned n = 72 + 8 + 576 + 8 + head;
        std::string body;
        for (unsigned i = 0; i < n; ++i) {
            if (i == 0 || i == 73) body += "0.25 ";
            else if (i == 8 || i == 663 || i+1 == n) body += "-0.25 ";
            else body += "0 ";
        }
        std::istringstream in(header + body);
        auto layers = direct15::readGrid(in, side);
        assert(layers.size() == 3);
        assert(layers[0].weights.size() == 72 && layers[0].slopes[1] == .25f);
        assert(layers[1].inputs == 8 && layers[1].outputs == 8 && layers[1].slopes[7] == -.25f);
        assert(layers[2].slopes.empty() && layers[2].span == (side == 3 ? 4u : 3u));
        assert(layers[2].weights.size() == head && layers[2].weights.back() == -.25f);
        assert(accepts(header + body, side));
        assert(!accepts(header + body, 7 - side));
        assert(!accepts(header + body, 2));
        assert(!accepts(header + body + "0", side));
        assert(!accepts(header + body.substr(0, body.size()-6), side));
        assert(!accepts(header + "0 " + body.substr(5), side));
        assert(!accepts(magic + " 9 8\n" + body, side));
        assert(!accepts(magic + " 3 16\n" + body, side));
        for (const char *bad : {"nan", "inf", "-17", "1e99"})
            assert(!accepts(header + body.substr(0, body.size()-6) + bad, side));
    }
}
