#pragma once
#include "spatial.h"
#include "shared_motion/motion_pair.h"

namespace zsr {
namespace mp = motion_pair;
enum class Controller { Full, Half, Packed };
struct Engine : Spatial {
    using Spatial::Spatial;
    static constexpr auto field = VK_FORMAT_R32G32B32A32_SFLOAT;
    Im color[4]{}, high[2]{}, grad[2]{}, pyr[2][6]{}, a[6]{}, med[6]{};
    Im refined[3]{}, trust[3]{}, ambiguity{}, local{}, camera{}, grid{}, bridgeGrid{}, out{};
    Buf upload{}, hints{};
    bool temporal = false, checked = false, detail = false, contour = false, matched = false;
    bool pivot = false, pivot2 = false, lines = false, wide = false;
    bool lines2 = false, lines3 = false, lines4 = false, bridge = false, hasCameraHint = false;
    unsigned age = 0;
    string resolveKey;

    void configure(const string &mode, Controller controller) {
        detail = !mode.empty() && mode.back() == '+';
        const string name = mode.substr(0, mode.size() - unsigned(detail));
        lines2 = name == "lines2" || name == "lines2-bridge";
        lines3 = name == "lines3" || name == "lines3-bridge";
        lines4 = name == "lines4" || name == "lines4-bridge";
        wide = name == "lines-wide" || name == "lines2" || name == "lines3" || name == "lines4";
        bridge = name == "lines-bridge" || name == "lines2-bridge" || name == "lines3-bridge" || name == "lines4-bridge";
        lines = wide || bridge || name == "lines" || name == "lines-checked";
        pivot2 = lines || name == "pivot2" || name == "pivot2-checked";
        pivot = pivot2 || name == "pivot" || name == "pivot-checked";
        matched = pivot || name == "resolve2" || name == "resolve2-checked";
        contour = matched || name == "contour" || name == "contour-checked";
        checked = name == "resolve-checked" || name == "contour-checked" ||
                  name == "resolve2-checked" || name == "pivot-checked" || name == "pivot2-checked" ||
                  name == "lines-checked" || bridge;
        temporal = contour || checked || name == "resolve";
        require(!checked || H == mp::height, "checked motion requires a 720p source");
        require(temporal || mode == "spatial", "unknown mode");
        resolveKey = lines4 ? "Line4HistoryResolve" :
                     lines3 ? "Line3HistoryResolve" : lines2 ? "Line2HistoryResolve" :
                     lines ? "LineHistoryResolve" : matched ? "R2HistoryResolve" : "HistoryResolve";
        if (controller == Controller::Packed) {
            require(lines3 || lines4, "--packed-controller needs lines3 or lines4, independent or bridge");
            require(halfEnabled, "--packed-controller needs shaderFloat16");
            resolveKey = lines4 ? "Line4PackedHistoryResolve16" : "Line3PackedHistoryResolve16";
        } else if (controller == Controller::Half) {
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
            if (bridge) bridgeGrid = image(W / 16, H / 16, VK_FORMAT_R32G32_SFLOAT);
            hints = buffer(mp::rows * mp::columns * 16, VK_BUFFER_USAGE_TRANSFER_SRC_BIT);
        } else {
            for (int l = wide ? 2 : 1; l < 6; ++l) {
                a[l] = image(W >> l, H >> l, VK_FORMAT_R16G16_SFLOAT);
                med[l] = image(W >> l, H >> l, VK_FORMAT_R16G16_SFLOAT);
            }
        }
    }

