#pragma once

// Masks, distances and fills on one canvas. Offline authoring only: the playback SDK never works on pixels.

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <utility>
#include <vector>

namespace morph2d::raster {

using Rgb = std::array<double, 3>;
using Mask = std::vector<std::uint8_t>;
using Field = std::vector<float>;
using Piece = std::vector<int>;          // the pixels of one connected area
using Image = std::vector<std::uint8_t>; // straight RGBA8

inline double unit(double v) { return std::clamp(v, 0., 1.); }
inline int nearest(double v) { return int(std::floor(v + .5)); }

// Colours are kept in 8 bits between the steps and rounded half to even.
inline std::uint8_t byte(double v) { return v > 0 ? std::uint8_t(std::nearbyint(std::min(v, 255.))) : 0; }

inline Rgb colour(const Image& d, int i) { return {double(d[4 * i]), double(d[4 * i + 1]), double(d[4 * i + 2])}; }
inline double light(const Rgb& p) { return (p[0] * 3 + p[1] * 6 + p[2]) / 10; }
inline double light(const Image& d, int i) { return (d[4 * i] * 3 + d[4 * i + 1] * 6 + d[4 * i + 2]) / 10.; }
inline double warmth(const Image& d, int i) { return double(d[4 * i]) - d[4 * i + 2]; }
inline void put(Image& d, int i, const Rgb& c, double alpha) {
    for (int k = 0; k < 3; ++k) d[4 * i + k] = byte(c[k]);
    d[4 * i + 3] = byte(alpha * 255);
}

struct Box {
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
    bool empty() const { return x1 <= x0 || y1 <= y0; }
    int width() const { return x1 - x0; }
    int height() const { return y1 - y0; }
    double middle() const { return (x0 + x1) / 2.; }
    double centre() const { return (y0 + y1) / 2.; }
    bool holds(int x, int y) const { return x >= x0 && y >= y0 && x < x1 && y < y1; }
};

struct Canvas {
    int w, h, n;
    Canvas(int width, int height) : w(width), h(height), n(width * height) {}

    bool holds(int x, int y) const { return x >= 0 && y >= 0 && x < w && y < h; }
    int at(int x, int y) const { return y * w + x; }

    template <class Test> // test(i, x, y)
    Mask mask(Test test) const {
        Mask m(n);
        for (int y = 0, i = 0; y < h; ++y)
            for (int x = 0; x < w; ++x, ++i) m[i] = test(i, x, y) ? 1 : 0;
        return m;
    }

    // Every pixel within across columns and down rows of pixel i, itself included.
    template <class Use> // use(j)
    void around(int i, int across, int down, Use use) const {
        const int x = i % w, y = i / w;
        for (int v = std::max(0, y - down); v <= std::min(h - 1, y + down); ++v)
            for (int u = std::max(0, x - across); u <= std::min(w - 1, x + across); ++u) use(at(u, v));
    }

    template <class Use>
    void beside(int i, Use use) const {
        const int x = i % w, y = i / w;
        if (x) use(i - 1);
        if (x + 1 < w) use(i + 1);
        if (y) use(i - w);
        if (y + 1 < h) use(i + w);
    }

    // Distance in px to the nearest pixel of the mask, steps of 1 and 1.414.
    Field distance(const Mask& m) const {
        Field f(n, 1e4f);
        for (int i = 0; i < n; ++i)
            if (m[i]) f[i] = 0;
        auto reach = [&](int i, int j, double step) {
            double d = double(f[j]) + step;
            if (d < f[i]) f[i] = float(d);
        };
        for (int y = 0, i = 0; y < h; ++y)
            for (int x = 0; x < w; ++x, ++i) {
                if (x) reach(i, i - 1, 1);
                if (!y) continue;
                reach(i, i - w, 1);
                if (x) reach(i, i - w - 1, 1.414);
                if (x + 1 < w) reach(i, i - w + 1, 1.414);
            }
        for (int y = h - 1, i = n - 1; y >= 0; --y)
            for (int x = w - 1; x >= 0; --x, --i) {
                if (x + 1 < w) reach(i, i + 1, 1);
                if (y + 1 == h) continue;
                reach(i, i + w, 1);
                if (x + 1 < w) reach(i, i + w + 1, 1.414);
                if (x) reach(i, i + w - 1, 1.414);
            }
        return f;
    }

    Mask grow(const Mask& m, double r) const {
        const auto d = distance(m);
        return mask([&](int i, int, int) { return d[i] <= r; });
    }

    Mask shrink(const Mask& m, double r) const {
        const auto d = distance(mask([&](int i, int, int) { return !m[i]; }));
        return mask([&](int i, int, int) { return d[i] > r; });
    }

