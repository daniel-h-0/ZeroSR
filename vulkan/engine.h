#pragma once
#include "spatial.h"
#include "motion_pair.h"

namespace zsr {
namespace mp = motion_pair;
struct Engine : Spatial {
    using Spatial::Spatial;
    static constexpr auto field = VK_FORMAT_R32G32B32A32_SFLOAT;
    Im color[4]{}, high[2]{}, grad[2]{}, pyr[2][6]{}, a[6]{}, med[6]{};
    Im refined[3]{}, trust[3]{}, ambiguity{}, local{}, camera{}, grid{}, out{};
    Buf upload{}, hints{};
    bool temporal = false, checked = false, detail = false, contour = false, matched = false;
    bool pivot = false, pivot2 = false, lines = false;
    unsigned age = 0;
    string resolveKey;

    void configure(const string &mode, bool halfController) {
        detail = !mode.empty() && mode.back() == '+';
        const string name = mode.substr(0, mode.size() - unsigned(detail));
        lines = name == "lines" || name == "lines-checked";
        pivot2 = lines || name == "pivot2" || name == "pivot2-checked";
        pivot = pivot2 || name == "pivot" || name == "pivot-checked";
        matched = pivot || name == "resolve2" || name == "resolve2-checked";
        contour = matched || name == "contour" || name == "contour-checked";
        checked = name == "resolve-checked" || name == "contour-checked" ||
                  name == "resolve2-checked" || name == "pivot-checked" || name == "pivot2-checked" ||
                  name == "lines-checked";
        temporal = contour || checked || name == "resolve";
        require(!checked || H == mp::height, "checked motion requires a 720p source");
        require(temporal || mode == "spatial", "unknown mode");
        resolveKey = lines ? "LineHistoryResolve" : matched ? "R2HistoryResolve" : "HistoryResolve";
        if (halfController) {
            require(matched, "--half-controller needs resolve2, pivot, pivot2 or lines");
            require(halfEnabled, "--half-controller needs shaderFloat16");
            resolveKey += "16";
        }
        upload = buffer(W * H * 4, VK_BUFFER_USAGE_TRANSFER_SRC_BIT);
        color[0] = image(W, H, rgba);
        if (!temporal) return;
        out = image(X, Y, rgba);
        for (int i = 1; i < 4; ++i) color[i] = image(W, H, rgba);
        for (int i = 0; i < 2; ++i) {
            high[i] = image(X, Y, rgba);
            grad[i] = image(W, H, VK_FORMAT_R16G16B16A16_SFLOAT);
            for (int l = 0; l < (checked ? 1 : 6); ++l) pyr[i][l] = image(W >> l, H >> l, VK_FORMAT_R16_SFLOAT);
        }
        for (int i = 0; i < 3; ++i) {
            refined[i] = image(W / 4, H / 4, field);
            trust[i] = image(lines ? 6 : 4, 1, VK_FORMAT_R32_SFLOAT);
        }
        ambiguity = image(W / 4, H / 4, VK_FORMAT_R32G32_SFLOAT);
        local = image(W / 4, H / 4, field);
        camera = image(4, 1, field);
        if (checked) {
            grid = image(mp::columns, mp::rows, field);
            hints = buffer(mp::rows * mp::columns * 16, VK_BUFFER_USAGE_TRANSFER_SRC_BIT);
        } else {
            for (int l = 1; l < 6; ++l) {
                a[l] = image(W >> l, H >> l, VK_FORMAT_R16G16_SFLOAT);
                med[l] = image(W >> l, H >> l, VK_FORMAT_R16G16_SFLOAT);
            }
        }
    }

