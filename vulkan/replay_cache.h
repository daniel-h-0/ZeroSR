// Local file replays only. The driver consumes opaque executable data.
// Trust the directory, not the checksum. Never share caches or import downloads.
#pragma once
#include "resources.h"

#if defined(__linux__) && (!defined(__ANDROID__) || __ANDROID_API__ >= 30)
#define ZSR_REPLAY_CACHE
#include <cerrno>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

namespace zsr {
class ReplayFile {
    struct Fd {
        int fd = -1;
        ~Fd() {
            if (fd >= 0)
                close(fd);
        }
    } dir, old;
    static constexpr const char *name = "zsr-v1.cache";
    struct Prefix {
        char tag[4];
        uint32_t driver, bytes, checksum;
    };

    static void transfer(int fd, void *data, size_t n, bool store) {
        auto p = static_cast<uint8_t *>(data);
        while (n) {
            auto count = store ? write(fd, p, n) : read(fd, p, n);
            if (count < 0 && errno == EINTR)
                continue;
            require(count > 0, store ? "pipeline cache write failed" : "short pipeline cache read");
            p += count;
            n -= count;
        }
    }
    static bool owned(const struct stat &s) { return s.st_uid == geteuid() && !(s.st_mode & 0077); }
    static Prefix check(const VkPhysicalDeviceProperties &gpu, const std::vector<uint8_t> &data) {
        VkPipelineCacheHeaderVersionOne expected{sizeof(expected), VK_PIPELINE_CACHE_HEADER_VERSION_ONE,
                                                 gpu.vendorID, gpu.deviceID};
        std::memcpy(expected.pipelineCacheUUID, gpu.pipelineCacheUUID, VK_UUID_SIZE);
        require(data.size() >= sizeof(expected) && data.size() <= limit &&
                    !std::memcmp(&expected, data.data(), sizeof(expected)),
                "incompatible pipeline cache header");
        uint32_t hash = 2166136261u;
        for (auto b : data)
            hash = (hash ^ b) * 16777619u;
        return {{'Z', 'S', 'R', '1'}, gpu.driverVersion, uint32_t(data.size()), hash};
    }

public:
    static constexpr size_t limit = 32u << 20;
    ReplayFile() = default;
    ReplayFile(const ReplayFile &) = delete;
    ReplayFile &operator=(const ReplayFile &) = delete;
    std::vector<uint8_t> load(string path, const VkPhysicalDeviceProperties &gpu) {
        while (path.size() > 1 && path.back() == '/')
            path.pop_back();
        dir.fd = open(path.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
        struct stat s{};
        require(dir.fd >= 0 && !fstat(dir.fd, &s) && owned(s),
                "expected a private pipeline cache directory (0700)");
        require(!flock(dir.fd, LOCK_EX | LOCK_NB), "cannot lock pipeline cache directory");
        if (fstatat(dir.fd, name, &s, AT_SYMLINK_NOFOLLOW) < 0) {
            require(errno == ENOENT, "cannot inspect pipeline cache");
            return {};
        }
        require(S_ISREG(s.st_mode), "expected a regular pipeline cache file");
        old.fd = openat(dir.fd, name, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
        require(old.fd >= 0 && !fstat(old.fd, &s) && S_ISREG(s.st_mode) && owned(s) && s.st_nlink == 1,
                "expected a private pipeline cache file");
        Prefix header{};
        transfer(old.fd, &header, sizeof(header), false);
        require(header.bytes <= limit && off_t(sizeof(header) + header.bytes) == s.st_size,
                "unexpected pipeline cache size");
        std::vector<uint8_t> data(header.bytes);
        transfer(old.fd, data.data(), data.size(), false);
        auto expected = check(gpu, data);
        require(!std::memcmp(&header, &expected, sizeof(header)), "stale or damaged pipeline cache");
        return data;
    }
    void save(const VkPhysicalDeviceProperties &gpu, std::vector<uint8_t> &data) {
        auto header = check(gpu, data);
        string tmp = string(name) + "." +
                     std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()) + ".tmp";
        Fd out{openat(dir.fd, tmp.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600)};
        require(out.fd >= 0, "cannot create temporary pipeline cache");
        try {
            transfer(out.fd, &header, sizeof(header), true);
            transfer(out.fd, data.data(), data.size(), true);
            require(!fsync(out.fd) && !close(std::exchange(out.fd, -1)), "pipeline cache flush failed");
            if (old.fd >= 0) {
                struct stat a{}, b{};
                require(!fstat(old.fd, &a) && !fstatat(dir.fd, name, &b, AT_SYMLINK_NOFOLLOW) &&
                            a.st_dev == b.st_dev && a.st_ino == b.st_ino && b.st_nlink == 1 && owned(b),
                        "pipeline cache replaced during replay");
            }
            require(!renameat2(dir.fd, tmp.c_str(), dir.fd, name, old.fd < 0 ? RENAME_NOREPLACE : 0),
                    "cannot publish pipeline cache");
        } catch (...) {
            unlinkat(dir.fd, tmp.c_str(), 0);
            throw;
        }
    }
};

// The replay owns the cache. Resolve these calls only for explicit opt-in.
struct ReplayCache {
    Resources &r;
    ReplayFile file;
    PFN_vkGetPipelineCacheData data{};
    PFN_vkDestroyPipelineCache destroy{};
    explicit ReplayCache(Resources &resources) : r(resources) {}
    ~ReplayCache() {
        if (r.pipelineCache)
            destroy(r.device, std::exchange(r.pipelineCache, VK_NULL_HANDLE), nullptr);
    }
    void open(const char *path) {
        auto create =
            reinterpret_cast<PFN_vkCreatePipelineCache>(r.GetDeviceProcAddr(r.device, "vkCreatePipelineCache"));
        data =
            reinterpret_cast<PFN_vkGetPipelineCacheData>(r.GetDeviceProcAddr(r.device, "vkGetPipelineCacheData"));
        destroy =
            reinterpret_cast<PFN_vkDestroyPipelineCache>(r.GetDeviceProcAddr(r.device, "vkDestroyPipelineCache"));
        require(create && data && destroy, "Vulkan pipeline cache unavailable");
        auto bytes = file.load(path, r.info);
        VkPipelineCacheCreateInfo spec{VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO};
        spec.initialDataSize = bytes.size();
        spec.pInitialData = bytes.empty() ? nullptr : bytes.data();
        VkPipelineCache cache{};
        ZVK(create(r.device, &spec, nullptr, &cache));
        r.pipelineCache = cache;
        std::fprintf(stderr, "pipeline cache: %zu initial bytes\n", bytes.size());
    }
    void save() {
        size_t n = 0;
        ZVK(data(r.device, r.pipelineCache, &n, nullptr));
        require(n >= sizeof(VkPipelineCacheHeaderVersionOne) && n <= ReplayFile::limit, "bad pipeline cache size");
        std::vector<uint8_t> bytes(n);
        ZVK(data(r.device, r.pipelineCache, &n, bytes.data()));
        require(n <= bytes.size(), "unexpected pipeline cache growth");
        bytes.resize(n);
        file.save(r.info, bytes);
        std::fprintf(stderr, "pipeline cache: %zu saved bytes\n", n);
    }
};
} // namespace zsr
#endif
