#include "morph2d/scene.hpp"

#include <charconv>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace fs = std::filesystem;
using namespace morph2d;

namespace {
std::string read_file(const fs::path& path, std::size_t limit) {
    std::ifstream stream(path, std::ios::binary | std::ios::ate);
    auto n = stream.tellg();
    if (n < 0 || n > std::streamoff(limit))
        throw std::runtime_error("missing or oversized input: " + path.string());
    std::string bytes(std::size_t(n), '\0');
    if (n > 0 && !stream.seekg(0).read(bytes.data(), n))
        throw std::runtime_error("read failed: " + path.string());
    return bytes;
}
} // namespace

int main(int argc, char** argv) try {
    if (argc < 3 || argc > 4) {
        std::cerr << "usage: morph2d_scene ASSET_DIRECTORY NEW_RGBA_FILE [SECONDS]\n";
        return 2;
    }
    const fs::path root(argv[1]), target(argv[2]);
    auto model = Model::load(read_file(root / "rig.m2d", Model::max_bytes));
    auto scene = SceneClip::load(*model, read_file(root / "scene.txt", Model::max_bytes));
    const auto frame_bytes = std::size_t(model->width) * std::size_t(model->height) * 4;
    std::vector<std::string> storage;
    storage.reserve(model->textures.size());
    std::vector<ExternalTexture> textures;
    textures.reserve(model->textures.size());
    for (const auto& tex : model->textures) {
        storage.push_back(read_file(root / (tex.id + ".rgba"), frame_bytes));
        if (storage.back().size() != frame_bytes)
            throw Diagnostic{"invalid_scene", "scene", tex.id, "size", "canvas rgba"};
        textures.push_back({model->width, model->height,
                            {reinterpret_cast<const std::uint8_t*>(storage.back().data()),
                             storage.back().size()}});
    }
    Motion motion(model, {scene.clip});
    const auto& keys = scene.clip.tracks.front().keys;
    double time = 0;
    if (argc == 4) {
        std::string_view arg(argv[3]);
        auto end = arg.data() + arg.size();
        auto [p, err] = std::from_chars(arg.data(), end, time);
        if (err != std::errc{} || p != end || !(time >= 0 && time <= keys.back().time))
            throw std::runtime_error("invalid sample time");
    }
    if (fs::symlink_status(target).type() != fs::file_type::not_found)
        throw std::runtime_error("expected a new output file");
    std::ofstream out(target, std::ios::binary);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    const std::size_t count = argc == 4 ? 1 : keys.size();
    for (std::size_t i = 0; i < count; ++i) {
        motion.seek(argc == 4 ? time : keys[i].time);
        auto frame = render_layered(motion.pose(), textures, {scene.pixel_art});
        static_assert(sizeof(Color) == 4);
        out.write(reinterpret_cast<const char*>(frame.data()), std::streamsize(frame.size() * 4));
    }
    out.close();
} catch (const Diagnostic& d) {
    std::cerr << d.code << " " << d.path << "\n";
    return 1;
} catch (const std::exception& e) {
    std::cerr << e.what() << "\n";
    return 2;
}
