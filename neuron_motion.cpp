// Offline adapter only. Link no frame generator code into the live viewer.
// Build on the host with g++ -std=c++17 -O3 neuron_motion.cpp -o neuron_motion
// Usage: neuron_motion [48|52|53|54|55|56|57|58|59|60|61|62|63|64|65|66|67|68|69|70|71] < input.rgba > motion.bin
#include "neuron_pair.h"
#include <cstdio>
#include <memory>
#include <string>
#include <vector>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

int main(int argc,char** argv) {
    using namespace neuron_pair;
    if (argc>2) return 1;
    int mode=52;
    if (argc==2) {
        mode=0;
        for (int v : {48,52,53,54,55,56,57,58,59,60,61,62,63,64,65,66,67,68,69,70,71}) if (std::to_string(v)==argv[1]) mode=v;
        if (!mode || mode>zr::latest_mode) return 1;
    }
#ifdef _WIN32
    _setmode(_fileno(stdin),_O_BINARY);
    _setmode(_fileno(stdout),_O_BINARY);
#endif
    auto state=std::make_unique<State>();
    auto levels=std::make_unique<Eighth[]>(2);
    std::vector<uint8_t> a(bytes),b(bytes);
    if (std::fread(a.data(),1,bytes,stdin)!=bytes) return 2;
    uint32_t last=mp::checksum(a.data());
    for (unsigned t=1; ; ++t) {
        auto n=std::fread(b.data(),1,bytes,stdin);
        if (!n && std::feof(stdin) && !std::ferror(stdin)) return (t==1 || std::fflush(stdout)) ? 3 : 0;
        if (n!=bytes) return 4;
        Job job{state.get(),a.data(),b.data(),nullptr,0,mode,2,false};
        Work work{job,levels.get(),3};
        estimate(work);
        auto pair=describe(work,t,last,mp::checksum(b.data()));
        if (std::fwrite(&pair,1,sizeof(pair),stdout)!=sizeof(pair)) return 5;
        last=pair.second;
        a.swap(b);
    }
}