    void prepareHints(const mp::Record &r) {
        hasCameraHint = (r.flags & mp::camera) != 0;
        auto *arr = reinterpret_cast<float (*)[mp::columns][4]>(hints->map);
        for (int y = 0; y < mp::rows; ++y)
            for (int x = 0; x < mp::columns; ++x) {
                const auto &v = r.grid[y][x];
                auto p = arr[y][x];
                // Keep the fallback in locals: reading mapped memory back can be very slow.
                const float cx = (r.flags & mp::camera) ? v.camera_x / 16.f : 0;
                const float cy = (r.flags & mp::camera) ? v.camera_y / 16.f : 0;
                p[2] = cx;
                p[3] = cy;
                p[0] = (r.flags & mp::local) ? v.dx / 16.f : cx;
                p[1] = (r.flags & mp::local) ? v.dy / 16.f : cy;
            }
    }
    void search(Im current, unsigned i) {
        auto &now = pyr[i], &prev = pyr[i ^ 1];
        dispatch("Gray", W, H, {{0, current}, {35, now[0]}});
        if (checked) return;
        for (unsigned l = 1; l < 6; ++l) dispatch("Shrink", W >> l, H >> l, {{1, now[l - 1]}, {35, now[l]}});
        if (age)
            for (int l = 5; l > 0; --l) {
                if (wide && l == 4) {
                    // One group per complete 8x8 region of the 1/16 image.
                    // a[5] is free, med[5] still holds its ordinary proposals.
                    dispatch("WideSeeds", (W >> 7) * 8, (H >> 7) * 8, {{1, now[l]}, {2, prev[l]}, {33, a[5]}});
                    dispatch("WideFlow", W >> l, H >> l,
                             {{1, now[l]}, {2, prev[l]}, {3, med[5]}, {6, a[5]}, {33, a[l]}}, Constants(1));
                } else if (wide && l == 1) {
                    // The last pass reads med[2] before reusing its allocation
                    // for the median of the new half-scale vectors.
                    dispatch("Flow", W >> 2, H >> 2,
                             {{1, now[1]}, {2, prev[1]}, {3, med[2]}, {33, a[2]}}, Constants(2));
                } else {
                    dispatch("Flow", W >> l, H >> l,
                             {{1, now[l]}, {2, prev[l]}, {3, l < 5 ? med[l + 1] : prev[l]}, {33, a[l]}},
                             Constants(l < 5));
                }
                const int dst = wide && l == 1 ? 2 : l;
                dispatch("Median", W >> dst, H >> dst, {{3, a[dst]}, {33, med[dst]}});
            }
    }
    void estimate(unsigned t, unsigned i) {
        unsigned j = t % 3;
        Im current = color[t % 4], prev = color[(t + 3) % 4];
        Im y = pyr[i][0], last = pyr[i ^ 1][0];
        // Use a valid sampled image for optional, unvisited branches.
        if (age == 1) dispatch("HistoryGradient", W, H, {{1, last}, {5, last}, {36, grad[i ^ 1]}});
        if (lines && age >= 2)
            dispatch("LineHistoryGradient", W, H,
                     {{1, y}, {4, trust[(t + 2) % 3]}, {5, grad[i ^ 1]}, {36, grad[i]}}, Constants(1));
        else
            dispatch("HistoryGradient", W, H, {{1, y}, {5, grad[i ^ 1]}, {36, grad[i]}}, Constants(1));
        if (bridge)
            dispatch("LineHistoryBridge", W / 16, H / 16,
                     {{6, grad[i]}, {7, grad[i ^ 1]}, {10, grid}, {33, bridgeGrid}});
        Im seed = bridge ? bridgeGrid : checked ? y : med[wide ? 2 : 1];
        dispatch(bridge ? "LineHistoryRefine" : "HistoryRefine", W / 4, H / 4,
                 {{3, seed}, {6, grad[i]}, {7, grad[i ^ 1]}, {10, checked ? grid : y}, {36, local}},
                 Constants(0, checked ? 2 : 0, pivot2, checked && lines ? 1.f : 0.f));
        Constants cameraHint(bridge && hasCameraHint ? 2 : 0);
        if (lines3 || lines4)
            dispatch(lines4 ? "Line4HistoryCamera" : "Line3HistoryCamera", 8, 8,
                     {{6, grad[i]}, {7, grad[i ^ 1]}, {11, local}, {36, camera}}, cameraHint);
        else
            dispatch(lines2 ? "Line2HistoryCamera" : pivot2 ? "P2HistoryCamera" : pivot ? "PvtHistoryCamera" : "HistoryCamera",
                     8, 8, {{11, local}, {36, camera}}, cameraHint);
        dispatch(lines4 ? "Line4HistoryConsensus" :
                 lines3 ? "Line3HistoryConsensus" : lines2 ? "Line2HistoryConsensus" :
                 lines ? "LineHistoryConsensus" : pivot2 ? "P2HistoryConsensus" : pivot ? "PvtHistoryConsensus" :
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
        // Lines carries display flags and an edge estimate. Never sample
        // the slot being overwritten, even on the first pair after a reset.
        dispatch(lines ? "LineHistoryCut" : matched ? "R2HistoryCut" : "HistoryCut", 8, 8,
                 {{0, current}, {4, age >= 2 ? trust[(t + 2) % 3] : y}, {5, prev},
                  {11, refined[j]}, {15, camera}, {35, trust[j]}},
                 Constants(wide, checked && lines && !detail, age));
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
                 Constants(6, contour, age, checked && lines ? 1.f : 0.f));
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
            dispatch(lines4 && age ? "Line4HistoryContour" :
                     lines && age ? "LineHistoryContour" : matched ? "R2HistoryContour" :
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
