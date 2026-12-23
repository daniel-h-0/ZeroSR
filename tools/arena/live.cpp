// ZeroSR Upscaler Arena. Start with Lines 2 and Lines 3 on the same direct model.
// F1 lists controls. Use --help for windowless comparisons and benchmarks.
#define NOMINMAX
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <windowsx.h>
#include <shellapi.h>
#include <dbghelp.h>
#include <d3d11_1.h>
#include <d3d11_4.h>
#include <d3d12.h>
#include <d3dcompiler.h>
#include <dxgi1_6.h>
#include <d2d1_1.h>
#include <dwrite.h>
#include <wincodec.h>
#include <wrl/client.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <cfloat>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <future>
#include <map>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#include "shared_motion/motion_pair.h"
#include "networks/model.h"
#include "networks/grid.h"
#pragma comment(lib, "dbghelp.lib")

using Microsoft::WRL::ComPtr;
namespace fs = std::filesystem;
struct Fail : std::runtime_error { using std::runtime_error::runtime_error; };
#define OK(x) do { HRESULT hr_ = (x); if (FAILED(hr_)) { char b_[400]; std::snprintf(b_, sizeof b_, "0x%08lx (line %d): %s", (unsigned long)hr_, __LINE__, #x); throw Fail(b_); } } while (0)
using Img = std::vector<unsigned char>;

// ---------------------------------------------------------------- the GPU and its passes
ComPtr<IDXGIAdapter1> adapter;
ComPtr<ID3D11Device> dev;
ComPtr<ID3D11DeviceContext> ctx;
ComPtr<ID3D11Buffer> cb0;
ComPtr<ID3D11SamplerState> smp_lin, smp_pnt;
fs::path here;                            // the program's folder: shaders, tables, libraries and networks beside it
std::string gpu_name;

std::string slurp(const fs::path &p) {
    FILE *f = nullptr; if (_wfopen_s(&f, p.c_str(), L"rb") || !f) return {};
    std::string s; char b[65536]; size_t n; while ((n = fread(b, 1, sizeof b, f)) > 0) s.append(b, n); fclose(f); return s;
}
bool spit(const fs::path &p, const void *d, size_t n) {
    FILE *f = nullptr; if (_wfopen_s(&f, p.c_str(), L"wb") || !f) return false;
    bool ok = fwrite(d, 1, n, f) == n; fclose(f); return ok;
}
uint64_t fnv(const std::string &s, uint64_t h = 1469598103934665603ull) { for (unsigned char c : s) { h ^= c; h *= 1099511628211ull; } return h; }

struct Tex {
    ComPtr<ID3D11Texture2D> t; ComPtr<ID3D11ShaderResourceView> s; ComPtr<ID3D11UnorderedAccessView> u;
    int w = 0, h = 0, n = 0; DXGI_FORMAT f = DXGI_FORMAT_UNKNOWN;
    Tex() = default;
    Tex(int w_, int h_, DXGI_FORMAT f_, int slices = 0) : w(w_), h(h_), n(slices), f(f_) {      // slices > 0: a texture array
        D3D11_TEXTURE2D_DESC d{UINT(w), UINT(h), 1, UINT(slices ? slices : 1), f, {1, 0}, D3D11_USAGE_DEFAULT, D3D11_BIND_SHADER_RESOURCE | D3D11_BIND_UNORDERED_ACCESS, 0, 0};
        OK(dev->CreateTexture2D(&d, nullptr, &t));
        if (slices) {
            D3D11_SHADER_RESOURCE_VIEW_DESC sd{}; sd.Format = f; sd.ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2DARRAY; sd.Texture2DArray = {0, 1, 0, UINT(slices)};
            D3D11_UNORDERED_ACCESS_VIEW_DESC ud{}; ud.Format = f; ud.ViewDimension = D3D11_UAV_DIMENSION_TEXTURE2DARRAY; ud.Texture2DArray = {0, 0, UINT(slices)};
            OK(dev->CreateShaderResourceView(t.Get(), &sd, &s)); OK(dev->CreateUnorderedAccessView(t.Get(), &ud, &u));
        } else { OK(dev->CreateShaderResourceView(t.Get(), nullptr, &s)); OK(dev->CreateUnorderedAccessView(t.Get(), nullptr, &u)); }
    }
    explicit operator bool() const { return t != nullptr; }
};
int bytes_of(DXGI_FORMAT f) {
    switch (f) {
    case DXGI_FORMAT_R32G32B32A32_FLOAT: return 16;
    case DXGI_FORMAT_R32G32_FLOAT:
    case DXGI_FORMAT_R16G16B16A16_FLOAT: return 8;
    case DXGI_FORMAT_R32_FLOAT:
    case DXGI_FORMAT_R16G16_FLOAT:
    case DXGI_FORMAT_R8G8B8A8_UNORM:
    case DXGI_FORMAT_B8G8R8A8_UNORM: return 4;
    case DXGI_FORMAT_R16_FLOAT:
    case DXGI_FORMAT_R8G8_UNORM: return 2;
    case DXGI_FORMAT_R8_UNORM: return 1;
    default: throw Fail("unsupported texture transfer format");
    }
}
Img read(const Tex &t, int slice = 0) {
    static std::map<std::string, ComPtr<ID3D11Texture2D>> st;
    auto &s = st[std::to_string(t.w) + "x" + std::to_string(t.h) + "f" + std::to_string(t.f)];
    if (!s) { D3D11_TEXTURE2D_DESC d{UINT(t.w), UINT(t.h), 1, 1, t.f, {1, 0}, D3D11_USAGE_STAGING, 0, D3D11_CPU_ACCESS_READ, 0}; OK(dev->CreateTexture2D(&d, nullptr, &s)); }
    ctx->CopySubresourceRegion(s.Get(), 0, 0, 0, 0, t.t.Get(), UINT(slice), nullptr);
    D3D11_MAPPED_SUBRESOURCE m; OK(ctx->Map(s.Get(), 0, D3D11_MAP_READ, 0, &m));
    const int b = bytes_of(t.f); Img o(size_t(t.w) * t.h * b);
    for (int y = 0; y < t.h; ++y) memcpy(&o[size_t(y) * t.w * b], (char *)m.pData + size_t(y) * m.RowPitch, size_t(t.w) * b);
    ctx->Unmap(s.Get(), 0);
    return o;
}
void upload(const Tex &t, const void *d, int slice = 0) { ctx->UpdateSubresource(t.t.Get(), UINT(slice), nullptr, d, UINT(t.w * bytes_of(t.f)), 0); }
ComPtr<ID3D11Buffer> make_cb(const void *p, size_t n) {
    std::vector<unsigned char> pad((n + 15) & ~size_t(15)); memcpy(pad.data(), p, n);
    D3D11_BUFFER_DESC d{UINT(pad.size()), D3D11_USAGE_IMMUTABLE, D3D11_BIND_CONSTANT_BUFFER, 0, 0, 0}; D3D11_SUBRESOURCE_DATA s{pad.data()};
    ComPtr<ID3D11Buffer> b; OK(dev->CreateBuffer(&d, &s, &b)); return b;
}
#include "video.h"

// Shaders: all compiled at the start (in parallel), kept in cache\ under a hash of every source file, so a key never stalls.
const char *CS_ENTRIES[] = {"GridFirst", "GridHidden", "Grid15", "Grid20", "Render", "Gray", "Shrink", "Flow", "WideSeeds", "WideFlow", "Median", "Cubic",
                            "HistoryGradient", "HistoryRefine", "HistoryCamera", "HistoryConsensus", "HistoryCut", "HistoryResolve", "HistorySamples", "HistoryProject", "HistoryCorrect", "HistoryFinish", "InverseArea", "ArtInverseArea",
                            "Crossing", "ZsrHistoryCut", "ZsrHistoryResolve", "ZsrHistoryFinish", "ZsrHistoryContour",
                            "R2HistoryConsensus", "R2HistoryCut", "R2HistoryResolve", "R2HistoryContour",
                            "LineHistoryGradient", "LineHistoryBridge", "LineHistoryRefine", "LineHistoryConsensus", "LineHistoryCut", "LineHistoryResolve", "LineHistoryContour",
                            "Line2HistoryCamera", "Line2HistoryConsensus", "Line2HistoryResolve",
                            "Line4HistoryCamera", "Line4HistoryConsensus", "Line4HistoryResolve", "Line4HistoryContour",
                            "Line3HistoryCamera", "Line3HistoryConsensus", "Line3HistoryResolve",
                            "PvtHistoryCamera", "PvtHistoryConsensus", "P2HistoryCamera", "P2HistoryConsensus",
                            "Bilin", "Mitch", "Resample", "NnLuma", "NnConv1", "NnConv16", "NnAdd", "NnConvOut", "NnLast", "FoldY", "DirectY", "DirectY20", "CnnConv", "CnnConvG", "CnnConv3", "CnnAdd", "VideoArea"};
std::map<std::string, ComPtr<ID3D11ComputeShader>> css;
ComPtr<ID3D11VertexShader> show_vs;
ComPtr<ID3D11PixelShader> show_ps;
bool fsr1 = false, gsr = false, smaa = false;
std::string source_key() {
    std::string all;
    for (const char *f : {"grid.hlsl", "live.hlsl", "lab.hlsl", "crossing.hlsl", "history.hlsl", "turn.hlsl", "recurrent_camera.hlsl", "recurrent.hlsl", "recurrent_weights.hlsl", "stroke_weights.hlsl", "history_weights.hlsl", "phase_weights.hlsl", "resolve_weights.hlsl", "matched_weights.hlsl", "lines.hlsl", "line_weights.hlsl", "area_weights.hlsl", "art_area_weights.hlsl"}) {
        std::string s = slurp(here / f);
        if (s.empty()) throw Fail(std::string(f) + " is missing. Extract the entire tools archive before running live.exe.");
        all += s;
    }
    auto available = [&](std::initializer_list<const char *> files) {
        for (auto name : files) if (!fs::is_regular_file(here / name)) return false;
        for (auto name : files) all += name + slurp(here / name);
        return true;
    };
    fsr1 = available({"ffx_a.h", "ffx_fsr1.h"});
    gsr = available({"sgsr1.h"});
    smaa = available({"SMAA.hlsl", "area.rg", "search.r"});
    char b[32]; std::snprintf(b, sizeof b, "%016llx", (unsigned long long)fnv(all)); return b;
}
ComPtr<ID3DBlob> compile_blob(const std::string &key, const std::string &entry, const char *target) {
    fs::path f = here / "cache" / (entry + "_" + key + ".cso");
    std::string kept = slurp(f);
    ComPtr<ID3DBlob> b;
    if (!kept.empty()) { OK(D3DCreateBlob(kept.size(), &b)); memcpy(b->GetBufferPointer(), kept.data(), kept.size()); return b; }
    ComPtr<ID3DBlob> e;
    // Training shaders are compiled only for an explicit data collection run.
    const bool art = entry == "ArtInverseArea";
    const bool resolve = entry.rfind("ZsrHistory",0) == 0;
    const D3D_SHADER_MACRO fit[] = {{art ? "ART_AREA" : "ZSR_RESOLVE","1"}, {nullptr,nullptr}};
    const D3D_SHADER_MACRO matched[] = {{"ZSR_RESOLVE","1"}, {"ZSR_SUPPORT","1"}, {"ZSR_MATCH","1"}, {nullptr,nullptr}};
    const D3D_SHADER_MACRO pivot[] = {{"ZSR_RESOLVE","1"}, {"ZSR_SUPPORT","1"}, {"ZSR_MATCH","1"},
                                      {"ZSR_PIVOT","1"}, {nullptr,nullptr}};
    const D3D_SHADER_MACRO pivot2[] = {{"ZSR_RESOLVE","1"}, {"ZSR_SUPPORT","1"}, {"ZSR_MATCH","1"},
                                       {"ZSR_PIVOT","1"}, {"ZSR_PIVOT2","1"}, {nullptr,nullptr}};
    const D3D_SHADER_MACRO lines[] = {{"ZSR_RESOLVE","1"}, {"ZSR_SUPPORT","1"}, {"ZSR_MATCH","1"},
                                      {"ZSR_PIVOT","1"}, {"ZSR_PIVOT2","1"}, {"ZSR_LINES","1"}, {nullptr,nullptr}};
    const D3D_SHADER_MACRO lines2[] = {{"ZSR_RESOLVE","1"}, {"ZSR_SUPPORT","1"}, {"ZSR_MATCH","1"},
                                       {"ZSR_PIVOT","1"}, {"ZSR_PIVOT2","1"}, {"ZSR_LINES","1"},
                                       {"ZSR_LINES2","1"}, {nullptr,nullptr}};
    const D3D_SHADER_MACRO lines3[] = {{"ZSR_RESOLVE","1"}, {"ZSR_SUPPORT","1"}, {"ZSR_MATCH","1"},
                                       {"ZSR_PIVOT","1"}, {"ZSR_PIVOT2","1"}, {"ZSR_LINES","1"},
                                       {"ZSR_LINES2","1"}, {"ZSR_LINES3","1"}, {nullptr,nullptr}};
    const D3D_SHADER_MACRO lines4[] = {{"ZSR_RESOLVE","1"}, {"ZSR_SUPPORT","1"}, {"ZSR_MATCH","1"},
                                       {"ZSR_PIVOT","1"}, {"ZSR_PIVOT2","1"}, {"ZSR_LINES","1"},
                                       {"ZSR_LINES2","1"}, {"ZSR_LINES3","1"}, {"ZSR_LINES4","1"}, {nullptr,nullptr}};
    const bool line4 = entry.rfind("Line4History",0) == 0;
    const bool line3 = entry.rfind("Line3History",0) == 0;
    const bool line2 = entry.rfind("Line2History",0) == 0;
    const bool line = entry.rfind("LineHistory",0) == 0;
    const bool p2 = entry.rfind("P2History",0) == 0;
    const bool r2 = entry.rfind("R2History",0) == 0;
    const bool pvt = entry.rfind("PvtHistory",0) == 0;
    const char *function = art ? "InverseArea" : entry.c_str() + (line2 || line3 || line4 ? 5 : line ? 4 : resolve || pvt ? 3 : r2 || p2 ? 2 : 0);
    const auto *defs = line4 ? lines4 : line3 ? lines3 : line2 ? lines2 : line ? lines : p2 ? pivot2 : pvt ? pivot : r2 ? matched : art || resolve ? fit : nullptr;
    std::vector<D3D_SHADER_MACRO> macros;
    if (defs) while (defs->Name) macros.push_back(*defs++);
    if (fsr1) macros.push_back({"ZSR_FSR1","1"});
    if (gsr) macros.push_back({"ZSR_GSR","1"});
    if (smaa) macros.push_back({"ZSR_SMAA","1"});
    const bool grid = entry.rfind("Grid",0)==0;
    if (grid) {
        function = "Grid";
        macros.push_back({"ZSR_ARENA","1"});
        macros.push_back({"GRID_FIRST",entry=="GridFirst" ? "1" : "0"});
        macros.push_back({"GRID_PHASES",entry=="Grid15" ? "3" : entry=="Grid20" ? "2" : "0"});
    }
    macros.push_back({nullptr,nullptr});
    HRESULT hr = D3DCompileFromFile((here / (grid ? "grid.hlsl" : "live.hlsl")).c_str(), macros.data(), D3D_COMPILE_STANDARD_FILE_INCLUDE,
                                    function, target, D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &b, &e);
    if (FAILED(hr)) throw Fail(entry + ": " + (e ? std::string((char *)e->GetBufferPointer()) : "compile failed"));
    spit(f, b->GetBufferPointer(), b->GetBufferSize());
    return b;
}
void compile_all(bool window) {
    const std::string key = source_key();
    fs::create_directories(here / "cache");
    std::vector<std::pair<std::string, const char *>> jobs;
    for (const char *e : CS_ENTRIES) jobs.push_back({e, "cs_5_0"});
    if (fsr1) for (auto e : {"Easu","Rcas"}) jobs.push_back({e,"cs_5_0"});
    if (gsr) for (auto e : {"Gsr","GsrQ"}) jobs.push_back({e,"cs_5_0"});
    if (smaa) for (auto e : {"SmaaEdges","SmaaWeights","SmaaBlend"}) jobs.push_back({e,"cs_5_0"});
    if (window) { jobs.push_back({"ShowVS", "vs_5_0"}); jobs.push_back({"ShowPS", "ps_5_0"}); }
    int fresh = 0; for (auto &j : jobs) if (!fs::exists(here / "cache" / (j.first + "_" + key + ".cso"))) ++fresh;
    if (fresh) std::printf("compiling %d shaders (once; kept in cache\\)...\n", fresh);
    std::vector<std::future<ComPtr<ID3DBlob>>> f;
    for (auto &j : jobs) f.push_back(std::async(std::launch::async, compile_blob, key, j.first, j.second));
    for (size_t i = 0; i < jobs.size(); ++i) {
        ComPtr<ID3DBlob> b = f[i].get();
        if (!strcmp(jobs[i].second, "cs_5_0")) OK(dev->CreateComputeShader(b->GetBufferPointer(), b->GetBufferSize(), nullptr, &css[jobs[i].first]));
        else if (!strcmp(jobs[i].second, "vs_5_0")) OK(dev->CreateVertexShader(b->GetBufferPointer(), b->GetBufferSize(), nullptr, &show_vs));
        else OK(dev->CreatePixelShader(b->GetBufferPointer(), b->GetBufferSize(), nullptr, &show_ps));
    }
}
struct B {                                // what a pass reads (t), writes (u) and its constant buffers above b0 (c)
    static constexpr UINT inputs = 19;
    std::array<ID3D11ShaderResourceView *, inputs> t{}; std::array<ID3D11UnorderedAccessView *, 8> u{}; std::array<ID3D11Buffer *, 6> c{};
    B &T(int i, const Tex &x) { t[i] = x.s.Get(); return *this; }
    B &T(int i, ID3D11ShaderResourceView *x) { t[i] = x; return *this; }
    B &U(int i, const Tex &x) { u[i] = x.u.Get(); return *this; }
    B &C(int i, ID3D11Buffer *x) { c[i] = x; return *this; }
};
void run(const char *name, const B &b, int w, int h, int d = 1) {
    auto it = css.find(name); if (it == css.end()) throw Fail(std::string("no shader ") + name);
    ctx->CSSetShader(it->second.Get(), nullptr, 0);
    ID3D11SamplerState *s[2] = {smp_lin.Get(), smp_pnt.Get()}; ctx->CSSetSamplers(0, 2, s);
    ID3D11Buffer *c[6] = {cb0.Get(), b.c[1], b.c[2], b.c[3], b.c[4], b.c[5]}; ctx->CSSetConstantBuffers(0, 6, c);
    ctx->CSSetUnorderedAccessViews(0, 8, b.u.data(), nullptr);
    ctx->CSSetShaderResources(0, B::inputs, b.t.data());
    ctx->Dispatch(UINT((w + 7) / 8), UINT((h + 7) / 8), UINT(d));
    ID3D11UnorderedAccessView *nu[8]{}; ID3D11ShaderResourceView *ns[B::inputs]{};
    ctx->CSSetUnorderedAccessViews(0, 8, nu, nullptr); ctx->CSSetShaderResources(0, B::inputs, ns);
}

// ---------------------------------------------------------------- the test world (lab.hlsl's constants and lab.cpp's camera paths)
struct V3 { float x, y, z; };
struct Consts {
    V3 cam; float time; V3 fwd; float tan_half; V3 rgt; float aspect; V3 up; float lod_height;
    V3 cam0; unsigned spp; V3 fwd0; unsigned level; V3 rgt0; unsigned flags; V3 up0; float knob;
    float res[2], shift[2]; float hom[12]; float dt, pad3[3];
};
static_assert(sizeof(Consts) % 16 == 0);
void set(const Consts &c) { ctx->UpdateSubresource(cb0.Get(), 0, nullptr, &c, 0, 0); }
struct Pose { V3 p; float yaw, pitch; };
Pose pose(int scene, float f) {           // lab.cpp's: 0 still, 1 a slow turn (0.4 px a lab frame), 2 a turn (7 px), 3 walking
    Pose q{{0, 1.6f, 0}, 0, -0.03f};
    if (scene == 1) q.yaw = -0.02f + 0.00061f * f;
    if (scene == 2) { q.yaw = -0.22f + 0.0105f * f; q.pitch += 0.0007f * f; }
    if (scene == 3) { q.p.z = 0.05f * f - 1; q.p.x = 0.06f * std::sin(f * 0.11f); q.p.y += 0.02f * std::sin(f * 0.23f); q.yaw = 0.03f * std::sin(f * 0.07f); }
    return q;
}
void basis(const Pose &q, V3 &f, V3 &r, V3 &u) {
    float cy = std::cos(q.yaw), sy = std::sin(q.yaw), cp = std::cos(q.pitch), sp = std::sin(q.pitch);
    f = {sy * cp, sp, cy * cp}; r = {cy, 0, -sy}; u = {-sy * sp, cp, -cy * sp};
}
const char *SCENES[] = {"still", "slow turn", "turn", "walking", "free (arrows, middle-drag)"};
const float SCENE_SPAN[] = {1, 240, 60, 100, 1};   // lab frames before a path turns back
const int WORLD_SCENES = 5;               // then the videos: videos.txt beside the program, files dropped on the window, --video
struct VideoScene { std::wstring path; std::unique_ptr<Video> v; };
std::vector<VideoScene> vscenes;
ComPtr<ID3D11Buffer> cb_video;