    void prepareHints(const mp::Record &r) {
        float arr[mp::rows][mp::columns][4];
        for (int y = 0; y < mp::rows; ++y)
            for (int x = 0; x < mp::columns; ++x) {
                const auto &v = r.grid[y][x];
                auto p = arr[y][x];
                p[2] = (r.flags & mp::camera) ? v.camera_x / 16.f : 0;
                p[3] = (r.flags & mp::camera) ? v.camera_y / 16.f : 0;
                p[0] = (r.flags & mp::local) ? v.dx / 16.f : p[2];
                p[1] = (r.flags & mp::local) ? v.dy / 16.f : p[3];
            }
        std::memcpy(hints->map, arr, sizeof(arr));
    }
    void search(Im current, unsigned i) {
        auto &now = pyr[i], &prev = pyr[i ^ 1];
        dispatch("Gray", W, H, {{0, current}, {35, now[0]}});
        if (checked) return;
        for (unsigned l = 1; l < 6; ++l) dispatch("Shrink", W >> l, H >> l, {{1, now[l - 1]}, {35, now[l]}});
        if (age)
            for (int l = 5; l > 0; --l) {
                dispatch("Flow", W >> l, H >> l,
                         {{1, now[l]}, {2, prev[l]}, {3, l < 5 ? med[l + 1] : prev[l]}, {33, a[l]}},
                         Constants(l < 5));
                dispatch("Median", W >> l, H >> l, {{3, a[l]}, {33, med[l]}});
            }
    }
    void estimate(unsigned t, unsigned i) {
        unsigned j = t % 3;
        Im current = color[t % 4], prev = color[(t + 3) % 4];
        Im y = pyr[i][0], last = pyr[i ^ 1][0];
        // Use a valid sampled image for optional, unvisited branches.
        if (age == 1) dispatch("HistoryGradient", W, H, {{1, last}, {5, last}, {36, grad[i ^ 1]}});
        dispatch("HistoryGradient", W, H, {{1, y}, {5, grad[i ^ 1]}, {36, grad[i]}}, Constants(1));
        dispatch(
            "HistoryRefine", W / 4, H / 4,
            {{3, checked ? y : med[1]}, {6, grad[i]}, {7, grad[i ^ 1]}, {10, checked ? grid : y}, {36, local}},
            Constants(0, checked ? 2 : 0, pivot2));
        dispatch(pivot2 ? "P2HistoryCamera" : pivot ? "PvtHistoryCamera" : "HistoryCamera",
                 8, 8, {{11, local}, {36, camera}});
        dispatch(lines ? "LineHistoryConsensus" : pivot2 ? "P2HistoryConsensus" : pivot ? "PvtHistoryConsensus" :
                 matched ? "R2HistoryConsensus" : "HistoryConsensus",
                 W / 4, H / 4,
                 {{1, y},
                  {2, last},
                  {5, camera},
                  {6, grad[i]},
                  {7, grad[i ^ 1]},
                  {10, y},
                  {11, local},
                  {33, ambiguity},
                  {36, refined[j]}},
                 Constants(0, 1));
        // Lines carries a display bit and an edge estimate. Never sample
        // the slot being overwritten, even on the first pair after a reset.
        dispatch(lines ? "LineHistoryCut" : matched ? "R2HistoryCut" : "HistoryCut", 8, 8,
                 {{0, current}, {4, age >= 2 ? trust[(t + 2) % 3] : y}, {5, prev},
                  {11, refined[j]}, {15, camera}, {35, trust[j]}},
                 Constants(0, 0, age));
    }
    void combine(unsigned t, unsigned i) {
        unsigned j = t % 3;
        Im current = color[t % 4], prev = color[(t + 3) % 4];
        unsigned f = age >= 2 ? (t + 2) % 3 : j, g = age >= 3 ? (t + 1) % 3 : j;
        dispatch(resolveKey, X, Y,
                 {{0, high[i ^ 1]},
                  {1, age >= 2 ? color[(t + 2) % 4] : prev},
                  {2, age >= 3 ? color[(t + 1) % 4] : prev},
                  {3, local},
                  {4, trust[j]},
                  {5, prev},
                  {6, current},
                  {7, refined[f]},
                  {8, refined[g]},
                  {10, mid},
                  {11, refined[j]},
                  {12, trust[f]},
                  {13, trust[g]},
                  {14, ambiguity},
                  {15, camera},
                  {16, grad[i]},
                  {32, high[i]}},
                 Constants(6, contour, age));
    }
    Im inputs(unsigned t, bool reset) {
        Im current = color[temporal ? t % 4 : 0];
        transfer(current, upload, true);
        if (checked && t && !reset) transfer(grid, hints, true);
        barrier();
        age = t && !reset ? std::min(3u, age + 1) : 0;
        return current;
    }
    // Neither motion refinement nor its history checks sample the spatial
    // network. Those passes can run while another processor produces mid.
    void motion(unsigned t, Im current) {
        if (temporal) {
            search(current, t % 2);
            if (age) estimate(t, t % 2);
        }
    }
    Im compose(unsigned t, bool profile = false) {
        if (!temporal) return mid;
        unsigned i = t % 2;
        if (age)
            combine(t, i);
        else
            copy(mid, high[i]);
        if (profile) mark();
        if (age || detail) {
            // With no valid predecessor the only available image is spatial.
            dispatch(lines && age ? "LineHistoryContour" : matched ? "R2HistoryContour" :
                     contour ? "HistoryContour" : "HistoryFinish", X, Y,
                     {{4, trust[t % 3]}, {10, high[i]}, {32, out}},
                     Constants(0, 0, 0, detail ? 2.f : 1.f));
        }
        return (age || detail) ? out : high[i];
    }
    // Times bracket only work on resident images. Keep the same stage
    // boundaries for the original single-submission benchmark.
    Im record(unsigned t, bool reset) {
        Im current = inputs(t, reset);
        mark();
        spatial(current);
        mark();
        if (!temporal) return mid;
        search(current, t % 2);
        mark();
        if (age) estimate(t, t % 2);
        Im result = compose(t, true);
        mark();
        return result;
    }
};
} // namespace zsr
