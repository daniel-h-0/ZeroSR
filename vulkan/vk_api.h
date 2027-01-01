// Vulkan 1.1 offscreen runner. The optional driver is selected only in this process.
#pragma once
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#ifdef _WIN32
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <dlfcn.h>
#ifdef ZSR_ADRENOTOOLS
#include <adrenotools/driver.h>
#endif
#endif
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <deque>
#include <filesystem>
#include <fstream>
#include <initializer_list>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace zsr {
namespace fs = std::filesystem;
using std::string;

inline void require(bool ok, const string &error) {
    if (!ok) throw std::runtime_error(error);
}
inline void result(VkResult rc, const char *call) {
    if (rc != VK_SUCCESS) throw std::runtime_error(string(call) + " failed (" + std::to_string(rc) + ")");
}
#define ZVK(call) ::zsr::result(call, #call)
// clang-format off
#define INSTANCE_FUNCTIONS(F) \
    F(DestroyInstance) F(EnumeratePhysicalDevices) F(GetPhysicalDeviceProperties) \
    F(GetPhysicalDeviceFeatures2) F(EnumerateDeviceExtensionProperties) \
    F(GetPhysicalDeviceProperties2) F(GetPhysicalDeviceFeatures) F(GetPhysicalDeviceQueueFamilyProperties) F(GetPhysicalDeviceMemoryProperties) \
    F(GetPhysicalDeviceExternalBufferProperties) F(GetPhysicalDeviceFormatProperties) F(CreateDevice) F(GetDeviceProcAddr)
#define DEVICE_FUNCTIONS(F) \
    F(DestroyDevice) F(GetDeviceQueue) F(CreateCommandPool) F(AllocateCommandBuffers) F(DestroyCommandPool) \
    F(CreateFence) F(DestroyFence) F(WaitForFences) F(ResetFences) F(DeviceWaitIdle) F(QueueSubmit) \
    F(CreateBuffer) F(GetBufferMemoryRequirements) F(GetBufferMemoryRequirements2) \
    F(AllocateMemory) F(BindBufferMemory) \
    F(MapMemory) F(UnmapMemory) F(DestroyBuffer) F(FreeMemory) \
    F(CreateImage) F(GetImageMemoryRequirements) F(BindImageMemory) F(CreateImageView) F(DestroyImageView) \
    F(DestroyImage) F(CreateSampler) F(DestroySampler) F(CreateQueryPool) F(DestroyQueryPool) F(GetQueryPoolResults) \
    F(CreateShaderModule) F(DestroyShaderModule) F(CreateDescriptorSetLayout) F(CreatePipelineLayout) \
    F(DestroyDescriptorSetLayout) F(DestroyPipelineLayout) F(CreateComputePipelines) F(DestroyPipeline) \
    F(CreateDescriptorPool) F(DestroyDescriptorPool) F(AllocateDescriptorSets) F(UpdateDescriptorSets) \
    F(BeginCommandBuffer) F(EndCommandBuffer) F(ResetCommandPool) F(ResetDescriptorPool) \
    F(CmdPipelineBarrier) F(CmdCopyBufferToImage) F(CmdCopyImageToBuffer) F(CmdCopyImage) \
    F(CmdBindPipeline) F(CmdBindDescriptorSets) F(CmdDispatch) F(CmdResetQueryPool) F(CmdWriteTimestamp)
// clang-format on