// ---------------------------------------------------------------- pictures in and out (WIC)
ComPtr<IWICImagingFactory> wic;
bool save_png(const fs::path &p, const unsigned char *px, int w, int h, bool bgra) {
    if (!wic) return false;
    std::vector<unsigned char> b(size_t(w) * h * 4);
    for (size_t i = 0; i < size_t(w) * h; ++i) { b[i * 4] = px[i * 4 + (bgra ? 0 : 2)]; b[i * 4 + 1] = px[i * 4 + 1]; b[i * 4 + 2] = px[i * 4 + (bgra ? 2 : 0)]; b[i * 4 + 3] = 255; }
    ComPtr<IWICStream> s; ComPtr<IWICBitmapEncoder> e; ComPtr<IWICBitmapFrameEncode> fr;
    if (FAILED(wic->CreateStream(&s)) || FAILED(s->InitializeFromFilename(p.c_str(), GENERIC_WRITE))) return false;
    if (FAILED(wic->CreateEncoder(GUID_ContainerFormatPng, nullptr, &e)) || FAILED(e->Initialize(s.Get(), WICBitmapEncoderNoCache))) return false;
    if (FAILED(e->CreateNewFrame(&fr, nullptr)) || FAILED(fr->Initialize(nullptr)) || FAILED(fr->SetSize(UINT(w), UINT(h)))) return false;
    WICPixelFormatGUID f = GUID_WICPixelFormat32bppBGRA; fr->SetPixelFormat(&f);
    if (FAILED(fr->WritePixels(UINT(h), UINT(w * 4), UINT(b.size()), b.data())) || FAILED(fr->Commit()) || FAILED(e->Commit())) return false;
    return true;
}
Img load_image(const fs::path &p, int &w, int &h) {   // RGBA, 8 bits
    ComPtr<IWICBitmapDecoder> d; ComPtr<IWICBitmapFrameDecode> fr; ComPtr<IWICFormatConverter> c;
    OK(wic->CreateDecoderFromFilename(p.c_str(), nullptr, GENERIC_READ, WICDecodeMetadataCacheOnDemand, &d));
    OK(d->GetFrame(0, &fr)); UINT a, b; OK(fr->GetSize(&a, &b)); w = int(a); h = int(b);
    OK(wic->CreateFormatConverter(&c)); OK(c->Initialize(fr.Get(), GUID_WICPixelFormat32bppRGBA, WICBitmapDitherTypeNone, nullptr, 0, WICBitmapPaletteTypeCustom));
    Img o(size_t(w) * h * 4); OK(c->CopyPixels(nullptr, UINT(w * 4), UINT(o.size()), o.data())); return o;
}

// ---------------------------------------------------------------- ArtCNN C4F16 as the Thor's mode 8 runs it (8 bits)
struct LayerCB { float nw[576][4]; float nb[4][4]; float nq[4]; };
ComPtr<ID3D11Buffer> nq_cb(float a, float b, float c, float d) {   // a pass that reads only nq: the whole NetLayer block all the same (a shorter buffer reads as zeros past its end)
    auto L = std::make_unique<LayerCB>(); memset(L.get(), 0, sizeof(LayerCB)); L->nq[0] = a; L->nq[1] = b; L->nq[2] = c; L->nq[3] = d; return make_cb(L.get(), sizeof(LayerCB));
}
struct Mode8 { bool ok = false; std::string why; ComPtr<ID3D11Buffer> conv[7], add, luma, last, last_y; };
Mode8 load_mode8(const fs::path &file) {
    Mode8 m; std::string text = slurp(file);
    if (text.empty()) { m.why = file.filename().string() + " is missing"; return m; }
    std::map<std::string, std::pair<double, double>> act; std::map<std::string, std::vector<double>> ws; std::map<std::string, std::vector<long long>> vs, bs;
    size_t at = 0;
    while (at < text.size()) {
        size_t e = text.find('\n', at); if (e == std::string::npos) e = text.size();
        std::string line = text.substr(at, e - at); at = e + 1;
        if (line.empty() || line[0] == '#') continue;
        char kind[8], name[16]; int used = 0;
        if (std::sscanf(line.c_str(), "%7s %15s%n", kind, name, &used) != 2) continue;
        const char *p = line.c_str() + used; char *q;
        if (!strcmp(kind, "act")) { double s = std::strtod(p, &q); double o = std::strtod(q, &q); act[name] = {s, o}; continue; }
        for (;;) {
            if (!strcmp(kind, "w")) { double v = std::strtod(p, &q); if (q == p) break; ws[name].push_back(v); }
            else { long long v = std::strtoll(p, &q, 10); if (q == p) break; (!strcmp(kind, "v") ? vs : bs)[name].push_back(v); }
            p = q;
        }
    }
    for (int i = 0; i < 7; ++i) {
        const std::string n = "c" + std::to_string(i), src = i == 0 ? "in8" : i == 6 ? "s" : "c" + std::to_string(i - 1);
        const int cin = i == 0 ? 4 : 16, cout = i == 6 ? 4 : 16;
        if (ws[n].size() != size_t(cout) || vs[n].size() != size_t(9 * cin * cout) || bs[n].size() != size_t(cout) || !act.count(src) || !act.count(n)) { m.why = file.filename().string() + ": layer " + n + " is incomplete"; return m; }
        auto L = std::make_unique<LayerCB>(); memset(L.get(), 0, sizeof(LayerCB));
        for (int t = 0; t < 9; ++t) for (int ci = 0; ci < (i == 0 ? 1 : 16); ++ci) for (int co = 0; co < cout; ++co)
            L->nw[(t * 16 + ci) * 4 + co / 4][co % 4] = float(double(vs[n][(size_t(t) * cin + ci) * cout + co]) * ws[n][co]);
        for (int co = 0; co < cout; ++co) L->nb[co / 4][co % 4] = float(double(bs[n][co]) * act[src].first * ws[n][co]);
        L->nq[0] = float(act[n].first); L->nq[1] = float(act[n].second); L->nq[3] = 1;
        m.conv[i] = make_cb(L.get(), sizeof(LayerCB));
    }
    if (!act.count("s")) { m.why = "no encoding for the skip"; return m; }
    m.add = nq_cb(float(act["s"].first), float(act["s"].second), 0, 1);
    m.luma = nq_cb(0, 0, 0, 1);
    m.last = nq_cb(0, 0, 0, 0);
    m.last_y = nq_cb(0, 0, 1, 0);
    m.ok = true; return m;
}

// ---------------------------------------------------------------- any network in cnn_export.py's format (floating point)
// gw/gc: the faster form (CnnConvG) in groups of up to four output slices, each group's weights in a 64 KB constant buffer
struct CnnOp { int type, src, a, b, k, cin, cout; ComPtr<ID3D11Buffer> cb; std::vector<ComPtr<ID3D11Buffer>> gw, gc; };
const int CNN_G = 4;                      // output slices a thread of CnnConvG computes (CG in live.hlsl)
struct Cnn { std::vector<ComPtr<ID3D11Buffer>> grid; bool ok = false; int directSide = 0; std::string file, name, family, why; double macs = 0; int widest = 0; std::vector<CnnOp> ops; int out_op = -1; ComPtr<ID3D11ShaderResourceView> w; std::vector<int> chans; };
Cnn load_cnn(const fs::path &file, bool direct = false) {
    Cnn n; n.file = file.filename().string(); n.directSide = direct ? (file.extension()==L".z20" ? 4 : 3) : 0;
    std::string d; size_t at = 0;
    auto u32 = [&]() -> uint32_t { if (at + 4 > d.size()) throw Fail("short"); uint32_t v; memcpy(&v, &d[at], 4); at += 4; return v; };
    auto f32s = [&](size_t k) { if (at + 4 * k > d.size()) throw Fail("short"); std::vector<float> v(k); memcpy(v.data(), &d[at], 4 * k); at += 4 * k; return v; };
    try {
        std::vector<direct15::Layer> layers;
        uint32_t nops;
        if (direct) {
            std::ifstream input(file);
            if (!input) throw Fail("cannot open direct model");
            layers = direct15::read(input,n.directSide);
            nops = uint32_t(layers.size());
            n.out_op = int(nops)-1;
        } else {
            d = slurp(file);
            if (d.size() < 12 || d.compare(0, 4, "CNN1")) throw Fail("not a CNN1 file");
            at = 4; nops = u32(); n.out_op = int(u32());
        }
        std::vector<float> all; n.chans = {direct ? 4 : 1};
        for (uint32_t i = 0; i < nops; ++i) {
            CnnOp o{}; o.type = direct ? 1 : int(u32());
            uint32_t cbv[12]{};
            if (o.type == 1) {
                uint32_t actk, pad;
                if (direct) {
                    o.src = int(i); o.k = 3; o.cin = layers[i].inputs; o.cout = layers[i].outputs;
                    actk = i+1 < nops ? 1 : 0;
                    pad = 1;
                } else {
                    o.src = int(u32()); o.k = int(u32()); o.cin = int(u32()); o.cout = int(u32());
                    actk = u32(); pad = u32();
                }
                if (actk > 3) throw Fail("unsupported CNN activation");
                if (o.src < 0 || o.src >= int(n.chans.size()) || n.chans[o.src] != o.cin) throw Fail("op " + std::to_string(i) + " reads a tensor of another size");
                auto w = direct ? std::move(layers[i].weights) : f32s(size_t(o.k) * o.k * o.cin * o.cout);
                auto b = direct ? std::vector<float>(o.cout) : f32s(size_t(o.cout));
                auto al = actk == 2 ? f32s(size_t(o.cout)) : std::vector<float>();
                const int ci4 = (o.cin + 3) / 4, co4 = (o.cout + 3) / 4, taps = o.k * o.k;
                while (all.size() % 4) all.push_back(0);
                const size_t woff = all.size() / 4; all.resize(all.size() + size_t(taps) * ci4 * 4 * co4 * 4, 0.f);
                for (int t = 0; t < taps; ++t) for (int ci = 0; ci < o.cin; ++ci) for (int co = 0; co < o.cout; ++co)
                    all[(woff + (size_t(t) * ci4 + ci / 4) * 4 * co4 + size_t(ci % 4) * co4 + co / 4) * 4 + co % 4] = w[(size_t(t) * o.cin + ci) * o.cout + co];
                const size_t boff = all.size() / 4; all.resize(all.size() + size_t(co4) * 4, 0.f);
                for (int co = 0; co < o.cout; ++co) all[boff * 4 + co] = b[co];
                size_t aoff = 0;
                if (actk == 2) { aoff = all.size() / 4; all.resize(all.size() + size_t(co4) * 4, 0.f); for (int co = 0; co < o.cout; ++co) all[aoff * 4 + co] = al[co]; }
                // CNN1 activation 3 is a clamp to [0,1] even on hidden layers.
                // Direct models return signed residuals. Clip only after adding the cubic base.
                const bool clip = actk == 3 || (!direct && i == uint32_t(n.out_op));
                uint32_t v[12] = {uint32_t(o.k), uint32_t(ci4), uint32_t(co4), actk, pad, uint32_t(woff), uint32_t(boff), uint32_t(aoff), clip, 0, 0, 0};
                memcpy(cbv, v, sizeof v);
                const size_t nw = size_t(taps) * ci4 * 4 * CNN_G;       // CnnConvG: [tap][input slice][input component][slice], bias, slopes
                if (nw + 2 * CNN_G <= 4096) for (int g0 = 0; g0 < co4; g0 += CNN_G) {
                    std::vector<float> c(4096 * 4, 0.f);
                    for (int t = 0; t < taps; ++t) for (int ci = 0; ci < o.cin; ++ci) for (int g = 0; g < CNN_G; ++g) for (int j = 0; j < 4; ++j) {
                        const int co = (g0 + g) * 4 + j; if (co >= o.cout) continue;
                        c[(((size_t(t) * ci4 + ci / 4) * 4 + ci % 4) * CNN_G + g) * 4 + j] = w[(size_t(t) * o.cin + ci) * o.cout + co];
                    }
                    for (int g = 0; g < CNN_G; ++g) for (int j = 0; j < 4; ++j) {
                        const int co = (g0 + g) * 4 + j; if (co >= o.cout) continue;
                        c[(nw + g) * 4 + j] = b[co]; if (actk == 2) c[(nw + CNN_G + g) * 4 + j] = al[co];
                    }
                    o.gw.push_back(make_cb(c.data(), c.size() * 4));
                    uint32_t gv[12]; memcpy(gv, v, sizeof v); gv[9] = uint32_t(std::min(CNN_G, co4 - g0)); gv[10] = uint32_t(g0);
                    o.gc.push_back(make_cb(gv, sizeof gv));
                }
                n.chans.push_back(o.cout); n.macs += double(taps) * o.cin * o.cout; n.widest = std::max({n.widest, o.cin, o.cout});
            } else if (o.type == 2) {
                o.a = int(u32()); o.b = int(u32());
                if (o.a >= int(n.chans.size()) || o.b >= int(n.chans.size()) || n.chans[o.a] != n.chans[o.b]) throw Fail("an add of tensors of other sizes");
                o.cout = n.chans[o.a];
                uint32_t v[12] = {0, 0, uint32_t((o.cout + 3) / 4), 0, 0, 0, 0, 0, i == uint32_t(n.out_op), 0, 0, 0}; memcpy(cbv, v, sizeof v);
                n.chans.push_back(o.cout);
            } else throw Fail("unknown op " + std::to_string(o.type));
            o.cb = make_cb(cbv, sizeof cbv);
            n.ops.push_back(std::move(o));
        }
        if (n.out_op < 0 || n.out_op >= int(nops) || n.chans[n.out_op + 1] != (direct ? n.directSide*n.directSide : 4)) throw Fail("unexpected output channel count");
        if (direct) n.macs /= 4;  // The UI reports operations per source pixel.
        if (all.empty()) all.resize(4);
        D3D11_BUFFER_DESC bd{UINT(all.size() * 4), D3D11_USAGE_IMMUTABLE, D3D11_BIND_SHADER_RESOURCE, 0, D3D11_RESOURCE_MISC_BUFFER_STRUCTURED, 16};
        D3D11_SUBRESOURCE_DATA sd{all.data()}; ComPtr<ID3D11Buffer> buf; OK(dev->CreateBuffer(&bd, &sd, &buf));
        OK(dev->CreateShaderResourceView(buf.Get(), nullptr, &n.w));
        n.ok = true;
    } catch (const std::exception &e) { n.why = n.file + ": " + e.what(); }
    return n;
}

// ---------------------------------------------------------------- the ways to compare
enum Kind { NATIVE, BILIN, CATROM, MITCH, EASU, EASU_RCAS, GSR, GSRQ, SMAA, MODE8, CNN, TRUTH, HISTORY };
bool is_temporal(Kind k) { return k == HISTORY; }
struct Way { Kind kind; std::string name, note; int vk = 0; std::string keyname; int arg = 0; };
std::vector<Way> ways;
std::vector<Cnn> cnns;
Mode8 mode8[2];                           // [0] from 540p (artcnn_quant_540.txt), [1] from 720p

struct Timer {
    double last = -1;
    ComPtr<ID3D11Query> dis[4], t0[4], t1[4]; bool used[4]{}; int i = 0, seen = 0; double ms = -1;   // the first 3 (a way's warm-up) not counted
    void begin() {
        if (!dis[0]) for (int k = 0; k < 4; ++k) { D3D11_QUERY_DESC d{D3D11_QUERY_TIMESTAMP_DISJOINT, 0}, t{D3D11_QUERY_TIMESTAMP, 0}; OK(dev->CreateQuery(&d, &dis[k])); OK(dev->CreateQuery(&t, &t0[k])); OK(dev->CreateQuery(&t, &t1[k])); }
        ctx->Begin(dis[i].Get()); ctx->End(t0[i].Get());
    }
    void end() {
        last = -1;
        ctx->End(t1[i].Get()); ctx->End(dis[i].Get()); used[i] = true; i = (i + 1) & 3;
        if (!used[i]) return;
        D3D11_QUERY_DATA_TIMESTAMP_DISJOINT d{}; UINT64 a = 0, b = 0;
        if (ctx->GetData(dis[i].Get(), &d, sizeof d, D3D11_ASYNC_GETDATA_DONOTFLUSH) == S_OK && ctx->GetData(t0[i].Get(), &a, 8, D3D11_ASYNC_GETDATA_DONOTFLUSH) == S_OK &&
            ctx->GetData(t1[i].Get(), &b, 8, D3D11_ASYNC_GETDATA_DONOTFLUSH) == S_OK) {
            used[i] = false;
            if (!d.Disjoint && d.Frequency && ++seen > 3) { last = double(b - a) * 1000.0 / double(d.Frequency); ms = ms < 0 ? last : ms * 0.9 + last * 0.1; }
        }
    }
};
void gpu_wait() {                         // until the GPU has done everything sent so far
    static ComPtr<ID3D11Query> done; if (!done) { D3D11_QUERY_DESC q{D3D11_QUERY_EVENT, 0}; OK(dev->CreateQuery(&q, &done)); }
    ctx->End(done.Get()); BOOL ok = FALSE; while (ctx->GetData(done.Get(), &ok, sizeof ok, 0) == S_FALSE) SwitchToThread();
}
// Keep Direct2D and the video decoder in the same device lock order.
struct DeviceLock {
    ComPtr<ID3D11Multithread> m;
    DeviceLock() { static const bool off = std::getenv("LIVE_NO_DEVICE_LOCK") != nullptr; if (!off && SUCCEEDED(ctx.As(&m))) m->Enter(); else m.Reset(); }
    ~DeviceLock() { if (m) m->Leave(); }
    DeviceLock(const DeviceLock &) = delete; DeviceLock &operator=(const DeviceLock &) = delete;
};
struct Side {
    struct History {
        Tex low, high, earlier[2];
        long long frame = -10;
        int way = -1, age = 0;
        bool vivid = false;
    } history;
    int way = 0; Tex out; Timer timer; double ms = -1; std::string err; bool reset = true;
    std::string detail;                   // what the active reconstruction is doing
};
Side sides[2];

enum Profile { Rendered, Filtered, Projection, Burst, LinearArea, ResampledArea, DisplayArea, Automatic };
enum class BurstMode { Original, Resolve, Compare, Contour, CompareContour, Resolve2, CompareResolve2, Pivot, ComparePivot, Pivot2, ComparePivot2, Lines, CompareLines, Compare23, Compare34, CompareSintel, CompareGrid, CompareLite };
struct App {
    int iw = 1280, ih = 720, ow = 1920, oh = 1080;
    bool capture_steps = false;
    bool out_window = false;              // O: the result at the window's size (16:9) instead of 1080p
    int scene = 1; double cam_t = 0, obj_t = 0; float speed = 1; bool paused = false, hud = true, cart = true; int spp = 1;
    Pose now{}, prev{}, freecam{{0, 1.6f, 0}, 0, -0.03f}; float step = 0.5f; long long frame = 0;
    int motion = 1;           // M: the dense flow from the pictures (1) or none (0); never the game's own data
    Profile reconstruction = Rendered;
    BurstMode burst_mode = BurstMode::Original;
    bool fixed_mix = false, skip_refine = false, detail_only = false;   // headless ablations only
    bool phase_train = false, consensus = true, vivid = false, camera_fit = true;
    // Optional endpoint hints for --sr-lab. Interactive runs never set these.
    bool share_search = false, share_camera = false, check_seeds = false;
    bool wide_search = false, bridge_search = false, lines2 = false, lines3 = false, lines4 = false;
    unsigned pair_flags = 0;
    float edge_gain = 1;
    bool split = false, blink = false, loupe = false, loupe_hold = false, info = true, help = false, frozen = false, dragging = false, looking = false;
    bool refreeze = false;                // while frozen: the same frame again, for a way picked (or anything changed) after F
    float split_x = 960, loupe_zoom = 4; int filter = 0; POINT mouse{}, look_from{};
    double vt = 0; std::string vid_err; bool headless = false;   // the video's clock (seconds, counting on across loops)
    bool pic = false; std::vector<fs::path> pics; int pic_i = 0, pic_loaded = -1; double pic_t = 0; float pic_fps = 30; Tex pic_tex; std::string pic_err;
    double frame_ms = 0; int refresh = 0, interval = 1; bool limiter = false; std::string shots_dir;
    std::string note; std::chrono::steady_clock::time_point note_until{};   // a failure outside the ways (a key's work, a frame), shown for a while
} app;
void set_note(const std::string &t) { app.note = t; app.note_until = std::chrono::steady_clock::now() + std::chrono::seconds(10); std::printf("%s\n", t.c_str()); }

// A comparison can use two different consensus rules. Reuse the local fit,
// but each rule needs its own three current-to-previous fields and trust.
struct MotionHistory {
    Tex refined, trust, earlierFlow[2], earlierTrust[2], ambiguity, camera, gradient[2];
    long long prepared = -10;

    void advance(bool burst) {
        if (!refined) {
            trust = Tex(6, 1, DXGI_FORMAT_R32_FLOAT); // Lines also tracks display flags and the source edge profile
            refined = Tex((app.iw+3)/4, (app.ih+3)/4, DXGI_FORMAT_R32G32B32A32_FLOAT);
        }
        if (!burst) return;
        if (!earlierFlow[0]) for (int k=0; k<2; ++k) {
            earlierFlow[k] = Tex(refined.w,refined.h,refined.f);
            earlierTrust[k] = Tex(trust.w,1,trust.f);
        }
        std::swap(earlierFlow[1],earlierFlow[0]);
        std::swap(earlierTrust[1],earlierTrust[0]);
        std::swap(earlierFlow[0],refined);
        std::swap(earlierTrust[0],trust);
    }
};

