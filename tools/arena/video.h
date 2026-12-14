// A video file decoded by the GPU (Media Foundation, the hardware decoder) straight into D3D11 NV12 textures, for live.cpp's video
// scenes. A thread of its own reads ahead (three frames at most); the window takes the frame its clock has reached, on the device the
// decoder shares (multithread protected). The includer has dev, ctx, ComPtr, OK and Fail.
#pragma once
#include <mfapi.h>
#include <mfidl.h>
#include <mferror.h>
#include <mfreadwrite.h>
#include <propvarutil.h>
#include <atomic>
#include <condition_variable>
#include <deque>
#include <mutex>
#include <thread>

struct Video {
    std::wstring path; std::string name, why;          // why: the reason it cannot play (empty while it can; the window's thread alone writes it)
    int w = 0, h = 0;                                  // the picture's size (the decoder's textures may be taller)
    double fps = 0, duration = 0; long long frames = 0;
    ComPtr<ID3D11Texture2D> tex; ComPtr<ID3D11ShaderResourceView> y, uv; int tw = 0, th = 0;   // the frame on show (a copy)
    long long shown = -1;                              // its index (counting on across loops)

    ~Video() { close(); }
    bool open(const std::wstring &file) {
        path = file; name = fs::path(file).filename().string();
        try {
            OK(MFCreateDXGIDeviceManager(&token_, &mgr_)); OK(mgr_->ResetDevice(dev.Get(), token_));
            ComPtr<IMFAttributes> a; OK(MFCreateAttributes(&a, 3));
            OK(a->SetUnknown(MF_SOURCE_READER_D3D_MANAGER, mgr_.Get()));
            OK(a->SetUINT32(MF_READWRITE_ENABLE_HARDWARE_TRANSFORMS, TRUE));
            OK(a->SetUINT32(MF_SOURCE_READER_DISABLE_DXVA, FALSE));
            if (FAILED(MFCreateSourceReaderFromURL(file.c_str(), a.Get(), &rd_))) throw Fail("Windows cannot open it (is its codec installed?)");
            OK(rd_->SetStreamSelection(DWORD(MF_SOURCE_READER_ALL_STREAMS), FALSE));
            OK(rd_->SetStreamSelection(DWORD(MF_SOURCE_READER_FIRST_VIDEO_STREAM), TRUE));
            ComPtr<IMFMediaType> t; OK(MFCreateMediaType(&t));
            OK(t->SetGUID(MF_MT_MAJOR_TYPE, MFMediaType_Video)); OK(t->SetGUID(MF_MT_SUBTYPE, MFVideoFormat_NV12));
            if (FAILED(rd_->SetCurrentMediaType(DWORD(MF_SOURCE_READER_FIRST_VIDEO_STREAM), nullptr, t.Get()))) throw Fail("no decoder gives NV12 for it");
            ComPtr<IMFMediaType> cur; OK(rd_->GetCurrentMediaType(DWORD(MF_SOURCE_READER_FIRST_VIDEO_STREAM), &cur));
            UINT32 fw = 0, fh = 0, num = 0, den = 0; OK(MFGetAttributeSize(cur.Get(), MF_MT_FRAME_SIZE, &fw, &fh));
            w = int(fw); h = int(fh);
            MFVideoArea area{}; UINT32 got = 0;
            if (SUCCEEDED(cur->GetBlob(MF_MT_MINIMUM_DISPLAY_APERTURE, (UINT8 *)&area, sizeof area, &got)) && got == sizeof area && area.Area.cx > 0) { w = area.Area.cx; h = area.Area.cy; }
            if (SUCCEEDED(MFGetAttributeRatio(cur.Get(), MF_MT_FRAME_RATE, &num, &den)) && den) fps = double(num) / den;
            if (fps <= 0) fps = 60;
            PROPVARIANT v; PropVariantInit(&v);
            if (SUCCEEDED(rd_->GetPresentationAttribute(DWORD(MF_SOURCE_READER_MEDIASOURCE), MF_PD_DURATION, &v)) && v.vt == VT_UI8) duration = double(v.uhVal.QuadPart) / 1e7;
            PropVariantClear(&v);
            if (duration <= 0) duration = 3600;
            frames = std::llround(duration * fps);
        } catch (const std::exception &e) { why = e.what(); rd_.Reset(); return false; }
        stop_ = false; th_ = std::thread([this] { decode(); });
        return true;
    }
    void close() {                                     // the queued frames go back to the decoder first: a read waiting for a free one returns
        if (th_.joinable()) { { std::lock_guard<std::mutex> l(mu_); stop_ = true; q_.clear(); } cv_.notify_all(); th_.join(); }
        q_.clear(); rd_.Reset(); if (mgr_) mgr_.Reset();
    }
    void seek(double t) {                              // t: seconds into the file; the caller's clock is set to t as well
        t = std::clamp(t, 0.0, std::max(0.0, duration - 0.5));
        std::lock_guard<std::mutex> l(mu_);
        seek_ = (long long)(t * 1e7); q_.clear(); hint_ = (long long)std::floor(t * fps + 1e-6);
        floor_ = floor_main_ = hint_;                  // the frames from the key frame before t up to t are skipped
        since_seek_ = false;                           // shown still holds the frame from before the seek until a new one comes
        cv_.notify_all();
    }
    // a frame from after the last seek is on show: from then on the caller's clock waits for a decoder slower than it (a background
    // window under the driver's frame cap, a heavy way) instead of running away from it
    bool settled() const { return since_seek_ && shown >= 0 && shown >= floor_main_; }
    // the frame for clock t (seconds, counting on across loops) into tex; wait: block until the decoder has reached it (pictures
    // without a window). False while nothing has come yet.
    bool update(double t, bool wait) {
        const long long target = (long long)std::floor(t * fps + 1e-6);
        hint_ = target;
        ComPtr<IMFSample> pick; long long at = -1;
        {
            std::unique_lock<std::mutex> l(mu_);
            // Do not wait for a distant sample with a full three-frame queue.
            // Drain up to the target so the decoder can advance, including after seeks.
            const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(10);
            for (;;) {
                if (!err_.empty()) { why = err_; return false; }
                while (!q_.empty() && q_.front().index <= target) {
                    pick = q_.front().s;
                    at = q_.front().index;
                    q_.pop_front();
                    cv_.notify_all();
                }
                // Some streams start after timestamp zero. Use the first available
                // sample after a seek rather than publishing an empty input.
                if (!pick && !settled() && !q_.empty()) {
                    pick = q_.front().s;
                    at = q_.front().index;
                    q_.pop_front();
                }
                if (!wait || at>=target || (shown>=target && settled()) || !q_.empty()) break;
                if (cv_.wait_until(l, until)==std::cv_status::timeout) {
                    why = "timed out waiting for a decoded frame";
                    return false;
                }
            }
        }
        cv_.notify_all();
        if (pick) { copy(pick.Get()); shown = at; since_seek_ = true; }   // (the queue holds only frames from after the last seek)
        return settled();
    }

private:
    struct Frame { ComPtr<IMFSample> s; long long index; };
    ComPtr<IMFDXGIDeviceManager> mgr_; UINT token_ = 0; ComPtr<IMFSourceReader> rd_;
    std::thread th_; std::mutex mu_; std::condition_variable cv_; std::deque<Frame> q_;
    bool stop_ = false; long long seek_ = -1; std::atomic<long long> hint_{0};
    std::string err_;                                  // the decoder thread's reason for stopping (under mu_)
    long long floor_ = -1;                             // the first frame the last seek wants (under mu_)
    long long floor_main_ = -1;                        // the same, the window's thread's copy
    bool since_seek_ = true;                           // a frame has been shown since the last seek (the window's thread's)
public:
    std::atomic<long long> decoded{0}, dropped{0}, last_index{-1};   // the decoder thread's counts (for the stress run and crash\log.txt)
    std::string stats() {
        size_t n; { std::lock_guard<std::mutex> l(mu_); n = q_.size(); }
        char b[160]; std::snprintf(b, sizeof b, "decoded %lld, dropped %lld, last %lld, queued %zu, shown %lld, clock at %lld", decoded.load(), dropped.load(), last_index.load(), n, shown, hint_.load());
        return b;
    }
private:

