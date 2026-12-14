// Small host fixture. The numerical D3D check is in check.py.
#include "model.h"
#include <cassert>
#include <sstream>

static bool accepts(const std::string &text, int side = 3) {
    std::istringstream s(text);
    try { direct15::read(s, side); }
    catch (const std::runtime_error &) { return false; }
    return true;
}

int main() {
    const std::string header = "ZSR15v1 2 4\n";
    std::string body;
    for (int j = 0; j < 144+324; ++j)
        body += j == 0 ? "0.25 " : (j == 4 || j == 467) ? "-0.25 " : "0 ";
    std::istringstream model(header+body);
    const auto layers = direct15::read(model);
    assert(layers.size() == 2);
    assert(layers[0].inputs == 4 && layers[0].outputs == 4 && layers[0].weights[4] == -.25f);
    assert(layers[1].inputs == 4 && layers[1].outputs == 9 && layers[1].weights.back() == -.25f);
    assert(accepts(header+body+"\n"));
    assert(!accepts(header+body+"0"));
    assert(!accepts(header+body.substr(0,body.size()-6)));
    assert(!accepts("ZSR15v2 2 4\n"+body));
    assert(!accepts("ZSR15v1 8 4000000\n"+body));
    for (const char *replacement : {"1", "nan", "-inf", "1e100", "120"})
        assert(!accepts(header+replacement+body.substr(4)));
    assert(direct15::fits(1280,720,1920,1080));
    assert(!direct15::fits(960,540,1920,1080));
    assert(!direct15::fits(1280,720,2560,1440));
    assert(!direct15::fits(1280,720,1920,1080,4));
    assert(direct15::fits(960,540,1920,1080,4));
    std::string wide = "ZSR20v1 2 4\n"+body;
    assert(!accepts(wide,4));
    for (int i = 0; i < 7*4*9; ++i) wide += "0 ";
    assert(accepts(wide,4));
    assert(!accepts(wide));
    assert(!accepts(header+body,4));
    assert(!accepts(wide,5));
}
