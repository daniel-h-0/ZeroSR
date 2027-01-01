#pragma once
#include "resources.h"

namespace zsr {
// Mirror the four slots used by the portable subset of lab.hlsl's b0.
struct Constants {
    uint32_t v[52]{};
    explicit Constants(uint32_t level = 0, uint32_t flags = 0, uint32_t age = 0, float gain = 0) {
        v[19] = age;
        v[23] = level;
        v[27] = flags;
        std::memcpy(v + 31, &gain, sizeof(float));
    }
};
struct Commands : Resources {
    void startFrame(bool initial) {
        ZVK(ResetCommandPool(device, commandPool, 0));
        ZVK(ResetDescriptorPool(device, descriptorPool, 0));
        nextConstant = timeCount = 0;
        VkCommandBufferBeginInfo b{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        b.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        ZVK(BeginCommandBuffer(cb, &b));
        if (timestamps) CmdResetQueryPool(cb, timestamps, 0, maxQueries);
        if (initial) {
            std::vector<VkImageMemoryBarrier> barriers;
            for (auto &img : images) {
                VkImageMemoryBarrier m{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
                m.oldLayout = VK_IMAGE_LAYOUT_UNDEFINED;
                m.newLayout = VK_IMAGE_LAYOUT_GENERAL;
                m.dstAccessMask = VK_ACCESS_MEMORY_WRITE_BIT | VK_ACCESS_MEMORY_READ_BIT;
                m.srcQueueFamilyIndex = m.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
                m.image = img.image;
                m.subresourceRange = img.range();
                barriers.push_back(m);
            }
            CmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 0,
                               nullptr, 0, nullptr, uint32_t(barriers.size()), barriers.data());
        } else
            barrier();
    }
    void barrier() {
        VkMemoryBarrier m{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        m.srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT;
        m.dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT;
        CmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 1, &m,
                           0, nullptr, 0, nullptr);
    }
    void mark() {
        if (!timestamps) return;
        require(timeCount < maxQueries, "out of queries");
        CmdWriteTimestamp(cb, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, timestamps, timeCount++);
    }
    void transfer(Im im, Buf buf, bool upload) {
        VkBufferImageCopy r{};
        r.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
        r.imageExtent = {im->w, im->h, 1};
        require(im->layers == 1 &&
                    (im->format == VK_FORMAT_R8G8B8A8_UNORM || im->format == VK_FORMAT_R32G32B32A32_SFLOAT),
                "bad transfer image");
        require(buf->size == size_t(im->w) * im->h * (im->format == VK_FORMAT_R8G8B8A8_UNORM ? 4u : 16u),
                "bad transfer length");
        if (upload)
            CmdCopyBufferToImage(cb, buf->buffer, im->image, VK_IMAGE_LAYOUT_GENERAL, 1, &r);
        else
            CmdCopyImageToBuffer(cb, im->image, VK_IMAGE_LAYOUT_GENERAL, buf->buffer, 1, &r);
    }
    void copy(Im a, Im b) {
        require(a != b && a->w == b->w && a->h == b->h && a->format == b->format && a->layers == 1 &&
                    b->layers == 1,
                "invalid copy");
        VkImageCopy r{};
        r.srcSubresource = r.dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
        r.extent = {a->w, a->h, 1};
        CmdCopyImage(cb, a->image, VK_IMAGE_LAYOUT_GENERAL, b->image, VK_IMAGE_LAYOUT_GENERAL, 1, &r);
        barrier();
    }
    void dispatch(std::string_view name, uint32_t w, uint32_t h, std::initializer_list<std::pair<unsigned, Im>> set,
                  const Constants &params = Constants(), Buf data = nullptr) {
        auto &p = pipeline(name);
        VkDescriptorSetAllocateInfo a{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
        a.descriptorPool = descriptorPool;
        a.descriptorSetCount = 1;
        a.pSetLayouts = &p.layout;
        VkDescriptorSet ds;
        ZVK(AllocateDescriptorSets(device, &a, &ds));
        VkDescriptorImageInfo img[32]{};
        VkDescriptorBufferInfo buf[32]{};
        VkWriteDescriptorSet writes[32]{};
        Im table[40]{};
        for (auto item : set) {
            require(item.first < 40 && !table[item.first], "bad or duplicate slot");
            table[item.first] = item.second;
        }
        unsigned n = 0;
        for (unsigned k : p.tags) {
            auto &d = writes[n];
            d.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
            d.dstSet = ds;
            d.dstBinding = k;
            d.descriptorCount = 1;
            d.descriptorType = p.descriptorTypes[n];
            if (k == 26 || k == 18 || k == 39) {
                require(data, "missing buffer");
                buf[n] = {data->buffer, 0, data->size};
                d.pBufferInfo = buf + n;
            } else if (k == 24) {
                size_t align = info.limits.minUniformBufferOffsetAlignment;
                size_t offset = (nextConstant + align - 1) & ~(align - 1);
                nextConstant = uint32_t(offset + sizeof(params));
                require(nextConstant <= constants->size, "uniform overflow");
                std::memcpy(constants->map + offset, &params, sizeof(params));
                buf[n] = {constants->buffer, offset, sizeof(params)};
                d.pBufferInfo = buf + n;
            } else {
                if (k >= 48)
                    img[n].sampler = samplers[k - 48];
                else {
                    if (!table[k]) throw std::runtime_error(string(name) + " is missing slot " + std::to_string(k));
                    img[n].imageView = table[k]->view;
                    img[n].imageLayout = VK_IMAGE_LAYOUT_GENERAL;
                    for (unsigned t = 0; t < k && k >= 32; ++t)
                        if (table[t] == table[k]) throw std::runtime_error(string(name) + " aliases read and write");
                }
                d.pImageInfo = img + n;
            }
            ++n;
        }
        UpdateDescriptorSets(device, n, writes, 0, nullptr);
        CmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, p.pipe);
        CmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_COMPUTE, p.pl, 0, 1, &ds, 0, nullptr);
        CmdDispatch(cb, (w + 7) / 8, (h + 7) / 8, 1);
        barrier();
    }
    void submit(Buf download = nullptr) {
        if (download) {
            VkMemoryBarrier m{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
            m.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT | VK_ACCESS_SHADER_WRITE_BIT;
            m.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
            CmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT | VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                               VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &m, 0, nullptr, 0, nullptr);
        }
        ZVK(EndCommandBuffer(cb));
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &cb;
        ZVK(QueueSubmit(queue, 1, &submit, fence));
    }
    std::vector<double> complete() {
        ZVK(WaitForFences(device, 1, &fence, VK_TRUE, UINT64_C(30000000000)));
        ZVK(ResetFences(device, 1, &fence));
        std::vector<double> times;
        if (timestamps && timeCount) {
            uint64_t t[maxQueries]{};
            ZVK(GetQueryPoolResults(device, timestamps, 0, timeCount, timeCount * 8, t, 8,
                                    VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT));
            uint64_t mask = UINT64_MAX >> (64 - bits);
            for (unsigned k = 1; k < timeCount; ++k)
                times.push_back(double((t[k] - t[k - 1]) & mask) * info.limits.timestampPeriod * 1.e-6);
        }
        return times;
    }
    std::vector<double> finish(Buf download = nullptr) {
        submit(download);
        return complete();
    }
};
} // namespace zsr