    void decode() {
        CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        long long loops = 0;
        for (;;) {
            {
                std::unique_lock<std::mutex> l(mu_);
                cv_.wait(l, [&] { return stop_ || seek_ >= 0 || q_.size() < 3; });
                if (stop_) break;
                if (seek_ >= 0) {
                    PROPVARIANT p; InitPropVariantFromInt64(seek_, &p); rd_->SetCurrentPosition(GUID_NULL, p); PropVariantClear(&p);
                    seek_ = -1; loops = 0; q_.clear();
                }
            }
            DWORD flags = 0; LONGLONG ts = 0; ComPtr<IMFSample> s;
            const HRESULT hr = rd_->ReadSample(DWORD(MF_SOURCE_READER_FIRST_VIDEO_STREAM), 0, nullptr, &flags, &ts, &s);
            if (FAILED(hr) || (flags & MF_SOURCE_READERF_ERROR)) {
                char b[96]; std::snprintf(b, sizeof b, "the decoder stopped (0x%08lx)", (unsigned long)hr);
                std::lock_guard<std::mutex> l(mu_); err_ = b; cv_.notify_all(); break;
            }
            if (flags & MF_SOURCE_READERF_ENDOFSTREAM) {   // round again from the start; the indices count on
                ++loops; PROPVARIANT p; InitPropVariantFromInt64(0, &p); rd_->SetCurrentPosition(GUID_NULL, p); PropVariantClear(&p);
                continue;
            }
            if (!s) continue;
            const long long index = std::llround(double(ts) * fps / 1e7) + loops * frames;
            ++decoded; last_index = index;
            std::lock_guard<std::mutex> l(mu_);
            // read before a seek, or between the key frame and a seek's time; a frame merely behind the clock is kept (dropping those
            // froze the picture for good whenever decoding fell behind: the caller's clock waits for the decoder instead)
            if (seek_ >= 0 || index < floor_) { ++dropped; continue; }
            q_.push_back({s, index}); cv_.notify_all();
        }
        CoUninitialize();
    }
    void copy(IMFSample *s) {
        ComPtr<IMFMediaBuffer> b; ComPtr<IMFDXGIBuffer> db; ComPtr<ID3D11Texture2D> t; UINT sub = 0;
        if (FAILED(s->GetBufferByIndex(0, &b)) || FAILED(b.As(&db)) || FAILED(db->GetResource(IID_PPV_ARGS(&t))) || FAILED(db->GetSubresourceIndex(&sub))) {
            why = "the decoder's frames are not on the GPU"; return;
        }
        D3D11_TEXTURE2D_DESC d; t->GetDesc(&d);
        if (!tex || int(d.Width) != tw || int(d.Height) != th) {
            tw = int(d.Width); th = int(d.Height);
            D3D11_TEXTURE2D_DESC n{d.Width, d.Height, 1, 1, DXGI_FORMAT_NV12, {1, 0}, D3D11_USAGE_DEFAULT, D3D11_BIND_SHADER_RESOURCE, 0, 0};
            tex.Reset(); y.Reset(); uv.Reset();
            OK(dev->CreateTexture2D(&n, nullptr, &tex));
            D3D11_SHADER_RESOURCE_VIEW_DESC v{}; v.ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2D; v.Texture2D.MipLevels = 1;
            v.Format = DXGI_FORMAT_R8_UNORM; OK(dev->CreateShaderResourceView(tex.Get(), &v, &y));       // NV12: R8 views the brightness,
            v.Format = DXGI_FORMAT_R8G8_UNORM; OK(dev->CreateShaderResourceView(tex.Get(), &v, &uv));   // R8G8 the colour at half size
        }
        ctx->CopySubresourceRegion(tex.Get(), 0, 0, 0, 0, t.Get(), sub, nullptr);
    }
};
