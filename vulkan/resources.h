#pragma once
#include "vk_api.h"
#include <chrono>

namespace zsr {
struct Buffer {
    VkBuffer buffer{};
    VkDeviceMemory memory{};
    uint8_t *map{};
    VkDeviceSize size = 0;
};
struct Image {
    VkImage image{};
    VkImageView view{};
    VkDeviceMemory memory{};
    uint32_t w = 0, h = 0, layers = 0;
    VkFormat format{};
    VkImageSubresourceRange range() const { return {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, layers}; }
};
struct Pipeline {
    std::vector<unsigned> tags;
    std::vector<VkDescriptorType> descriptorTypes;
    VkDescriptorSetLayout layout{};
    VkPipelineLayout pl{};
    VkPipeline pipe{};
};
using Im = Image *;
using Buf = Buffer *;

struct Resources : Api {
    std::deque<Image> images;
    std::deque<Buffer> buffers;
    std::map<string, Pipeline, std::less<>> pipelines;
    std::map<string, std::pair<string, std::vector<unsigned>>, std::less<>> specs;
    fs::path base;
    VkCommandPool commandPool{};
    VkCommandBuffer cb{};
    VkDescriptorPool descriptorPool{};
    VkSampler samplers[2]{};
    VkFence fence{};
    VkQueryPool timestamps{};
    VkPipelineCache pipelineCache{}; // borrowed, only set by the file replay CLI
    Buf constants = nullptr;
    uint32_t nextConstant = 0;
    static constexpr unsigned maxQueries = 16;
    uint32_t timeCount = 0;
    uint64_t allocated = 0;
    ~Resources() {
        if (!device || !DeviceWaitIdle) return;
        DeviceWaitIdle(device);
        if (descriptorPool) DestroyDescriptorPool(device, descriptorPool, nullptr);
        if (commandPool) DestroyCommandPool(device, commandPool, nullptr);
        for (auto &entry : pipelines) {
            auto &p = entry.second;
            if (p.pipe) DestroyPipeline(device, p.pipe, nullptr);
            if (p.pl) DestroyPipelineLayout(device, p.pl, nullptr);
            if (p.layout) DestroyDescriptorSetLayout(device, p.layout, nullptr);
        }
        for (auto &obj : images) {
            if (obj.view) DestroyImageView(device, obj.view, nullptr);
            if (obj.image) DestroyImage(device, obj.image, nullptr);
            if (obj.memory) FreeMemory(device, obj.memory, nullptr);
        }
        for (auto &b : buffers) {
            if (b.map) UnmapMemory(device, b.memory);
            if (b.buffer) DestroyBuffer(device, b.buffer, nullptr);
            if (b.memory) FreeMemory(device, b.memory, nullptr);
        }
        for (auto s : samplers)
            if (s) DestroySampler(device, s, nullptr);
        if (timestamps) DestroyQueryPool(device, timestamps, nullptr);
        if (fence) DestroyFence(device, fence, nullptr);
    }

