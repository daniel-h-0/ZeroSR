// Optional Android-only QNN execution. The same context supports the two
// transfer strategies. The allocation stays alive until Vulkan releases it.
#pragma once
#include "engine.h"
#ifdef ZSR_HTP
#include "dma.h"
#include "tf_qnn.h"
#include <cerrno>
#include <linux/dma-buf.h>
#include <sys/ioctl.h>
#include <unistd.h>
#endif

namespace zsr {
constexpr uint32_t outputBytes = X * Y;
constexpr float residualScale = .46f / 127.f;

#ifdef ZSR_HTP
struct Accelerator {
    TfQnn q;
    uint32_t inputBytes = 0;
    void *lib = nullptr;
    void (*freeBlock)(void *) = nullptr;
    Accelerator() = default;
    Accelerator(const Accelerator &) = delete;
    Accelerator &operator=(const Accelerator &) = delete;
    ~Accelerator() {
        if (freeBlock) q.unload(freeBlock);
        if (lib) dlclose(lib);
    }
    static void tensor(const Scale &g, const Qnn_Tensor_t &t, unsigned channels, float scale, int offset) {
        auto &v = t.v1;
        require(v.dataType == QNN_DATATYPE_UFIXED_POINT_8 && v.rank == 4 && v.dimensions &&
                    v.dimensions[0] == 1 && v.dimensions[1] == g.H / 2 && v.dimensions[2] == g.W / 2 &&
                    v.dimensions[3] == channels,
                "unexpected graph tensor");
        auto &p = v.quantizeParams;
        require(p.quantizationEncoding == QNN_QUANTIZATION_ENCODING_SCALE_OFFSET &&
                    std::abs(p.scaleOffsetEncoding.scale - scale) < 1e-8f &&
                    p.scaleOffsetEncoding.offset == offset,
                "unexpected activation encoding");
    }
    void open(const char *path, const Scale &g) {
        lib = dlopen("libcdsprpc.so", RTLD_NOW | RTLD_LOCAL);
        require(lib, "libcdsprpc unavailable");
        auto alloc = reinterpret_cast<void *(*)(int, uint32_t, int)>(dlsym(lib, "rpcmem_alloc"));
        auto fd = reinterpret_cast<int (*)(void *)>(dlsym(lib, "rpcmem_to_fd"));
        freeBlock = reinterpret_cast<void (*)(void *)>(dlsym(lib, "rpcmem_free"));
        require(alloc && fd && freeBlock, "missing RPC allocator");
        if (!q.load(path, "thor_npu_selftest", alloc, fd)) throw std::runtime_error("HTP context: " + q.err);
        require(q.in.size() == 1 && q.out.size() == 1 && q.block && q.fd >= 0,
                "need one graph input and one output");
        tensor(g, q.in[0], 4, 1.f / 255.f, 0);
        tensor(g, q.out[0], g.side * g.side, residualScale, -128);
        inputBytes = g.inputBytes;
        // TfQnn packs registered tensors in 64-byte units, inputs first.
        require(inputBytes % 64 == 0, "unaligned graph input");
        require(q.total == ((inputBytes + outputBytes + 4095u) & ~4095u), "unexpected RPC layout");
        // Drain the allocator's initial CPU fill before a foreign queue writes.
        sync(DMA_BUF_SYNC_START | DMA_BUF_SYNC_WRITE);
        sync(DMA_BUF_SYNC_END | DMA_BUF_SYNC_WRITE);
    }
    void sync(uint64_t flags) {
        dma_buf_sync s{flags};
        int rc;
        do rc = ioctl(q.fd, DMA_BUF_IOCTL_SYNC, &s);
        while (rc < 0 && (errno == EINTR || errno == EAGAIN));
        require(rc == 0, "DMA-BUF CPU synchronization failed");
    }
    void write(const void *src) {
        sync(DMA_BUF_SYNC_START | DMA_BUF_SYNC_WRITE);
        std::memcpy(q.block, src, inputBytes);
        sync(DMA_BUF_SYNC_END | DMA_BUF_SYNC_WRITE);
    }
    void execute() { require(q.execute(), "HTP execution failed"); }
    void read(void *dst) {
        sync(DMA_BUF_SYNC_START | DMA_BUF_SYNC_READ);
        std::memcpy(dst, q.block + inputBytes, outputBytes);
        sync(DMA_BUF_SYNC_END | DMA_BUF_SYNC_READ);
    }
    Buf imported(Engine &e) {
        constexpr auto kind = VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT;
        auto fdProps = reinterpret_cast<PFN_vkGetMemoryFdPropertiesKHR>(
            e.GetDeviceProcAddr(e.device, "vkGetMemoryFdPropertiesKHR"));
        require(fdProps, "missing fd properties entry point");
        VkPhysicalDeviceExternalBufferInfo info{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_BUFFER_INFO};
        info.usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
        info.handleType = kind;
        VkExternalBufferProperties caps{VK_STRUCTURE_TYPE_EXTERNAL_BUFFER_PROPERTIES};
        e.GetPhysicalDeviceExternalBufferProperties(e.adapter, &info, &caps);
        const auto flags = caps.externalMemoryProperties.externalMemoryFeatures;
        std::printf("dma_buffer features %#x allocation %u\n", flags, unsigned(q.total));
        require(flags & VK_EXTERNAL_MEMORY_FEATURE_IMPORTABLE_BIT, "DMA-BUF handle is not importable");
        auto &b = e.buffers.emplace_back();
        VkExternalMemoryBufferCreateInfo link{VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_BUFFER_CREATE_INFO};
        link.handleTypes = kind;
        VkBufferCreateInfo ci{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        ci.pNext = &link;
        ci.size = b.size = inputBytes + outputBytes;
        ci.usage = info.usage;
        ZVK(e.CreateBuffer(e.device, &ci, nullptr, &b.buffer));
        VkBufferMemoryRequirementsInfo2 query{VK_STRUCTURE_TYPE_BUFFER_MEMORY_REQUIREMENTS_INFO_2};
        query.buffer = b.buffer;
        VkMemoryDedicatedRequirements dedicated{VK_STRUCTURE_TYPE_MEMORY_DEDICATED_REQUIREMENTS};
        VkMemoryRequirements2 requirements{VK_STRUCTURE_TYPE_MEMORY_REQUIREMENTS_2};
        requirements.pNext = &dedicated;
        e.GetBufferMemoryRequirements2(e.device, &query, &requirements);
        const auto &r = requirements.memoryRequirements;
        VkMemoryFdPropertiesKHR prop{VK_STRUCTURE_TYPE_MEMORY_FD_PROPERTIES_KHR};
        ZVK(fdProps(e.device, kind, q.fd, &prop));
        std::printf("dma_buffer required_bytes %llu buffer_types %#x fd_types %#x required %u preferred %u\n",
                    static_cast<unsigned long long>(r.size), r.memoryTypeBits, prop.memoryTypeBits,
                    dedicated.requiresDedicatedAllocation, dedicated.prefersDedicatedAllocation);
        const auto plan = planImport(e.memory, flags, r, dedicated, prop.memoryTypeBits, q.total);
        std::printf("dma_buffer type %u flags %#x dedicated %u\n", plan.type,
                    e.memory.memoryTypes[plan.type].propertyFlags, unsigned(plan.dedicated));
        VkMemoryDedicatedAllocateInfo single{VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO};
        single.buffer = b.buffer;
        VkImportMemoryFdInfoKHR imp{VK_STRUCTURE_TYPE_IMPORT_MEMORY_FD_INFO_KHR};
        if (plan.dedicated) imp.pNext = &single;
        imp.handleType = kind;
        VkMemoryAllocateInfo alloc{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        alloc.pNext = &imp;
        alloc.memoryTypeIndex = plan.type;
        alloc.allocationSize = q.total;
        imp.fd = dup(q.fd);
        require(imp.fd >= 0, "cannot duplicate RPC descriptor");
        auto rc = e.AllocateMemory(e.device, &alloc, nullptr, &b.memory);
        if (rc != VK_SUCCESS) ::close(imp.fd);
        result(rc, "DMA-BUF import");
        e.allocated += q.total;
        ZVK(e.BindBufferMemory(e.device, b.buffer, b.memory, 0));
        return &b;
    }
};
#else
struct Accelerator {
    void open(const char *, const Scale &) { throw std::runtime_error("requires Android HTP build"); }
    void execute() = delete;
};
#endif

inline void ownership(Engine &e, Buf b, bool acquire) {
    VkBufferMemoryBarrier m{VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER};
    m.buffer = b->buffer;
    m.size = VK_WHOLE_SIZE;
    m.srcQueueFamilyIndex = acquire ? VK_QUEUE_FAMILY_FOREIGN_EXT : e.family;
    m.dstQueueFamilyIndex = acquire ? e.family : VK_QUEUE_FAMILY_FOREIGN_EXT;
    auto access = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT;
    if (acquire)
        m.dstAccessMask = access;
    else
        m.srcAccessMask = access;
    e.CmdPipelineBarrier(e.cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 0,
                         nullptr, 1, &m, 0, nullptr);
}
} // namespace zsr
