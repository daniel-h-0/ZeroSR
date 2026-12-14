// Replay profile parsing shared by desktop batch modes.
#pragma once
#include <fstream>

std::wstring replay_profile(std::wstring profile) {
    if (profile.size()>1 && profile.back()==L'+') { profile.pop_back(); app.vivid = true; }
    if (profile==L"resolve") { app.burst_mode=BurstMode::Resolve; profile=L"phase"; }
    if (profile==L"contour") { app.burst_mode=BurstMode::Contour; profile=L"phase"; }
    if (profile==L"resolve2") { app.burst_mode=BurstMode::Resolve2; profile=L"phase"; }
    if (profile==L"pivot") { app.burst_mode=BurstMode::Pivot; profile=L"phase"; }
    if (profile==L"pivot2") { app.burst_mode=BurstMode::Pivot2; profile=L"phase"; }
    if (profile==L"lines") { app.burst_mode=BurstMode::Lines; profile=L"phase"; }
    if (profile==L"phase-v1") { app.camera_fit=false; profile=L"phase"; }
    if (app.vivid && profile!=L"phase" && profile!=L"linear" && profile!=L"resampled" && profile!=L"area" && profile!=L"auto")
        throw Fail("unsupported detail profile");
    if (profile == L"auto") app.reconstruction = Automatic;
    else if (profile == L"filtered") app.reconstruction = Filtered;
    else if (profile == L"linear") app.reconstruction = LinearArea;
    else if (profile == L"resampled") app.reconstruction = ResampledArea;
    else if (profile == L"area") app.reconstruction = DisplayArea;
    else if (profile == L"phase" || profile == L"untrimmed" || profile == L"local") {
        app.reconstruction = Burst;
        app.consensus = profile != L"local";
        app.edge_gain = profile == L"phase" ? 1.f : 0.f;
    }
    else if (profile == L"projection") app.reconstruction = Projection;
    else if (profile == L"fixed") app.fixed_mix = true;
    else if (profile == L"coarse") app.skip_refine = true;
    else if (profile == L"detail") app.detail_only = true;
    else if (profile != L"rendered") throw Fail("unknown history profile");
    return profile;
}