    void allocate(const VkMemoryRequirements &r, VkMemoryPropertyFlags mask, VkDeviceMemory &dst) {
        for (uint32_t i = 0; i < memory.memoryTypeCount; ++i) {
            if (!(r.memoryTypeBits & (1u << i)) || (memory.memoryTypes[i].propertyFlags & mask) != mask) continue;
            VkMemoryAllocateInfo a{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
            a.allocationSize = r.size;
            a.memoryTypeIndex = i;
            ZVK(AllocateMemory(device, &a, nullptr, &dst));
            allocated += r.size;
            return;
        }
        throw std::runtime_error("no suitable memory type");
    }
    Buf buffer(size_t bytes, VkBufferUsageFlags usage, const void *data = nullptr) {
        auto &b = buffers.emplace_back();
        VkBufferCreateInfo c{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
        c.size = b.size = bytes;
        c.usage = usage;
        ZVK(CreateBuffer(device, &c, nullptr, &b.buffer));
        VkMemoryRequirements r{};
        GetBufferMemoryRequirements(device, b.buffer, &r);
        VkMemoryPropertyFlags memoryFlags =
            VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
        if (usage & (VK_BUFFER_USAGE_TRANSFER_DST_BIT | VK_BUFFER_USAGE_STORAGE_BUFFER_BIT)) {
            const auto preferred = memoryFlags | VK_MEMORY_PROPERTY_HOST_CACHED_BIT;
            for (uint32_t i = 0; i < memory.memoryTypeCount; ++i)
                if ((r.memoryTypeBits & (1u << i)) &&
                    (memory.memoryTypes[i].propertyFlags & preferred) == preferred)
                    memoryFlags = preferred;
        }
        allocate(r, memoryFlags, b.memory);
        ZVK(BindBufferMemory(device, b.buffer, b.memory, 0));
        void *ptr{};
        ZVK(MapMemory(device, b.memory, 0, bytes, 0, &ptr));
        b.map = static_cast<uint8_t *>(ptr);
        if (data) std::memcpy(b.map, data, bytes);
        return &b;
    }
    Im image(uint32_t w, uint32_t h, VkFormat format, uint32_t slices = 0) {
        auto &o = images.emplace_back();
        o.w = w;
        o.h = h;
        o.format = format;
        o.layers = std::max(1u, slices);
        VkFormatProperties fp{};
        GetPhysicalDeviceFormatProperties(adapter, format, &fp);
        auto mask = VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT | VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT;
        if (!slices) mask |= VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT;
        require((fp.optimalTilingFeatures & mask) == VkFormatFeatureFlags(mask),
                "unsupported image format " + std::to_string(format));
        VkImageCreateInfo i{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
        i.imageType = VK_IMAGE_TYPE_2D;
        i.format = format;
        i.extent = {w, h, 1};
        i.mipLevels = 1;
        i.arrayLayers = o.layers;
        i.samples = VK_SAMPLE_COUNT_1_BIT;
        i.usage = VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_STORAGE_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT |
                  VK_IMAGE_USAGE_TRANSFER_DST_BIT;
        ZVK(CreateImage(device, &i, nullptr, &o.image));
        VkMemoryRequirements r{};
        GetImageMemoryRequirements(device, o.image, &r);
        allocate(r, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, o.memory);
        ZVK(BindImageMemory(device, o.image, o.memory, 0));
        VkImageViewCreateInfo v{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
        v.image = o.image;
        v.viewType = slices ? VK_IMAGE_VIEW_TYPE_2D_ARRAY : VK_IMAGE_VIEW_TYPE_2D;
        v.subresourceRange = o.range();
        v.format = format;
        ZVK(CreateImageView(device, &v, nullptr, &o.view));
        return &o;
    }
    void loadSpecs(const fs::path &path) {
        base = path;
        std::ifstream in(base / "shaders.txt");
        require(bool(in), "missing shaders.txt");
        for (string line; std::getline(in, line);) {
            std::istringstream ss(line);
            string name, entry;
            require(bool(ss >> name >> entry), "malformed shader list");
            auto [it, inserted] = specs.try_emplace(name);
            require(inserted, "duplicate kernel");
            auto &spec = it->second;
            spec.first = entry;
            for (unsigned slot; ss >> slot;) {
                type(slot);
                require(spec.second.empty() || slot > spec.second.back(), "invalid slot order");
                spec.second.push_back(slot);
            }
            require(ss.eof() && !spec.second.empty() && spec.second.size() <= 32, "bad descriptor list");
        }
    }

    void init(const fs::path &path, const char *driver, bool interop = false) {
        start(driver, interop);
        loadSpecs(path);
        for (int i = 0; i < 2; ++i) {
            VkSamplerCreateInfo si{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
            si.magFilter = si.minFilter = i ? VK_FILTER_NEAREST : VK_FILTER_LINEAR;
            si.addressModeU = si.addressModeV = si.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
            ZVK(CreateSampler(device, &si, nullptr, &samplers[i]));
        }
        VkCommandPoolCreateInfo cp{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
        cp.queueFamilyIndex = family;
        ZVK(CreateCommandPool(device, &cp, nullptr, &commandPool));
        VkCommandBufferAllocateInfo ca{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
        ca.commandPool = commandPool;
        ca.commandBufferCount = 1;
        ZVK(AllocateCommandBuffers(device, &ca, &cb));
        VkFenceCreateInfo fi{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
        ZVK(CreateFence(device, &fi, nullptr, &fence));
        if (bits) {
            VkQueryPoolCreateInfo t{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
            t.queryType = VK_QUERY_TYPE_TIMESTAMP;
            t.queryCount = maxQueries;
            ZVK(CreateQueryPool(device, &t, nullptr, &timestamps));
        }
        VkDescriptorPoolSize sizes[] = {{VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 512},
                                        {VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, 128},
                                        {VK_DESCRIPTOR_TYPE_SAMPLER, 128},
                                        {VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 96},
                                        {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 8}};
        VkDescriptorPoolCreateInfo d{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
        d.maxSets = 64;
        d.poolSizeCount = 5;
        d.pPoolSizes = sizes;
        ZVK(CreateDescriptorPool(device, &d, nullptr, &descriptorPool));
        constants = buffer(65536, VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT);
    }
    static VkDescriptorType type(unsigned slot) {
        if (slot <= 16) return VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE;
        if (slot == 18 || slot == 39) return VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        if (slot == 26) return VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;
        if (slot == 24) return VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;
        if (slot >= 32 && slot <= 39) return VK_DESCRIPTOR_TYPE_STORAGE_IMAGE;
        if (slot == 48 || slot == 49) return VK_DESCRIPTOR_TYPE_SAMPLER;
        throw std::runtime_error("unknown shader slot " + std::to_string(slot));
    }
    Pipeline &pipeline(std::string_view key) {
        auto it = pipelines.find(key);
        if (it != pipelines.end() && it->second.pipe) return it->second;
        const string ownedKey(key);
        auto &p = pipelines[ownedKey];
        auto specIt = specs.find(key);
        require(specIt != specs.end(), "missing shader " + ownedKey);
        auto &spec = specIt->second;
        p.tags = spec.second;
        p.descriptorTypes.clear();
        std::vector<VkDescriptorSetLayoutBinding> bindings;
        for (auto slot : p.tags) {
            auto descriptorType = type(slot);
            p.descriptorTypes.push_back(descriptorType);
            bindings.push_back({slot, descriptorType, 1, VK_SHADER_STAGE_COMPUTE_BIT, nullptr});
        }
        VkDescriptorSetLayoutCreateInfo ds{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
        ds.bindingCount = uint32_t(bindings.size());
        ds.pBindings = bindings.data();
        ZVK(CreateDescriptorSetLayout(device, &ds, nullptr, &p.layout));
        VkPipelineLayoutCreateInfo cl{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
        cl.setLayoutCount = 1;
        cl.pSetLayouts = &p.layout;
        ZVK(CreatePipelineLayout(device, &cl, nullptr, &p.pl));
        auto file = base / (ownedKey + ".spv");
        auto size = fs::file_size(file);
        require(size && size % 4 == 0 && size < (64u << 20), "unexpected shader length");
        std::vector<uint32_t> code(size / 4);
        std::ifstream is(file, std::ios::binary);
        require(bool(is.read(reinterpret_cast<char *>(code.data()), size)), "short shader read");
        VkShaderModule m{};
        VkShaderModuleCreateInfo mi{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        mi.codeSize = size;
        mi.pCode = code.data();
        ZVK(CreateShaderModule(device, &mi, nullptr, &m));
        VkComputePipelineCreateInfo ci{VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO};
        if (statistics) ci.flags |= VK_PIPELINE_CREATE_CAPTURE_STATISTICS_BIT_KHR;
        ci.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        ci.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
        ci.stage.module = m;
        ci.stage.pName = spec.first.c_str();
        ci.layout = p.pl;
        auto begin = std::chrono::steady_clock::now();
        VkResult rc = CreateComputePipelines(device, pipelineCache, 1, &ci, nullptr, &p.pipe);
        auto elapsed =
            std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - begin).count();
        if (std::getenv("ZSR_COMPILE_TIMES")) std::fprintf(stderr, "create %s %.3f ms\n", ownedKey.c_str(), elapsed);
        DestroyShaderModule(device, m, nullptr);
        result(rc, ownedKey.c_str());
        return p;
    }
};
} // namespace zsr
