// Drive the in-process controls in a hidden window. No system keyboard input.
int check_arena() {
    app.headless = true;
    make_window(false);
    on_resize();
    open_arena();
    if (!app.split || !fourth(sides[0]) || !fourth(sides[1]) ||
        cnns[ways[sides[1].way].arg].file!=grid_file(false))
        throw Fail("could not select the startup comparison");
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
        for (int selection : {int('E'),int('P'),VK_F6,VK_F7,VK_F8}) {
            const bool models = selection==VK_F6 || selection==VK_F7 || selection==VK_F8;
            key(selection);
            pick_scene(2);
            std::vector<Img> inputs;
            for (int i=0; i<7; ++i) {
                frame(false);
                inputs.push_back(read(R.color));
            }
            const Img split[] = {read(sides[0].out), read(sides[1].out)};
            const int selected[] = {sides[0].way,sides[1].way};
            for (int method=0; method<2; ++method) {
                choose(0,selected[method]);
                const char *file = !models || !method ? direct_file() :
                                   selection==VK_F6 ? sintel_file() : grid_file(selection==VK_F8);
                if (cnns[ways[sides[0].way].arg].file!=file) throw Fail("wrong spatial model");
                app.frame += 4;
                app.burst_mode = BurstMode::Lines;
                const int version=models ? 4 : (selection=='E' ? 2 : 3)+method;
                app.lines2 = version==2;
                app.lines3 = version==3;
                app.lines4 = version==4;
                app.wide_search = true;
                drop_temporal(sides[0]);
                for (const auto &pixels : inputs) {
                    ++app.frame;
                    upload(R.color,pixels.data());
                    run_way(sides[0]);
                    if (!sides[0].err.empty()) throw Fail(sides[0].err);
                }
                if (split[method]!=read(sides[0].out))
                    throw Fail("Split differs from Lines "+std::to_string(version)+" replay");
            }
            app.lines2 = app.lines3 = app.lines4 = app.wide_search = false;
            key(selection);
            settle();
            if (!app.split || app.vivid || (models ? !fourth(sides[0]) || !fourth(sides[1]) :
                                  selection=='E' ? !second(sides[0]) || !third(sides[1]) :
                                  !third(sides[0]) || !fourth(sides[1])) ||
                !has_line_fit(sides[0]) || !has_line_fit(sides[1]) ||
                &line_motion(sides[0]) == &line_motion(sides[1]))
                throw Fail("Split lost independent motion or selected the wrong profile");
        }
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
        for (int keycode : {VK_F6,VK_F7,VK_F8}) {
            key(keycode);
            settle();
            key('R');
            settle();
            const char *expected = keycode==VK_F6 ? sintel_file() : grid_file(keycode==VK_F8);
            if (cnns[ways[sides[0].way].arg].file!=direct_file() ||
                cnns[ways[sides[1].way].arg].file!=expected)
                throw Fail("model comparison did not follow the input size");
        }
        std::printf("%dp: all ten pairs, history, frozen detail, blink and scale change passed\n",size);
    }
    settle();
    if (app.ih!=720 || !use_lines(sides[1])) throw Fail("return to 720p failed");
    return 0;
}
