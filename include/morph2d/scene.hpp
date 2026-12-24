#pragma once

#include "morph2d/motion.hpp"

#include <cstdint>
#include <span>
#include <string_view>
#include <vector>

namespace morph2d {

// Straight RGBA8 buffer, tightly packed, top-to-bottom row-major.
// Borrowed only during render_layered().
struct ExternalTexture {
    int width = 0;
    int height = 0;
    std::span<const std::uint8_t> rgba{};
};

struct LayeredOptions {
    bool pixel_art = false;
    std::span<const Shadow> shadows{};
};

// General-purpose external RGBA8 renderer for any model version.
// textures must match model.textures in count and declaration order.
std::vector<Color> render_layered(const Instance& pose,
                                  std::span<const ExternalTexture> textures,
                                  LayeredOptions options = {});

// Uniformly sampled clip file ("scene 1 ..."). Axes follow model.axes order.
struct SceneClip {
    int width = 0;
    int height = 0;
    int hz = 30;
    bool pixel_art = false;
    bool loop = false;
    Clip clip{};

    static SceneClip load(const Model& model, std::string_view data);
};

} // namespace morph2d
