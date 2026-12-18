#include "morph2d/model.hpp"

#include <algorithm>
#include <cmath>

namespace morph2d {
namespace {

double edge(Point a, Point b, Point p) {
    // Evaluate a shared edge in a single order to avoid floating-point cracks.
    if (a.y > b.y || (a.y == b.y && a.x > b.x)) return -edge(b, a, p);
    return (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x);
}

// For clockwise triangles in y-down coordinates, own the top and left edges.
bool inside(Point a, Point b, double e) {
    return e > 0 || (e == 0 && (b.y < a.y || (b.y == a.y && b.x > a.x)));
}

void blend(Color& dst, Color src) {
    int from_src = src[3] * 255;
    int from_dst = dst[3] * (255 - src[3]);
    int alpha = from_src + from_dst;
    if (!alpha) return;
    for (int i = 0; i < 3; ++i)
        dst[i] = (src[i] * from_src + dst[i] * from_dst + alpha / 2) / alpha;
    dst[3] = (alpha + 127) / 255;
}

} // namespace

std::vector<Color> Instance::render() const {
    auto pose = evaluate();
    int w = model_->width, h = model_->height;
    std::vector<Color> pixels(w * h);
    std::int64_t remaining = 64 * 1024 * 1024;
    std::vector<Color> mask;
    auto raster = [&](Draw draw, std::vector<Color>& output, bool clipped) {
        auto n = draw.part;
        const auto& part = model_->parts[n];
        const auto& tex = model_->textures[draw.texture];
        const auto& uv = part.uv;
        for (auto [i, j, k] : part.triangles) {
            Point a = pose[n][i], b = pose[n][j], c = pose[n][k];
            double area = edge(a, b, c);
            if (area == 0) continue;
            if (area < 0) {
                std::swap(b, c);
                std::swap(j, k);
                area = -area;
            }
            int left = std::max(0, int(std::floor(std::min({a.x, b.x, c.x}))));
            int top = std::max(0, int(std::floor(std::min({a.y, b.y, c.y}))));
            int right = std::min(w, int(std::ceil(std::max({a.x, b.x, c.x}))));
            int bottom = std::min(h, int(std::ceil(std::max({a.y, b.y, c.y}))));
            if (right <= left || bottom <= top) continue;
            remaining -= (right - left) * (bottom - top);
            if (remaining < 0)
                throw Diagnostic{"render_limit", part.id, "triangles", "over budget", "64 Mi samples"};
            for (int y = top; y < bottom; ++y) {
                for (int x = left; x < right; ++x) {
                    Point p{x + .5, y + .5};
                    double u = edge(b, c, p), v = edge(c, a, p), s = edge(a, b, p);
                    if (!inside(b, c, u) || !inside(c, a, v) || !inside(a, b, s)) continue;
                    auto sample = [&](double f, double g, double l, int size) {
                        double coord = (u * f + v * g + s * l) / area;
                        return std::min(size - 1, int(std::clamp(coord, 0., 1.) * size));
                    };
                    int tx = sample(uv[i].x, uv[j].x, uv[k].x, tex.width);
                    int ty = sample(uv[i].y, uv[j].y, uv[k].y, tex.height);
                    Color src = tex.pixels[ty * tex.width + tx];
                    int at = y * w + x;
                    double coverage = clipped ? mask[at][3] / 255.0 : 1.0;
                    src[3] = std::uint8_t(std::lround(src[3] * part.opacity * coverage));
                    blend(output[at], src);
                }
            }
        }
    };
    // Keep at most one full-size mask. Only adjacent users of the same mask
    // need to share its rasterization, regardless of part declaration order.
    int cached = -1;
    for (auto draw : draw_order()) {
        int source = model_->parts[draw.part].mask;
        if (source >= 0 && source != cached) {
            remaining -= w * h;
            if (remaining < 0)
                throw Diagnostic{"render_limit", model_->parts[source].id, "mask", "over budget", "64 Mi samples"};
            mask.assign(w * h, Color{});
            raster(appearance(source), mask, false);
            cached = source;
        }
        raster(draw, pixels, source >= 0);
    }
    return pixels;
}
} // namespace morph2d