struct Res {
    Tex color, mtrue, depth, flat, mzero, native, truth, mid, edges, weights, dummy_m, dummy_d, area, search;
    Tex pyr[2][6], fla[6], flb[6];
    Tex samples, candidate, residual, localFlow;
    unsigned trackFrame = 0;
    MotionHistory motion, comparison;
    Tex pair_grid, bridge, grid[2];
    long long refined_at = -10, full_at = -10;
    Tex nin, nc0, na, nb, ns, nans;       // mode 8's tensors (game size)
    std::vector<Tex> pool; std::vector<int> pool_free;   // the networks' tensors
    long long native_at = -1, truth_at = -1, flow_at = -10, flow_ok_at = -10;
    Timer flow_timer; double flow_ms = -1;   // the dense flow's own GPU time, apart from the way it feeds
} R;
const float ZERO4[4]{}, FLAT4[4] = {0.01f, 0.01f, 0.01f, 0.01f};

void drop_temporal(Side &s);
void rebuild() {                          // every texture whose size depends on the game's or the result's size
    const int iw = app.iw, ih = app.ih, ow = app.ow, oh = app.oh;
    R.color = Tex(iw, ih, DXGI_FORMAT_R8G8B8A8_UNORM); R.mtrue = Tex(iw, ih, DXGI_FORMAT_R16G16_FLOAT); R.depth = Tex(iw, ih, DXGI_FORMAT_R32_FLOAT);
    R.flat = Tex(iw, ih, DXGI_FORMAT_R32_FLOAT); R.mzero = Tex(iw, ih, DXGI_FORMAT_R16G16_FLOAT);
    ctx->ClearUnorderedAccessViewFloat(R.flat.u.Get(), FLAT4); ctx->ClearUnorderedAccessViewFloat(R.mzero.u.Get(), ZERO4);
    for (Tex *t : {&R.native, &R.truth, &R.mid, &R.edges, &R.weights}) *t = Tex(ow, oh, DXGI_FORMAT_R8G8B8A8_UNORM);
    R.dummy_m = Tex(ow, oh, DXGI_FORMAT_R16G16_FLOAT); R.dummy_d = Tex(ow, oh, DXGI_FORMAT_R32_FLOAT);
    for (int l = 0; l < 6; ++l) { int w = iw >> l, h = ih >> l; for (auto &p : R.pyr) p[l] = Tex(w, h, DXGI_FORMAT_R16_FLOAT); R.fla[l] = Tex(w, h, DXGI_FORMAT_R16G16_FLOAT); R.flb[l] = Tex(w, h, DXGI_FORMAT_R16G16_FLOAT); }
    R.nin = Tex(iw, ih, DXGI_FORMAT_R32G32B32A32_FLOAT, 1); R.nans = Tex(iw, ih, DXGI_FORMAT_R32G32B32A32_FLOAT, 1);
    for (Tex *t : {&R.nc0, &R.na, &R.nb, &R.ns}) *t = Tex(iw, ih, DXGI_FORMAT_R32G32B32A32_FLOAT, 4);
    R.pool.clear(); R.pool_free.clear();
    for (auto &t : R.grid) t = Tex();
    for (auto &s : sides) { drop_temporal(s); s.out = Tex(ow, oh, DXGI_FORMAT_R8G8B8A8_UNORM); }
    R.refined_at = -10;
    R.motion = R.comparison = MotionHistory();
    R.candidate = R.residual = R.localFlow = R.bridge = Tex();
    R.native_at = R.truth_at = -1; R.flow_at = R.flow_ok_at = R.full_at = -10;
    app.split_x = std::min(app.split_x, float(ow));
}

Consts consts() {
    Consts c{};
    c.cam = app.now.p; basis(app.now, c.fwd, c.rgt, c.up); c.cam0 = app.prev.p; basis(app.prev, c.fwd0, c.rgt0, c.up0);
    c.time = float(app.obj_t); c.tan_half = 0.5774f; c.aspect = 16 / 9.f;
    c.flags = (app.hud ? 1u : 0u) | (app.cart ? 4u : 0u);
    c.dt = std::max(app.step, 1e-6f);    // (0 would mean one lab frame to lab.hlsl)
    c.spp = unsigned(app.spp); c.lod_height = float(app.ih); c.res[0] = float(app.iw); c.res[1] = float(app.ih);
    return c;
}
Video *video() {                          // the video scene's video (opened when first shown); null in the test world and with pictures
    if (app.pic || app.scene < WORLD_SCENES || app.scene - WORLD_SCENES >= int(vscenes.size())) return nullptr;
    auto &s = vscenes[app.scene - WORLD_SCENES];
    if (!s.v) { s.v = std::make_unique<Video>(); s.v->open(s.path); }
    return s.v.get();
}
int scene_count() { return WORLD_SCENES + int(vscenes.size()); }
std::string scene_name(int i) { return i < WORLD_SCENES ? std::string(SCENES[i]) : "video: " + fs::path(vscenes[i - WORLD_SCENES].path).filename().string(); }
void pick_scene(int i) {                  // a video scene starts from its beginning; the others' decoders are let go
    app.scene = i;
    for (int k = 0; k < int(vscenes.size()); ++k) if (k != app.scene - WORLD_SCENES) vscenes[k].v.reset();
    if (app.scene == 4) app.freecam = app.now;
    app.vt = 0; if (Video *v = video()) if (v->why.empty()) v->seek(0);
    for (auto &s : sides) s.reset = true;
}
void add_video(const fs::path &p, bool remember) {
    for (int k = 0; k < int(vscenes.size()); ++k) { std::error_code ec; if (fs::equivalent(vscenes[k].path, p, ec)) { pick_scene(WORLD_SCENES + k); return; } }
    vscenes.push_back({p.wstring(), nullptr});
    if (remember) { std::string line = p.u8string() + "\n"; FILE *f = nullptr; if (!_wfopen_s(&f, (here / "videos.txt").c_str(), L"ab") && f) { fwrite(line.data(), 1, line.size(), f); fclose(f); } }
    pick_scene(scene_count() - 1);
}
void load_videos() {                      // Dropped videos are saved locally, one path per line.
    std::string t = slurp(here / "videos.txt"); size_t at = 0;
    while (at < t.size()) {
        size_t e = t.find('\n', at); if (e == std::string::npos) e = t.size();
        std::string line = t.substr(at, e - at); at = e + 1;
        while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        fs::path p = fs::u8path(line); std::error_code ec;
        if (fs::exists(p, ec)) vscenes.push_back({p.wstring(), nullptr}); else std::printf("videos.txt: %s is not there\n", line.c_str());
    }
}
bool video_frame() {                      // the video's frame for its clock into its texture, and the area pass's numbers
    Video *v = video();
    if (!v) return false;
    if (!v->why.empty()) { app.vid_err = v->name + ": " + v->why; return false; }
    const bool ready = v->update(app.vt, app.headless);
    if (!v->why.empty()) { app.vid_err = v->name + ": " + v->why; return false; }
    if (!ready) { app.vid_err = v->name + ": starting"; return false; }
    app.vid_err.clear();
    float c[4] = {float(v->w), float(v->h), 1.f / float(v->tw), 1.f / float(v->th)}; ctx->UpdateSubresource(cb_video.Get(), 0, nullptr, c, 0, 0);
    return true;
}
void video_area(const Tex &out) { Video *v = video(); run("VideoArea", B().T(16, v->y.Get()).T(17, v->uv.Get()).U(0, out).C(4, cb_video.Get()), out.w, out.h); }
void advance(double real_dt) {            // the world moves at the lab's 60 frames a second, times the speed; the camera turns back at the path's end
    app.prev = app.now;
    app.step = app.paused ? 0.f : float(std::min(real_dt, 0.1) * 60.0 * app.speed);
    if (Video *v = video()) {             // its own frame rate: one frame a refresh while the window keeps it (120 fps at 120 Hz), else real time
        const bool locked = app.frame_ms > 0 && std::abs(1000.0 / app.frame_ms - v->fps) < 0.05 * v->fps;
        if (app.capture_steps && !app.paused) {
            // In a hidden window advance one decoded frame per capture step,
            // independent of compilation, machine speed or monitor refresh.
            if (v->settled()) app.vt = (v->shown + 1) / v->fps;
        } else if (!app.paused) app.vt += locked ? app.speed / v->fps : std::min(real_dt, 0.1) * app.speed;
        if (v->settled()) app.vt = std::min(app.vt, (v->shown + 1 + v->fps / 2) / v->fps);   // at most half a second ahead of the picture
    } else if (app.scene == 4) {
        const float k = std::max(app.step, 0.f);
        if (GetForegroundWindow() && !app.paused) {
            if (GetAsyncKeyState(VK_LEFT) & 0x8000) app.freecam.yaw -= 0.01f * k;
            if (GetAsyncKeyState(VK_RIGHT) & 0x8000) app.freecam.yaw += 0.01f * k;
            float sy = std::sin(app.freecam.yaw), cy = std::cos(app.freecam.yaw), m = 0;
            if (GetAsyncKeyState(VK_UP) & 0x8000) m += 0.04f * k;
            if (GetAsyncKeyState(VK_DOWN) & 0x8000) m -= 0.04f * k;
            app.freecam.p.x += sy * m; app.freecam.p.z += cy * m;
        }
        app.now = app.freecam;
    } else if (app.scene < 4) {
        app.cam_t += app.step;
        const double span = SCENE_SPAN[app.scene], t = std::fmod(app.cam_t, 2 * span);
        app.now = pose(app.scene, float(t < span ? t : 2 * span - t));
    }
    app.obj_t = std::fmod(app.obj_t + app.step, 180.0);      // the HUD's counter runs 30 to 0 in 180 lab frames, then all starts over
    ++app.frame;
}

// ---------------------------------------------------------------- one frame's input: the game's picture
void game_picture() {
    if (app.pic) {
        if (app.pics.empty()) return;
        if (!app.paused) app.pic_t += app.frame_ms / 1000.0;
        int want = int(std::floor(app.pic_t * app.pic_fps)) % int(app.pics.size());
        if (want != app.pic_loaded) {
            try { int w, h; Img a = load_image(app.pics[want], w, h); app.pic_tex = Tex(w, h, DXGI_FORMAT_R8G8B8A8_UNORM); upload(app.pic_tex, a.data()); app.pic_err.clear(); }
            catch (const std::exception &e) { app.pic_err = app.pics[want].filename().string() + ": " + e.what(); }
            app.pic_loaded = want; app.pic_i = want;
        }
        if (app.pic_tex) run("Resample", B().T(0, app.pic_tex).U(0, R.color), app.iw, app.ih);
        return;
    }
    if (app.scene >= WORLD_SCENES) {     // the video, averaged over each game pixel's area
        if (video_frame()) video_area(R.color);
        else if (app.headless) throw Fail(app.vid_err + " (" + video()->stats() + ")");
        else ctx->ClearUnorderedAccessViewFloat(R.color.u.Get(), ZERO4);
        return;
    }
    Consts c = consts(); set(c);
    run("Render", B().U(0, R.color).U(1, R.mtrue).U(2, R.depth), app.iw, app.ih);
}
bool native_picture() {                  // the result's size drawn directly (or the user's picture at that size, if it is big enough)
    if (R.native_at == app.frame) return true;
    if (app.pic) {
        if (!app.pic_tex || app.pic_tex.h < app.oh * 0.95) return false;
        run("Resample", B().T(0, app.pic_tex).U(0, R.native), app.ow, app.oh);
    } else if (app.scene >= WORLD_SCENES) {
        Video *v = video(); if (!v || v->shown < 0 || !v->why.empty()) return false;
        video_area(R.native);
    } else {
        Consts c = consts(); c.lod_height = float(app.oh); c.res[0] = float(app.ow); c.res[1] = float(app.oh); set(c);
        run("Render", B().U(0, R.native).U(1, R.dummy_m).U(2, R.dummy_d), app.ow, app.oh);
    }
    R.native_at = app.frame; return true;
}
bool compare_models() {
    return app.burst_mode == BurstMode::CompareSintel ||
           app.burst_mode == BurstMode::CompareGrid || app.burst_mode == BurstMode::CompareLite;
}
bool compare_versions() {
    return app.burst_mode == BurstMode::Compare23 || app.burst_mode == BurstMode::Compare34 ||
           compare_models();
}
bool wide_search() { return app.wide_search || compare_versions(); }
bool flow(bool half = false) {            // the history shader does its own subpixel fit from level 1
    bool fresh = R.flow_at != app.frame;
    if (!fresh && (half || R.full_at == app.frame || R.flow_ok_at != app.frame)) return R.flow_ok_at == app.frame;
    auto &now = R.pyr[app.frame & 1], &was = R.pyr[~app.frame & 1];
    R.flow_timer.begin();
    if (fresh) {
        run("Gray", B().T(0, R.color).U(3, now[0]), app.iw, app.ih);
        if (!app.share_search) for (int l = 1; l < 6; ++l)
            run("Shrink", B().T(1, now[l - 1]).U(3, now[l]), now[l].w, now[l].h);
    }
    const bool ok = !fresh || R.flow_at == app.frame - 1;
    if (ok) {
        if (!app.share_search) {
            Consts c = consts();
            for (int l = fresh ? 5 : 0; l >= int(half); --l) {
                // Wide replay seeds level 4 from the dead level-5 scratch.
                // At level 1 keep half-scale units, matching only the sites
                // needed by the 4x4 fit. Median overwrites med[2] after use.
                const bool wide = wide_search() && l == 4;
                const bool thin = wide_search() && l == 1;
                const int dst = thin ? 2 : l;
                c.level = thin ? 2 : l < 5; set(c);
                B pass; pass.T(1, now[l]).T(2, was[l]);
                if (wide) {
                    run("WideSeeds", B().T(1, now[l]).T(2, was[l]).U(1, R.fla[5]),
                        (now[l].w / 8) * 8, (now[l].h / 8) * 8);
                    pass.T(6, R.fla[5]);
                }
                if (l < 5) pass.T(3, R.flb[l + 1]);
                run(wide ? "WideFlow" : "Flow", pass.U(1, R.fla[dst]), now[dst].w, now[dst].h);
                run("Median", B().T(3, R.fla[dst]).U(1, R.flb[dst]), now[dst].w, now[dst].h);
            }
            if (!half) R.full_at = app.frame;
        }
        R.flow_ok_at = app.frame;
    }
    R.flow_timer.end(); if (ok && R.flow_timer.ms >= 0) R.flow_ms = R.flow_timer.ms;
    R.flow_at = app.frame; return ok;
}

// ---------------------------------------------------------------- running a way into a side's result
void set_knob(float k) { Consts c = consts(); c.knob = k; set(c); }
void run_mode8(const Mode8 &m, const Tex &out) {
    run("NnLuma", B().T(0, R.color).U(6, R.nin).C(1, m.luma.Get()), app.iw, app.ih);
    run("NnConv1", B().T(8, R.nin).U(6, R.nc0).C(1, m.conv[0].Get()), app.iw, app.ih);
    const Tex *a = &R.nc0; Tex *b = &R.na;
    for (int i = 1; i <= 5; ++i) { run("NnConv16", B().T(8, *a).U(6, *b).C(1, m.conv[i].Get()), app.iw, app.ih); a = b; b = b == &R.na ? &R.nb : &R.na; }
    run("NnAdd", B().T(8, *a).T(9, R.nc0).U(6, R.ns).C(1, m.add.Get()), app.iw, app.ih);
    run("NnConvOut", B().T(8, R.ns).U(6, R.nans).C(1, m.conv[6].Get()), app.iw, app.ih);
    run("NnLast", B().T(0, R.color).T(8, R.nans).U(0, out).C(1, m.last.Get()), out.w, out.h);
}
const Tex &run_cnn(const Cnn &n, const Tex *luma_in = nullptr) {
    const int iw = n.directSide ? app.iw / 2 : app.iw, ih = n.directSide ? app.ih / 2 : app.ih;
    if (n.directSide && (luma_in || !direct15::fits(app.iw,app.ih,app.ow,app.oh,n.directSide)))
        throw Fail(n.directSide==4 ? "ZeroSR20 requires 540p to 1080p (R for input, O for output)" :
                                   "ZeroSR15 requires 720p to 1080p (R for input, O for output)");
    static ComPtr<ID3D11Buffer> luma_cb; if (!luma_cb) luma_cb = nq_cb(0, 0, 0, 0);
    std::vector<int> last(n.chans.size(), -1);                  // the last op that reads each tensor
    for (int i = 0; i < int(n.ops.size()); ++i) { const CnnOp &o = n.ops[i]; if (o.type == 1) last[o.src] = i; else { last[o.a] = i; last[o.b] = i; } }
    std::vector<int> slot(n.chans.size(), -1);
    std::vector<int> busy(R.pool.size(), 0);
    auto take = [&](int slices) {
        for (size_t k = 0; k < R.pool.size(); ++k) if (!busy[k] && R.pool[k].n == slices && R.pool[k].w == iw && R.pool[k].h == ih) { busy[k] = 1; return int(k); }
        R.pool.push_back(Tex(iw, ih, DXGI_FORMAT_R32G32B32A32_FLOAT, slices)); busy.push_back(1); return int(R.pool.size() - 1);
    };
    slot[0] = take(1);
    if (luma_in) ctx->CopyResource(R.pool[slot[0]].t.Get(), luma_in->t.Get());
    else run(n.directSide ? "FoldY" : "NnLuma", B().T(0, R.color).U(6, R.pool[slot[0]]).C(1, luma_cb.Get()), iw, ih);
    for (int i = 0; i < int(n.ops.size()); ++i) {
        const CnnOp &o = n.ops[i]; const int c4 = (o.cout + 3) / 4;
        slot[i + 1] = take(c4);
        static const bool plain = std::getenv("LIVE_CNN_PLAIN") != nullptr;    // the first, simple form (for comparing the two)
        if (o.type == 1 && !o.gw.empty() && !plain)
            for (size_t g = 0; g < o.gw.size(); ++g) {
                const B b = B().T(13, R.pool[slot[o.src]]).U(7, R.pool[slot[i + 1]]).C(3, o.gc[g].Get()).C(5, o.gw[g].Get());
                if (o.k == 3) run("CnnConv3", b, (iw + 3) / 4, ih); else run("CnnConvG", b, (iw + 1) / 2, ih);
            }
        else if (o.type == 1) run("CnnConv", B().T(12, n.w.Get()).T(13, R.pool[slot[o.src]]).U(7, R.pool[slot[i + 1]]).C(3, o.cb.Get()), iw, ih, c4);
        else run("CnnAdd", B().T(13, R.pool[slot[o.a]]).T(14, R.pool[slot[o.b]]).U(7, R.pool[slot[i + 1]]).C(3, o.cb.Get()), iw, ih, c4);
        for (int t = 0; t <= i; ++t) if (slot[t] >= 0 && last[t] == i && t != n.out_op + 1) { busy[slot[t]] = 0; slot[t] = -1; }
    }
    return R.pool[slot[n.out_op + 1]];
}
bool mode8_fits() { return app.ow >= app.iw && app.oh >= app.ih && app.ow <= 2 * app.iw && app.oh <= 2 * app.ih; }

void drop_temporal(Side &s) {
    s.history = {};
    s.reset = true;
}

void project(Side &s, const Tex &image) {
    if (!R.residual) R.residual = Tex(app.iw, app.ih, DXGI_FORMAT_R16G16B16A16_FLOAT);
    run("HistoryProject", B().T(0, image).T(6, R.color).U(4, R.residual), app.iw, app.ih);
    run("HistoryCorrect", B().T(0, R.residual).T(10, image).U(0, s.out), app.ow, app.oh);
}

// Use the actual input resampler for the live comparison. An arbitrary game
// capture has no such metadata, so the manual profiles are available as well.
Profile profile() {
    if (app.reconstruction != Automatic) return app.reconstruction;
    bool trained_size = app.ow == 1920 && app.oh == 1080 && (app.ih == 720 || app.ih == 540);
    if (app.pic) return trained_size && app.pic_tex.h == app.oh && app.pic_tex.w == app.ow ? DisplayArea : Filtered;
    if (app.scene >= WORLD_SCENES) {
        if (!trained_size) return Filtered;
        Video *v = video();
        return v && (v->h != app.oh || v->w != app.ow) ? ResampledArea : LinearArea;
    }
    return trained_size ? Burst : Rendered;
}
bool inverse_profile(Profile p) { return p == LinearArea || p == ResampledArea || p == DisplayArea; }
bool single_image() { Profile p = profile(); return p == Projection || inverse_profile(p); }

void inverse_area(Side &s, const std::string &core) {
    Profile p = profile();
    set_knob(p == ResampledArea ? 0.f : p == LinearArea ? 1.f : -1.f);
    if (app.vivid && !R.candidate) R.candidate = Tex(app.ow,app.oh,s.out.f);
    bool art = core=="ArtCNN_C4F16.cnn" || core=="ArtCNN_C4F32.cnn";
    run(art ? "ArtInverseArea" : "InverseArea", B().T(0,R.color).T(10,R.mid).U(0,app.vivid ? R.candidate : s.out),app.ow,app.oh);
    if (app.vivid) {
        set_knob(3);
        run("HistoryFinish", B().T(10,R.candidate).U(0,s.out),app.ow,app.oh);
    }
    s.detail = p == ResampledArea ? "Video, resized" : p == LinearArea ? "Video, linear light" : "Image, display light";
    if (app.vivid) s.detail += " + detail";
}

