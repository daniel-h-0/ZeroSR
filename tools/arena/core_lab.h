// Isolated replay for each spatial core. Inputs are real frames, optional
// full-size predictions and optional pair motion. Keep references in the scorer.
#pragma once
#include <fstream>

// Synthetic training material for the direct spatial model. The program
// generates both sizes independently. The last eight poses are for validation.
int sr_synthetic(int argc, wchar_t **argv) {
    if (argc!=3 && argc!=4) throw Fail("--sr-synthetic <new directory> [540|720]");
    const std::wstring height = argc==4 ? argv[3] : L"720";
    if (height!=L"540" && height!=L"720") throw Fail("bad synthetic input height");
    const fs::path target = argv[2];
    if (!fs::create_directory(target)) throw Fail("use a fresh output directory");
    app.headless = true;
    app.step = 1;
    app.ih = height==L"540" ? 540 : 720;
    app.iw = app.ih*16/9;
    rebuild();
    auto write_luma = [](std::ofstream &f, const Tex &texture) {
        Img im = read(texture);
        for (size_t i = 0; i < im.size()/4; ++i)
            im[i] = static_cast<unsigned char>(.2126*im[4*i]+.7152*im[4*i+1]+.0722*im[4*i+2]+.5);
        if (!f.write(reinterpret_cast<const char *>(im.data()), im.size()/4)) throw Fail("failed writing luma");
    };
    std::ofstream low[3], high(target/"reference.y", std::ios::binary);
    for (int j = 0; j < 3; ++j)
        low[j].open(target/("input"+std::to_string(1<<(2*j))+".y"),std::ios::binary);
    for (int i = 0; i < 120; ++i) {
        ++app.frame;
        app.obj_t = 120+i*1.331;
        app.hud = i%4 == 1;
        app.cart = true;
        app.prev = app.now;
        app.now.p = {1.5f*std::cos(i*.734f), 1.54f+.36f*std::sin(i*1.32f), -1.02f+2.1f*std::sin(i*.919f)};
        app.now.yaw = .68f*std::sin(i*.619f)+.14f;
        app.now.pitch = -.038f+.19f*std::cos(i*.448f);
        for (int j = 0; j < 3; ++j) {
            app.spp = 1<<(2*j);
            game_picture();
            write_luma(low[j], R.color);
        }
        Consts c = consts();
        c.spp = 36; c.lod_height = float(app.oh); c.flags |= 16;
        c.res[0] = float(app.ow); c.res[1] = float(app.oh); set(c);
        run("Render", B().U(0,R.truth).U(1,R.dummy_m).U(2,R.dummy_d),app.ow,app.oh);
        write_luma(high, R.truth);
    }
    for (auto &f : low) if (!f.flush()) throw Fail("input flush failed");
    if (!high.flush()) throw Fail("reference flush failed");
    return 0;
}

// Replay the same real pair for each core, and refuse stale files before
// binding any hints from them.
struct PairReplay {
    std::ifstream file;
    uint32_t previous = 0;
    void open(const fs::path& dir, size_t frames) {
        namespace mp = motion_pair;
        auto path = dir/"motion.bin";
        if (app.iw!=mp::width || app.ih!=mp::height || frames<2 ||
            fs::file_size(path)!=(frames-1)*sizeof(mp::Record)) throw Fail("expected one 720p motion record per pair");
        file.open(path,std::ios::binary);
        if (!file) throw Fail("cannot open motion.bin");
        R.pair_grid = Tex(mp::columns,mp::rows,DXGI_FORMAT_R32G32B32A32_FLOAT);
    }
    void frame(const Img& image, unsigned index, Side& side) {
        namespace mp = motion_pair;
        auto sum = mp::checksum(image.data());
        app.pair_flags=0;
        if (index) {
            mp::Record pair;
            if (!file.read(reinterpret_cast<char*>(&pair),sizeof(pair)) || !pair.matches(index,previous,sum))
                throw Fail("motion.bin does not match input pair ending at frame "+std::to_string(index));
            app.pair_flags=pair.flags;
            if (pair.flags & mp::reset) side.reset=true;
            float grid[mp::rows][mp::columns][4];
            for (int y=0;y<mp::rows;++y) for (int x=0;x<mp::columns;++x) {
                auto& v=pair.grid[y][x];
                float *p=grid[y][x];
                p[2]=(pair.flags & mp::camera) ? v.camera_x/16.f : 0;
                p[3]=(pair.flags & mp::camera) ? v.camera_y/16.f : 0;
                p[0]=(pair.flags & mp::local) ? v.dx/16.f : p[2];
                p[1]=(pair.flags & mp::local) ? v.dy/16.f : p[3];
            }
            upload(R.pair_grid,grid);
        }
        previous=sum;
    }
};

