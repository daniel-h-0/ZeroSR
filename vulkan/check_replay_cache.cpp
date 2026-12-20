// File format and publication checks only. No Vulkan loader or device required.
#include "replay_cache.h"
#ifdef ZSR_REPLAY_CACHE
using namespace zsr;

template <class F> void reject(F test) {
    try {
        test();
    } catch (const std::runtime_error &) {
        return;
    }
    throw std::runtime_error("unexpected cache acceptance");
}

int main(int argc, char **argv) {
    umask(0077);
    require(argc == 2 && fs::create_directory(argv[1]), "expected a new test directory");
    string dir = argv[1];
    fs::path path = fs::path(dir) / "zsr-v1.cache";
    VkPhysicalDeviceProperties gpu{};
    gpu.vendorID = 1;
    gpu.deviceID = 2;
    gpu.driverVersion = 3;
    gpu.pipelineCacheUUID[0] = 4;
    VkPipelineCacheHeaderVersionOne header{sizeof(header), VK_PIPELINE_CACHE_HEADER_VERSION_ONE, 1, 2, {4}};
    std::vector<uint8_t> data(sizeof(header) + 8, 5);
    std::memcpy(data.data(), &header, sizeof(header));
    auto load = [&] { return ReplayFile{}.load(dir, gpu); };
    {
        ReplayFile cold;
        require(cold.load(dir, gpu).empty(), "expected a cold cache");
        reject(load); // concurrent writer
        cold.save(gpu, data);
    }
    require(load() == data, "cache round trip");
    for (auto *field : {&gpu.vendorID, &gpu.deviceID, &gpu.driverVersion}) {
        ++*field;
        reject(load);
        --*field;
    }
    gpu.pipelineCacheUUID[0]++;
    reject(load);
    gpu.pipelineCacheUUID[0]--;
    {
        ReplayFile warm;
        warm.load(dir, gpu);
        for (size_t i : {0, 4}) {
            data[i] ^= 1;
            reject([&] { warm.save(gpu, data); });
            data[i] ^= 1;
        }
        data.back()++;
        warm.save(gpu, data);
    }
    require(load() == data, "cache update");
    fs::create_directory_symlink(fs::absolute(dir), dir + "-alias");
    reject([&] { ReplayFile{}.load(dir + "-alias/", gpu); });
    chmod(dir.c_str(), 0755);
    reject(load);
    chmod(dir.c_str(), 0700);
    chmod(path.c_str(), 0644);
    reject(load);
    chmod(path.c_str(), 0600);
    fs::create_hard_link(path, path.string() + ".link");
    reject(load);
    fs::remove(path);
    fs::create_symlink("zsr-v1.cache.link", path);
    reject(load);
    fs::remove(path);
    fs::rename(path.string() + ".link", path);
    {
        ReplayFile warm;
        warm.load(dir, gpu);
        fs::rename(path, path.string() + ".original");
        std::ofstream(path) << "keep";
        reject([&] { warm.save(gpu, data); });
        require(fs::file_size(path) == 4, "overwrote a replacement file");
        fs::remove(path);
        fs::rename(path.string() + ".original", path);
    }
    auto n = fs::file_size(path);
    std::ofstream(path, std::ios::binary | std::ios::app).put('x');
    reject(load);
    fs::resize_file(path, n);
    std::fstream(path, std::ios::binary | std::ios::in | std::ios::out).seekp(-1, std::ios::end).put('x');
    reject(load);
    fs::resize_file(path, 7);
    reject(load);
    fs::resize_file(path, ReplayFile::limit + 100);
    reject(load);
    fs::remove(path);
    ReplayFile cold;
    cold.load(dir, gpu);
    std::ofstream(path) << "output"; // appeared since open, never replace it
    reject([&] { cold.save(gpu, data); });
    require(fs::file_size(path) == 6 && std::distance(fs::directory_iterator(dir), fs::directory_iterator{}) == 1,
            "cache collision must preserve the output and clean up the temporary");
}
#else
int main() {
}
#endif