    // Three box averages, each over the part of the box that lies on the canvas.
    Field blur(Field a, int r) const {
        Field t(n);
        auto pass = [&](const Field& in, Field& out, int lines, int length, int line, int step) {
            for (int k = 0; k < lines; ++k) {
                double sum = 0;
                for (int p = -r; p < length; ++p) {
                    if (p + r < length) sum += in[k * line + (p + r) * step];
                    if (p - r - 1 >= 0) sum -= in[k * line + (p - r - 1) * step];
                    if (p >= 0)
                        out[k * line + p * step] =
                            float(sum / (std::min(length - 1, p + r) - std::max(0, p - r) + 1));
                }
            }
        };
        for (int k = 0; k < 3; ++k) {
            pass(a, t, h, w, w, 1);
            pass(t, a, w, h, 1, w);
        }
        return a;
    }

    // The largest (or smallest) value within r columns and r rows.
    template <class Pick>
    Field slide(Field a, int r, Pick pick) const {
        for (int step : {1, w}) {
            Field t(n);
            for (int i = 0; i < n; ++i) {
                const int c = step == 1 ? i % w : i / w, end = step == 1 ? w : h;
                float v = a[i];
                for (int k = std::max(-r, -c); k <= r && c + k < end; ++k) v = pick(v, a[i + k * step]);
                t[i] = v;
            }
            a = std::move(t);
        }
        return a;
    }

    // Areas joined over sides and corners with at least this many pixels, the largest first.
    std::vector<Piece> pieces(const Mask& m, std::size_t least) const {
        Mask seen(n);
        std::vector<Piece> found;
        for (int s = 0; s < n; ++s) {
            if (!m[s] || seen[s]) continue;
            Piece q{s};
            seen[s] = 1;
            for (std::size_t k = 0; k < q.size(); ++k)
                around(q[k], 1, 1, [&](int j) {
                    if (m[j] && !seen[j]) seen[j] = 1, q.push_back(j);
                });
            if (q.size() >= least) found.push_back(std::move(q));
        }
        std::stable_sort(found.begin(), found.end(), [](const Piece& a, const Piece& b) { return a.size() > b.size(); });
        return found;
    }

    Mask fill(const std::vector<Piece>& pieces, std::size_t first = 0, std::size_t count = std::size_t(-1)) const {
        Mask m(n);
        for (std::size_t k = first; k < pieces.size() && k - first < count; ++k)
            for (int i : pieces[k]) m[i] = 1;
        return m;
    }

    // The largest areas of a mask, crumbs under 30 px left out.
    Mask largest(const Mask& m, std::size_t count = 1) const { return fill(pieces(m, 30), 0, count); }

    Box box(const Mask& m) const {
        Box b{w, h, 0, 0};
        for (int y = 0, i = 0; y < h; ++y)
            for (int x = 0; x < w; ++x, ++i)
                if (m[i]) b = {std::min(b.x0, x), std::min(b.y0, y), std::max(b.x1, x + 1), std::max(b.y1, y + 1)};
        return b.empty() ? Box{} : b;
    }
};

// Texture of a calm square: every pixel minus the average of the 7x7 px round it. The tile is laid out in
// mirrored copies, so it has no seams.
struct Grain {
    int size = 0;
    std::vector<Rgb> tile;

    Grain() = default;
    Grain(const Canvas& c, const Image& d, int left, int top, int side) : size(side) {
        constexpr int r = 3;
        for (int y = 0; y < side; ++y)
            for (int x = 0; x < side; ++x) {
                Rgb sum{};
                const int i = c.at(left + x, top + y);
                c.around(i, r, r, [&](int j) {
                    for (int k = 0; k < 3; ++k) sum[k] += d[4 * j + k];
                });
                for (int k = 0; k < 3; ++k) sum[k] = d[4 * i + k] - sum[k] / ((2 * r + 1) * (2 * r + 1));
                tile.push_back(sum);
            }
    }