bool use_lines(const Side &s) {
    return compare_versions() || app.burst_mode == BurstMode::Lines ||
           (app.burst_mode == BurstMode::CompareLines && &s == &sides[1]);
}
bool use_pivot2(const Side &s) {
    return compare_versions() || app.burst_mode == BurstMode::Lines || app.burst_mode == BurstMode::CompareLines ||
           app.burst_mode == BurstMode::Pivot2 ||
           (app.burst_mode == BurstMode::ComparePivot2 && &s == &sides[1]);
}
bool use_pivot(const Side &s) {
    if (use_pivot2(s) || app.burst_mode == BurstMode::ComparePivot2) return true;
    return app.burst_mode == BurstMode::Pivot ||
           (app.burst_mode == BurstMode::ComparePivot && &s == &sides[1]);
}
bool use_resolve2(const Side &s) {
    return use_pivot(s) || app.burst_mode == BurstMode::ComparePivot ||
           app.burst_mode == BurstMode::Resolve2 ||
           (app.burst_mode == BurstMode::CompareResolve2 && &s == &sides[1]);
}
bool use_contour(const Side &s) {
    return use_resolve2(s) || app.burst_mode == BurstMode::CompareResolve2 ||
           app.burst_mode == BurstMode::Contour ||
           (app.burst_mode == BurstMode::CompareContour && &s == &sides[1]);
}
bool use_resolve(const Side &s) {
    return use_contour(s) || app.burst_mode == BurstMode::Resolve || app.burst_mode == BurstMode::CompareContour ||
           (app.burst_mode == BurstMode::Compare && &s == &sides[1]);
}
// Adjacent Lines versions share the wide seed search. Each needs its own camera,
// consensus, cut decisions and display flags, including while frozen.
MotionHistory &line_motion(const Side &s) {
    return compare_versions() && &s == &sides[0] ? R.comparison : R.motion;
}
bool fourth(const Side &s) {
    return app.lines4 || compare_models() ||
           (app.burst_mode == BurstMode::Compare34 && &s == &sides[1]);
}
bool third(const Side &s) {
    return app.lines3 || (app.burst_mode == BurstMode::Compare23 && &s == &sides[1]) ||
           (app.burst_mode == BurstMode::Compare34 && &s == &sides[0]);
}
bool second(const Side &s) { return app.lines2 || (app.burst_mode == BurstMode::Compare23 && &s == &sides[0]); }
bool has_line_fit(const Side &s) {
    return use_lines(s) && s.history.age && app.consensus && app.camera_fit &&
           !(app.share_camera && (app.pair_flags & motion_pair::camera)) &&
           line_motion(s).prepared == app.frame && line_motion(s).camera;
}
void show_burst(Side &s) {
    set_knob(app.vivid ? 2.f : app.edge_gain);
    const bool lines = has_line_fit(s);
    const char *pass = lines && fourth(s) ? "Line4HistoryContour" :
                       lines ? "LineHistoryContour" : use_resolve2(s) ? "R2HistoryContour" :
                       use_contour(s) ? "ZsrHistoryContour" :
                       use_resolve(s) ? "ZsrHistoryFinish" : "HistoryFinish";
    B present;
    if (lines) present.T(4,line_motion(s).trust);
    run(pass,present.T(10,s.history.high).U(0,s.out),app.ow,app.oh);
    s.history.vivid = app.vivid;
    s.detail = fourth(s) ? "Lines 4 / recurrent" : third(s) ? "Lines 3 / recurrent" : second(s) ? "Lines 2 / 4 frames" : lines ? "Lines / 4 frames" : use_pivot2(s) ? "Pivot 2 / 4 frames" : use_pivot(s) ? "Pivot / 4 frames" : use_resolve2(s) ? "Resolve 2 / 4 frames" :
               use_resolve(s) ? "Resolve / 4 frames" : "4 frames";
    if (app.camera_fit && app.consensus) s.detail += " + camera fit";
    if (use_contour(s)) s.detail += " + contour";
    if (app.vivid) s.detail += " + detail";
}

// Share flow and its subpixel fit, never the reconstructed history, between the two sides.
void run_history(Side &s) {
    auto &h = s.history;
    if (!h.low || h.low.w != app.iw || h.low.h != app.ih || h.high.w != app.ow || h.high.h != app.oh) {
        h.low = Tex(app.iw, app.ih, R.color.f);
        h.high = Tex(app.ow, app.oh, s.out.f);
        s.reset = true;
    }
    const bool phase = profile() == Burst;
    const bool burst = phase || app.phase_train;
    if (burst && !h.earlier[0]) {
        for (auto &t : h.earlier) t = Tex(app.iw, app.ih, R.color.f);
        s.reset = true;
    }
    bool valid = app.motion && !s.reset && h.frame == app.frame - 1 && h.way == s.way && R.flow_ok_at == app.frame;
    h.age = valid && burst ? std::min(3,h.age+1) : 0;
    if (!valid) {
        if (profile() == Filtered && app.motion) project(s,R.mid);
        else ctx->CopyResource(s.out.t.Get(), R.mid.t.Get());
    } else {
        const bool matched = use_resolve2(s);
        const bool pivot = use_pivot(s);
        const bool pivot2 = use_pivot2(s);
        const bool fitBoth = compare_versions() || app.burst_mode == BurstMode::ComparePivot || app.burst_mode == BurstMode::ComparePivot2;
        const bool splitLines = compare_versions() || app.burst_mode == BurstMode::CompareLines;
        const bool separate = app.burst_mode == BurstMode::CompareResolve2 || fitBoth || splitLines;
        // In the Lines split keep the original Pivot 2 motion for the left
        // image. Neither side may consume the other's earlier motion fields.
        const bool comparison = separate && (splitLines ? &s==&sides[0] : &s==&sides[1]);
        auto &m = comparison ? R.comparison : R.motion;
        Tex &camera = fitBoth ? m.camera : R.motion.camera;
        int i = int(app.frame & 1);
        const bool consensus = phase && app.consensus;
        const bool provided = app.share_camera && (app.pair_flags & motion_pair::camera);
        const bool layerFit = use_lines(s) && consensus && app.camera_fit && !provided;
        const bool sharedFit = consensus || separate;
        const bool firstFit = R.refined_at != app.frame;
        // The desktop Pivot 2 / Lines comparison shares the vector fit.
        // Only Lines clears stationary-edge evidence at detected cuts,
        // so these two histories need independent gradient alpha.
        auto &edges = splitLines ? m.gradient : R.motion.gradient;
        if (firstFit || m.prepared != app.frame) {
            m.advance(burst);
            if (firstFit || splitLines) {
                const bool fresh = !edges[0] || (splitLines ? m.prepared : R.refined_at)!=app.frame-1;
                if (!edges[0]) for (auto &g : edges)
                    g = Tex(app.iw, app.ih, DXGI_FORMAT_R16G16B16A16_FLOAT);
                auto gradient = [&](int k, bool prior) {
                    Consts c{}; c.level = prior; set(c);
                    const bool check = prior && layerFit && h.age>=2 && !fresh;
                    B pass;
                    if (check) pass.T(4,m.earlierTrust[0]);
                    run(check ? "LineHistoryGradient" : "HistoryGradient",
                        pass.T(1,R.pyr[k][0]).T(5,prior ? edges[k^1].s.Get() : nullptr)
                            .U(4,edges[k]),app.iw,app.ih);
                };
                if (fresh) gradient(i^1,false);
                gradient(i,true);
            }
            if (firstFit) {
                if (sharedFit && !R.localFlow) R.localFlow = Tex(m.refined.w,m.refined.h,m.refined.f);
                Consts fit{}; fit.level = app.skip_refine; fit.flags = app.check_seeds ? 2 : app.share_search;
                fit.spp = consensus && (pivot2 || app.burst_mode == BurstMode::ComparePivot2);
                // The Pivot 2 comparison shares the fit. Keep its original seeds on both sides.
                fit.knob = layerFit && app.check_seeds && app.burst_mode != BurstMode::CompareLines ? 1.f : 0.f;
                if (app.bridge_search) {
                    if (!R.bridge) R.bridge = Tex(app.iw/16,app.ih/16,DXGI_FORMAT_R32G32_FLOAT);
                    run("LineHistoryBridge", B().T(10,R.pair_grid).T(6,edges[i]).T(7,edges[i^1]).U(1,R.bridge),
                        R.bridge.w,R.bridge.h);
                }
                const Tex &seed = app.bridge_search ? R.bridge : R.flb[wide_search() ? 2 : 1];
                set(fit);
                run(app.bridge_search ? "LineHistoryRefine" : "HistoryRefine",
                    B().T(3,seed).T(10,R.pair_grid).T(6,edges[i]).T(7,edges[i^1])
                    .U(4,sharedFit ? R.localFlow : m.refined),m.refined.w,m.refined.h);
                R.refined_at = app.frame;
            }
            if (consensus) {
                // G and H fit both cameras to the same local field. Keep each
                // result with its consensus even if the right side ran first.
                if (app.camera_fit && !provided && (firstFit || fitBoth)) {
                    if (!camera) camera = Tex(4,1,m.refined.f);
                    Consts view{};
                    if (app.bridge_search && (app.pair_flags & motion_pair::camera)) view.level = 2;
                    set(view);
                    B inputs;
                    if (third(s) || fourth(s)) inputs.T(6,edges[i]).T(7,edges[i^1]);
                    run(fourth(s) ? "Line4HistoryCamera" : third(s) ? "Line3HistoryCamera" :
                        second(s) ? "Line2HistoryCamera" :
                        pivot2 ? "P2HistoryCamera" : pivot ? "PvtHistoryCamera" : "HistoryCamera",
                        inputs.T(11,R.localFlow).U(4,camera),8,8);
                }
                if (!m.ambiguity) m.ambiguity = Tex(m.refined.w,m.refined.h,DXGI_FORMAT_R32G32_FLOAT);
                B field;
                if (app.camera_fit) {
                    if (provided) field.T(10,R.pair_grid);
                    else field.T(5,camera);
                    field.T(6,edges[i]).T(7,edges[i^1]).T(1,R.pyr[i][0]).T(2,R.pyr[i^1][0]);
                }
                Consts c{}; c.flags = provided ? 2 : app.camera_fit; set(c);
                run(fourth(s) ? "Line4HistoryConsensus" :
                    third(s) ? "Line3HistoryConsensus" : second(s) ? "Line2HistoryConsensus" :
                    layerFit ? "LineHistoryConsensus" : pivot2 ? "P2HistoryConsensus" : pivot ? "PvtHistoryConsensus" :
                    matched ? "R2HistoryConsensus" : "HistoryConsensus",
                    field.T(11,R.localFlow).U(4,m.refined).U(1,m.ambiguity),m.refined.w,m.refined.h);
            } else if (sharedFit) {
                ctx->CopyResource(m.refined.t.Get(),R.localFlow.t.Get());
            }
            B cut;
            if (layerFit) {
                Consts display{};
                display.spp = h.age;
                display.level = wide_search();
                // A frozen frame can switch Detail off without recomputing the fit.
                display.flags = app.check_seeds;
                set(display);
                cut.T(15,camera).T(4,h.age>=2 ? m.earlierTrust[0] : R.pyr[i][0]);
            }
            run(layerFit ? "LineHistoryCut" : matched ? "R2HistoryCut" :
                app.burst_mode==BurstMode::Original ? "HistoryCut" : "ZsrHistoryCut",
                cut.T(0,R.color).T(5,h.low).T(11,m.refined).U(3,m.trust),8,8);
            m.prepared = app.frame;
        }
        if (!phase) std::swap(h.high, s.out);
        B input;
        input.T(0,h.high).T(4,m.trust).T(5,h.low).T(6,R.color).T(10,R.mid).T(11,m.refined).T(16,edges[i]);
        if (burst) for (int k=0; k<2; ++k) if (h.age>=k+2)
            input.T(1+k,h.earlier[k]).T(7+k,m.earlierFlow[k]).T(12+k,m.earlierTrust[k]);
        Consts mode{};
        mode.spp = h.age;
        mode.flags = phase && use_contour(s);
        mode.knob = phase && has_line_fit(s) && app.check_seeds ? 1.f : 0.f;
        if (consensus) input.T(14,m.ambiguity);
        mode.level = phase ? 6u : app.phase_train ? 0u : R.samples ? 3u : app.fixed_mix ? 4u : app.detail_only ? 5u : unsigned(profile());
        set(mode);
        if (phase) {
            if (!R.candidate) R.candidate = Tex(app.ow,app.oh,s.out.f);
            const bool lines = has_line_fit(s);
            if (lines) input.T(3,R.localFlow).T(15,camera);
            run(lines && fourth(s) ? "Line4HistoryResolve" :
                lines && third(s) ? "Line3HistoryResolve" : lines && second(s) ? "Line2HistoryResolve" :
                lines ? "LineHistoryResolve" : matched ? "R2HistoryResolve" :
                use_resolve(s) ? "ZsrHistoryResolve" : "HistoryResolve",
                B(input).U(0,R.candidate),app.ow,app.oh);
            std::swap(h.high,R.candidate);
            show_burst(s);
        } else if (profile() == Filtered) {
            if (!R.candidate) R.candidate = Tex(app.ow, app.oh, s.out.f);
            run("HistoryResolve", B(input).U(0, R.candidate), app.ow, app.oh);
            project(s,R.candidate);
        } else run("HistoryResolve", B(input).U(0, s.out), app.ow, app.oh);
        if (R.samples) { // lab only, never feed the reference to HistoryResolve
            Consts c{}; c.level = unsigned(app.frame); c.flags = app.phase_train; c.spp = h.age; set(c);
            run("HistorySamples", input.T(15, R.truth).U(7, R.samples), R.samples.w, R.samples.h);
        }
    }
    if (burst) {
        std::swap(h.earlier[0],h.earlier[1]);
        std::swap(h.low,h.earlier[0]);
    }
    if (!valid && phase) {
        ctx->CopyResource(h.high.t.Get(),s.out.t.Get());
        h.vivid = false;
        if (app.vivid && app.motion) show_burst(s);
    }
    ctx->CopyResource(h.low.t.Get(), R.color.t.Get());
    h.frame = app.frame; h.way = s.way; s.reset = false;
    if (!valid) s.detail = phase && app.vivid && app.motion ? "spatial + detail" : "spatial";
    else if (!phase) s.detail = profile() == Filtered ? "filtered" : "rendered v1";
}

// Every spatial core hands the same output-sized RGBA8 image to reconstruction.
// The headless lab can supply R.mid itself, including from an offline RGB model.
void reconstruct(Side &s, const std::string &core) {
    if (profile() == Projection && app.motion) {
        project(s,R.mid);
        s.detail = "spatial + projection (J)";
    } else if (single_image() && app.motion) {
        inverse_area(s,core);
    } else run_history(s);
    if (app.reconstruction == Automatic && app.motion) s.detail = "Auto / " + s.detail;
}

// Both sides execute serially on the immediate context. Keep two temporary
// feature arrays for the whole comparison, separate from each side's history.
void run_grid(const Cnn &n, const Tex &dst) {
    if (!direct15::fits(app.iw,app.ih,app.ow,app.oh,n.directSide))
        throw Fail("Grid requires matching 540p or 720p input and 1080p output");
    for (size_t i=0; i<n.grid.size(); ++i) {
        const bool last = i+1==n.grid.size();
        auto &out = R.grid[i%2];
        if (!last && !out) out = Tex(app.iw,app.ih,DXGI_FORMAT_R16G16B16A16_FLOAT,2);
        B bindings;
        bindings.T(0,R.color).C(2,n.grid[i].Get());
        if (i) bindings.T(13,R.grid[(i-1)%2]);
        if (last) bindings.U(0,dst);
        else bindings.U(6,out);
        const int step = last && n.directSide==3 ? 2 : 1;
        run(!i ? "GridFirst" : !last ? "GridHidden" : step==2 ? "Grid15" : "Grid20",
            bindings,app.iw/step,app.ih/step);
    }
}
void run_way(Side &s) {
    const Way &w = ways[s.way];
    s.err.clear();
    const bool temporal = is_temporal(w.kind);
    if (w.kind != HISTORY && s.history.low) drop_temporal(s);
    if (w.kind == HISTORY && !s.reset && s.history.frame == app.frame && s.history.way == s.way) {
        // The detail control can be compared on the same frozen reconstruction.
        if (profile() == Burst && app.motion && s.history.vivid != app.vivid) {
            show_burst(s);
            if (!s.history.age) s.detail = app.vivid ? "spatial + detail" : "spatial";
            if (app.reconstruction == Automatic) s.detail = "Auto / " + s.detail;
        }
        return;
    }
    if (temporal && app.motion && !single_image()) flow(true);
    try {
        s.timer.begin();
        switch (w.kind) {
        case NATIVE:
            if (!native_picture()) throw Fail(video() ? "the video has no frame yet" : "needs a picture at least " + std::to_string(app.oh) + " pixels tall (this one is the game's size)");
            ctx->CopyResource(s.out.t.Get(), R.native.t.Get()); break;
        case TRUTH: {
            if (app.pic) throw Fail("only the test world and videos have a true picture");
            if (video()) {                // the video at the result's size is its reference
                if (!native_picture()) throw Fail("the video has no frame yet");
                ctx->CopyResource(s.out.t.Get(), R.native.t.Get()); break;
            }
            if (R.truth_at != app.frame) {
                Consts c = consts(); c.spp = 64; c.lod_height = float(app.oh); c.res[0] = float(app.ow); c.res[1] = float(app.oh); set(c);
                run("Render", B().U(0, R.truth).U(1, R.dummy_m).U(2, R.dummy_d), app.ow, app.oh); R.truth_at = app.frame;
            }
            ctx->CopyResource(s.out.t.Get(), R.truth.t.Get()); break;
        }
        case SMAA: {
            if (!native_picture()) throw Fail(video() ? "the video has no frame yet" : "needs a picture at least " + std::to_string(app.oh) + " pixels tall");
            Consts c = consts(); c.res[0] = float(app.ow); c.res[1] = float(app.oh); set(c);
            run("SmaaEdges", B().T(0, R.native).U(5, R.edges), app.ow, app.oh);
            run("SmaaWeights", B().T(5, R.edges).T(6, R.area).T(7, R.search).U(5, R.weights), app.ow, app.oh);
            run("SmaaBlend", B().T(0, R.native).T(5, R.weights).U(0, s.out), app.ow, app.oh); break;
        }
        case BILIN: run("Bilin", B().T(0, R.color).U(0, s.out), app.ow, app.oh); break;
        case CATROM: run("Cubic", B().T(0, R.color).U(0, s.out), app.ow, app.oh); break;
        case MITCH: run("Mitch", B().T(0, R.color).U(0, s.out), app.ow, app.oh); break;
        case EASU: run("Easu", B().T(0, R.color).U(0, s.out), app.ow, app.oh); break;
        case EASU_RCAS: set_knob(0.75f); run("Easu", B().T(0, R.color).U(0, R.mid), app.ow, app.oh); run("Rcas", B().T(0, R.mid).U(0, s.out), app.ow, app.oh); break;
        case GSR: set_knob(3.5f); run("Gsr", B().T(0, R.color).U(0, s.out), app.ow, app.oh); break;
        case GSRQ: set_knob(3.5f); run("GsrQ", B().T(0, R.color).U(0, s.out), app.ow, app.oh); break;
        case MODE8: {
            const Mode8 &m = mode8[app.ih > 600];
            if (!m.ok) throw Fail(m.why);
            if (!mode8_fits()) throw Fail("mode 8 serves only results of 1 to 2 times the game's size (DroidDeck uses GSR quality here)");
            run_mode8(m, s.out); break;
        }
        case CNN: case HISTORY: {
            const Cnn &n = cnns[w.arg];
            if (!n.ok) throw Fail(n.why);
            if (!mode8_fits()) throw Fail("these 2x networks serve results of 1 to 2 times the game's size here");
            if (!n.grid.empty()) {
                run_grid(n,w.kind==HISTORY ? R.mid : s.out);
                if (w.kind==HISTORY) reconstruct(s,n.file);
                break;
            }
            const Tex &a = run_cnn(n);
            static ComPtr<ID3D11Buffer> last_cb; if (!last_cb) last_cb = nq_cb(0, 0, 0, 0);
            const char *finish = n.directSide==4 ? "DirectY20" : n.directSide ? "DirectY" : "NnLast";
            run(finish, B().T(0, R.color).T(8, a).U(0, w.kind == HISTORY ? R.mid : s.out).C(1, last_cb.Get()), app.ow, app.oh);
            if (w.kind == HISTORY) reconstruct(s,n.file);
            break;
        }
        }
        s.timer.end(); s.ms = s.timer.ms;
    } catch (const std::exception &e) {
        s.timer.end();
        s.err = e.what(); drop_temporal(s);
        ctx->ClearUnorderedAccessViewFloat(s.out.u.Get(), ZERO4);
    }
}

// Keep each slot's identity stable so a change of backbone invalidates history.
// Only add the extra combinations on demand, outside of rendering.
int history_way(int i) {
    for (int j=0; j<int(ways.size()); ++j)
        if (ways[j].kind == HISTORY && ways[j].arg == i) return j;
    ways.push_back({HISTORY, cnns[i].name + " + history", "J profile, M on/off", 0, "", i});
    return int(ways.size())-1;
}

