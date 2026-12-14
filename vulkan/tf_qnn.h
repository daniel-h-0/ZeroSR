// Android QNN HTP context runner. Loads the runtime dynamically and registers RPC buffers.
#pragma once
#include <dlfcn.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>

#include <string>
#include <vector>

#include "HTP/QnnHtpDevice.h"
#include "HTP/QnnHtpMem.h"
#include "HTP/QnnHtpPerfInfrastructure.h"
#include "QnnInterface.h"
#include "QnnMem.h"
#include "System/QnnSystemInterface.h"

struct TfQnn {
  QNN_INTERFACE_VER_TYPE api{};
  QNN_SYSTEM_INTERFACE_VER_TYPE sapi{};
  Qnn_LogHandle_t log = nullptr;
  Qnn_BackendHandle_t backend = nullptr;
  Qnn_DeviceHandle_t device = nullptr;
  Qnn_ContextHandle_t ctx = nullptr;
  Qnn_GraphHandle_t graph = nullptr;
  QnnSystemContext_Handle_t sysctx = nullptr;
  QnnHtpDevice_PerfInfrastructure_t pinfra{};
  uint32_t power_id = 0;
  std::vector<uint8_t> bin;
  std::vector<Qnn_Tensor_t> in, out;
  std::vector<Qnn_MemHandle_t> handles;
  uint8_t* block = nullptr;
  size_t total = 0;
  int fd = -1;
  std::string graphs;   // names of the graphs in the binary
  std::string err;

  static void qlog(const char* fmt, QnnLog_Level_t level, uint64_t, va_list args) {
    if (level > QNN_LOG_LEVEL_WARN) return;
    fprintf(stderr, "  qnn[%d] ", (int)level);
    vfprintf(stderr, fmt, args);
    fputc('\n', stderr);
  }
  static size_t type_bytes(Qnn_DataType_t t) {
    switch (t) {
      case QNN_DATATYPE_UFIXED_POINT_8: case QNN_DATATYPE_SFIXED_POINT_8: case QNN_DATATYPE_UINT_8: case QNN_DATATYPE_INT_8:
      case QNN_DATATYPE_BOOL_8: return 1;
      case QNN_DATATYPE_UFIXED_POINT_16: case QNN_DATATYPE_SFIXED_POINT_16: case QNN_DATATYPE_UINT_16: case QNN_DATATYPE_INT_16:
      case QNN_DATATYPE_FLOAT_16: return 2;
      case QNN_DATATYPE_FLOAT_32: case QNN_DATATYPE_UINT_32: case QNN_DATATYPE_INT_32: case QNN_DATATYPE_UFIXED_POINT_32:
      case QNN_DATATYPE_SFIXED_POINT_32: return 4;
      default: return 0;
    }
  }
  static size_t tensor_bytes(const Qnn_Tensor_t& t) {
    size_t n = type_bytes(t.v1.dataType);
    for (uint32_t i = 0; i < t.v1.rank; i++) n *= t.v1.dimensions[i];
    return n;
  }
  bool fail(const char* fmt, ...) {
    char b[256];
    va_list ap; va_start(ap, fmt); vsnprintf(b, sizeof b, fmt, ap); va_end(ap);
    err = b;
    return false;
  }

