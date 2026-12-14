// The RPC block belongs to one VkBuffer, even when it holds two tensors.
// Keep this policy separate from Android/QNN so the capability matrix is testable.
#pragma once
#include "vk_api.h"

namespace zsr {
struct ImportPlan {
    uint32_t type;
    bool dedicated;
};

inline ImportPlan planImport(const VkPhysicalDeviceMemoryProperties &memory, VkExternalMemoryFeatureFlags caps,
                             const VkMemoryRequirements &r, const VkMemoryDedicatedRequirements &dedication,
                             uint32_t fdTypes, VkDeviceSize size) {
    require(caps & VK_EXTERNAL_MEMORY_FEATURE_IMPORTABLE_BIT, "DMA-BUF handle is not importable");
    require(r.size <= size, "RPC allocation too short for Vulkan");
    uint32_t best = VK_MAX_MEMORY_TYPES;
    int score = -1;
    for (uint32_t i = 0; i < memory.memoryTypeCount; ++i) {
        if (!(fdTypes & r.memoryTypeBits & (1u << i))) continue;
        const auto flags = memory.memoryTypes[i].propertyFlags;
        if (flags & (VK_MEMORY_PROPERTY_PROTECTED_BIT | VK_MEMORY_PROPERTY_LAZILY_ALLOCATED_BIT)) continue;
        // Vulkan never maps this buffer. Rank only equally compatible types,
        // keeping device locality first and driver order for equivalent choices.
        int rank = ((flags & VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT) ? 2 : 0) +
                   ((flags & VK_MEMORY_PROPERTY_HOST_COHERENT_BIT) ? 1 : 0);
        if (rank > score) {
            best = i;
            score = rank;
        }
    }
    require(best != VK_MAX_MEMORY_TYPES, "no compatible unprotected DMA-BUF memory type");
    return {best, (caps & VK_EXTERNAL_MEMORY_FEATURE_DEDICATED_ONLY_BIT) ||
                      dedication.requiresDedicatedAllocation || dedication.prefersDedicatedAllocation};
}
} // namespace zsr
