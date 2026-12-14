// Offline capability and memory layout checks. No Vulkan device or QNN SDK required.
#include "dma.h"

using namespace zsr;

int main() {
    VkPhysicalDeviceMemoryProperties memory{};
    memory.memoryTypeCount = VK_MAX_MEMORY_TYPES;
    constexpr auto coherent = VK_MEMORY_PROPERTY_HOST_COHERENT_BIT | VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT;
    memory.memoryTypes[1].propertyFlags = coherent;
    memory.memoryTypes[2].propertyFlags = VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT;
    memory.memoryTypes[3].propertyFlags = VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT | VK_MEMORY_PROPERTY_PROTECTED_BIT;
    memory.memoryTypes[4].propertyFlags =
        VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT | VK_MEMORY_PROPERTY_LAZILY_ALLOCATED_BIT;
    memory.memoryTypes[5].propertyFlags = VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT | coherent;
    memory.memoryTypes[31].propertyFlags = VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT | coherent;
    VkMemoryRequirements r{};
    r.size = 2995200;
    r.memoryTypeBits = 0x8000003f;
    VkMemoryDedicatedRequirements d{};
    constexpr uint32_t importable = VK_EXTERNAL_MEMORY_FEATURE_IMPORTABLE_BIT;
    constexpr uint32_t dedicated = VK_EXTERNAL_MEMORY_FEATURE_DEDICATED_ONLY_BIT;
    auto choose = [&](uint32_t types, uint32_t caps = VK_EXTERNAL_MEMORY_FEATURE_IMPORTABLE_BIT,
                      uint32_t size = 2998272) {
        return planImport(memory, caps, r, d, types, size);
    };
    auto reject = [&](uint32_t types, uint32_t caps, uint32_t size) {
        try {
            choose(types, caps, size);
        } catch (const std::runtime_error &) {
            return;
        }
        throw std::runtime_error("invalid import accepted");
    };
    require(!choose(1, importable, r.size).dedicated, "unneeded dedication");
    require(choose(1, importable | dedicated).dedicated, "external handle dedication");
    d.requiresDedicatedAllocation = true;
    require(choose(1).dedicated, "per-buffer dedication");
    d.requiresDedicatedAllocation = false;
    d.prefersDedicatedAllocation = true;
    require(choose(1).dedicated, "preferred dedication");
    require(choose(3).type == 1 && choose(7).type == 2, "locality and coherency");
    require(choose(0xffffffffu).type == 5 && choose(0x80000000u).type == 31, "type range");
    require(choose(0x19).type == 0, "protected or lazy type selected");
    reject(0x18, importable, r.size);
    reject(1, dedicated, r.size);
    reject(1, importable | dedicated, r.size - 1);
    reject(0x40, importable, r.size);
    r.memoryTypeBits = 1;
    require(choose(0xffffffffu).type == 0, "buffer mask ignored");
    reject(0x80000000u, importable, r.size);
    std::puts("DMA-BUF import policy passed");
}