  // Everything up to a loaded graph with registered tensors. rpc_* are libcdsprpc's rpcmem functions.
  bool load(const char* path, const char* graph_name, void* (*rpc_alloc)(int, uint32_t, int), int (*rpc_to_fd)(void*)) {
    void* lib = dlopen("libQnnHtp.so", RTLD_NOW | RTLD_GLOBAL);
    if (!lib) return fail("libQnnHtp.so: %s", dlerror());
    typedef Qnn_ErrorHandle_t (*GetProviders)(const QnnInterface_t***, uint32_t*);
    GetProviders get = (GetProviders)dlsym(lib, "QnnInterface_getProviders");
    const QnnInterface_t** prov = nullptr; uint32_t np = 0;
    if (!get || get(&prov, &np) != QNN_SUCCESS || !np) return fail("no QNN interface provider");
    api = prov[0]->QNN_INTERFACE_VER_NAME;
    void* slib = dlopen("libQnnSystem.so", RTLD_NOW);
    if (!slib) return fail("libQnnSystem.so: %s", dlerror());
    typedef Qnn_ErrorHandle_t (*SysProviders)(const QnnSystemInterface_t***, uint32_t*);
    SysProviders sget = (SysProviders)dlsym(slib, "QnnSystemInterface_getProviders");
    const QnnSystemInterface_t** sp = nullptr; uint32_t ns = 0;
    if (!sget || sget(&sp, &ns) != QNN_SUCCESS || !ns) return fail("no QNN system interface");
    sapi = sp[0]->QNN_SYSTEM_INTERFACE_VER_NAME;
    if (api.logCreate(qlog, QNN_LOG_LEVEL_WARN, &log) != QNN_SUCCESS) log = nullptr;
    if (api.backendCreate(log, nullptr, &backend) != QNN_SUCCESS) return fail("backendCreate");
    if (api.deviceCreate(log, nullptr, &device) != QNN_SUCCESS) return fail("deviceCreate");
    // power: the service setup (performance mode, DCVS off, sleep disabled, max corners, RPC polling)
    QnnDevice_Infrastructure_t infra = nullptr;
    if (api.deviceGetInfrastructure(&infra) == QNN_SUCCESS && infra) {
      pinfra = ((QnnHtpDevice_Infrastructure_t*)infra)->perfInfra;
      if (pinfra.createPowerConfigId && pinfra.createPowerConfigId(0, 0, &power_id) == QNN_SUCCESS) {
        QnnHtpPerfInfrastructure_PowerConfig_t dcvs; memset(&dcvs, 0, sizeof dcvs);
        dcvs.option = QNN_HTP_PERF_INFRASTRUCTURE_POWER_CONFIGOPTION_DCVS_V3;
        dcvs.dcvsV3Config.contextId = power_id;
        dcvs.dcvsV3Config.setDcvsEnable = 1; dcvs.dcvsV3Config.dcvsEnable = 0;
        dcvs.dcvsV3Config.powerMode = QNN_HTP_PERF_INFRASTRUCTURE_POWERMODE_PERFORMANCE_MODE;
        dcvs.dcvsV3Config.setSleepLatency = 1; dcvs.dcvsV3Config.sleepLatency = 40;
        dcvs.dcvsV3Config.setSleepDisable = 1; dcvs.dcvsV3Config.sleepDisable = 1;
        dcvs.dcvsV3Config.setBusParams = 1;
        dcvs.dcvsV3Config.busVoltageCornerMin = dcvs.dcvsV3Config.busVoltageCornerTarget = dcvs.dcvsV3Config.busVoltageCornerMax = DCVS_VOLTAGE_VCORNER_MAX_VOLTAGE_CORNER;
        dcvs.dcvsV3Config.setCoreParams = 1;
        dcvs.dcvsV3Config.coreVoltageCornerMin = dcvs.dcvsV3Config.coreVoltageCornerTarget = dcvs.dcvsV3Config.coreVoltageCornerMax = DCVS_VOLTAGE_VCORNER_MAX_VOLTAGE_CORNER;
        QnnHtpPerfInfrastructure_PowerConfig_t lat; memset(&lat, 0, sizeof lat);
        lat.option = QNN_HTP_PERF_INFRASTRUCTURE_POWER_CONFIGOPTION_RPC_CONTROL_LATENCY; lat.rpcControlLatencyConfig = 100;
        QnnHtpPerfInfrastructure_PowerConfig_t poll; memset(&poll, 0, sizeof poll);
        poll.option = QNN_HTP_PERF_INFRASTRUCTURE_POWER_CONFIGOPTION_RPC_POLLING_TIME; poll.rpcPollingTimeConfig = 9999;
        const QnnHtpPerfInfrastructure_PowerConfig_t* cfg[] = {&dcvs, &lat, &poll, nullptr};
        if (pinfra.setPowerConfig(power_id, cfg) != QNN_SUCCESS) fprintf(stderr, "qnn: setPowerConfig refused\n");
      }
    }
    FILE* f = fopen(path, "rb");
    if (!f) return fail("%s: cannot open", path);
    fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    bin.resize((size_t)sz);
    bool rd = fread(bin.data(), 1, bin.size(), f) == bin.size();
    fclose(f);
    if (!rd) return fail("%s: short read", path);
    const QnnSystemContext_BinaryInfo_t* binfo = nullptr;
    Qnn_ContextBinarySize_t isz = 0;
    if (sapi.systemContextCreate(&sysctx) != QNN_SUCCESS ||
        sapi.systemContextGetBinaryInfo(sysctx, bin.data(), bin.size(), &binfo, &isz) != QNN_SUCCESS || !binfo)
      return fail("%s: not a readable context binary", path);
    uint32_t ng = 0; const QnnSystemContext_GraphInfo_t* gs = nullptr;
    if (binfo->version == QNN_SYSTEM_CONTEXT_BINARY_INFO_VERSION_1) { ng = binfo->contextBinaryInfoV1.numGraphs; gs = binfo->contextBinaryInfoV1.graphs; }
    else if (binfo->version == QNN_SYSTEM_CONTEXT_BINARY_INFO_VERSION_2) { ng = binfo->contextBinaryInfoV2.numGraphs; gs = binfo->contextBinaryInfoV2.graphs; }
    else if (binfo->version == QNN_SYSTEM_CONTEXT_BINARY_INFO_VERSION_3) { ng = binfo->contextBinaryInfoV3.numGraphs; gs = binfo->contextBinaryInfoV3.graphs; }
    const Qnn_Tensor_t* bi = nullptr; const Qnn_Tensor_t* bo = nullptr; uint32_t ni = 0, no = 0;
    for (uint32_t k = 0; k < ng; k++) {
      const QnnSystemContext_GraphInfo_t& gi = gs[k];
      const char* name = nullptr; const Qnn_Tensor_t* ti = nullptr; const Qnn_Tensor_t* to = nullptr; uint32_t a = 0, b = 0;
      if (gi.version == QNN_SYSTEM_CONTEXT_GRAPH_INFO_VERSION_1) { name = gi.graphInfoV1.graphName; ti = gi.graphInfoV1.graphInputs; a = gi.graphInfoV1.numGraphInputs; to = gi.graphInfoV1.graphOutputs; b = gi.graphInfoV1.numGraphOutputs; }
      else if (gi.version == QNN_SYSTEM_CONTEXT_GRAPH_INFO_VERSION_2) { name = gi.graphInfoV2.graphName; ti = gi.graphInfoV2.graphInputs; a = gi.graphInfoV2.numGraphInputs; to = gi.graphInfoV2.graphOutputs; b = gi.graphInfoV2.numGraphOutputs; }
      else if (gi.version == QNN_SYSTEM_CONTEXT_GRAPH_INFO_VERSION_3) { name = gi.graphInfoV3.graphName; ti = gi.graphInfoV3.graphInputs; a = gi.graphInfoV3.numGraphInputs; to = gi.graphInfoV3.graphOutputs; b = gi.graphInfoV3.numGraphOutputs; }
      if (name) { graphs += graphs.empty() ? "" : ","; graphs += name; }
      if (name && !strcmp(name, graph_name)) { bi = ti; bo = to; ni = a; no = b; }
    }
    if (!bi && !bo) return fail("no graph %s in %s (has: %s)", graph_name, path, graphs.c_str());
    if (api.contextCreateFromBinary(backend, device, nullptr, bin.data(), bin.size(), &ctx, nullptr) != QNN_SUCCESS)
      return fail("contextCreateFromBinary");
    if (api.graphRetrieve(ctx, graph_name, &graph) != QNN_SUCCESS) return fail("graphRetrieve %s", graph_name);
    in.assign(bi, bi + ni); out.assign(bo, bo + no);
    std::vector<Qnn_Tensor_t*> all;
    for (auto& t : in) all.push_back(&t);
    for (auto& t : out) all.push_back(&t);
    std::vector<size_t> offs;
    for (Qnn_Tensor_t* t : all) {
      const size_t n = tensor_bytes(*t);
      if (!n) return fail("tensor %s: unsized type", t->v1.name);
      offs.push_back(total);
      total += (n + 63) & ~(size_t)63;
    }
    total = (total + 4095) & ~(size_t)4095;
    block = (uint8_t*)rpc_alloc(25, 1, (int)total);
    fd = block ? rpc_to_fd(block) : -1;
    if (!block || fd < 0) return fail("rpcmem %zu bytes", total);
    memset(block, 0, total);
    for (size_t i = 0; i < all.size(); i++) {
      Qnn_Tensor_t* t = all[i];
      const size_t n = tensor_bytes(*t);
      if (i < in.size()) for (size_t k = 0; k < n; k++) block[offs[i] + k] = (uint8_t)((k * 2654435761u >> 13) ^ (k >> 3));
      QnnMemHtp_Descriptor_t hd; memset(&hd, 0, sizeof hd);
      hd.type = QNN_HTP_MEM_SHARED_BUFFER; hd.size = total; hd.sharedBufferConfig.fd = fd; hd.sharedBufferConfig.offset = offs[i];
      Qnn_MemDescriptor_t d = QNN_MEM_DESCRIPTOR_INIT;
      d.memShape.numDim = t->v1.rank; d.memShape.dimSize = t->v1.dimensions; d.memShape.shapeConfig = nullptr;
      d.dataType = t->v1.dataType; d.memType = QNN_MEM_TYPE_CUSTOM; d.customInfo = &hd;
      Qnn_MemHandle_t mh = nullptr;
      if (api.memRegister(ctx, &d, 1, &mh) != QNN_SUCCESS) return fail("memRegister %s", t->v1.name);
      handles.push_back(mh);
      t->v1.memType = QNN_TENSORMEMTYPE_MEMHANDLE;
      t->v1.memHandle = mh;
    }
    return true;
  }

  bool execute() {
    return api.graphExecute(graph, in.data(), (uint32_t)in.size(), out.data(), (uint32_t)out.size(), nullptr, nullptr) == QNN_SUCCESS;
  }

  uint64_t block_checksum() const {   // inputs and outputs (the outputs change only if the graph ran)
    uint64_t s = 0;
    for (size_t k = 0; k + 4 <= total; k += 4) s += (uint64_t)(*(const uint32_t*)(block + k)) * (k % 251 + 1);
    return s;
  }

  void unload(void (*rpc_free)(void*)) {
    if (!handles.empty() && api.memDeRegister) api.memDeRegister(handles.data(), (uint32_t)handles.size());
    handles.clear();
    if (ctx) api.contextFree(ctx, nullptr);
    ctx = nullptr; graph = nullptr;
    if (power_id && pinfra.destroyPowerConfigId) pinfra.destroyPowerConfigId(power_id);
    power_id = 0;
    if (device) api.deviceFree(device);
    device = nullptr;
    if (backend) api.backendFree(backend);
    backend = nullptr;
    if (sysctx) sapi.systemContextFree(sysctx);
    sysctx = nullptr;
    if (block) rpc_free(block);
    block = nullptr;
  }
};