struct Api {
    FILE *diagnostics = stdout;
    VkInstance instance{};
    VkPhysicalDevice adapter{};
    VkPhysicalDeviceProperties info{};
    VkPhysicalDeviceMemoryProperties memory{};
    VkDevice device{};
    bool halfEnabled = false;
    PFN_vkGetPipelineExecutablePropertiesKHR executables{};
    PFN_vkGetPipelineExecutableStatisticsKHR statistics{};
    VkQueue queue{};
    uint32_t family = UINT32_MAX, bits = 0;
#ifdef _WIN32
    HMODULE handle = nullptr;
#else
    void *handle = nullptr;
#endif
#define DECLARE(name) PFN_vk##name name = nullptr;
    INSTANCE_FUNCTIONS(DECLARE)
    DEVICE_FUNCTIONS(DECLARE)
#undef DECLARE
    Api() = default;
    Api(const Api &) = delete;
    Api &operator=(const Api &) = delete;
    ~Api() {
        if (device && DestroyDevice) DestroyDevice(device, nullptr);
        if (instance && DestroyInstance) DestroyInstance(instance, nullptr);
#ifdef _WIN32
        if (handle) FreeLibrary(handle);
#else
        if (handle) dlclose(handle);
#endif
    }
    void start(const char *driver, bool interop, bool captureStats = false) {
#ifdef _WIN32
        require(!driver, "custom drivers are only supported by the Android runner");
        handle = LoadLibraryExW(L"vulkan-1.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
        require(handle, "cannot load Vulkan");
        auto get = reinterpret_cast<PFN_vkGetInstanceProcAddr>(GetProcAddress(handle, "vkGetInstanceProcAddr"));
#else
        constexpr int flags = RTLD_NOW | RTLD_LOCAL;
        if (driver) {
#ifdef ZSR_ADRENOTOOLS
            fs::path path(driver);
            require(path.is_absolute() && fs::is_regular_file(path), "expected absolute path to Turnip");
            const string dir = path.parent_path().string() + "/";
            const string tmp = dir + "temp";
            fs::create_directory(tmp);
            handle = adrenotools_open_libvulkan(flags, ADRENOTOOLS_DRIVER_CUSTOM, tmp.c_str(), dir.c_str(),
                                                dir.c_str(), path.filename().c_str(), nullptr, nullptr);
            require(handle, "adrenotools could not load Turnip");
#else
            throw std::runtime_error("custom drivers require an Android adrenotools build");
#endif
        } else {
#ifdef __ANDROID__
            handle = dlopen("libvulkan.so", flags);
#else
            handle = dlopen("libvulkan.so.1", flags);
#endif
            if (!handle) throw std::runtime_error(dlerror());
        }
        auto get = reinterpret_cast<PFN_vkGetInstanceProcAddr>(dlsym(handle, "vkGetInstanceProcAddr"));
#endif
        require(get, "missing vkGetInstanceProcAddr");
        auto create = reinterpret_cast<PFN_vkCreateInstance>(get(nullptr, "vkCreateInstance"));
        require(create, "missing vkCreateInstance");
        VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
        app.pApplicationName = "ZeroSR lab";
        app.apiVersion = VK_API_VERSION_1_1;
        VkInstanceCreateInfo ci{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
        ci.pApplicationInfo = &app;
        ZVK(create(&ci, nullptr, &instance));
#define LOAD_I(name)                                                                                             \
    name = reinterpret_cast<PFN_vk##name>(get(instance, "vk" #name));                                            \
    require(name, "missing vk" #name);
        INSTANCE_FUNCTIONS(LOAD_I)
#undef LOAD_I
        uint32_t count = 0;
        ZVK(EnumeratePhysicalDevices(instance, &count, nullptr));
        require(count, "no physical device");
        std::vector<VkPhysicalDevice> list(count);
        ZVK(EnumeratePhysicalDevices(instance, &count, list.data()));
        for (auto gpu : list) {
            VkPhysicalDeviceProperties prop{};
            GetPhysicalDeviceProperties(gpu, &prop);
            if (prop.apiVersion < VK_API_VERSION_1_1) continue;
            uint32_t n = 0;
            GetPhysicalDeviceQueueFamilyProperties(gpu, &n, nullptr);
            std::vector<VkQueueFamilyProperties> q(n);
            GetPhysicalDeviceQueueFamilyProperties(gpu, &n, q.data());
            for (uint32_t i = 0; i < n; ++i) {
                if (!(q[i].queueFlags & VK_QUEUE_COMPUTE_BIT)) continue;
                if (!adapter || prop.deviceType == VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU) {
                    adapter = gpu;
                    info = prop;
                    family = i;
                    bits = q[i].timestampValidBits;
                }
                break;
            }
        }
        require(adapter, "need Vulkan 1.1 compute");
        std::fprintf(diagnostics, "device %s driver %u timestamp_bits %u period_ns %.3f\n", info.deviceName, info.driverVersion,
                    bits, info.limits.timestampPeriod);
        if (driver) {
            VkPhysicalDeviceDriverProperties id{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES};
            VkPhysicalDeviceProperties2 prop{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2};
            prop.pNext = &id;
            GetPhysicalDeviceProperties2(adapter, &prop);
            require(id.driverID == VK_DRIVER_ID_MESA_TURNIP, "Turnip requested, got another driver");
            std::ifstream mappings("/proc/self/maps");
            string line, suffix = string(" ") + driver;
            bool found = false;
            while (std::getline(mappings, line))
                if (line.size() >= suffix.size() &&
                    line.compare(line.size() - suffix.size(), suffix.size(), suffix) == 0)
                    found = true;
            require(found, "requested Turnip file is not mapped");
            std::fprintf(diagnostics, "verified driver %s %s\n", id.driverName, id.driverInfo);
        }
        GetPhysicalDeviceMemoryProperties(adapter, &memory);
        VkPhysicalDeviceFeatures support{}, enabled{};
        GetPhysicalDeviceFeatures(adapter, &support);
        require(support.shaderStorageImageExtendedFormats, "need storage image extended formats");
        enabled.shaderStorageImageExtendedFormats = VK_TRUE;
        float priority = 1;
        VkDeviceQueueCreateInfo q{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
        q.queueFamilyIndex = family;
        q.queueCount = 1;
        q.pQueuePriorities = &priority;
        VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
        di.queueCreateInfoCount = 1;
        di.pQueueCreateInfos = &q;
        di.pEnabledFeatures = &enabled;
        // Target Vulkan 1.1. Half arithmetic is optional and does not
        // require 16-bit buffer storage. Keep the color path at FP32.
        uint32_t extCount = 0;
        ZVK(EnumerateDeviceExtensionProperties(adapter, nullptr, &extCount, nullptr));
        std::vector<VkExtensionProperties> extensions(extCount);
        ZVK(EnumerateDeviceExtensionProperties(adapter, nullptr, &extCount, extensions.data()));
        std::vector<const char *> want;
        if (interop) {
            for (auto item :
                 {VK_KHR_EXTERNAL_MEMORY_FD_EXTENSION_NAME, VK_EXT_EXTERNAL_MEMORY_DMA_BUF_EXTENSION_NAME,
                  VK_EXT_QUEUE_FAMILY_FOREIGN_EXTENSION_NAME}) {
                require(std::any_of(extensions.begin(), extensions.end(),
                                    [&](auto &e) { return !std::strcmp(item, e.extensionName); }),
                        string("missing ") + item);
                want.push_back(item);
            }
        }
        const char *halfExtension = VK_KHR_SHADER_FLOAT16_INT8_EXTENSION_NAME;
        VkPhysicalDeviceShaderFloat16Int8Features half{
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SHADER_FLOAT16_INT8_FEATURES};
        for (auto &ext : extensions)
            if (!std::strcmp(ext.extensionName, halfExtension)) {
                VkPhysicalDeviceFeatures2 query{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
                query.pNext = &half;
                GetPhysicalDeviceFeatures2(adapter, &query);
                if (half.shaderFloat16) {
                    half.shaderInt8 = VK_FALSE;
                    halfEnabled = true;
                    want.push_back(halfExtension);
                    di.pNext = &half;
                }
                break;
            }
        VkPhysicalDevicePipelineExecutablePropertiesFeaturesKHR capture{
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PIPELINE_EXECUTABLE_PROPERTIES_FEATURES_KHR};
        if (captureStats) {
            const char *name = VK_KHR_PIPELINE_EXECUTABLE_PROPERTIES_EXTENSION_NAME;
            require(std::any_of(extensions.begin(), extensions.end(),
                                [&](auto &e) { return !std::strcmp(name, e.extensionName); }),
                    "driver lacks VK_KHR_pipeline_executable_properties");
            VkPhysicalDeviceFeatures2 query{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
            query.pNext = &capture;
            GetPhysicalDeviceFeatures2(adapter, &query);
            require(capture.pipelineExecutableInfo, "driver disabled pipeline executable information");
            capture.pNext = halfEnabled ? &half : nullptr;
            di.pNext = &capture;
            want.push_back(name);
        }
        di.enabledExtensionCount = uint32_t(want.size());
        di.ppEnabledExtensionNames = want.data();
        ZVK(CreateDevice(adapter, &di, nullptr, &device));
#define LOAD_D(name)                                                                                             \
    name = reinterpret_cast<PFN_vk##name>(GetDeviceProcAddr(device, "vk" #name));                                \
    require(name, "missing vk" #name);
        DEVICE_FUNCTIONS(LOAD_D)
#undef LOAD_D
        if (captureStats) {
            executables = reinterpret_cast<PFN_vkGetPipelineExecutablePropertiesKHR>(
                GetDeviceProcAddr(device, "vkGetPipelineExecutablePropertiesKHR"));
            statistics = reinterpret_cast<PFN_vkGetPipelineExecutableStatisticsKHR>(
                GetDeviceProcAddr(device, "vkGetPipelineExecutableStatisticsKHR"));
            require(executables && statistics, "missing executable query functions");
        }
        GetDeviceQueue(device, family, 0, &queue);
    }
};
#undef INSTANCE_FUNCTIONS
#undef DEVICE_FUNCTIONS
} // namespace zsr