void add_ways() {
    ways = {{NATIVE, "Native", "drawn at the result's size, the game's own AA setting (A)", '1', "1"},
            {BILIN, "Bilinear", "", '2', "2"},
            {CATROM, "Catmull-Rom", "bicubic, a = -0.5", '3', "3"},
            {MITCH, "Mitchell", "B = C = 1/3", '4', "4"},
            {EASU_RCAS, "FSR 1 + RCAS 0.75", "DroidDeck's FSR", '5', "5"},
            {GSR, "Snapdragon GSR, 3.5", "DroidDeck mode 3", '6', "6"},
            {GSRQ, "Snapdragon GSR quality, 3.5", "DroidDeck mode 8's fallback", '7', "7"},
            {MODE8, "ArtCNN C4F16, 8 bits", "local 8-bit weights", '8', "8"},
            {SMAA, "SMAA 1x", "on the native picture, no upscale", '0', "0"},
            {EASU, "FSR 1 (EASU alone)", "", 0, ""},
            {TRUTH, "Reference, 64 samples a pixel", "the test world's true picture", 'T', "T"}};
    ways.erase(std::remove_if(ways.begin(),ways.end(),[](const Way &w) {
        return (!fsr1 && (w.kind==EASU || w.kind==EASU_RCAS)) ||
               (!gsr && (w.kind==GSR || w.kind==GSRQ)) ||
               (!smaa && w.kind==SMAA) || (w.kind==MODE8 && !mode8[0].ok && !mode8[1].ok);
    }),ways.end());
    bool first = true;
    for (int i = 0; i < int(cnns.size()); ++i) {
        ways.push_back({CNN, cnns[i].name, cnns[i].family + (cnns[i].macs ? ", " + std::to_string(int(cnns[i].macs / 1000 + 0.5)) + "k multiply-adds a pixel" : ""), first ? '9' : 0, first ? "9" : "", i});
        first = false;
    }
    for (int i = 0; i < int(cnns.size()); ++i) {
        const auto &file = cnns[i].file;
        if (file == "ArtCNN_C4F16.cnn" || file == "FSRCNNX_x2_16-0-4-1.cnn") {
            bool art = file == "ArtCNN_C4F16.cnn";
            ways.push_back({HISTORY, cnns[i].name + " + history", "J profile, M on/off", art ? VK_F2 : VK_F3, art ? "F2" : "F3", i});
        }
    }
}
void load_nets() {
    mode8[0] = load_mode8(here / "artcnn_quant_540.txt"); mode8[1] = load_mode8(here / "artcnn_quant_720.txt");
    cnns.clear();
    std::string man = slurp(here / "nets" / "nets.txt");
    size_t at = 0;
    while (at < man.size()) {
        size_t e = man.find('\n', at); if (e == std::string::npos) e = man.size();
        std::string line = man.substr(at, e - at); at = e + 1;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        std::vector<std::string> f; size_t k = 0; while (k <= line.size()) { size_t t = line.find('\t', k); if (t == std::string::npos) t = line.size(); f.push_back(line.substr(k, t - k)); k = t + 1; }
        if (f.size() < 3 || f[0].empty() || f[0][0] == '#') continue;
        const auto file = fs::u8path(f[0]);
        if (file.has_parent_path() || file.has_root_path() || file.extension() != ".cnn") continue;
        Cnn n = load_cnn(here / "nets" / file); n.name = f[1]; n.family = f[2];
        cnns.push_back(std::move(n));
    }
}

// ---------------------------------------------------------------- the window
HWND hwnd; ComPtr<IDXGISwapChain2> swap; HANDLE waitable = nullptr; ComPtr<ID3D11RenderTargetView> rtv; ComPtr<ID3D11Buffer> cb_show;
ComPtr<ID2D1Factory1> d2f; ComPtr<ID2D1Device> d2dev; ComPtr<ID2D1DeviceContext> d2c; ComPtr<ID2D1Bitmap1> d2target;
ComPtr<IDWriteFactory> dwf; ComPtr<IDWriteTextFormat> tf_label, tf_small, tf_help; ComPtr<ID2D1SolidColorBrush> br;
int cw = 0, ch = 0; bool fullscreen = false, resized = false, quit = false; WINDOWPLACEMENT placed{sizeof(WINDOWPLACEMENT)}; LONG_PTR style_was = 0;
HANDLE pace_timer = nullptr; std::chrono::steady_clock::time_point next_frame;
struct ShowCB { float rect[4], img[4], loupe[4], opt[4]; };
struct View { float x, y, w, h, s; } view;

void targets() {
    ComPtr<ID3D11Texture2D> bb; OK(swap->GetBuffer(0, IID_PPV_ARGS(&bb))); OK(dev->CreateRenderTargetView(bb.Get(), nullptr, &rtv));
    ComPtr<IDXGISurface> surf; OK(swap->GetBuffer(0, IID_PPV_ARGS(&surf)));
    D2D1_BITMAP_PROPERTIES1 bp = D2D1::BitmapProperties1(D2D1_BITMAP_OPTIONS_TARGET | D2D1_BITMAP_OPTIONS_CANNOT_DRAW, D2D1::PixelFormat(DXGI_FORMAT_B8G8R8A8_UNORM, D2D1_ALPHA_MODE_PREMULTIPLIED), 96, 96);
    OK(d2c->CreateBitmapFromDxgiSurface(surf.Get(), &bp, &d2target)); d2c->SetTarget(d2target.Get());
    RECT r; GetClientRect(hwnd, &r); cw = r.right; ch = r.bottom;
}
void fonts() {
    const float dpi = float(GetDpiForWindow(hwnd)) / 96.f;
    tf_label.Reset(); tf_small.Reset(); tf_help.Reset();
    OK(dwf->CreateTextFormat(L"Segoe UI", nullptr, DWRITE_FONT_WEIGHT_SEMI_BOLD, DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL, 15 * dpi, L"", &tf_label));
    OK(dwf->CreateTextFormat(L"Segoe UI", nullptr, DWRITE_FONT_WEIGHT_NORMAL, DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL, 12.5f * dpi, L"", &tf_small));
    OK(dwf->CreateTextFormat(L"Consolas", nullptr, DWRITE_FONT_WEIGHT_NORMAL, DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL, 13 * dpi, L"", &tf_help));
}
void fit_client(int w, int h) {           // the client area w x h physical pixels, centred on its screen's work area
    const UINT dpi = GetDpiForWindow(hwnd);
    const DWORD st = DWORD(GetWindowLongPtrW(hwnd, GWL_STYLE)), ex = DWORD(GetWindowLongPtrW(hwnd, GWL_EXSTYLE));
    RECT r{0, 0, w, h}; AdjustWindowRectExForDpi(&r, st, FALSE, ex, dpi);
    MONITORINFO mi{sizeof mi}; GetMonitorInfoW(MonitorFromWindow(hwnd, MONITOR_DEFAULTTOPRIMARY), &mi);
    const int ww = r.right - r.left, wh = r.bottom - r.top;
    const int x = mi.rcWork.left + std::max(0L, (mi.rcWork.right - mi.rcWork.left - ww) / 2), y = mi.rcWork.top + std::max(0L, (mi.rcWork.bottom - mi.rcWork.top - wh) / 2);
    SetWindowPos(hwnd, nullptr, x, y, ww, wh, SWP_NOZORDER | SWP_NOACTIVATE);
}
void toggle_fullscreen() {
    if (!fullscreen) {
        GetWindowPlacement(hwnd, &placed); style_was = GetWindowLongPtrW(hwnd, GWL_STYLE);
        MONITORINFO mi{sizeof mi}; GetMonitorInfoW(MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST), &mi);
        SetWindowLongPtrW(hwnd, GWL_STYLE, (style_was & ~WS_OVERLAPPEDWINDOW) | WS_POPUP);
        SetWindowPos(hwnd, HWND_TOP, mi.rcMonitor.left, mi.rcMonitor.top, mi.rcMonitor.right - mi.rcMonitor.left, mi.rcMonitor.bottom - mi.rcMonitor.top, SWP_FRAMECHANGED | SWP_NOOWNERZORDER);
    } else {
        SetWindowLongPtrW(hwnd, GWL_STYLE, style_was); SetWindowPlacement(hwnd, &placed);
        SetWindowPos(hwnd, nullptr, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
    }
    fullscreen = !fullscreen;
}
void layout() {                           // where the result goes: windowed at whole multiples (1:1 at 1080p), full screen fitted to the panel
    const float fit = std::min(float(cw) / app.ow, float(ch) / app.oh);
    float s = fullscreen ? fit : fit >= 1 ? std::floor(fit) : fit;
    if (s <= 0) s = 1;
    view = {std::floor((cw - app.ow * s) / 2), std::floor((ch - app.oh * s) / 2), app.ow * s, app.oh * s, s};
}
int side_for(bool shift) { return shift ? 1 : 0; }
void choose(int side, int way) {
    if (way < 0 || way >= int(ways.size())) return;
    if (sides[side].way != way) { sides[side].timer = Timer(); sides[side].ms = -1; }   // a new way, a new average
    sides[side].way = way; sides[side].reset = true;
    if (side == 1 && !app.split) app.split = true;
}
void compare_history(bool art) {
    for (int i=0; i<int(ways.size()); ++i) {
        if (ways[i].kind != HISTORY || ways[i].vk != (art ? VK_F2 : VK_F3)) continue;
        for (int j=0; j<int(ways.size()); ++j) {
            if (ways[j].kind != CNN || ways[j].arg != ways[i].arg) continue;
            choose(0,j); choose(1,i);
            app.reconstruction = art ? Rendered : Automatic;
            app.burst_mode = BurstMode::Original;
            app.vivid = false;
            app.split_x = app.ow*0.5f;
            app.motion = 1;
            return;
        }
    }
    set_note("The matching spatial model is missing");
}
void compare_zerosr(bool quality) {
    int fsx=-1, art=-1, wide=-1, plain=-1;
    for (int j=0; j<int(ways.size()); ++j) {
        if (ways[j].kind != CNN) continue;
        int i=ways[j].arg;
        if (!cnns[i].ok) continue;
        const auto &file=cnns[i].file;
        if (file == "FSRCNNX_x2_16-0-4-1.cnn") fsx=i;
        if (file == "ArtCNN_C4F16.cnn") { art=i; plain=j; }
        if (file == "ArtCNN_C4F32.cnn") wide=i;
    }
    if (art<0 || (quality && wide<0)) {
        set_note(art<0 ? "ZeroSR needs ArtCNN C4F16" : "Install ArtCNN C4F32 for this comparison");
        return;
    }
    // A minimal ArtCNN-only pack still offers a spatial vs reconstruction split.
    choose(0,quality ? history_way(art) : fsx<0 ? plain : history_way(fsx));
    choose(1,history_way(quality ? wide : art));
    app.reconstruction = Automatic;
    app.burst_mode = BurstMode::Original;
    app.motion = 1;
    app.vivid = true;
    app.split_x = app.ow*0.5f;
}
// Lazy loading keeps the standard CNN1 list, 2x checks and NPU estimates
// independent of the optional direct core.
int direct_network(const fs::path &file) {
    for (int i=0; i<int(cnns.size()); ++i)
        if (cnns[i].directSide && cnns[i].file == file.filename().string()) return i;
    Cnn n;
    if (file.extension()==L".g15" || file.extension()==L".g20") {
        n.file = file.filename().string();
        n.directSide = file.extension()==L".g15" ? 3 : 4;
        std::ifstream input(file);
        if (!input) throw Fail("cannot open Grid model");
        for (const auto &layer : direct15::readGrid(input,n.directSide)) {
            const auto data = direct15::gridConstants(layer);
            n.grid.push_back(make_cb(data.data(),data.size()*sizeof(float)));
            n.macs += double(layer.weights.size()) /
                      (layer.outputs==9 ? 4 : 1);
        }
        n.ok = true;
    } else n = load_cnn(file,true);
    if (!n.ok) throw Fail(n.why);
    n.name = file.stem().string() + (n.directSide==4 ? " (2x)" : " (1.5x)");
    n.family = "ZeroSR";
    cnns.push_back(std::move(n));
    return int(cnns.size())-1;
}
int direct_side() {
    for (int side : {3,4})
        if (direct15::fits(app.iw,app.ih,app.ow,app.oh,side)) return side;
    return 0;
}
const char *direct_file() { return direct_side()==4 ? "ZeroSR20.z20" : "ZeroSR15.z15"; }
const char *grid_file(bool lite) {
    if (direct_side()==4) return lite ? "Grid20Lite.g20" : "Grid20.g20";
    return lite ? "Grid15Lite.g15" : "Grid15.g15";
}
const char *sintel_file() { return direct_side()==4 ? "Sintel20.z20" : "Sintel15.z15"; }
// R can change the input while one or both sides use the direct core.
// Switch both to the matching phase count, preserving single-view mode.
void match_direct_scale() {
    const int side = direct_side();
    if (!side) return;
    for (auto &s : sides) {
        const int way = s.way;
        if (way<0 || way>=int(ways.size()) || ways[way].kind!=HISTORY) continue;
        const int network = ways[way].arg;
        if (network<0 || network>=int(cnns.size())) continue;
        const int old = cnns[network].directSide;
        if (!old || old==side) continue;
        const auto &file = cnns[network].file;
        const bool sintel = file=="Sintel15.z15" || file=="Sintel20.z20";
        const char *name = !cnns[network].grid.empty() ? grid_file(file.find("Lite")!=std::string::npos) :
                           sintel ? sintel_file() : direct_file();
        try { s.way = history_way(direct_network(here/name)); }
        catch (const std::exception &e) { set_note(e.what()); return; }
        s.timer = Timer(); s.ms = -1;
    }
}
void compare_resolve(bool compact = false, BurstMode comparison = BurstMode::Compare) {
    const bool same_core = comparison != BurstMode::Compare;
    int left = -1;
    if (!same_core || !compact) {
        for (int i=0; i<int(cnns.size()); ++i)
            if (cnns[i].ok && cnns[i].file=="ArtCNN_C4F16.cnn") { left=history_way(i); break; }
        if (left<0) { set_note("Resolve needs ArtCNN C4F16"); return; }
    }
    int right = left;
    if (compact) {
        if (!direct_side()) {
            set_note("Shift+X requires 540p or 720p to 1080p (R for input, O for output)");
            return;
        }
        try { right = history_way(direct_network(here/direct_file())); }
        catch (const std::exception &e) { set_note(e.what()); return; }
    }
    if (comparison == BurstMode::CompareSintel || comparison == BurstMode::CompareGrid ||
        comparison == BurstMode::CompareLite) {
        left = right;
        const char *name = comparison == BurstMode::CompareSintel ? sintel_file() :
                           grid_file(comparison == BurstMode::CompareLite);
        try { right = history_way(direct_network(here/name)); }
        catch (const std::exception &e) { set_note(e.what()); return; }
    } else if (same_core) {
        left = right;
    }
    choose(0,left); choose(1,right);
    app.reconstruction = Burst;
    app.burst_mode = compact && !same_core ? BurstMode::Resolve : comparison;
    app.motion = 1;
    app.vivid = !compare_versions();
    app.split_x = app.ow*.5f;
    R.refined_at = -10;
    for (auto &s : sides) { drop_temporal(s); s.timer=Timer(); s.ms=-1; }
}
void next_network(int side) {
    int start = sides[side].way;
    bool history = ways[start].kind == HISTORY;
    if (history) {
        int current = ways[start].arg;
        for (int k=1; k<int(cnns.size()); ++k) {
            int i = (current+k) % int(cnns.size());
            if (cnns[i].ok && (!cnns[i].directSide || cnns[i].directSide==direct_side())) { choose(side,history_way(i)); return; }
        }
        set_note("No other compatible network");
        return;
    }
    for (int k=1; k<=int(ways.size()); ++k) {
        int i = (start+k) % int(ways.size());
        if (ways[i].kind == CNN || ways[i].kind == MODE8) { choose(side,i); return; }
    }
}
bool is_video(const fs::path &p) {
    auto x = p.extension().string(); std::transform(x.begin(), x.end(), x.begin(), ::tolower);
    return x == ".mp4" || x == ".mkv" || x == ".mov" || x == ".m4v" || x == ".avi" || x == ".wmv" || x == ".webm" || x == ".ts";
}
void pictures_from(const std::vector<fs::path> &dropped) {
    std::vector<fs::path> list;
    for (const auto &p : dropped) if (is_video(p)) { app.pic = false; app.pics.clear(); app.pic_tex = Tex(); add_video(p, true); return; }
    for (const auto &p : dropped) {
        std::error_code ec;
        if (fs::is_directory(p, ec)) { for (auto &e : fs::directory_iterator(p, ec)) { auto x = e.path().extension().string(); std::transform(x.begin(), x.end(), x.begin(), ::tolower); if (x == ".png" || x == ".jpg" || x == ".jpeg" || x == ".bmp" || x == ".tif" || x == ".tiff") list.push_back(e.path()); } }
        else list.push_back(p);
    }
    std::sort(list.begin(), list.end());
    if (list.empty()) return;
    app.pics = list; app.pic = true; app.pic_loaded = -1; app.pic_t = 0; app.pic_tex = Tex();
    for (auto &s : sides) s.reset = true;
}
void refresh_rate() {                     // pace to 120 Hz: by the swap interval where the display's rate is a multiple of it, else by a timer
    ComPtr<IDXGIOutput> out; int hz = 0;
    if (SUCCEEDED(swap->GetContainingOutput(&out))) {
        DXGI_OUTPUT_DESC d; out->GetDesc(&d); DEVMODEW m{}; m.dmSize = sizeof m;
        if (EnumDisplaySettingsW(d.DeviceName, ENUM_CURRENT_SETTINGS, &m)) hz = int(m.dmDisplayFrequency);
    }
    app.refresh = hz; app.limiter = false; app.interval = 1;
    if (hz > 130) { int k = int(std::lround(hz / 120.0)); if (k >= 1 && std::abs(hz / double(k) - 120) <= 3) app.interval = k; else app.limiter = true; }
}

