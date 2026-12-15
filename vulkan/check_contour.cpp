// Isolate the last Lines 4 dispatch. One RGBA8 image, including the two
// presentation controls in alpha. No model, game, motion or history update.
#include "commands.h"
#include <memory>

namespace zsr {
static void checkContour(int argc, char **argv) {
    require(argc == 6, "usage: check-contour SHADERS normal|detail 0|1 INPUT OUTPUT");
    const string mode(argv[2]), repair(argv[3]);
    require(mode == "normal" || mode == "detail", "expected normal or detail");
    require(repair == "0" || repair == "1", "expected a binary repair flag");
    constexpr unsigned width = 1920, height = 1080;
    constexpr size_t bytes = width * height * 4;
    require(fs::file_size(argv[4]) == bytes, "expected one 1920 x 1080 RGBA8 frame");
    require(!fs::exists(argv[5]), "use a fresh output path");

    Commands e;
    e.init(argv[1], nullptr);
    Im high = e.image(width, height, VK_FORMAT_R8G8B8A8_UNORM);
    Im out = e.image(width, height, VK_FORMAT_R8G8B8A8_UNORM);
    Im trust = e.image(6, 1, VK_FORMAT_R32_SFLOAT);
    Buf upload = e.buffer(bytes, VK_BUFFER_USAGE_TRANSFER_SRC_BIT);
    Buf download = e.buffer(bytes, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
    const float flags[6] = {0, 0, 0, 0, repair == "1" ? 1.f : 0.f, 0};
    Buf control = e.buffer(sizeof(flags), VK_BUFFER_USAGE_TRANSFER_SRC_BIT, flags);
    std::ifstream input(argv[4], std::ios::binary);
    require(bool(input.read(reinterpret_cast<char *>(upload->map), bytes)), "input read failed");

    e.startFrame(true);
    e.transfer(high, upload, true);
    VkBufferImageCopy r{};
    r.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
    r.imageExtent = {6, 1, 1};
    e.CmdCopyBufferToImage(e.cb, control->buffer, trust->image, VK_IMAGE_LAYOUT_GENERAL, 1, &r);
    e.barrier();
    e.dispatch("Line4HistoryContour", width, height, {{4, trust}, {10, high}, {32, out}},
               Constants(0, 0, 0, mode == "detail" ? 2.f : 1.f));
    e.transfer(out, download, false);
    e.finish(download);

    auto close = [](FILE *f) { std::fclose(f); };
    std::unique_ptr<FILE, decltype(close)> file(std::fopen(argv[5], "wbx"), close);
    require(bool(file), "create failed, use a fresh output path");
    require(std::fwrite(download->map, 1, bytes, file.get()) == bytes, "output write failed");
    require(std::fclose(file.release()) == 0, "output close failed");
}
} // namespace zsr

int main(int argc, char **argv) {
    try {
        zsr::checkContour(argc, argv);
        return 0;
    } catch (const std::exception &e) {
        std::fprintf(stderr, "check-contour: %s\n", e.what());
        return 1;
    }
}
