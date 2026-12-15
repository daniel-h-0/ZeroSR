#pragma once

// Only the source pixels enter the two replays. The field scorer computes
// the reference motion separately from the same camera and layer parameters.
int sr_sweep(int argc, wchar_t **argv) {
    if (argc!=6) throw Fail("--sr-sweep <new directory> <scene> <540|720> <1|4>");
    const std::wstring scene=argv[3], height=argv[4], samples=argv[5];
    const wchar_t *names[] = {L"wings", L"gantry", L"spokes", L"skein", L"wicket", L"banks", L"signs", L"orchard"};
    int shot=0;
    for (const auto *name : names) { if (scene==name) break; ++shot; }
    if (shot==int(std::size(names))) throw Fail("unknown sweep scene");
    if (height!=L"540" && height!=L"720") throw Fail("expected 540 or 720");
    if (samples!=L"1" && samples!=L"4") throw Fail("expected 1 or 4 samples");
    app.headless=true;
    app.ih=_wtoi(argv[4]);
    app.iw=app.ih*16/9;
    app.spp=_wtoi(argv[5]);
    rebuild();

    // Compile only for this diagnostic. Normal playback uses the existing shaders.
    ComPtr<ID3DBlob> shader, errors;
    HRESULT hr=D3DCompileFromFile((here/"sweep.hlsl").c_str(), nullptr, D3D_COMPILE_STANDARD_FILE_INCLUDE,
                                  "FitSweep", "cs_5_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &shader, &errors);
    if (FAILED(hr)) throw Fail(errors ? (const char*)errors->GetBufferPointer() : "cannot compile sweep.hlsl");
    OK(dev->CreateComputeShader(shader->GetBufferPointer(),shader->GetBufferSize(),nullptr,&css["FitSweep"]));
    const fs::path target=argv[2];
    if (!fs::create_directory(target)) throw Fail("use a fresh sweep directory");
    std::ofstream out(target/"input.rgba",std::ios::binary);
    if (!out) throw Fail("cannot create sweep input");
    for (int frame=0; frame<38; ++frame) {
        app.obj_t=frame+30+64*shot;
        set(consts());
        run("FitSweep",B().U(0,R.color).U(1,R.mtrue).U(2,R.depth),app.iw,app.ih);
        const Img image=read(R.color);
        if (!out.write(reinterpret_cast<const char*>(image.data()),image.size())) throw Fail("sweep write failed");
    }
    out.close();
    if (!out) throw Fail("sweep close failed");
    return 0;
}