std::wstring wide(const std::string &s) { std::wstring w(s.size() + 1, L'\0'); int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, &w[0], int(w.size())); w.resize(n > 0 ? n - 1 : 0); return w; }
void box_text(const std::wstring &t, IDWriteTextFormat *f, float x, float y, float maxw, D2D1_COLOR_F col, bool right = false) {
    ComPtr<IDWriteTextLayout> l; if (FAILED(dwf->CreateTextLayout(t.c_str(), UINT32(t.size()), f, maxw, 4000, &l))) return;
    DWRITE_TEXT_METRICS m; l->GetMetrics(&m);
    const float pad = 6, bx = right ? x - m.width - 2 * pad : x;
    br->SetColor(D2D1::ColorF(0, 0, 0, 0.62f)); d2c->FillRoundedRectangle(D2D1::RoundedRect(D2D1::RectF(bx, y, bx + m.width + 2 * pad, y + m.height + 2 * pad), 4, 4), br.Get());
    br->SetColor(col); d2c->DrawTextLayout(D2D1::Point2F(bx + pad, y + pad), l.Get(), br.Get());
}
std::string label(int side) {
    const Side &s = sides[side]; const Way &w = ways[s.way];
    std::string name = w.kind == NATIVE ? "Native " + std::to_string(app.oh) + "p" : w.name;
    std::string t = std::string(side ? "B" : "A") + (w.keyname.empty() ? "" : "  [" + w.keyname + "]") + "  " + name;
    if (w.kind != HISTORY && !w.note.empty()) t += "  -  " + w.note;
    const bool temporal = is_temporal(w.kind) && !(w.kind == HISTORY && single_image() && app.motion);
    if (w.kind == HISTORY) t += "\n" + s.detail;
    char b[96];
    if (!s.err.empty()) t += "\nnot available: " + s.err;
    else if (s.ms >= 0 && temporal && app.motion == 1 && R.flow_ms >= 0) { std::snprintf(b, sizeof b, "\nGPU %.2f ms   |   Shared flow %.2f ms", s.ms, R.flow_ms); t += b; }
    else if (s.ms >= 0) { std::snprintf(b, sizeof b, "\nGPU %.2f ms", s.ms); t += b; }
    return t;
}
void overlay() {
    DeviceLock lock;                      // Direct2D (a single-threaded factory) takes no lock of its own on the device the decoder shares
    d2c->BeginDraw();
    const float dpi = float(GetDpiForWindow(hwnd)) / 96.f, top = view.y + 92 * view.s;
    if (app.info && !app.help) {
        box_text(wide(label(0)), tf_label.Get(), view.x + 12 * dpi, top, view.w * 0.45f, D2D1::ColorF(sides[0].err.empty() ? D2D1::ColorF::White : D2D1::ColorF::OrangeRed));
        if (app.split || app.blink) box_text(wide(label(1)), tf_label.Get(), view.x + view.w - 12 * dpi, top, view.w * 0.45f, D2D1::ColorF(sides[1].err.empty() ? D2D1::ColorF::White : D2D1::ColorF::OrangeRed), true);
        char b[600];
        std::string src = app.pic ? "your pictures: " + (app.pics.empty() ? std::string("-") : app.pics[app.pic_i].filename().string()) + " (" + std::to_string(app.pic_i + 1) + "/" + std::to_string(app.pics.size()) + ", Backspace: the test world)"
                                  : "scene: " + scene_name(app.scene) + " (V)";
        std::string aa = app.spp > 1 ? "its own AA: 4 samples (A)" : "its own AA: off (A)";
        if (Video *v = video()) {
            const double at = std::fmod(app.vt, v->duration);
            char t[160]; std::snprintf(t, sizeof t, " %d:%04.1f / %d:%02d, %.0f fps (arrows seek)", int(at / 60), std::fmod(at, 60.0), int(v->duration / 60), int(std::fmod(v->duration, 60.0)), v->fps);
            src += t;
            aa = v->w ? "averaged from " + std::to_string(v->w) + "x" + std::to_string(v->h) + " in linear light" : "the video";
        }
        std::snprintf(b, sizeof b, "game %dx%d (R)  |  %s  |  result %dx%d (O), %s%s  |  %s%s  |  display %d Hz, frame %.1f ms%s  |  F1 keys",
                      app.iw, app.ih, aa.c_str(), app.ow, app.oh, view.s == 1 ? "1:1" : "scaled x", view.s == 1 ? "" : (std::to_string(view.s).substr(0, 4)).c_str(),
                      src.c_str(), app.paused ? " (paused)" : app.frozen ? " (frozen)" : "", app.refresh, app.frame_ms, app.limiter ? " (paced)" : "");
        box_text(wide(b), tf_small.Get(), view.x + 12 * dpi, view.y + view.h - 40 * dpi - 44 * view.s, view.w - 24 * dpi, D2D1::ColorF(0.85f, 0.88f, 0.92f));
        std::string err = app.pic ? app.pic_err : video() ? app.vid_err : "";
        if (!app.note.empty() && std::chrono::steady_clock::now() < app.note_until) err += (err.empty() ? "" : "  |  ") + app.note;
        if (!err.empty()) box_text(wide(err), tf_small.Get(), view.x + 12 * dpi, view.y + view.h - 80 * dpi - 44 * view.s, view.w - 24 * dpi, D2D1::ColorF(D2D1::ColorF::OrangeRed));
    }
    if (app.help) {
        std::string t =
            "ZeroSR    Upscaler Arena      /      F1 closes this guide\n\n"
            "Pairs     E   Lines 2  vs  Lines 3              S   Pivot 2  vs  Lines\n"
            "          H   Pivot    vs  Pivot 2              P   Lines 3  vs  Lines 4\n"
            "          G   Resolve 2  vs  Pivot              W   Contour  vs  Resolve 2\n"
            "          F6  Stock vs Sintel   F7  Stock vs Grid   F8  Stock vs Grid Lite   (Lines 4)\n"
            "          Y   Resolve  vs  Contour              D   Detail on / off\n"
            "          R   720p / 540p input                 M   Temporal history on / off\n"
            "          B   Camera fit on / off               A   Input antialiasing\n\n"
            "Inspect   Tab split   |   Drag divider   |   Hold Q to blink   |   L or hold right button for loupe   |   Wheel zoom\n"
            "          F freeze   |   Space pause   |   . step   |   [ ] speed   |   I labels   |   F12 save PNGs\n"
            "Sources   V next scene   |   Shift+V previous   |   U HUD   |   C cart and sign   |   Arrow keys free camera or seek\n"
            "          Drop images, a folder or a video   |   Backspace returns to the test scene\n"
            "Window    F11 full screen   |   K display filter   |   O output size (direct models need 1080p)   |   Esc exit\n\n"
            "Baselines    Shift + key sets side B. Page Up / Down cycles methods.\n";
        for (const auto &w : ways) {
            if (w.kind == HISTORY && !w.vk) continue;
            if (w.kind == CNN && !w.vk) continue;
            t += "  " + (w.keyname.empty() ? "-" : w.keyname) + "    " + w.name + "\n";
        }
        if (std::any_of(ways.begin(), ways.end(), [](const Way &w) {return w.kind==CNN;}))
            t += "Optional models   N change core   |   Z compare CNNs   |   X Resolve   |   J profile   |   F4 history pair\n";

        box_text(wide(t), tf_help.Get(), view.x + 20 * dpi, view.y + 20 * dpi, view.w - 40 * dpi, D2D1::ColorF(D2D1::ColorF::White));
    }
    d2c->EndDraw();
}
void present_frame(bool capture, const fs::path &capture_to = {}) {
    layout();
    ShowCB s{};
    s.rect[0] = view.x; s.rect[1] = view.y; s.rect[2] = view.w; s.rect[3] = view.h;
    s.img[0] = float(app.ow); s.img[1] = float(app.oh); s.img[2] = app.split_x; s.img[3] = view.s;
    const float lz = std::max(view.s * app.loupe_zoom, 1.f);
    s.loupe[0] = float(app.mouse.x); s.loupe[1] = float(app.mouse.y); s.loupe[2] = 170.f * float(GetDpiForWindow(hwnd)) / 96.f; s.loupe[3] = lz;
    s.opt[0] = app.split ? 1.f : 0.f; s.opt[1] = app.blink ? 1.f : 0.f; s.opt[2] = float(app.filter); s.opt[3] = (app.loupe || app.loupe_hold) ? 1.f : 0.f;
    ctx->UpdateSubresource(cb_show.Get(), 0, nullptr, &s, 0, 0);
    ID3D11RenderTargetView *r = rtv.Get(); ctx->OMSetRenderTargets(1, &r, nullptr);
    D3D11_VIEWPORT vp{0, 0, float(cw), float(ch), 0, 1}; ctx->RSSetViewports(1, &vp);
    ctx->IASetInputLayout(nullptr); ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ctx->VSSetShader(show_vs.Get(), nullptr, 0); ctx->PSSetShader(show_ps.Get(), nullptr, 0);
    ID3D11ShaderResourceView *srv[12]{}; srv[10] = sides[0].out.s.Get(); srv[11] = (app.split || app.blink ? sides[1] : sides[0]).out.s.Get();
    ctx->PSSetShaderResources(0, 12, srv);
    ID3D11SamplerState *sm[2] = {smp_lin.Get(), smp_pnt.Get()}; ctx->PSSetSamplers(0, 2, sm);
    ID3D11Buffer *cbs[3] = {cb0.Get(), nullptr, cb_show.Get()}; ctx->PSSetConstantBuffers(0, 3, cbs);
    ctx->Draw(3, 0);
    ID3D11ShaderResourceView *none[12]{}; ctx->PSSetShaderResources(0, 12, none);
    ctx->OMSetRenderTargets(0, nullptr, nullptr);
    overlay();
    if (capture) {
        ComPtr<ID3D11Texture2D> bb, st; OK(swap->GetBuffer(0, IID_PPV_ARGS(&bb)));
        D3D11_TEXTURE2D_DESC d; bb->GetDesc(&d); d.Usage = D3D11_USAGE_STAGING; d.BindFlags = 0; d.CPUAccessFlags = D3D11_CPU_ACCESS_READ; d.MiscFlags = 0; OK(dev->CreateTexture2D(&d, nullptr, &st));
        ctx->CopyResource(st.Get(), bb.Get());
        D3D11_MAPPED_SUBRESOURCE m; OK(ctx->Map(st.Get(), 0, D3D11_MAP_READ, 0, &m));
        Img px(size_t(d.Width) * d.Height * 4); for (UINT y = 0; y < d.Height; ++y) memcpy(&px[size_t(y) * d.Width * 4], (char *)m.pData + size_t(y) * m.RowPitch, size_t(d.Width) * 4);
        ctx->Unmap(st.Get(), 0);
        if (!save_png(capture_to, px.data(), int(d.Width), int(d.Height), true)) throw Fail("could not write screenshot");
    }
}
void save_now() {                         // F12: the window, and both sides' results at their own size
    fs::path dir = here / "shots"; fs::create_directories(dir);
    SYSTEMTIME t; GetLocalTime(&t); char b[64]; std::snprintf(b, sizeof b, "%04d%02d%02d_%02d%02d%02d_%03d", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
    present_frame(true, dir / (std::string(b) + "_window.png"));
    for (int k = 0; k < (app.split ? 2 : 1); ++k) {
        Img a = read(sides[k].out);
        if (!save_png(dir / (std::string(b) + (k ? "_B.png" : "_A.png")), a.data(), app.ow, app.oh, false))
            throw Fail("could not write comparison image");
    }
    set_note("Saved to shots / "+std::string(b));
}

// ---------------------------------------------------------------- evidence when it stops: a dump and a line in crash\log.txt
// A crash (an access fault, an exception nothing caught) or a window whose loop stands still for 10 s (a hang) writes a minidump into
// crash\ beside the program and the state it was in (scene, ways, sizes, video clock) into crash\log.txt;
// cdb -z <dump> -c "~*k; q" (Windows SDK debuggers) shows every thread's stack.
std::atomic<long long> beat{0};           // the window's loop and its messages count it on; the watchdog looks for it standing still
std::atomic<bool> watch_paused{false};    // while Windows moves or sizes the window (its own loop), or a message box is up
std::mutex state_mu; std::string state_now = "starting";
bool window_mode = false;                 // a crash is also told in a message box
void note_state() {                       // the state in one line, for the log (each frame)
    std::string t = (app.pic ? std::string("your pictures") : "scene " + scene_name(app.scene)) + "; A " + ways[sides[0].way].name +
                    (app.split || app.blink ? ", B " + ways[sides[1].way].name : "") + "; game " + std::to_string(app.iw) + "x" + std::to_string(app.ih) +
                    ", result " + std::to_string(app.ow) + "x" + std::to_string(app.oh) + "; motion " + std::string(app.motion ? "flow" : "none") +
                    (app.frozen ? ", frozen" : "") + (app.paused ? ", paused" : "");
    if (!app.pic && app.scene >= WORLD_SCENES && app.scene - WORLD_SCENES < int(vscenes.size())) {
        char b[48]; std::snprintf(b, sizeof b, "; video at %.2f s", app.vt); t += b;
        if (auto &v = vscenes[app.scene - WORLD_SCENES].v) t += " (" + v->stats() + ")";
    }
    char b[48]; std::snprintf(b, sizeof b, "; frame %lld", app.frame); t += b;
    std::lock_guard<std::mutex> l(state_mu); state_now = std::move(t);
}
std::string stamp_now() {
    SYSTEMTIME t; GetLocalTime(&t); char b[40];
    std::snprintf(b, sizeof b, "%04d%02d%02d_%02d%02d%02d_%03d", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond, t.wMilliseconds); return b;
}
void log_line(const std::string &line) {
    std::error_code ec; const fs::path dir = here / "crash"; fs::create_directories(dir, ec);
    FILE *f = nullptr; if (!_wfopen_s(&f, (dir / "log.txt").c_str(), L"ab") && f) { fputs(line.c_str(), f); fclose(f); }
    std::fputs(line.c_str(), stdout); std::fflush(stdout);
}
fs::path write_dump(const char *kind, const std::string &why, EXCEPTION_POINTERS *ep = nullptr) {
    std::error_code ec; const fs::path dir = here / "crash"; fs::create_directories(dir, ec);
    const fs::path file = dir / (std::string(kind) + "_" + stamp_now() + ".dmp");
    {                                     // the newest 10 dumps kept (the names sort by time)
        std::vector<fs::path> old;
        for (auto it = fs::directory_iterator(dir, ec); !ec && it != fs::directory_iterator(); it.increment(ec)) if (it->path().extension() == ".dmp") old.push_back(it->path());
        std::sort(old.begin(), old.end(), [](const fs::path &a, const fs::path &b) { return a.filename().string().substr(a.filename().string().find('_')) < b.filename().string().substr(b.filename().string().find('_')); });
        for (size_t i = 0; i + 9 < old.size(); ++i) fs::remove(old[i], ec);
    }
    bool ok = false;
    HANDLE f = CreateFileW(file.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (f != INVALID_HANDLE_VALUE) {
        MINIDUMP_EXCEPTION_INFORMATION mei{GetCurrentThreadId(), ep, FALSE};
        ok = MiniDumpWriteDump(GetCurrentProcess(), GetCurrentProcessId(), f, MINIDUMP_TYPE(MiniDumpWithThreadInfo | MiniDumpWithIndirectlyReferencedMemory | MiniDumpWithUnloadedModules),
                               ep ? &mei : nullptr, nullptr, nullptr);
        CloseHandle(f);
    }
    std::string state = "(busy)"; { std::unique_lock<std::mutex> l(state_mu, std::try_to_lock); if (l.owns_lock()) state = state_now; }
    log_line(stamp_now() + "  " + kind + ": " + why + "\n    state: " + state + "\n    dump: " + (ok ? file.string() : "not written") + "\n");
    return ok ? file : fs::path();
}
LONG WINAPI on_crash(EXCEPTION_POINTERS *ep) {
    static std::atomic<bool> once{false}; if (once.exchange(true)) return EXCEPTION_CONTINUE_SEARCH;
    watch_paused = true;
    void *at = ep->ExceptionRecord->ExceptionAddress; HMODULE h = nullptr; char mod[MAX_PATH] = "?";
    if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, (LPCSTR)at, &h)) GetModuleFileNameA(h, mod, MAX_PATH);
    char b[MAX_PATH + 160];
    std::snprintf(b, sizeof b, "exception 0x%08lx at %s+0x%llx, thread %lu", ep->ExceptionRecord->ExceptionCode, fs::path(mod).filename().string().c_str(),
                  (unsigned long long)((char *)at - (char *)h), GetCurrentThreadId());
    const fs::path d = write_dump("crash", b, ep);
    if (window_mode) MessageBoxA(nullptr, (std::string("The viewer crashed: ") + b + "\n\nA dump and the state it was in are in\n" + (here / "crash").string()).c_str(),
                                 "Upscaler live comparison", MB_OK | MB_ICONERROR);
    return EXCEPTION_EXECUTE_HANDLER;
}
void on_terminate() {                     // an exception that left a thread (or noexcept) uncaught
    watch_paused = true;
    std::string what = "std::terminate";
    try { if (auto e = std::current_exception()) std::rethrow_exception(e); } catch (const std::exception &e) { what += ": " + std::string(e.what()); } catch (...) {}
    write_dump("crash", what);
    if (window_mode) MessageBoxA(nullptr, ("The viewer stopped: " + what + "\n\nA dump is in " + (here / "crash").string()).c_str(), "Upscaler live comparison", MB_OK | MB_ICONERROR);
    TerminateProcess(GetCurrentProcess(), 3);
}
void start_watchdog(int limit_s, bool end_it) {   // end_it (the stress run): out with code 4 at the first hang, its answer
    std::thread([limit_s, end_it] {
        long long last = beat.load(); int still = 0; bool told = false;
        for (;;) {
            Sleep(1000);
            const long long b = beat.load();
            if (watch_paused) { last = b; still = 0; continue; }
            if (b != last) { if (told) log_line(stamp_now() + "  the window's loop moved again after " + std::to_string(still) + " s\n"); last = b; still = 0; told = false; continue; }
            if (++still >= limit_s && !told) {
                told = true; write_dump("hang", "the window's loop has not moved for " + std::to_string(still) + " s");
                if (end_it) { std::fflush(stdout); TerminateProcess(GetCurrentProcess(), 4); }
            }
        }
    }).detach();
}

LRESULT proc_body(HWND h, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_CLOSE: quit = true; return 0;
    case WM_SIZE: resized = true; return 0;
    case WM_ENTERSIZEMOVE: watch_paused = true; break;     // Windows' own loop while the window is dragged: not a hang
    case WM_EXITSIZEMOVE: watch_paused = false; break;
    case WM_DPICHANGED: {                 // keep the client's physical size (Windows would keep its logical size)
        const RECT *r = (const RECT *)lp; RECT c{0, 0, cw, ch};
        AdjustWindowRectExForDpi(&c, DWORD(GetWindowLongPtrW(h, GWL_STYLE)), FALSE, DWORD(GetWindowLongPtrW(h, GWL_EXSTYLE)), HIWORD(wp));
        if (!fullscreen) SetWindowPos(h, nullptr, r->left, r->top, c.right - c.left, c.bottom - c.top, SWP_NOZORDER | SWP_NOACTIVATE);
        if (dwf) fonts();
        return 0;
    }
    case WM_DISPLAYCHANGE: case WM_MOVE: if (swap) refresh_rate(); return 0;
    case WM_MOUSEMOVE:
        app.mouse = {GET_X_LPARAM(lp), GET_Y_LPARAM(lp)};
        if (app.dragging) app.split_x = std::clamp((app.mouse.x - view.x) / view.s, 0.f, float(app.ow));
        if (app.looking) { app.freecam.yaw += (app.mouse.x - app.look_from.x) * 0.003f; app.freecam.pitch = std::clamp(app.freecam.pitch - (app.mouse.y - app.look_from.y) * 0.003f, -1.2f, 1.2f); app.look_from = app.mouse; }
        return 0;
    case WM_LBUTTONDOWN: app.mouse = {GET_X_LPARAM(lp), GET_Y_LPARAM(lp)}; if (!app.split) app.split = true; app.dragging = true; app.split_x = std::clamp((app.mouse.x - view.x) / view.s, 0.f, float(app.ow)); SetCapture(h); return 0;
    case WM_LBUTTONUP: app.dragging = false; ReleaseCapture(); return 0;
    case WM_RBUTTONDOWN: app.loupe_hold = true; return 0;
    case WM_RBUTTONUP: app.loupe_hold = false; return 0;
    case WM_MBUTTONDOWN: app.looking = true; app.look_from = {GET_X_LPARAM(lp), GET_Y_LPARAM(lp)}; if (app.scene != 4) { app.freecam = app.now; app.scene = 4; } SetCapture(h); return 0;
    case WM_MBUTTONUP: app.looking = false; ReleaseCapture(); return 0;
    case WM_MOUSEWHEEL: app.loupe_zoom = std::clamp(app.loupe_zoom * (GET_WHEEL_DELTA_WPARAM(wp) > 0 ? 2.f : 0.5f), 1.f, 16.f); return 0;
    case WM_DROPFILES: {
        HDROP d = HDROP(wp); std::vector<fs::path> got; wchar_t b[MAX_PATH * 4];
        for (UINT i = 0, n = DragQueryFileW(d, 0xFFFFFFFF, nullptr, 0); i < n; ++i) if (DragQueryFileW(d, i, b, UINT(std::size(b)))) got.push_back(b);
        DragFinish(d); pictures_from(got); app.refreeze = true; return 0;
    }
    case WM_KEYUP: if (wp == 'Q') app.blink = false; return 0;
    case WM_SYSKEYDOWN: if (wp == VK_F10) { /* F10 is a system key */ } else break; [[fallthrough]];
    case WM_KEYDOWN: {
        const bool shift = !app.headless && (GetKeyState(VK_SHIFT) & 0x8000), rep = lp & (1 << 30);
        const int side = side_for(shift);
        app.refreeze = true;              // frozen: any key that changes a way or the scene recomputes the frozen frame once
        for (int i = 0; i < int(ways.size()); ++i) if (ways[i].vk && int(wp) == ways[i].vk) { if (!rep) choose(side, i); return 0; }
        switch (wp) {
        case VK_PRIOR: case VK_NEXT: {
            const int count = int(ways.size());
            for (int i=1; i<=count; ++i) {
                int next = (sides[side].way + count + (wp==VK_NEXT ? i : -i)) % count;
                const auto &w = ways[next];
                if (w.kind==HISTORY && cnns[w.arg].directSide && cnns[w.arg].directSide!=direct_side()) continue;
                choose(side,next);
                break;
            }
            break;
        }
        case VK_F6: case VK_F7: case VK_F8:
            if (!rep) {
                if (direct_side()) compare_resolve(true, wp==VK_F6 ? BurstMode::CompareSintel :
                                                   wp==VK_F7 ? BurstMode::CompareGrid : BurstMode::CompareLite);
                else set_note("F6-F8 require 540p or 720p input and 1080p output");
            }
            break;
        case 'N': next_network(side); break;
        case 'Z': if (!rep) compare_zerosr(shift); break;
        case 'X': if (!rep) compare_resolve(shift); break;
        case 'P': case 'E': case 'Y': case 'W': case 'G': case 'H': case 'S':
            if (!rep) compare_resolve(direct_side() && !shift && fs::exists(here/direct_file()),
                                     wp=='P' ? BurstMode::Compare34 : wp=='E' ? BurstMode::Compare23 : wp=='S' ? BurstMode::CompareLines :
                                     wp=='H' ? BurstMode::ComparePivot2 : wp=='G' ? BurstMode::ComparePivot :
                                     wp=='W' ? BurstMode::CompareResolve2 : BurstMode::CompareContour);
            break;
        case VK_TAB: app.split = !app.split; break;
        case 'Q': app.blink = true; break;
        case 'L': app.loupe = !app.loupe; break;
        case VK_SPACE: if (!rep) app.paused = !app.paused; break;
        case VK_OEM_PERIOD: if (app.paused) { app.paused = false; advance(1 / 60.0); app.paused = true; app.frozen = false; } break;
        case 'F': app.frozen = !app.frozen; break;
        case 'R':
            app.ih = app.ih == 720 ? 540 : 720;
            app.iw = app.ih*16/9;
            match_direct_scale();
            rebuild();
            break;
        case 'A': app.spp = app.spp > 1 ? 1 : 4; for (auto &s : sides) s.reset = true; break;
        case 'U': app.hud = !app.hud; break;
        case 'C': app.cart = !app.cart; break;
        case 'V': pick_scene((app.scene + (shift ? scene_count() - 1 : 1)) % scene_count()); break;
        case VK_LEFT: case VK_RIGHT: case VK_UP: case VK_DOWN: case VK_HOME:   // in a video: seek (in the free camera the arrows drive)
            if (Video *v = video()) {
                const double d = wp == VK_LEFT ? -5 : wp == VK_RIGHT ? 5 : wp == VK_UP ? 60 : wp == VK_DOWN ? -60 : 0;
                double t = wp == VK_HOME ? 0 : std::fmod(app.vt, v->duration) + d;
                t = std::clamp(t, 0.0, std::max(0.0, v->duration - 1)); v->seek(t); app.vt = t; for (auto &x : sides) x.reset = true;
            }
            break;
        case 'M': app.motion = 1 - app.motion; for (auto &s : sides) s.reset = true; break;
        case 'B':
            if (rep) break;
            if (profile()!=Burst) { set_note("Camera fitting is available on the 4 frames profile (J)"); break; }
            app.camera_fit = !app.camera_fit;
            R.refined_at = -10;
            for (auto &s : sides) if (ways[s.way].kind == HISTORY) {
                drop_temporal(s);
                s.timer = Timer(); s.ms = -1;
            }
            set_note(app.camera_fit ? "4 frames with camera fit" : "4 frames with local motion only");
            break;
        case 'D': case 'J':
            if (rep) break;
            if (wp == 'D') {
                if (profile() != Burst && !inverse_profile(profile())) {
                    set_note("Extra detail is available on 4 frames, Video and Image. F4 picks Auto.");
                    break;
                }
                app.vivid = !app.vivid;
            } else {
                app.burst_mode = BurstMode::Original;
                app.reconstruction = Profile((app.reconstruction+1) % (Automatic+1));
            }
            for (auto &s : sides) if (ways[s.way].kind == HISTORY) {
                if (wp == 'J' || profile() != Burst) drop_temporal(s);
                s.timer = Timer(); s.ms = -1;
            }
            break;
        case 'K': app.filter = (app.filter + 1) % 2; break;
        case 'O': app.out_window = !app.out_window; resized = true; break;
        case 'I': app.info = !app.info; break;
        case VK_F1: app.help = !app.help; break;
        case VK_F4: compare_history(shift); break;
        case VK_F11: toggle_fullscreen(); break;
        case VK_F12: save_now(); break;
        case VK_OEM_4: if (app.pic) app.pic_fps = std::max(1.f, app.pic_fps / 2); else app.speed = std::max(0.125f, app.speed / 2); break;
        case VK_OEM_6: if (app.pic) app.pic_fps = std::min(240.f, app.pic_fps * 2); else app.speed = std::min(8.f, app.speed * 2); break;
        case VK_BACK: app.pic = false; app.pics.clear(); app.pic_tex = Tex(); app.pic_err.clear(); for (auto &s : sides) s.reset = true; break;
        case VK_ESCAPE: if (app.help) app.help = false; else if (fullscreen) toggle_fullscreen(); else quit = true; break;
        }
        return 0;
    }
    }
    return DefWindowProcW(h, msg, wp, lp);
}
LRESULT CALLBACK proc(HWND h, UINT msg, WPARAM wp, LPARAM lp) {   // a key's work that fails is shown, never thrown through Windows
    ++beat;
    try { return proc_body(h, msg, wp, lp); }
    catch (const std::exception &e) { set_note(std::string("that key failed: ") + e.what()); return 0; }
}