    const Rgb& at(int x, int y) const {
        auto fold = [&](int v) {
            v %= 2 * size;
            return v < size ? v : 2 * size - 1 - v;
        };
        return tile[std::size_t(fold(y)) * size + fold(x)];
    }
};

namespace detail {
enum : std::uint8_t { Open, Given, Ignored }; // to be filled, a source, neither

// Solve coarse to fine: every open pixel becomes the average of its neighbours.
inline void relax(Field& v, const Mask& k, int w, int h) {
    if (w > 3 && h > 3) {
        const int cw = (w + 1) / 2, ch = (h + 1) / 2;
        Field coarse(std::size_t(cw) * ch);
        Mask kind(std::size_t(cw) * ch);
        for (int y = 0; y < ch; ++y)
            for (int x = 0; x < cw; ++x) {
                double sum = 0;
                int given = 0, open = 0;
                for (int j = 2 * y; j < std::min(h, 2 * y + 2); ++j)
                    for (int i = 2 * x; i < std::min(w, 2 * x + 2); ++i) {
                        const auto what = k[std::size_t(j) * w + i];
                        if (what == Given) sum += v[std::size_t(j) * w + i], ++given;
                        else if (what == Open) ++open;
                    }
                coarse[std::size_t(y) * cw + x] = given ? float(sum / given) : 0;
                kind[std::size_t(y) * cw + x] = given ? Given : open ? Open : Ignored;
            }
        relax(coarse, kind, cw, ch);
        for (int y = 0; y < h; ++y)
            for (int x = 0; x < w; ++x)
                if (k[std::size_t(y) * w + x] == Open)
                    v[std::size_t(y) * w + x] = coarse[std::size_t(y / 2) * cw + x / 2];
    }
    for (int turn = 0; turn < (w > 200 ? 14 : 40); ++turn)
        for (int y = 0; y < h; ++y)
            for (int x = 0; x < w; ++x) {
                const std::size_t i = std::size_t(y) * w + x;
                if (k[i] != Open) continue;
                double sum = 0;
                int count = 0;
                auto add = [&](std::size_t j) {
                    if (k[j] != Ignored) sum += v[j], ++count;
                };
                if (x) add(i - 1);
                if (x + 1 < w) add(i + 1);
                if (y) add(i - w);
                if (y + 1 < h) add(i + w);
                if (count) v[i] = float(sum / count);
            }
}
} // namespace detail

// Close a hole with a smooth surface spanned by its rim, plus grain. Only pixels in known count as rim.
inline Image close(const Canvas& c, const Image& src, const Mask& hole, const Mask& known, const Grain& grain) {
    Image out = src;
    const Box tight = c.box(hole);
    if (tight.empty()) return out;
    const Box b{std::max(0, tight.x0 - 4), std::max(0, tight.y0 - 4), std::min(c.w, tight.x1 + 4),
                std::min(c.h, tight.y1 + 4)};
    const int w = b.width(), h = b.height();
    Mask kind(std::size_t(w) * h);
    for (int y = 0; y < h; ++y)
        for (int x = 0; x < w; ++x) {
            const int i = c.at(x + b.x0, y + b.y0);
            kind[std::size_t(y) * w + x] = hole[i] ? detail::Open : known[i] ? detail::Given : detail::Ignored;
        }
    for (int k = 0; k < 3; ++k) {
        Field v(std::size_t(w) * h);
        for (int y = 0; y < h; ++y)
            for (int x = 0; x < w; ++x) v[std::size_t(y) * w + x] = src[4 * c.at(x + b.x0, y + b.y0) + k];
        detail::relax(v, kind, w, h);
        for (int y = b.y0; y < b.y1; ++y)
            for (int x = b.x0; x < b.x1; ++x)
                if (const int i = c.at(x, y); hole[i]) {
                    out[4 * i + k] = byte(v[std::size_t(y - b.y0) * w + x - b.x0] + grain.at(x, y)[k]);
                    out[4 * i + 3] = 255;
                }
    }
    return out;
}

// Smooth noise in -1..1 with spots about size px wide. The same place always gives the same value.
inline double noise(double x, double y, double size) {
    auto spot = [](double u, double v) {
        auto h = std::uint32_t(std::int32_t(u)) * 374761393u + std::uint32_t(std::int32_t(v)) * 668265263u;
        h = (h ^ (h >> 13)) * 1274126177u;
        return (h ^ (h >> 16)) / 4294967296.;
    };
    x /= size, y /= size;
    const double left = std::floor(x), top = std::floor(y);
    auto ease = [](double t) { return t * t * (3 - 2 * t); };
    const double u = ease(x - left), v = ease(y - top);
    return 2 * ((spot(left, top) * (1 - u) + spot(left + 1, top) * u) * (1 - v)
                + (spot(left, top + 1) * (1 - u) + spot(left + 1, top + 1) * u) * v) - 1;
}

struct Unmixed { double alpha; Rgb colour; };

// Opacity and own colour of a pixel painted over a background, given the colour of the undiluted paint.
inline Unmixed unmix(const Rgb& p, const Rgb& ground, const Rgb& paint) {
    double u = 0, v = 0;
    for (int k = 0; k < 3; ++k) {
        u += (ground[k] - p[k]) * (ground[k] - paint[k]);
        v += (ground[k] - paint[k]) * (ground[k] - paint[k]);
    }
    const double a = v ? unit(u / v) : 0;
    if (a <= .02) return {a, paint};
    Rgb c;
    for (int k = 0; k < 3; ++k) c[k] = std::clamp((p[k] - (1 - a) * ground[k]) / a, 0., 255.);
    return {a, c};
}

// The colour that gives p when laid over the ground with this opacity.
inline Rgb lift(const Rgb& p, const Rgb& ground, double alpha) {
    Rgb c;
    for (int k = 0; k < 3; ++k) c[k] = std::clamp((p[k] - (1 - alpha) * ground[k]) / alpha, 0., 255.);
    return c;
}

// Lay one picture over another, straight alpha.
inline void over(Image& below, const Image& above) {
    for (std::size_t i = 0; i < below.size(); i += 4) {
        const double a = above[i + 3] / 255.;
        if (a == 0) continue;
        const double b = below[i + 3] / 255., sum = a + b * (1 - a);
        for (int k = 0; k < 3; ++k) below[i + k] = byte((above[i + k] * a + below[i + k] * b * (1 - a)) / sum);
        below[i + 3] = byte(sum * 255);
    }
}

} // namespace morph2d::raster
