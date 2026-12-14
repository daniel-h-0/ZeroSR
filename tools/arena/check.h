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
        std::printf("%dp: all five pairs, history, frozen detail and blink passed\n",size);
        key('R');
    }
    settle();
    if (app.ih!=720 || !use_lines(sides[1])) throw Fail("return to 720p failed");
    return 0;
}
