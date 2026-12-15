// Query compiled pipeline statistics. No frame resources or submissions.
#pragma once
#include "resources.h"

namespace zsr {
template <typename T, typename Query>
static std::vector<T> properties(VkStructureType type, Query query) {
    // Counts can change between the two calls. Never print a partial table.
    for (int attempt = 0; attempt < 4; ++attempt) {
        uint32_t n = 0;
        result(query(&n, nullptr), "count executable properties");
        if (!n) return {};
        std::vector<T> rows(n);
        for (auto &row : rows) row.sType = type;
        auto status = query(&n, rows.data());
        if (status == VK_INCOMPLETE) continue;
        result(status, "read executable properties");
        rows.resize(n);
        return rows;
    }
    throw std::runtime_error("unstable executable property count");
}

static string oneLine(string text) {
    for (auto &c : text) if (c == '\t' || c == '\n' || c == '\r') c = ' ';
    return text;
}

static void shaderStats(int argc, char **argv, const char *usage) {
    require(argc >= 4, usage);
    const char *driver = nullptr;
    int first = 3;
    if (string(argv[first]) == "--driver") {
        require(argc >= 6, usage);
        driver = argv[first+1];
        first += 2;
    }
    Resources r;
    r.loadSpecs(argv[2]);
    for (int i = first; i < argc; ++i)
        require(r.specs.count(argv[i]), string("unknown shader ") + argv[i]);
    r.start(driver, false, true);
    for (int i = first; i < argc; ++i) {
        const string name = argv[i];
        // Keep in sync with make.py's require_half test. Storage-only 16-bit
        // images (such as FoldY16) do not need half arithmetic.
        auto ends = [&](const string &suffix) {
            return name.size() >= suffix.size() &&
                   name.compare(name.size() - suffix.size(), suffix.size(), suffix) == 0;
        };
        if (ends("HistoryResolve16") || ends("_fast") || ends("_compact"))
            require(r.halfEnabled, "shaderFloat16 unavailable for " + name);
        VkPipelineInfoKHR info{VK_STRUCTURE_TYPE_PIPELINE_INFO_KHR};
        info.pipeline = r.pipeline(name).pipe;
        auto list = properties<VkPipelineExecutablePropertiesKHR>(
            VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_PROPERTIES_KHR,
            [&](uint32_t *n, VkPipelineExecutablePropertiesKHR *data) {
                return r.executables(r.device, &info, n, data);
            });
        require(!list.empty(), "no executables for " + name);
        for (uint32_t j = 0; j < list.size(); ++j) {
            VkPipelineExecutableInfoKHR exe{VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_INFO_KHR};
            exe.pipeline = info.pipeline;
            exe.executableIndex = j;
            auto rows = properties<VkPipelineExecutableStatisticKHR>(
                VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_STATISTIC_KHR,
                [&](uint32_t *n, VkPipelineExecutableStatisticKHR *data) {
                    return r.statistics(r.device, &exe, n, data);
                });
            require(!rows.empty(), "no statistics for " + name);
            std::printf("executable\t%s\t%u\t%u\t%s\n", name.c_str(), j, list[j].subgroupSize, oneLine(list[j].name).c_str());
            for (const auto &row : rows) {
                std::printf("stat\t%s\t%u\t%s\t", name.c_str(), j, oneLine(row.name).c_str());
                switch (row.format) {
                case VK_PIPELINE_EXECUTABLE_STATISTIC_FORMAT_BOOL32_KHR:
                    std::printf("%u", row.value.b32); break;
                case VK_PIPELINE_EXECUTABLE_STATISTIC_FORMAT_INT64_KHR:
                    std::printf("%lld", (long long)row.value.i64); break;
                case VK_PIPELINE_EXECUTABLE_STATISTIC_FORMAT_UINT64_KHR:
                    std::printf("%llu", (unsigned long long)row.value.u64); break;
                case VK_PIPELINE_EXECUTABLE_STATISTIC_FORMAT_FLOAT64_KHR:
                    std::printf("%.17g", row.value.f64); break;
                default:
                    throw std::runtime_error("unrecognized pipeline statistic format");
                }
                std::printf("\t%s\n", oneLine(row.description).c_str());
            }
        }
    }
}
} // namespace zsr