// Read the frame just completed after gpu_wait(). The viewer normally polls
// three frames behind. Do not attribute those times to a different frame or
// miss the last three frames of a short clip.
static double completed_ms(const Timer &timer) {
    const int slot = (timer.i+3)&3;
    if (!timer.used[slot]) return -1;
    D3D11_QUERY_DATA_TIMESTAMP_DISJOINT d{};
    UINT64 begin=0, end=0;
    if (ctx->GetData(timer.dis[slot].Get(),&d,sizeof d,0)!=S_OK || d.Disjoint || !d.Frequency ||
        ctx->GetData(timer.t0[slot].Get(),&begin,sizeof begin,0)!=S_OK ||
        ctx->GetData(timer.t1[slot].Get(),&end,sizeof end,0)!=S_OK || end<begin) return -1;
    return double(end-begin)*1000.0/d.Frequency;
}

int core_lab(int argc, wchar_t **argv, bool bench=false) {
    if (argc < 6) throw Fail("--sr-lab, --sr-camera, --sr-field, --sr-trust or --sr-bench <directory> <540|720> <profile> <model> ...");
    const bool field = std::wstring(argv[1]) == L"--sr-field";
    const bool trust = std::wstring(argv[1]) == L"--sr-trust";
    const bool diagnostic = field || trust || std::wstring(argv[1]) == L"--sr-camera";
    const fs::path dir = argv[2];
    const std::wstring size = argv[3], preset = argv[4];
    if (size!=L"540" && size!=L"720") throw Fail("bad input height");
    app.ih = _wtoi(argv[3]);
    app.iw = app.ih*16/9;
    const bool spatial = preset == L"spatial";
    auto key = preset;
    const bool detail = !key.empty() && key.back()==L'+';
    if (detail) key.pop_back();
    // The later replays retain Lines' history and motion-record format.
    app.lines2 = key==L"lines2" || key==L"lines2-bridge";
    app.lines3 = key==L"lines3" || key==L"lines3-bridge";
    app.lines4 = key==L"lines4" || key==L"lines4-bridge";
    if (app.lines2 || app.lines3 || app.lines4)
        key = key==L"lines2" || key==L"lines3" || key==L"lines4" ? L"lines-wide" : L"lines-bridge";
    app.wide_search = key==L"lines-wide";
    if (app.wide_search) key = L"lines";
    const bool resolve_pairs = key.rfind(L"resolve-",0) == 0;
    const bool contour_pairs = key.rfind(L"contour-",0) == 0;
    const bool matched_pairs = key.rfind(L"resolve2-",0) == 0;
    const bool pivot_pairs = key.rfind(L"pivot-",0) == 0;
    const bool pivot2_pairs = key.rfind(L"pivot2-",0) == 0;
    const bool lines_pairs = key.rfind(L"lines-",0) == 0;
    if (lines_pairs) key.erase(0,6);
    if (pivot2_pairs) key.erase(0,7);
    if (pivot_pairs) key.erase(0,6);
    if (matched_pairs) key.erase(0,9);
    if (resolve_pairs) key.erase(0,8);
    if (contour_pairs) key.erase(0,8);
    app.share_camera = key==L"guide" || key==L"joint";
    app.bridge_search = lines_pairs && key==L"bridge";
    app.check_seeds = key==L"checked" || app.bridge_search;
    app.share_search = key==L"seed" || key==L"joint" || app.check_seeds;
    const bool shared = app.share_camera || app.share_search;
    if (resolve_pairs && !shared) throw Fail("unknown Resolve motion source");
    if (contour_pairs && !app.check_seeds) throw Fail("use contour-checked for shared motion");
    if (matched_pairs && !app.check_seeds) throw Fail("use resolve2-checked for shared motion");
    if (pivot_pairs && !app.check_seeds) throw Fail("use pivot-checked for shared motion");
    if (pivot2_pairs && !app.check_seeds) throw Fail("use pivot2-checked for shared motion");
    if (lines_pairs && !app.check_seeds) throw Fail("use lines-checked or lines-bridge for shared motion");
    const bool fit = key==L"lines" || lines_pairs || preset==L"resolve2" || preset==L"pivot" || preset==L"pivot2" ||
                     preset==L"resolve2-checked" || preset==L"pivot-checked" || preset==L"pivot2-checked";
    if (trust && key!=L"lines" && !lines_pairs)
        throw Fail("trust readback requires a Lines profile");
    if (diagnostic && (argc!=6 || !fit))
        throw Fail("motion readback requires resolve2, pivot, pivot2 or lines (optionally -checked) and a single model");
    if (!spatial) {
        std::wstring stream = (lines_pairs || app.wide_search) ? L"lines" : pivot2_pairs ? L"pivot2" : pivot_pairs ? L"pivot" : matched_pairs ? L"resolve2" :
                              contour_pairs ? L"contour" : resolve_pairs ? L"resolve" : L"phase";
        if (detail) stream += L"+";
        auto mode = replay_profile((shared || app.wide_search) ? stream : preset);
        if (mode!=L"phase" && mode!=L"linear" && mode!=L"resampled" && mode!=L"area" && mode!=L"filtered")
            throw Fail("use an explicit reconstruction profile");
    }

    Img im(size_t(app.iw)*app.ih*4);
    const auto bytes = fs::file_size(dir/"input.rgba");
    if (!bytes || bytes % im.size()) throw Fail("incomplete input stream");
    const size_t frames = size_t(bytes/im.size());
    if (bench && frames<6) throw Fail("timing needs at least six frames");
    if (diagnostic && frames<2) throw Fail("camera readback needs at least two frames");
    const fs::path out = dir/preset;
    struct Entry { fs::path file; int index; };
    std::vector<Entry> models;
    for (int a=5; a<argc; ++a) {
        fs::path file = argv[a];
        if (file != file.filename() || file.native().find(L':') != std::wstring::npos)
            throw Fail("expected a bare file name");
        for (const auto &m : models)
            if (!_wcsicmp(file.stem().c_str(),m.file.stem().c_str())) throw Fail("duplicate output name");
        int index = -1;
        if (file.extension()==L".cnn") {
            for (int i=0; i<int(cnns.size()); ++i) if (cnns[i].file == file.string()) index = i;
            if (index < 0) throw Fail("model missing from nets.txt: " + file.string());
            if (!cnns[index].ok) throw Fail(cnns[index].why);
        } else if (file.extension()==L".z15" || file.extension()==L".z20" ||
                   file.extension()==L".g15" || file.extension()==L".g20") {
            const bool large = file.extension()==L".z15" || file.extension()==L".g15";
            if (direct_side()!=(large ? 3 : 4))
                throw Fail("wrong scale for direct core (use 15 at 720p or 20 at 540p)");
            const bool built_in = file==direct_file() || file==grid_file(false) || file==grid_file(true);
            index = direct_network(built_in ? here/file : dir/"cores"/file);
        } else if (file.extension()==L".rgba" && !spatial) {
            if (bench) throw Fail("timing needs an in-process model");
            if (fs::file_size(dir/"cores"/file)!=frames*size_t(app.ow)*app.oh*4)
                throw Fail("wrong number or size of supplied predictions");
        } else throw Fail("expected .cnn, .z15, .z20, .g15, .g20 or, for reconstruction, .rgba");
        models.push_back({file,index});
    }
    if (!bench) fs::create_directories(out);
    rebuild();
    for (const auto &[file,i] : models) {
        const auto dest = out/(file.stem().string()+(trust ? ".trust.f32" : field ? ".field.f32" : diagnostic ? ".camera.f32" : ".rgba"));
        if (!bench && fs::exists(dest)) throw Fail("output exists, use a fresh clip folder");
        std::ifstream input(dir/"input.rgba",std::ios::binary), supplied;
        PairReplay motion;
        if (shared) motion.open(dir,frames);
        // Never publish a partial diagnostic as a complete clip. A later
        // record can still fail its checksum or announce a reset.
        struct Pending {
            fs::path path;
            ~Pending() { if (!path.empty()) DeleteFileW(path.c_str()); }
        } pending;
        std::ofstream output;
        if (diagnostic) {
            fs::path tmp = dest;
            tmp += L".partial";
            output.open(tmp,std::ios::binary | std::ios_base::_Noreplace);
            if (output) pending.path=tmp;
        } else if (!bench) output.open(dest,std::ios::binary);
        if (!input || (!bench && !output)) throw Fail("cannot open replay files");
        const bool external = i<0;
        const auto core = file.stem().string()+".cnn";
        if (external) supplied.open(dir/"cores"/file,std::ios::binary);
        Img prediction(external ? size_t(app.ow)*app.oh*4 : 0);
        // A frame gap breaks the shared flow chain. Each side's reconstructed
        // images and validity counters are also independent of all prior cores.
        app.frame += 4;
        int index = int(ways.size());
        ways.push_back({spatial ? CNN : HISTORY,file.string(),"",0,"",i});
        choose(0,index);
        auto &s = sides[0];
        drop_temporal(s);
        s.timer = Timer();
        std::vector<double> times;
        // Warm up on one whole clip. For timing, rewind and reset history
        // between repetitions. Only the GPU work inside flow and the chosen
        // method is measured. Pair decoding, upload and waiting are excluded.
        const size_t passes = bench ? 2+127/(frames-4) : 1;
        for (size_t pass=0; pass<passes; ++pass) for (size_t t=0; t<frames; ++t) {
            if (pass && t==0) {
                input.seekg(0);
                if (shared) motion.file.seekg(0);
                if (!input || (shared && !motion.file)) throw Fail("cannot rewind replay");
                app.frame += 4;
                s.reset = true;
            }
            if (!input.read(reinterpret_cast<char*>(im.data()),im.size())) throw Fail("short replay");
            ++app.frame;
            if (shared) motion.frame(im,unsigned(t),s);
            upload(R.color,im.data());
            if (external) {
                if (!supplied.read(reinterpret_cast<char*>(prediction.data()),prediction.size())) throw Fail("short prediction");
                // The fourth channel belongs to Contour's history. A caller
                // supplies RGB only, even when its container has spare alpha.
                if (use_contour(s))
                    for (size_t p=3; p<prediction.size(); p+=4) prediction[p]=255;
                upload(R.mid,prediction.data());
                if (!single_image()) flow(true);
                reconstruct(s,core);
            } else {
                run_way(s);
                if (!s.err.empty()) throw Fail(s.err);
                if (bench) {
                    gpu_wait();
                    if (pass && t>=4) {
                        const double core_ms = completed_ms(s.timer);
                        const double flow_ms = spatial || single_image() ? 0 : completed_ms(R.flow_timer);
                        if (core_ms>=0 && flow_ms>=0) times.push_back(core_ms+flow_ms);
                    }
                    continue;
                }
                const double extra = spatial || single_image() ? 0 : R.flow_timer.last;
                if (t>=4 && s.timer.last>=0 && extra>=0) times.push_back(s.timer.last+extra);
            }
            // Trust emits the six Lines decisions alone. The other modes
            // emit one 4x1 RGBA32F camera record per pair, optionally followed
            // by one RGBA32F vector per 4x4 input cell in row-major order.
            // Never write a stale fit, and never use these reads for timing.
            if (diagnostic) {
                if (!t) continue;
                if (shared && (app.pair_flags & motion_pair::reset))
                    throw Fail("split motion diagnostics into uninterrupted clips at resets");
                if (R.refined_at!=app.frame || R.motion.prepared!=app.frame || !R.motion.camera)
                    throw Fail("missing camera fit");
                if (trust) {
                    auto votes = read(R.motion.trust);
                    if (votes.size()!=6*sizeof(float) ||
                        !output.write(reinterpret_cast<const char*>(votes.data()),votes.size()))
                        throw Fail("trust write failed");
                    continue;
                }
                auto row = read(R.motion.camera);
                if (row.size()!=16*sizeof(float) ||
                    !output.write(reinterpret_cast<const char*>(row.data()),row.size()))
                    throw Fail("camera write failed");
                if (field) {
                    auto vectors = read(R.motion.refined);
                    if (vectors.size()!=size_t(app.iw/4)*(app.ih/4)*4*sizeof(float) ||
                        !output.write(reinterpret_cast<const char*>(vectors.data()),vectors.size()))
                        throw Fail("motion field write failed");
                }
                continue;
            }
            auto pixels = read(s.out);
            if (!output.write(reinterpret_cast<char*>(pixels.data()),pixels.size())) throw Fail("replay write failed");
        }
        if (!bench && !output.flush()) throw Fail("replay flush failed");
        std::sort(times.begin(),times.end());
        if (diagnostic) {
            output.close();
            if (!output || !MoveFileW(pending.path.c_str(),dest.c_str()))
                throw Fail("cannot publish diagnostic");
            pending.path.clear();
            std::printf("core %s %s pairs %zu\n",file.string().c_str(),trust ? "trust" : field ? "field" : "camera",frames-1);
        } else if (bench) {
            if (times.empty()) throw Fail("no valid timestamps");
            std::printf("core %s frames %zu passes %zu samples %zu p50_ms %.5f p95_ms %.5f\n",
                file.string().c_str(),frames,passes-1,times.size(),times[times.size()/2],times[(times.size()*95-1)/100]);
        } else {
            std::printf("core %s frames %zu samples %zu median_ms %.5f\n",file.string().c_str(),frames,times.size(),
                        times.empty() ? -1.0 : times[times.size()/2]);
        }
        choose(0,0);
        ways.pop_back();
    }
    return 0;
}