void make_window(int show) {              // show: 0 hidden, 1 shown and in front, 2 shown behind the window in front (the stress run)
    WNDCLASSEXW wc{sizeof wc}; wc.lpfnWndProc = proc; wc.hInstance = GetModuleHandleW(nullptr); wc.hCursor = LoadCursorW(nullptr, IDC_ARROW); wc.lpszClassName = L"ThorUpscalerLive";
    wc.hIcon = LoadIconW(nullptr, IDI_APPLICATION); RegisterClassExW(&wc);
    hwnd = CreateWindowExW(0, wc.lpszClassName, L"ZeroSR  |  Upscaler Arena", WS_OVERLAPPEDWINDOW, CW_USEDEFAULT, CW_USEDEFAULT, 1280, 720, nullptr, nullptr, wc.hInstance, nullptr);
    if (!hwnd) throw Fail("no window");
    fit_client(1920, 1080);
    DragAcceptFiles(hwnd, TRUE);
    ComPtr<IDXGIFactory2> fac; OK(CreateDXGIFactory2(0, IID_PPV_ARGS(&fac)));
    DXGI_SWAP_CHAIN_DESC1 d{}; d.Format = DXGI_FORMAT_B8G8R8A8_UNORM; d.SampleDesc = {1, 0}; d.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; d.BufferCount = 2;
    d.Scaling = DXGI_SCALING_NONE; d.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD; d.AlphaMode = DXGI_ALPHA_MODE_IGNORE; d.Flags = DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
    ComPtr<IDXGISwapChain1> s1; OK(fac->CreateSwapChainForHwnd(dev.Get(), hwnd, &d, nullptr, nullptr, &s1)); OK(s1.As(&swap));
    fac->MakeWindowAssociation(hwnd, DXGI_MWA_NO_ALT_ENTER);
    swap->SetMaximumFrameLatency(1); waitable = swap->GetFrameLatencyWaitableObject();
    OK(D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, __uuidof(ID2D1Factory1), nullptr, (void **)d2f.GetAddressOf()));
    ComPtr<IDXGIDevice> dx; OK(dev.As(&dx)); OK(d2f->CreateDevice(dx.Get(), &d2dev)); OK(d2dev->CreateDeviceContext(D2D1_DEVICE_CONTEXT_OPTIONS_NONE, &d2c));
    OK(DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, __uuidof(IDWriteFactory), (IUnknown **)dwf.GetAddressOf()));
    OK(d2c->CreateSolidColorBrush(D2D1::ColorF(D2D1::ColorF::White), &br));
    fonts(); targets();
    ShowCB z{}; D3D11_BUFFER_DESC bd{sizeof(ShowCB), D3D11_USAGE_DEFAULT, D3D11_BIND_CONSTANT_BUFFER, 0, 0, 0}; OK(dev->CreateBuffer(&bd, nullptr, &cb_show)); (void)z;
    pace_timer = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS);
    refresh_rate();
    if (show == 1) { ShowWindow(hwnd, SW_SHOW); SetForegroundWindow(hwnd); }
    else if (show == 2) ShowWindow(hwnd, SW_SHOWNOACTIVATE);
}
void on_resize() {
    resized = false;
    d2c->SetTarget(nullptr); d2target.Reset(); rtv.Reset();
    OK(swap->ResizeBuffers(0, 0, 0, DXGI_FORMAT_UNKNOWN, DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT));
    targets();
    int ow = 1920, oh = 1080;
    if (app.out_window && cw >= 64 && ch >= 36) { ow = cw; oh = cw * 9 / 16; if (oh > ch) { oh = ch; ow = ch * 16 / 9; } ow &= ~1; oh &= ~1; }
    if (ow != app.ow || oh != app.oh) {
        app.ow = ow; app.oh = oh; app.split_x = ow / 2.f;
        match_direct_scale();
        rebuild();
    }
    refresh_rate();
}

// ---------------------------------------------------------------- start-up
void start_gpu() {
    ComPtr<IDXGIFactory1> fac; OK(CreateDXGIFactory1(IID_PPV_ARGS(&fac)));
    ComPtr<IDXGIAdapter1> ad, first;
    for (UINT i = 0; fac->EnumAdapters1(i, &ad) == S_OK; ++i) {
        DXGI_ADAPTER_DESC1 d; ad->GetDesc1(&d);
        if (d.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) { ad.Reset(); continue; }
        if (!first) first = ad;
        if (d.VendorId == 0x10DE) break;     // prefer the discrete NVIDIA card on hybrid systems
        ad.Reset();
    }
    adapter = ad ? ad : first;
    if (!adapter) throw Fail("no GPU");
    DXGI_ADAPTER_DESC1 d; adapter->GetDesc1(&d); char n[256]; WideCharToMultiByte(CP_UTF8, 0, d.Description, -1, n, sizeof n, nullptr, nullptr); gpu_name = n;
    D3D_FEATURE_LEVEL fl = D3D_FEATURE_LEVEL_11_1;
    OK(D3D11CreateDevice(adapter.Get(), D3D_DRIVER_TYPE_UNKNOWN, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT | D3D11_CREATE_DEVICE_VIDEO_SUPPORT, &fl, 1, D3D11_SDK_VERSION, &dev, nullptr, &ctx));
    { ComPtr<ID3D11Multithread> mt; if (SUCCEEDED(ctx.As(&mt))) mt->SetMultithreadProtected(TRUE); }   // the video decoder shares the device
    { D3D11_BUFFER_DESC vb{16, D3D11_USAGE_DEFAULT, D3D11_BIND_CONSTANT_BUFFER, 0, 0, 0}; OK(dev->CreateBuffer(&vb, nullptr, &cb_video)); }
    D3D11_BUFFER_DESC bd{sizeof(Consts), D3D11_USAGE_DEFAULT, D3D11_BIND_CONSTANT_BUFFER, 0, 0, 0}; OK(dev->CreateBuffer(&bd, nullptr, &cb0));
    D3D11_SAMPLER_DESC sd{}; sd.Filter = D3D11_FILTER_MIN_MAG_LINEAR_MIP_POINT; sd.AddressU = sd.AddressV = sd.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP; sd.MaxLOD = D3D11_FLOAT32_MAX;
    OK(dev->CreateSamplerState(&sd, &smp_lin)); sd.Filter = D3D11_FILTER_MIN_MAG_MIP_POINT; OK(dev->CreateSamplerState(&sd, &smp_pnt));
    OK(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&wic)));
}
Tex table(const char *file, int w, int h, DXGI_FORMAT f) {
    std::string d = slurp(here / file);
    if (d.size() != size_t(w) * h * (f == DXGI_FORMAT_R8G8_UNORM ? 2 : 1)) throw Fail(std::string(file) + " is missing or not the right size (SMAA's table)");
    D3D11_TEXTURE2D_DESC td{UINT(w), UINT(h), 1, 1, f, {1, 0}, D3D11_USAGE_IMMUTABLE, D3D11_BIND_SHADER_RESOURCE, 0, 0}; D3D11_SUBRESOURCE_DATA s{d.data(), UINT(w * (f == DXGI_FORMAT_R8G8_UNORM ? 2 : 1)), 0};
    Tex t; t.w = w; t.h = h; t.f = f; OK(dev->CreateTexture2D(&td, &s, &t.t)); OK(dev->CreateShaderResourceView(t.t.Get(), nullptr, &t.s)); return t;
}
void start_common(bool window) {
    wchar_t p[MAX_PATH]; GetModuleFileNameW(nullptr, p, MAX_PATH); here = fs::path(p).parent_path();
    start_gpu();
    compile_all(window);
    if (smaa) { R.area = table("area.rg", 160, 560, DXGI_FORMAT_R8G8_UNORM); R.search = table("search.r", 64, 16, DXGI_FORMAT_R8_UNORM); }
    load_nets(); add_ways(); load_videos();
    sides[0].way = 0; sides[1].way = 2;
    rebuild();
    app.now = app.prev = pose(app.scene, 0);
}

// ---------------------------------------------------------------- checks and pictures without a window
int nn_check(const fs::path &dir, const std::string &frame, const fs::path &out) {
    std::string in = slurp(dir / "device" / "in" / (frame + ".raw"));
    const int h = in.size() == size_t(960) * 540 * 4 ? 540 : in.size() == size_t(1280) * 720 * 4 ? 720 : 0;
    if (!h) { std::printf("%s: not a 540p or 720p input\n", frame.c_str()); return 2; }
    app.iw = h * 16 / 9; app.ih = h; rebuild();
    Mode8 m = load_mode8(dir / "device" / "quant.txt"); if (!m.ok) { std::printf("%s\n", m.why.c_str()); return 2; }
    std::vector<float> f(size_t(app.iw) * app.ih * 4);
    for (size_t i = 0; i < f.size(); ++i) f[i] = (unsigned char)in[i] / 255.f;     // the input as the NPU reads it (in8: q / 255)
    upload(R.nin, f.data());
    std::map<std::string, std::pair<double, double>> enc;          // each tensor's encoding, read again for the integers
    { std::string q = slurp(dir / "device" / "quant.txt"); size_t at = 0; while (at < q.size()) { size_t e = q.find('\n', at); if (e == std::string::npos) e = q.size(); char k[8], n[16]; double s, o;
        if (std::sscanf(q.substr(at, e - at).c_str(), "%7s %15s %lf %lf", k, n, &s, &o) == 4 && !strcmp(k, "act")) enc[n] = {s, o}; at = e + 1; } }
    run("NnConv1", B().T(8, R.nin).U(6, R.nc0).C(1, m.conv[0].Get()), app.iw, app.ih);
    std::vector<std::pair<std::string, const Tex *>> keep = {{"c0", &R.nc0}};
    Tex t[5]; for (auto &x : t) x = Tex(app.iw, app.ih, DXGI_FORMAT_R32G32B32A32_FLOAT, 4);
    const Tex *a = &R.nc0;
    for (int i = 1; i <= 5; ++i) { run("NnConv16", B().T(8, *a).U(6, t[i - 1]).C(1, m.conv[i].Get()), app.iw, app.ih); a = &t[i - 1]; keep.push_back({"c" + std::to_string(i), a}); }
    run("NnAdd", B().T(8, *a).T(9, R.nc0).U(6, R.ns).C(1, m.add.Get()), app.iw, app.ih); keep.push_back({"s", &R.ns});
    run("NnConvOut", B().T(8, R.ns).U(6, R.nans).C(1, m.conv[6].Get()), app.iw, app.ih); keep.push_back({"c6", &R.nans});
    fs::create_directories(out / "Result_0");
    for (auto &k : keep) {
        const int c = k.second->n * 4; const auto [s, o] = enc[k.first];
        std::vector<unsigned char> q(size_t(app.iw) * app.ih * c);
        for (int sl = 0; sl < k.second->n; ++sl) {
            Img r = read(*k.second, sl); const float *v = (const float *)r.data();
            for (size_t px = 0; px < size_t(app.iw) * app.ih; ++px) for (int j = 0; j < 4; ++j)
                q[px * c + sl * 4 + j] = (unsigned char)std::clamp(std::lround(v[px * 4 + j] / s - o), 0L, 255L);
        }
        spit(out / "Result_0" / (k.first + "_native.raw"), q.data(), q.size());
    }
    std::printf("mode 8's tensors of %s (%dx%d) written to %s\\Result_0\n", frame.c_str(), app.iw, app.ih, out.string().c_str());
    return 0;
}
int nn_last(const fs::path &dir, const std::string &stem, const fs::path &out) {
    std::string in = slurp(dir / (stem + "_in.rgba")), nn = slurp(dir / (stem + "_nn.rgba"));
    const int h = in.size() == size_t(960) * 540 * 4 ? 540 : in.size() == size_t(1280) * 720 * 4 ? 720 : 0;
    if (!h || nn.size() != in.size()) { std::printf("%s: inputs missing or of another size\n", stem.c_str()); return 2; }
    app.iw = h * 16 / 9; app.ih = h; app.ow = 1920; app.oh = 1080; rebuild();
    upload(R.color, in.data());
    std::vector<float> f(nn.size()); for (size_t i = 0; i < f.size(); ++i) f[i] = (unsigned char)nn[i] / 255.f; upload(R.nans, f.data());
    fs::create_directories(out);
    Mode8 m; m.last = nq_cb(0, 0, 0, 0); m.last_y = nq_cb(0, 0, 1, 0);
    for (int k = 0; k < 2; ++k) {
        run("NnLast", B().T(0, R.color).T(8, R.nans).U(0, sides[0].out).C(1, (k ? m.last_y : m.last).Get()), 1920, 1080);
        Img r = read(sides[0].out); spit(out / (std::string(k ? "last_y_" : "last_") + std::to_string(h) + ".rgba"), r.data(), r.size());
    }
    std::printf("mode 8's last pass from %dp written to %s\n", h, out.string().c_str());
    return 0;
}
int cnn_check(const fs::path &in_file, int w, int h, const fs::path &out) {
    std::string in = slurp(in_file);
    if (in.size() != size_t(w) * h * 4) { std::printf("%s is not %dx%d RGBA\n", in_file.string().c_str(), w, h); return 2; }
    app.iw = w; app.ih = h; app.ow = 2 * w; app.oh = 2 * h; rebuild();
    upload(R.color, in.data());
    fs::create_directories(out);
    static ComPtr<ID3D11Buffer> y_cb; y_cb = nq_cb(0, 0, 1, 0);
    int bad = 0;
    for (const Cnn &n : cnns) {
        if (!n.ok) { std::printf("%-34s %s\n", n.name.c_str(), n.why.c_str()); ++bad; continue; }
        const Tex &a = run_cnn(n);
        run("NnLast", B().T(0, R.color).T(8, a).U(0, sides[0].out).C(1, y_cb.Get()), app.ow, app.oh);   // exactly 2x: the answer put in place, brightness alone
        Img r = read(a);                  // the answer as floats, [h][w][4]
        std::vector<float> y(size_t(4) * w * h); const float *v = (const float *)r.data();
        for (int yy = 0; yy < h; ++yy) for (int xx = 0; xx < w; ++xx) for (int k = 0; k < 4; ++k) y[size_t(2 * yy + k / 2) * 2 * w + 2 * xx + k % 2] = v[(size_t(yy) * w + xx) * 4 + k];
        const fs::path f = out / (fs::path(n.file).stem().string() + ".f32"); spit(f, y.data(), y.size() * 4);
        std::printf("%-34s -> %s\n", n.name.c_str(), f.filename().string().c_str());
    }
    return bad ? 2 : 0;
}
int shots(const fs::path &dir, int argc, wchar_t **argv) {
    if (fs::exists(dir) && !fs::is_empty(dir)) throw Fail("choose an empty capture directory");
    int scene = 1, frames = 60; double at = 0;
    for (int i = 0; i < argc; ++i) {
        std::wstring a = argv[i];
        if (a == L"--size" && i + 1 < argc) { int h = _wtoi(argv[++i]); app.ih = h == 540 ? 540 : 720; app.iw = app.ih * 16 / 9; }
        else if (a == L"--scene" && i + 1 < argc) scene = _wtoi(argv[++i]);
        else if (a == L"--video" && i + 1 < argc) { vscenes.push_back({argv[++i], nullptr}); scene = scene_count() - 1; }
        else if (a == L"--at" && i + 1 < argc) at = _wtof(argv[++i]);
        else if (a == L"--frames" && i + 1 < argc) frames = std::max(1, _wtoi(argv[++i]));
        else if (a == L"--spp" && i + 1 < argc) app.spp = _wtoi(argv[++i]) > 1 ? 4 : 1;
        else if (a == L"--motion" && i + 1 < argc) app.motion = std::wstring(argv[++i]) == L"none" ? 0 : 1;   // flow (the default) or none
        else throw Fail("unknown or incomplete --shots argument");
    }
    app.headless = true; app.frame_ms = 1000 / 120.0;
    rebuild(); pick_scene(std::clamp(scene, 0, scene_count() - 1)); fs::create_directories(dir);
    if (Video *v = video()) {
        if (!v->why.empty()) { std::printf("%s: %s\n", v->name.c_str(), v->why.c_str()); return 2; }
        app.vt = std::clamp(at, 0.0, std::max(0.0, v->duration-0.5));
        if (app.vt>0) v->seek(app.vt);
        std::printf("%s: %dx%d, %.2f fps, %.0f s; from %.1f s\n", v->name.c_str(), v->w, v->h, v->fps, v->duration, at);
    }
    std::vector<int> list;
    for (int i = 0; i < int(ways.size()); ++i) list.push_back(i);
    std::vector<Side> s(list.size());
    for (size_t k = 0; k < list.size(); ++k) { s[k].way = list[k]; s[k].out = Tex(app.ow, app.oh, DXGI_FORMAT_R8G8B8A8_UNORM); }
    for (int f = 0; f < frames; ++f) {
        advance(1 / 120.0);
        game_picture();
        for (auto &x : s) { run_way(x); gpu_wait(); }           // each way's timer read as the window reads it, not behind a queue
    }
    for (int f = 0; f < 6; ++f) { for (auto &x : s) if (!is_temporal(ways[x.way].kind) && x.err.empty()) { run_way(x); gpu_wait(); } }   // a few more for the timers
    Img g = read(R.color); save_png(dir / "00_game.png", g.data(), app.iw, app.ih, false);
    std::string log;
    for (size_t k = 0; k < list.size(); ++k) {
        const Way &w = ways[s[k].way];
        char n[160]; std::snprintf(n, sizeof n, "%02d_%s.png", int(k + 1), w.name.c_str());
        std::string name = n; for (char &c : name) if (strchr("\\/:*?\"<>|", c)) c = '_';
        if (s[k].err.empty()) { Img a = read(s[k].out); save_png(dir / name, a.data(), app.ow, app.oh, false); }
        char b[400]; std::snprintf(b, sizeof b, "%-36s %s%s\n", w.name.c_str(), s[k].err.empty() ? (s[k].ms >= 0 ? (std::to_string(s[k].ms).substr(0, 5) + " ms").c_str() : "-") : ("not available: " + s[k].err).c_str(), s[k].detail.empty() ? "" : ("  (" + s[k].detail + ")").c_str());
        log += b; std::fputs(b, stdout);
        drop_temporal(s[k]);
    }
    if (app.motion == 1 && R.flow_ms >= 0) { char b[120]; std::snprintf(b, sizeof b, "%-36s %.3f ms  (shared by temporal ways, timed separately)\n", "dense flow", R.flow_ms); log += b; std::fputs(b, stdout); }
    spit(dir / "times.txt", log.data(), log.size());
    return 0;
}
int video_rate(int argc, wchar_t **argv) {  // how fast the first video decodes and averages to the game size, as fast as it can
    double at = 60; int n = 1200;
    for (int i = 0; i < argc; ++i) { std::wstring a = argv[i]; if (a == L"--at" && i + 1 < argc) at = _wtof(argv[++i]); else if (a == L"--frames" && i + 1 < argc) n = _wtoi(argv[++i]); else if (a == L"--size" && i + 1 < argc) { app.ih = _wtoi(argv[++i]) == 540 ? 540 : 720; app.iw = app.ih * 16 / 9; } }
    if (vscenes.empty()) { std::printf("no video: videos.txt is empty\n"); return 2; }
    app.headless = true; rebuild(); pick_scene(WORLD_SCENES); Video *v = video();
    if (!v || !v->why.empty()) { std::printf("%s\n", v ? v->why.c_str() : "no video"); return 2; }
    v->seek(at); app.vt = at; video_frame(); video_area(R.color); ctx->Flush();
    long long first = v->shown, skipped = 0; auto t0 = std::chrono::steady_clock::now();
    for (int i = 1; i <= n; ++i) {
        app.vt = at + i / v->fps; const long long was = v->shown;
        if (!video_frame()) { std::printf("%s\n", app.vid_err.c_str()); return 2; }
        video_area(R.color); ctx->Flush();
        if (v->shown != was + 1) ++skipped;
    }
    read(R.color);                        // waits for the GPU
    const double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("%s from %.0f s: %d frames in %.2f s = %.0f fps decoded and averaged to %dx%d (%lld not the next frame; first %lld)\n", v->name.c_str(), at, n, s, n / s, app.iw, app.ih, skipped, first);
    return 0;
}
void frame(bool draw);
void open_arena(bool capture = false) {
    if (!direct_side()) throw Fail("use 1080p output for the direct models");
    // The existing capture script records a specific historical comparison.
    compare_resolve(true, capture ? BurstMode::Compare23 : BurstMode::CompareGrid);
    if (!app.split || (capture ? !second(sides[0]) || !third(sides[1]) :
                                !fourth(sides[0]) || !fourth(sides[1])))
        throw Fail("could not select the startup comparison");
}

