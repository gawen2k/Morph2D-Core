#include "morph2d/scene.hpp"

#include <algorithm>
#include <cmath>
#include <locale>
#include <sstream>

namespace morph2d {
namespace {

constexpr int kMaxTextureDim = 8192;

void require_scene(bool valid, const char* field) {
    if (!valid)
        throw Diagnostic{"invalid_scene", "scene", field, "invalid", "valid layered scene input"};
}

// Interpolate in premultiplied space so transparent neighbors never bleed dark halos.
Color mix_premul(Color a, Color b, double t) {
    if (t <= 0) return a;
    if (t >= 1) return b;
    double x = a[3] * (1.0 - t);
    double y = b[3] * t;
    if (x + y == 0.0) return {};
    for (int i = 0; i < 3; ++i)
        a[i] = std::uint8_t(std::lround((a[i] * x + b[i] * y) / (x + y)));
    a[3] = std::uint8_t(std::lround(x + y));
    return a;
}

Color sample_texture(const ExternalTexture& tex, Point uv, bool pixel_art) {
    double x = std::clamp(uv.x * tex.width - 0.5, 0.0, double(tex.width - 1));
    double y = std::clamp(uv.y * tex.height - 0.5, 0.0, double(tex.height - 1));
    const auto* bytes = tex.rgba.data();
    if (pixel_art) {
        const int ix = int(std::lround(x));
        const int iy = int(std::lround(y));
        const auto* p = bytes + 4 * (std::size_t(iy) * tex.width + ix);
        return {p[0], p[1], p[2], p[3]};
    }
    const int i = int(x);
    const int j = int(y);
    const int next_x = std::min(i + 1, tex.width - 1);
    const int next_y = std::min(j + 1, tex.height - 1);
    const auto* a0 = bytes + 4 * (std::size_t(j) * tex.width + i);
    const auto* a1 = bytes + 4 * (std::size_t(j) * tex.width + next_x);
    const auto* b0 = bytes + 4 * (std::size_t(next_y) * tex.width + i);
    const auto* b1 = bytes + 4 * (std::size_t(next_y) * tex.width + next_x);
    if ((a0[3] & a1[3] & b0[3] & b1[3]) == 255) {
        const double u = x - i;
        const double v = y - j;
        Color out{0, 0, 0, 255};
        for (int k = 0; k < 3; ++k) {
            double top = a0[k] + u * (a1[k] - a0[k]);
            double bottom = b0[k] + u * (b1[k] - b0[k]);
            out[k] = std::uint8_t(0.5 + top + v * (bottom - top));
        }
        return out;
    }
    auto top = mix_premul({a0[0], a0[1], a0[2], a0[3]}, {a1[0], a1[1], a1[2], a1[3]}, x - i);
    auto bottom = mix_premul({b0[0], b0[1], b0[2], b0[3]}, {b1[0], b1[1], b1[2], b1[3]}, x - i);
    return mix_premul(top, bottom, y - j);
}

} // namespace

std::vector<Color> render_layered(const Instance& pose,
                                  std::span<const ExternalTexture> textures,
                                  LayeredOptions options) {
    const auto& model = pose.model();
    require_scene(!textures.empty() && textures.size() == model.textures.size(), "textures");
    for (const auto& tex : textures) {
        require_scene(tex.width >= 1 && tex.width <= kMaxTextureDim &&
                      tex.height >= 1 && tex.height <= kMaxTextureDim, "dimensions");
        const auto expected = std::size_t(tex.width) * std::size_t(tex.height) * 4;
        require_scene(tex.rgba.size() == expected, "rgba");
    }
    require_scene(options.shadows.empty() || options.shadows.size() == textures.size(), "shadows");
    return pose.render_sampled(
        [&](std::size_t index, Point uv) {
            return sample_texture(textures[index], uv, options.pixel_art);
        },
        options.shadows);
}

SceneClip SceneClip::load(const Model& model, std::string_view data) {
    require_scene(data.size() <= Model::legacy_max_bytes, "size");
    std::istringstream in{std::string(data)};
    in.imbue(std::locale::classic());
    std::string magic, id;
    int version = 0, width = 0, height = 0, hz = 0, frames = 0, pixel = 0, loop = 0;
    require_scene(bool(in >> magic >> version >> width >> height >> hz >> frames >> pixel >> loop)
                  && magic == "scene" && version == 1
                  && width == model.width && height == model.height
                  && hz >= 1 && hz <= 120
                  && frames >= 2 && frames <= 120 * hz + 1
                  && (pixel == 0 || pixel == 1)
                  && (loop == 0 || loop == 1), "header");
    SceneClip result{};
    result.width = width;
    result.height = height;
    result.hz = hz;
    result.pixel_art = pixel == 1;
    result.loop = loop == 1;
    result.clip.loop = result.loop;
    for (const auto& axis : model.axes) {
        require_scene(bool(in >> id) && id == axis.id, "axis");
        Track track{id, {}, false};
        track.keys.reserve(std::size_t(frames));
        for (int i = 0; i < frames; ++i) {
            double v = 0;
            require_scene(bool(in >> v) && std::isfinite(v)
                          && v >= axis.minimum && v <= axis.maximum, "value");
            track.keys.push_back({double(i) / hz, v});
        }
        require_scene(!result.loop || track.keys.front().value == track.keys.back().value, "loop");
        result.clip.tracks.push_back(std::move(track));
    }
    in >> std::ws;
    require_scene(in.eof(), "trailing");
    return result;
}

} // namespace morph2d
