// A short, deterministic turn. Each method owns the whole motion pipeline.
// Warm up once, reverse order between passes, then sample only settled history.
#pragma once

int benchmark() {
    app.headless = true;
    app.frame_ms = 1000.0/60;
    std::puts("Fast turn with HUD and moving sign. GPU milliseconds, including motion.\n"
              "Excludes scene rendering, CPU waits and presentation. Detail enabled.");
    std::printf("%-8s %-10s %8s %10s %10s\n", "Input", "Method", "Samples", "Median", "P95");
    for (int height : {540, 720}) {
        app.ih = height;
        app.iw = height*16/9;
        rebuild();
        open_arena();
        app.split = false;
        std::vector<double> times[2];
        for (int pass=0; pass<5; ++pass) for (int turn=0; turn<2; ++turn) {
            const int method = turn ^ (pass & 1);
            app.burst_mode = method ? BurstMode::Lines : BurstMode::Pivot2;
            pick_scene(2);
            app.cam_t = app.obj_t = 0;
            app.now = app.prev = pose(2, 0);
            app.frame += 4; // force a discontinuity between independent runs
            auto &side = sides[0];
            drop_temporal(side);
            for (int t=0; t<32; ++t) {
                advance(1.0/60);
                game_picture();
                run_way(side);
                if (!side.err.empty()) throw Fail(side.err);
                gpu_wait();
                if (pass && t>=4) {
                    if (!side.history.age || R.flow_at != app.frame)
                        throw Fail("incomplete history or stale motion during benchmark");
                    const double core = completed_ms(side.timer);
                    const double motion = completed_ms(R.flow_timer);
                    if (core>=0 && motion>=0) times[method].push_back(core + motion);
                }
            }
        }
        for (int method=0; method<2; ++method) {
            auto &t = times[method];
            if (t.empty()) throw Fail("GPU timestamps unavailable");
            std::sort(t.begin(),t.end());
            std::printf("%-8d %-10s %8zu %10.3f %10.3f\n", height, method ? "Lines" : "Pivot 2",
                        t.size(), t[t.size()/2], t[(t.size()*95-1)/100]);
        }
    }
    return 0;
}
