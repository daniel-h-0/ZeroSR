// Drive the in-process controls in a hidden window. No system keyboard input.
int check_arena() {
    app.headless = true;
    make_window(0);
    on_resize();
    open_arena();
    auto key = [](WPARAM k) { proc_body(hwnd, WM_KEYDOWN, k, 0); };
    auto settle = [] {
        for (int i=0; i<6; ++i) frame(false);
        for (auto &s : sides) {
            if (!s.err.empty()) throw Fail(s.err);
            if (ways[s.way].kind != HISTORY || cnns[ways[s.way].arg].directSide!=direct_side() ||
                s.history.frame!=app.frame || !s.history.age) throw Fail("history did not settle at this size");
        }
    };
    for (int size : {720,540}) {
        if (app.ih!=size) throw Fail("R did not select the requested size");
        // Feed identical pixels to the split view and each standalone profile.
        // Check both sides after motion and color history have filled.
        key('E');
        pick_scene(2);
        std::vector<Img> inputs;
        for (int i=0; i<7; ++i) {
            frame(false);
            inputs.push_back(read(R.color));
        }
        const Img split[] = {read(sides[0].out), read(sides[1].out)};
        for (int method=0; method<2; ++method) {
            app.frame += 4;
            app.burst_mode = BurstMode::Lines;
            app.lines2 = method==0;
            app.lines3 = method==1;
            app.wide_search = true;
            drop_temporal(sides[0]);
            for (const auto &pixels : inputs) {
                ++app.frame;
                upload(R.color,pixels.data());
                run_way(sides[0]);
                if (!sides[0].err.empty()) throw Fail(sides[0].err);
            }
            if (split[method]!=read(sides[0].out))
                throw Fail(method ? "Lines 3 split differs from replay" : "Lines 2 split differs from replay");
        }
        app.lines2 = app.lines3 = app.wide_search = false;
        key('E');
        settle();
        if (!app.split || app.vivid || !second(sides[0]) || !third(sides[1]) ||
            !has_line_fit(sides[0]) || !has_line_fit(sides[1]) ||
            &line_motion(sides[0]) == &line_motion(sides[1]))
            throw Fail("Lines 2/3 lost independent motion or selected the wrong profile");
        key('F'); frame(false);
        const auto saved = app.frame;
        key('D'); frame(false);
        if (!app.frozen || !app.vivid || app.frame!=saved) throw Fail("Lines detail changed time");
        key('F');
        for (auto &pair : {std::pair<char,BurstMode>{'Y',BurstMode::CompareContour},
                            {'W',BurstMode::CompareResolve2}, {'G',BurstMode::ComparePivot},
                            {'H',BurstMode::ComparePivot2}, {'S',BurstMode::CompareLines}}) {
            key(pair.first);
            settle();
            if (!app.split || !app.vivid || app.burst_mode!=pair.second) throw Fail("wrong comparison");
        }
        if (use_lines(sides[0]) || !use_lines(sides[1])) throw Fail("wrong side for Lines");
        key('F'); frame(false);
        const auto frame_id=app.frame;
        key('D'); frame(false);
        if (!app.frozen || app.vivid || app.frame!=frame_id) throw Fail("detail advanced the frozen frame");
        key('D'); key('F');
        key(VK_TAB); key('Q'); frame(false);
        if (app.split || !app.blink) throw Fail("blink compare failed");
        proc_body(hwnd, WM_KEYUP, 'Q', 0);
        key(VK_TAB); settle();
        if (app.blink || !app.split) throw Fail("split view did not return");
        std::printf("%dp: all six pairs, history, frozen detail and blink passed\n",size);
        key('R');
    }
    settle();
    if (app.ih!=720 || !use_lines(sides[1])) throw Fail("return to 720p failed");
    return 0;
}