int window_shots(const fs::path &dir, int argc, wchar_t **argv) {   // [--scene n] [--at seconds] [--size 540]
    int scene = 1; double at = 0;
    if (fs::exists(dir) && !fs::is_empty(dir)) throw Fail("choose an empty capture directory");
    for (int i = 0; i < argc; ++i) {
        const std::wstring a = argv[i];
        if (++i == argc) throw Fail("missing capture option value");
        if (a == L"--scene") scene = _wtoi(argv[i]);
        else if (a == L"--at") at = _wtof(argv[i]);
        else if (a == L"--video") { vscenes.push_back({argv[i],nullptr}); scene=scene_count()-1; }
        else if (a == L"--size") {
            app.ih = _wtoi(argv[i]);
            if (app.ih != 540 && app.ih != 720) throw Fail("use --size 540 or 720");
            app.iw = app.ih*16/9;
        } else throw Fail("unknown capture option");
    }
    app.capture_steps = true;
    app.headless = true;                  // a video frame is waited for (no window on screen, nothing paced)
    make_window(0); on_resize(); fs::create_directories(dir); rebuild();
    pick_scene(std::clamp(scene, 0, scene_count() - 1));
    if (Video *v = video()) {
        if (!v->why.empty()) throw Fail(v->why);
        app.vt = std::clamp(at, 0.0, std::max(0.0, v->duration-0.5));
        if (app.vt>0) v->seek(app.vt);
    }
    auto settle = [&](int n) { for (int i = 0; i < n; ++i) frame(false); };
    open_arena(true);
    settle(12);
    app.frozen = true;
    auto capture = [&](const char *name) {
        for (auto &s : sides) if (!s.err.empty()) throw Fail(s.err);
        present_frame(true, dir / name);
        std::printf("%s\n", name);
    };
    app.mouse = {int(view.x + view.w/2), int(view.y + view.h/2)};
    capture("1_split.png");
    app.loupe = true; capture("2_loupe.png"); app.loupe = false;
    app.help = true; capture("3_keys.png"); app.help = false;
    // All screenshots, including the clean A/B pair, show the same frame.
    if (auto v = video()) std::printf("%s\n",v->stats().c_str());
    auto input = read(R.color);
    if (!save_png(dir / "input.png", input.data(), app.iw, app.ih, false)) throw Fail("failed to save input");
    for (int i=0; i<2; ++i) {
        auto &s = sides[i];
        if (!s.err.empty() || !s.history.age) throw Fail("no live history");
        auto pixels = read(s.out);
        if (!save_png(dir / (i ? "B_Lines3.png" : "A_Lines2.png"), pixels.data(), app.ow, app.oh, false))
            throw Fail("failed to save comparison");
    }
    app.split = false; app.info = false;
    present_frame(true, dir / "4_plain.png");
    ComPtr<ID3D11Texture2D> bb, st; OK(swap->GetBuffer(0, IID_PPV_ARGS(&bb)));
    D3D11_TEXTURE2D_DESC d; bb->GetDesc(&d); d.Usage = D3D11_USAGE_STAGING; d.BindFlags = 0; d.CPUAccessFlags = D3D11_CPU_ACCESS_READ; d.MiscFlags = 0; OK(dev->CreateTexture2D(&d, nullptr, &st));
    ctx->CopyResource(st.Get(), bb.Get());
    D3D11_MAPPED_SUBRESOURCE m; OK(ctx->Map(st.Get(), 0, D3D11_MAP_READ, 0, &m));
    if (view.s != 1 || view.x<0 || view.y<0 || view.x+app.ow>d.Width || view.y+app.oh>d.Height) {
        ctx->Unmap(st.Get(),0);
        throw Fail("cannot verify 1:1 presentation at this window size");
    }
    Img a = read(sides[0].out); long long diff = 0, n = 0;
    for (int y = 0; y < app.oh && y + int(view.y) < int(d.Height); ++y) for (int x = 0; x < app.ow && x + int(view.x) < int(d.Width); ++x) {
        const unsigned char *p = (const unsigned char *)m.pData + size_t(y + int(view.y)) * m.RowPitch + size_t(x + int(view.x)) * 4, *q = &a[(size_t(y) * app.ow + x) * 4];
        diff += p[0] != q[2] || p[1] != q[1] || p[2] != q[0]; ++n;
    }
    ctx->Unmap(st.Get(), 0);
    std::printf("client %dx%d, result %dx%d at %.0f,%.0f, scale %.3f: %lld of %lld presented pixels differ from the result\n", cw, ch, app.ow, app.oh, view.x, view.y, view.s, diff, n);
    return diff ? 3 : 0;
}

// ---------------------------------------------------------------- the loop
std::chrono::steady_clock::time_point last_t;
void frame(bool draw) {
    ++beat; note_state();
    if (resized) on_resize();
    auto t = std::chrono::steady_clock::now();
    double dt = std::chrono::duration<double>(t - last_t).count(); last_t = t;
    if (app.headless) dt = 1 / 60.0;
    if (dt > 0.25 || dt <= 0) dt = 1 / 120.0;   // the first frame, or after a stall (a drag of the window): one frame, not a jump
    app.frame_ms = app.frame_ms ? app.frame_ms * 0.9 + dt * 1000 * 0.1 : dt * 1000;
    if (!app.frozen) {
        advance(dt);
        game_picture();
        run_way(sides[0]);
        if (app.split || app.blink) run_way(sides[1]);
    } else if (app.refreeze) {            // nothing moves on: the frozen state drawn again and run through both sides once
        game_picture();                   // a newly selected method needs new frames for its history
        run_way(sides[0]);
        if (app.split || app.blink) run_way(sides[1]);
    }
    app.refreeze = false;
    present_frame(false);
    if (draw) {
        const HRESULT hr = swap->Present(UINT(app.interval), 0);
        if (hr == DXGI_ERROR_DEVICE_REMOVED || hr == DXGI_ERROR_DEVICE_RESET) { char b[120]; std::snprintf(b, sizeof b, "Present: the GPU device was lost (0x%08lx)", (unsigned long)hr); throw Fail(b); }
    }
    else if (app.headless) gpu_wait();    // no Present to hold the CPU back: wait for the GPU, so that the timers keep up as in the window
    else ctx->Flush();
}
// One turn of the window's loop: its messages, the wait for the display (or the 120 Hz pacer), one frame. A frame that fails is shown
// and the loop goes on, unless the GPU device is gone (then out, with Windows' reason) or every frame fails for two seconds.
bool no_present = false;                  // the stress run's --no-present: each frame waited for, never shown (no driver frame cap in Present)
void loop_turn() {
    static int failing = 0;
    MSG msg; while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) { TranslateMessage(&msg); DispatchMessageW(&msg); if (msg.message == WM_QUIT) quit = true; }
    if (quit) return;
    if (IsIconic(hwnd)) { ++beat; Sleep(30); return; }
    if (waitable && !no_present) WaitForSingleObjectEx(waitable, 200, TRUE);
    if (app.limiter || no_present) {      // a display that is not a multiple of 120 Hz (or nothing presented): hold each frame to 1/120 s
        next_frame += std::chrono::microseconds(8333);
        auto now = std::chrono::steady_clock::now();
        if (next_frame < now - std::chrono::milliseconds(20)) next_frame = now;
        if (next_frame > now) { LARGE_INTEGER due; due.QuadPart = -LONGLONG(std::chrono::duration_cast<std::chrono::nanoseconds>(next_frame - now).count() / 100); SetWaitableTimerEx(pace_timer, &due, 0, nullptr, nullptr, nullptr, 0); WaitForSingleObject(pace_timer, 50); }
    }
    try {
        frame(!no_present);
        if (no_present) {                 // nothing presented holds the CPU back: without this, frames queue up and a heavy way's backlog is timed as the next way's
            static ComPtr<ID3D11Query> done[2]; static long long n = 0;          // so the CPU stays at most one frame ahead, as with a present queue
            if (!done[0]) for (auto &q : done) { D3D11_QUERY_DESC d{D3D11_QUERY_EVENT, 0}; OK(dev->CreateQuery(&d, &q)); }
            ctx->End(done[n & 1].Get()); ctx->Flush();
            if (n++ > 0) { BOOL ok = FALSE; while (ctx->GetData(done[n & 1].Get(), &ok, sizeof ok, D3D11_ASYNC_GETDATA_DONOTFLUSH) == S_FALSE) SwitchToThread(); }
        }
        failing = 0;
    }
    catch (const std::exception &e) {
        const HRESULT gone = dev->GetDeviceRemovedReason();
        if (gone != S_OK) { char b[160]; std::snprintf(b, sizeof b, "the GPU device was lost (Windows' reason 0x%08lx); start the viewer again. The last failure: ", (unsigned long)gone); throw Fail(b + std::string(e.what())); }
        set_note(std::string("a frame failed: ") + e.what());
        if (++failing > 240) throw;
    }
}
int window_loop() {
    open_arena();
    make_window(1); on_resize();
    start_watchdog(10, false);
    last_t = std::chrono::steady_clock::now(); next_frame = last_t;
    while (!quit) loop_turn();
    for (auto &s : sides) drop_temporal(s);
    return 0;
}

// The window driven by a script, with the watchdog ending it at a hang (code 4): every way on every scene, the keys that change a way's
// state (motion, seeks, sizes, freeze, pause, split), then an optional soak.
//   live.exe --stress <folder> [--scene n]... [--way text]... [--step s] [--soak s] [--at s] [--visible] [--no-present]
// --way keeps the ways whose name holds the text; --visible shows the window (behind the one in front) instead of a hidden one;
// --no-present paces frames to 1/120 s without presenting them (a window not in front gets the driver's background frame cap).
int stress(const fs::path &dir, int argc, wchar_t **argv) {
    std::vector<int> scenes; std::vector<std::string> only; double step = 0.8, soak = 0, at = 60; bool visible = false;
    for (int i = 0; i < argc; ++i) {
        std::wstring a = argv[i];
        if (a == L"--scene" && i + 1 < argc) scenes.push_back(_wtoi(argv[++i]));
        else if (a == L"--way" && i + 1 < argc) { char b[200]; WideCharToMultiByte(CP_UTF8, 0, argv[++i], -1, b, sizeof b, nullptr, nullptr); only.push_back(b); }
        else if (a == L"--step" && i + 1 < argc) step = std::max(0.1, _wtof(argv[++i]));
        else if (a == L"--soak" && i + 1 < argc) soak = _wtof(argv[++i]);
        else if (a == L"--at" && i + 1 < argc) at = _wtof(argv[++i]);
        else if (a == L"--visible") visible = true;
        else if (a == L"--no-present") no_present = true;
    }
    make_window(visible ? 2 : 0); on_resize(); fs::create_directories(dir);
    start_watchdog(10, true);
    if (scenes.empty()) for (int i = 0; i < scene_count(); ++i) scenes.push_back(i);
    std::vector<int> list;
    for (int i = 0; i < int(ways.size()); ++i) {
        bool keep = only.empty(); for (auto &o : only) keep = keep || ways[i].name.find(o) != std::string::npos;
        if (keep) list.push_back(i);
    }
    last_t = std::chrono::steady_clock::now(); next_frame = last_t;
    int failed_ways = 0; std::string fails;
    auto run_for = [&](double s) { const auto end = std::chrono::steady_clock::now() + std::chrono::duration<double>(s); while (!quit && std::chrono::steady_clock::now() < end) loop_turn(); };
    auto key = [&](WPARAM vk, double s) { proc(hwnd, WM_KEYDOWN, vk, 0); run_for(s); };
    auto told = [&](const std::string &t) { std::printf("  %s\n", t.c_str()); };
    auto seek_at = [&] {                  // on a video: to --at, and on until the seek's first frame shows (decoding up to it can take a second)
        Video *v = video(); if (!v || !v->why.empty()) return;
        app.vt = std::clamp(at, 0.0, std::max(0.0, v->duration-0.5));
        if (app.vt>0) v->seek(app.vt);
        const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(5);
        while (!quit && !v->settled() && v->why.empty() && std::chrono::steady_clock::now() < end) loop_turn();
    };
    for (int sc : scenes) {
        pick_scene(std::clamp(sc, 0, scene_count() - 1)); seek_at();
        std::printf("scene %s\n", scene_name(app.scene).c_str());
        for (int i : list) {
            const Way &w = ways[i]; const bool temporal = is_temporal(w.kind);
            choose(0, i); app.split = false; app.frozen = false; app.paused = false; run_for(0.3);   // its start (a library's, a network's)
            const long long f0 = app.frame; const auto t0 = std::chrono::steady_clock::now();
            run_for(step);
            const double fps = (app.frame - f0) / std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            if (!sides[0].err.empty() && w.kind != TRUTH) { ++failed_ways; fails += "  " + scene_name(app.scene) + " / " + w.name + ": " + sides[0].err + "\n"; }
            char b[96]; std::snprintf(b, sizeof b, "  %.0f frames/s, GPU %.2f ms", fps, sides[0].ms);
            told(w.name + b + (sides[0].err.empty() ? "" : "  (not available: " + sides[0].err + ")"));
            if (!temporal || !sides[0].err.empty()) continue;
            for (int k = 0; k < 2; ++k) key('M', step / 2);   // both motions, ending where it started
            if (video()) for (WPARAM vk : {VK_RIGHT, VK_UP, VK_LEFT, VK_DOWN, VK_HOME}) key(vk, step / 2);
            key('R', step); key('R', step); key('O', step / 2); key('O', step / 2);
            key('F', step / 2); key('F', step / 2); key(VK_SPACE, step / 2); key(VK_SPACE, step / 2);
            told("  its keys done");
        }
    }
    if (soak > 0) {
        pick_scene(std::clamp(scenes[0], 0, scene_count() - 1));
        choose(0, list.empty() ? 0 : list[0]); app.split = false;
        std::printf("soak: %s on %s for %.0f s\n", ways[sides[0].way].name.c_str(), scene_name(app.scene).c_str(), soak);
        seek_at(); run_for(1);            // past the seek and the way's start
        Video *v = video(); const long long f0 = app.frame, s0 = v ? v->shown : 0; const auto t0 = std::chrono::steady_clock::now();
        run_for(soak);
        const double t = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("  %.0f frames/s, GPU %.2f ms%s\n", (app.frame - f0) / t, sides[0].ms, sides[0].err.empty() ? "" : ("  (not available: " + sides[0].err + ")").c_str());
        if (v) std::printf("  the video: %lld frames shown in %.1f s (%.0f a second, the file has %.0f); %s\n", v->shown - s0, t, (v->shown - s0) / t, v->fps, v->stats().c_str());
    }
    std::printf("stress done: no hang, no crash; %d way(s) not available%s\n%s", failed_ways, failed_ways ? ":" : "", fails.c_str());
    for (auto &s : sides) drop_temporal(s);
    return 0;
}

int finish(int code) {                    // the libraries let go of first, then out at once: a library's own clean-up at exit is not ours to wait on
    for (auto &s : sides) drop_temporal(s);
    vscenes.clear();                      // the decoders' threads stopped
    if (ctx) { ctx->ClearState(); ctx->Flush(); }
    std::fflush(stdout);
    TerminateProcess(GetCurrentProcess(), UINT(code));
    return code;
}
#include "profiles.h"
#include "core_lab.h"
#include "sweep.h"
#include "benchmark.h"
#include "check.h"

int wmain(int argc, wchar_t **argv) {
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);   // physical pixels: a 1920x1080 client is 1920x1080 on a 150 % desktop
    CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    MFStartup(MF_VERSION, MFSTARTUP_LITE);
    setvbuf(stdout, nullptr, _IONBF, 0);  // every line at once, also into a pipe
    const std::wstring mode = argc > 1 ? argv[1] : L"";
    if (mode==L"--help") {
        std::puts("ZeroSR Upscaler Arena\n"
                  "  live.exe                                  E: Lines 2 vs 3, P: Lines 3 vs 4, F6/F7/F8: stock vs Sintel/Grid/Grid Lite, F1 for controls\n"
                  "  live.exe --check                          exercise pairs and controls in a hidden window\n"
                  "  live.exe --benchmark                      540p and 720p fast turn, no output files\n"
                  "  live.exe --window-shots DIR [--size 540|720] [--scene N | --video FILE] [--at SEC]\n"
                  "  live.exe --shots DIR [--size 540|720] [--scene N | --video FILE] [--frames N]\n"
                  "  live.exe --sr-lab DIR 540 lines3 ZeroSR20.z20      render input.rgba to a new file\n"
                  "  live.exe --sr-sweep DIR banks 720 4               render 38 inputs for the field scorer\n"
                  "  live.exe --sr-bench DIR 720 pivot2+ ZeroSR15.z15   time input.rgba without saving");
        return 0;
    }
    window_mode = mode.empty();
    SetUnhandledExceptionFilter(on_crash); std::set_terminate(on_terminate);   // a crash leaves a local dump in the crash folder
    try {
        start_common(window_mode || mode == L"--check" || mode == L"--window-shots" || mode == L"--stress");
        std::printf("ZeroSR Arena   |   %s   |   %zu optional CNNs\n", gpu_name.c_str(), cnns.size());
        if (mode == L"--check" && argc == 2) return finish(check_arena());
        if (mode == L"--benchmark" && argc == 2) return finish(benchmark());
        if (mode == L"--sr-lab" || mode == L"--sr-camera" || mode == L"--sr-field" || mode == L"--sr-trust") return finish(core_lab(argc, argv));
        if (mode == L"--sr-bench") return finish(core_lab(argc, argv, true));
        if (mode == L"--sr-sweep") return finish(sr_sweep(argc, argv));
        if (mode == L"--sr-synthetic") return finish(sr_synthetic(argc, argv));
        if (mode == L"--shots" && argc > 2) return finish(shots(argv[2], argc - 3, argv + 3));
        if (mode == L"--window-shots" && argc > 2) return finish(window_shots(argv[2], argc - 3, argv + 3));
        if (mode == L"--stress" && argc > 2) return finish(stress(argv[2], argc - 3, argv + 3));
        if (mode == L"--nn-check" && argc > 4) { char f[64]; WideCharToMultiByte(CP_UTF8, 0, argv[3], -1, f, sizeof f, nullptr, nullptr); return finish(nn_check(argv[2], f, argv[4])); }
        if (mode == L"--nn-last" && argc > 4) { char f[64]; WideCharToMultiByte(CP_UTF8, 0, argv[3], -1, f, sizeof f, nullptr, nullptr); return finish(nn_last(argv[2], f, argv[4])); }
        if (mode == L"--video-rate") return finish(video_rate(argc - 2, argv + 2));
        if (mode == L"--cnn-check" && argc > 5) return finish(cnn_check(argv[2], _wtoi(argv[3]), _wtoi(argv[4]), argv[5]));
        if (!mode.empty()) { std::printf("unknown arguments (use --help)\n"); return finish(2); }
        return finish(window_loop());
    } catch (const std::exception &e) {
        std::printf("stopped: %s\n", e.what());
        watch_paused = true;
        if (window_mode) MessageBoxA(nullptr, e.what(), "ZeroSR Upscaler Arena", MB_OK | MB_ICONERROR);
        return finish(1);
    }
}
