// What a pose brings to light: parts of the artwork that the rest pose keeps hidden, backdrop the
// figure stood on, and holes in the figure. Every pixel a pose shows is traced back to the place
// where its part has it at rest, so nothing has to be known about how the layers are named.

#include "bridge.hpp"
#include "morph2d/model.hpp"

#include <algorithm>
#include <cmath>
#include <iomanip>
#include <limits>
#include <locale>
#include <memory>
#include <span>
#include <sstream>
#include <string>
#include <string_view>
#include <vector>

struct ExposureSettings {
    int band;             // width in px of the edge of a layer that counts as its rim
    int near;             // a rim counts this close to the backdrop
    int grain_radius;     // box used to tell texture from a flat area
    double grain;         // flat below this mean difference from the box average
    double flat_share;    // a layer flatter than this at rest is not expected to have texture
    int smooth_radius;    // box used to find leftovers in the backdrop
    double leftover;      // leftover above this difference from the box average
    double rough_share;   // a backdrop more uneven than this at rest is a pattern
    int smallest_gap;     // px
    int smallest_piece;   // px
    int box[4];           // report who shows inside this box; no report without a size
};

namespace {
using namespace morph2d;

enum Mark : std::uint8_t { Rim = 1, Flat = 2, Leftover = 4, Gap = 8 };
constexpr int kCell = 64;
constexpr int kSolid = 128;    // alpha from which a pixel hides what is below it
constexpr int kInk = 40;       // alpha that still counts as reaching a place

double cross(Point a, Point b, Point p) {
    return (b.x - a.x) * (p.y - a.y) - (b.y - a.y) * (p.x - a.x);
}

struct Rect {
    int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
    int width() const { return std::max(0, x1 - x0); }
    int height() const { return std::max(0, y1 - y0); }
    int area() const { return width() * height(); }
    bool holds(int x, int y) const { return x >= x0 && x < x1 && y >= y0 && y < y1; }
    int at(int x, int y) const { return (y - y0) * width() + x - x0; }
    void add(int x, int y) {
        if (x1 <= x0) *this = {x, y, x + 1, y + 1};
        else *this = {std::min(x0, x), std::min(y0, y), std::max(x1, x + 1), std::max(y1, y + 1)};
    }
};

struct Ink { double alpha, light; };

// The four texels round a place and their shares, the way the renderer looks a texture up.
template <class Use>
void lookup(const LayeredBuffer& t, Point uv, Use use) {
    double x = std::clamp(uv.x * t.width - .5, 0., double(t.width - 1));
    double y = std::clamp(uv.y * t.height - .5, 0., double(t.height - 1));
    int i = int(x), j = int(y);
    double u = x - i, v = y - j;
    for (int k = 0; k < 4; ++k) {
        double part = (k & 1 ? u : 1 - u) * (k & 2 ? v : 1 - v);
        if (part != 0) use(part, t.data + 4 * (std::size_t(j + (k >> 1)) * t.width + i + (k & 1)));
    }
}

double opacity(const LayeredBuffer& t, Point uv) {
    double alpha = 0;
    lookup(t, uv, [&](double part, const std::uint8_t* p) { alpha += part * p[3]; });
    return alpha;
}

// light is the brightness times the alpha.
Ink sample(const LayeredBuffer& t, Point uv) {
    Ink out{0, 0};
    lookup(t, uv, [&](double part, const std::uint8_t* p) {
        out.alpha += part * p[3];
        out.light += part * p[3] * (p[0] * 3 + p[1] * 6 + p[2]) / 2550.;
    });
    return out;
}

// Mean over a square, repeating the edge.
std::vector<float> smooth(const std::vector<float>& in, int w, int h, int r) {
    std::vector<float> mid(in.size()), out(in.size());
    const double scale = 1. / (2 * r + 1);
    for (int y = 0; y < h; ++y) {
        const float* row = in.data() + std::size_t(y) * w;
        double sum = 0;
        for (int x = -r; x <= r; ++x) sum += row[std::clamp(x, 0, w - 1)];
        for (int x = 0; x < w; ++x) {
            mid[std::size_t(y) * w + x] = float(sum * scale);
            sum += row[std::min(w - 1, x + r + 1)] - row[std::max(0, x - r)];
        }
    }
    for (int x = 0; x < w; ++x) {
        double sum = 0;
        for (int y = -r; y <= r; ++y) sum += mid[std::size_t(std::clamp(y, 0, h - 1)) * w + x];
        for (int y = 0; y < h; ++y) {
            out[std::size_t(y) * w + x] = float(sum * scale);
            sum += mid[std::size_t(std::min(h - 1, y + r + 1)) * w + x] - mid[std::size_t(std::max(0, y - r)) * w + x];
        }
    }
    return out;
}

// Grow a mask by r px in every direction. Nothing comes in from outside the picture.
std::vector<std::uint8_t> grow(const std::vector<std::uint8_t>& in, int w, int h, int r) {
    std::vector<std::uint8_t> mid(in.size()), out(in.size());
    auto pass = [r](const std::uint8_t* from, std::uint8_t* to, int n, int step) {
        for (int i = 0, last = -r - 1; i < n; ++i) {
            if (from[std::size_t(i) * step]) last = i;
            if (i - last <= r) to[std::size_t(i) * step] = 1;
        }
        for (int i = n - 1, last = n + r; i >= 0; --i) {
            if (from[std::size_t(i) * step]) last = i;
            if (last - i <= r) to[std::size_t(i) * step] = 1;
        }
    };
    for (int y = 0; y < h; ++y) pass(in.data() + std::size_t(y) * w, mid.data() + std::size_t(y) * w, w, 1);
    for (int x = 0; x < w; ++x) pass(mid.data() + x, out.data() + x, h, w);
    return out;
}

// Visit every connected area (four neighbours) of the pixels that pass.
template <class Pass, class Visit>
void areas(int w, int h, std::vector<std::uint8_t>& seen, Pass pass, Visit visit) {
    std::vector<int> stack, area;
    for (int start = 0; start < w * h; ++start) {
        if (seen[start] || !pass(start)) continue;
        area.clear();
        stack.assign(1, start);
        seen[start] = 1;
        while (!stack.empty()) {
            int at = stack.back(), x = at % w, y = at / w;
            stack.pop_back();
            area.push_back(at);
            auto go = [&](int next) {
                if (!seen[next] && pass(next)) {
                    seen[next] = 1;
                    stack.push_back(next);
                }
            };
            if (x > 0) go(at - 1);
            if (x + 1 < w) go(at + 1);
            if (y > 0) go(at - w);
            if (y + 1 < h) go(at + w);
        }
        visit(area);
    }
}

// What is known about a part at rest, over the area it covers.
struct Layer {
    Rect area;
    std::vector<std::uint8_t> marks;
    int seen = 0, flat = 0, rough = 0;  // px that show at rest, and how many of them are flat or uneven
    bool judged = false;  // flat areas, or leftovers in a backdrop, mean something here
    int pieces = 0, largest = 0, inked = 0;
};

// A pixel of a pose: the part on top and where that part has the pixel at rest.
struct Trace {
    std::vector<std::int16_t> part;
    std::vector<int> home;  // pixel index at rest, -1 when it lies outside the canvas
    std::vector<Rect> reach;  // per part, not clipped to the canvas
};

class Study {
public:
    Study(const Instance& rest, std::span<const LayeredBuffer> textures, const ExposureSettings& settings,
          std::string_view backdrop, std::string_view grained)
        : model_(rest.model()), textures_(textures), set_(settings), w_(model_.width), h_(model_.height),
          rest_(rest.evaluate()), rank_(model_.parts.size(), -1), back_(model_.parts.size(), 0),
          layers_(model_.parts.size()), drawn_(model_.parts.size()) {
        auto order = rest.draw_order();
        for (std::size_t i = 0; i < order.size(); ++i) {
            drawn_[order[i].part] = order[i].texture;
            if (order[i].opacity * 255 >= kSolid) rank_[order[i].part] = int(i);
        }
        first_ = trace(rest);
        if (backdrop == "*") search(order);
        for (std::size_t i = 0; i < back_.size(); ++i)
            if (backdrop != "*") back_[i] = listed(backdrop, model_.parts[i].id);
        for (auto draw : order) {
            learn(draw);
            auto& layer = layers_[draw.part];
            layer.judged = back_[draw.part] ? layer.rough <= set_.rough_share * layer.seen
                         : grained == "*"   ? layer.seen && layer.flat < set_.flat_share * layer.seen
                                            : listed(grained, model_.parts[draw.part].id);
        }
        std::vector<std::uint8_t> open(first_.part.size());
        for (std::size_t i = 0; i < open.size(); ++i) open[i] = !figure(first_, i);
        beside_ = grow(open, w_, h_, std::max(1, set_.near));
    }

    const std::vector<Layer>& layers() const { return layers_; }
    const std::vector<std::uint8_t>& back() const { return back_; }

    Trace trace(const Instance& pose) const {
        const std::size_t size = std::size_t(w_) * h_;
        Trace out{std::vector<std::int16_t>(size, -1), std::vector<int>(size, -1),
                  std::vector<Rect>(model_.parts.size())};
        auto points = pose.evaluate();
        std::int64_t budget = 512 * 1024 * 1024;
        std::vector<std::uint8_t> mask;
        int cached = -1;
        for (auto draw : pose.draw_order()) {
            if (draw.opacity == 0) continue;
            int source = model_.parts[draw.part].mask;
            if (source >= 0 && source != cached) {
                mask.assign(size, 0);
                auto cover = pose.appearance(source);
                raster(cover.part, points[source], budget, [&](int x, int y, Point uv, const Triangle&, const double*) {
                    if (x < 0 || y < 0 || x >= w_ || y >= h_) return;
                    if (opacity(textures_[cover.texture], uv) * cover.opacity >= kSolid)
                        mask[std::size_t(y) * w_ + x] = 1;
                });
                cached = source;
            }
            auto& reach = out.reach[draw.part];
            raster(draw.part, points[draw.part], budget,
                   [&](int x, int y, Point uv, const Triangle& tri, const double* share) {
                double alpha = opacity(textures_[draw.texture], uv) * draw.opacity;
                if (alpha < kInk) return;
                bool inside = x >= 0 && y >= 0 && x < w_ && y < h_;
                std::size_t at = inside ? std::size_t(y) * w_ + x : 0;
                if (source >= 0 && !(inside && mask[at])) return;
                reach.add(x, y);
                if (!inside || alpha < kSolid) return;
                out.part[at] = std::int16_t(draw.part);
                out.home[at] = -1;
                if (draw.texture != drawn_[draw.part]) return;  // another picture than the one at rest
                Point home{0, 0};
                for (int k = 0; k < 3; ++k) {
                    home.x += share[k] * rest_[draw.part][tri[k]].x;
                    home.y += share[k] * rest_[draw.part][tri[k]].y;
                }
                int hx = int(std::floor(home.x)), hy = int(std::floor(home.y));
                if (hx >= 0 && hy >= 0 && hx < w_ && hy < h_) out.home[at] = hy * w_ + hx;
            });
        }
        return out;
    }

    // Whether another part lies over this place of the part at rest. A part that only fades in
    // with the pose has no such place.
    bool hidden(int part, int home) const {
        if (rank_[part] < 0 || home < 0) return false;
        int top = first_.part[home];
        return top >= 0 && rank_[top] > rank_[part];
    }

    bool figure(const Trace& t, std::size_t at) const { return t.part[at] >= 0 && !back_[t.part[at]]; }

    // Whether this place of the part already met the backdrop at rest.
    bool bordered(int part, int home) const { return home >= 0 && !hidden(part, home) && beside_[home]; }

    bool stood(int home) const { return home >= 0 && figure(first_, std::size_t(home)); }

    std::uint8_t mark(int part, int home) const {
        const auto& layer = layers_[part];
        int x = home % w_, y = home / w_;
        if (home < 0 || !layer.area.holds(x, y)) return 0;
        return layer.marks[layer.area.at(x, y)] & (layer.judged ? Rim | Flat | Leftover : Rim);
    }

private:
    template <class Paint>
    void raster(std::size_t index, const std::vector<Point>& at, std::int64_t& budget, Paint paint) const {
        const auto& part = model_.parts[index];
        for (const auto& tri : part.triangles) {
            Point a = at[tri[0]], b = at[tri[1]], c = at[tri[2]];
            double area = cross(a, b, c);
            if (area == 0) continue;
            // Ink further out than one canvas adds nothing to the report.
            int left = int(std::floor(std::max(double(-w_), std::min({a.x, b.x, c.x}))));
            int right = int(std::ceil(std::min(2. * w_, std::max({a.x, b.x, c.x}))));
            int top = int(std::floor(std::max(double(-h_), std::min({a.y, b.y, c.y}))));
            int bottom = int(std::ceil(std::min(2. * h_, std::max({a.y, b.y, c.y}))));
            if (right <= left || bottom <= top) continue;
            budget -= std::int64_t(right - left) * (bottom - top);
            if (budget < 0) throw Diagnostic{"render_limit", part.id, "triangles", "over budget", "512 Mi samples"};
            for (int y = top; y < bottom; ++y) {
                for (int x = left; x < right; ++x) {
                    Point p{x + .5, y + .5};
                    double share[3] = {cross(b, c, p) / area, cross(c, a, p) / area, cross(a, b, p) / area};
                    // A pixel on a shared edge is drawn twice with the same result.
                    if (share[0] < 0 || share[1] < 0 || share[2] < 0) continue;
                    Point uv{0, 0};
                    for (int k = 0; k < 3; ++k) {
                        uv.x += share[k] * part.uv[tri[k]].x;
                        uv.y += share[k] * part.uv[tri[k]].y;
                    }
                    paint(x, y, uv, tri, share);
                }
            }
        }
    }

    static bool listed(std::string_view names, std::string_view id) {
        for (std::size_t from = 0; from <= names.size();) {
            auto to = std::min(names.find('\n', from), names.size());
            if (names.substr(from, to - from) == id) return true;
            from = to + 1;
        }
        return false;
    }

    void search(const std::vector<Draw>& order) {
        // The lowest part is the backdrop when it alone fills nine tenths of the canvas.
        for (auto draw : order) {
            if (rank_[draw.part] < 0) continue;
            std::int64_t budget = 512 * 1024 * 1024, solid = 0;
            raster(draw.part, rest_[draw.part], budget, [&](int x, int y, Point uv, const Triangle&, const double*) {
                if (x >= 0 && y >= 0 && x < w_ && y < h_)
                    solid += opacity(textures_[draw.texture], uv) * draw.opacity >= kSolid;
            });
            back_[draw.part] = solid * 10 >= std::int64_t(w_) * h_ * 9;
            break;
        }
    }

    // Where a part ends, where it is flat and where it is uneven, all in rest pixels.
    void learn(Draw draw) {
        auto& layer = layers_[draw.part];
        const auto& points = rest_[draw.part];
        const auto& texture = textures_[draw.texture];
        double x0 = points[0].x, x1 = x0, y0 = points[0].y, y1 = y0;
        for (auto p : points) {
            x0 = std::min(x0, p.x), x1 = std::max(x1, p.x);
            y0 = std::min(y0, p.y), y1 = std::max(y1, p.y);
        }
        const int pad = std::max(set_.band, 2 * set_.grain_radius) + 1;
        auto clip = [](double v, int limit) { return int(std::clamp(v, 0., double(limit))); };
        Rect area{clip(std::floor(x0) - pad, w_), clip(std::floor(y0) - pad, h_),
                  clip(std::ceil(x1) + pad, w_), clip(std::ceil(y1) + pad, h_)};
        if (area.area() == 0) return;
        const int w = area.width(), h = area.height();
        std::vector<float> light(area.area());
        std::vector<std::uint8_t> alpha(area.area()), empty(area.area());
        std::int64_t budget = 512 * 1024 * 1024;
        raster(draw.part, points, budget, [&](int x, int y, Point uv, const Triangle&, const double*) {
            if (!area.holds(x, y)) return;
            auto ink = sample(texture, uv);
            light[area.at(x, y)] = float(ink.light);
            alpha[area.at(x, y)] = std::uint8_t(std::lround(ink.alpha));
        });
        for (int i = 0; i < w * h; ++i) empty[i] = alpha[i] < kSolid;
        auto rim = grow(empty, w, h, set_.band);
        layer.area = area;
        layer.marks.assign(area.area(), 0);
        for (int i = 0; i < w * h; ++i)
            if (rim[i] && !empty[i]) layer.marks[i] |= Rim;
        if (back_[draw.part]) {
            auto mean = smooth(light, w, h, set_.smooth_radius);
            for (int i = 0; i < w * h; ++i)
                if (!empty[i] && std::abs(light[i] - mean[i]) > set_.leftover) layer.marks[i] |= Leftover;
        } else {
            auto mean = smooth(light, w, h, set_.grain_radius);
            for (int i = 0; i < w * h; ++i) mean[i] = std::abs(light[i] - mean[i]);
            mean = smooth(mean, w, h, set_.grain_radius);
            for (int i = 0; i < w * h; ++i)
                if (alpha[i] > 200 && mean[i] < set_.grain) layer.marks[i] |= Flat;
            std::vector<std::uint8_t> seen(area.area());
            areas(w, h, seen, [&](int i) { return alpha[i] > 60; }, [&](const std::vector<int>& piece) {
                int size = int(piece.size());
                if (size < set_.smallest_piece) return;
                ++layer.pieces;
                layer.inked += size;
                layer.largest = std::max(layer.largest, size);
            });
        }
        if (rank_[draw.part] < 0) return;
        for (int y = area.y0; y < area.y1; ++y) {
            for (int x = area.x0; x < area.x1; ++x) {
                if (first_.part[std::size_t(y) * w_ + x] != int(draw.part)) continue;
                auto mark = layer.marks[area.at(x, y)];
                ++layer.seen;
                layer.flat += (mark & Flat) != 0;
                layer.rough += (mark & Leftover) != 0;
            }
        }
    }

    const Model& model_;
    std::span<const LayeredBuffer> textures_;
    ExposureSettings set_;
    int w_, h_;
    Pose rest_;
    std::vector<int> rank_;
    std::vector<std::uint8_t> back_;
    std::vector<Layer> layers_;
    std::vector<std::size_t> drawn_;
    Trace first_;
    std::vector<std::uint8_t> beside_;
};

// Pixels of one kind of mark: how many, which 64 px cell has most of them, and whose they are.
struct Tally {
    int width, height;
    std::vector<int> cells, parts;
    std::vector<double> xs, ys;
    int total = 0;

    Tally(int w, int h, std::size_t count)
        : width((w + kCell - 1) / kCell), height((h + kCell - 1) / kCell), cells(width * height), parts(count),
          xs(cells.size()), ys(cells.size()) {}

    void add(int x, int y, int part) {
        int cell = y / kCell * width + x / kCell;
        ++total;
        ++cells[cell];
        xs[cell] += x;
        ys[cell] += y;
        if (part >= 0) ++parts[part];
    }

    void write(std::ostream& out, const Model& model) const {
        auto top = std::max_element(cells.begin(), cells.end()) - cells.begin();
        out << R"({"total":)" << total << R"(,"most":)" << cells[top] << R"(,"position":)";
        if (total) out << '[' << int(xs[top] / cells[top]) << ',' << int(ys[top] / cells[top]) << ']';
        else out << "null";
        out << R"(,"parts":{)";
        bool first = true;
        for (std::size_t i = 0; i < parts.size(); ++i) {
            if (!parts[i]) continue;
            if (!first) out << ',';
            first = false;
            out << std::quoted(model.parts[i].id) << ':' << parts[i];
        }
        out << "}}";
    }
};

void report(std::ostream& out, const Study& study, const Model& model, const Trace& pose, const ExposureSettings& set,
            std::uint8_t* marks) {
    const int w = model.width, h = model.height;
    const std::size_t size = std::size_t(w) * h;
    std::vector<std::uint8_t> open(size);
    for (std::size_t i = 0; i < size; ++i) open[i] = !study.figure(pose, i);
    auto near = grow(open, w, h, set.near);
    Tally rim(w, h, model.parts.size()), flat = rim, leftover = rim, gap = rim;
    for (std::size_t i = 0; i < size; ++i) {
        int part = pose.part[i], home = pose.home[i], x = int(i % w), y = int(i / w);
        if (part < 0 || home < 0) continue;
        auto mark = study.mark(part, home);
        if (open[i]) {
            if ((mark & Leftover) && study.stood(home)) {
                marks[i] |= Leftover;
                leftover.add(x, y, part);
            }
        } else if (mark && study.hidden(part, home)) {
            if ((mark & Rim) && near[i]) {
                marks[i] |= Rim;
                rim.add(x, y, part);
            }
            if (mark & Flat) {
                marks[i] |= Flat;
                flat.add(x, y, part);
            }
        }
    }
    // Backdrop closed in by the figure. Strands leave such holes at rest too, so a hole only counts as a
    // gap when most of what surrounds it did not meet the backdrop at rest.
    std::vector<std::uint8_t> seen(size);
    int holes = 0, enclosed = 0;
    areas(w, h, seen, [&](int i) { return open[i] != 0; }, [&](const std::vector<int>& area) {
        if (int(area.size()) < set.smallest_gap) return;
        int around = 0, fresh = 0;
        std::vector<int> owners(model.parts.size());
        for (int at : area) {
            int x = at % w, y = at / w;
            if (x == 0 || x == w - 1 || y == 0 || y == h - 1) return;
            for (int next : {at - 1, at + 1, at - w, at + w}) {
                if (open[next]) continue;
                ++around;
                if (study.bordered(pose.part[next], pose.home[next])) continue;
                ++fresh;
                ++owners[pose.part[next]];
            }
        }
        ++holes;
        enclosed += int(area.size());
        if (2 * fresh <= around) return;
        for (int at : area) {
            marks[at] |= Gap;
            gap.add(at % w, at / w, -1);
        }
        for (std::size_t i = 0; i < owners.size(); ++i) gap.parts[i] += owners[i];
    });
    out << R"({"rim":)";
    rim.write(out, model);
    out << R"(,"flat":)";
    flat.write(out, model);
    out << R"(,"leftover":)";
    leftover.write(out, model);
    out << R"(,"gap":)";
    gap.write(out, model);
    out << R"(,"holes":)" << holes << R"(,"enclosed":)" << enclosed << R"(,"reach":{)";
    bool first = true;
    for (std::size_t i = 0; i < pose.reach.size(); ++i) {
        const auto& r = pose.reach[i];
        if (!r.area()) continue;
        if (!first) out << ',';
        first = false;
        out << std::quoted(model.parts[i].id) << ":[" << r.x0 << ',' << r.y0 << ',' << r.x1 << ',' << r.y1 << ']';
    }
    out << '}';
    if (set.box[2] > 0 && set.box[3] > 0) {
        struct Shown { int all = 0, hidden = 0, rim = 0; Rect area; };
        std::vector<Shown> shown(model.parts.size());
        for (int y = std::max(0, set.box[1]); y < std::min(h, set.box[1] + set.box[3]); ++y) {
            for (int x = std::max(0, set.box[0]); x < std::min(w, set.box[0] + set.box[2]); ++x) {
                std::size_t i = std::size_t(y) * w + x;
                int part = pose.part[i];
                if (part < 0) continue;
                auto& s = shown[part];
                bool hidden = study.hidden(part, pose.home[i]);
                ++s.all;
                s.hidden += hidden;
                s.rim += hidden && (study.mark(part, pose.home[i]) & Rim);
                s.area.add(x, y);
            }
        }
        out << R"(,"box":[)";
        first = true;
        for (std::size_t i = 0; i < shown.size(); ++i) {
            const auto& s = shown[i];
            if (!s.all) continue;
            if (!first) out << ',';
            first = false;
            out << R"({"part":)" << std::quoted(model.parts[i].id) << R"(,"pixels":)" << s.all << R"(,"hidden":)"
                << s.hidden << R"(,"rim":)" << s.rim << R"(,"area":[)" << s.area.x0 << ',' << s.area.y0 << ','
                << s.area.x1 << ',' << s.area.y1 << "]}";
        }
        out << ']';
    }
    out << '}';
}
} // namespace

// values holds one row per pose, count wide. The first row is the pose the artwork was approved in.
// backdrop and grained: part ids joined by line feeds, or "*" to work them out. Sends a JSON header and one byte of
// marks per pixel and pose.
extern "C" int morph2d_exposure(const char* bytes, std::size_t size, const char* const* ids, const double* values,
                                std::size_t count, std::size_t poses, const LayeredBuffer* textures, std::size_t n,
                                const char* backdrop, const char* grained, const ExposureSettings* settings,
                                Receive receive) noexcept {
    if (!bytes || !values || !ids || !textures || !backdrop || !grained || !settings || !receive || !poses || poses > 64
        || settings->band < 1 || settings->near < 0 || settings->grain_radius < 1 || settings->smooth_radius < 1)
        return -1;
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << std::setprecision(6);
    try {
        auto model = Model::load({bytes, size});
        if (n != model->textures.size()) return -1;
        for (std::size_t i = 0; i < n; ++i)
            if (!textures[i].data || textures[i].width < 1 || textures[i].height < 1
                || textures[i].size != std::size_t(textures[i].width) * textures[i].height * 4)
                return -1;
        auto pose = [&](std::size_t row) {
            Instance player(model);
            for (std::size_t i = 0; i < count; ++i) player.set(ids[i], values[row * count + i]);
            return player;
        };
        Study study(pose(0), {textures, n}, *settings, backdrop, grained);
        const std::size_t pixels = std::size_t(model->width) * model->height;
        std::vector<std::uint8_t> marks(pixels * poses);
        out << R"({"width":)" << model->width << R"(,"height":)" << model->height << R"(,"layers":[)";
        for (std::size_t i = 0; i < model->parts.size(); ++i) {
            const auto& layer = study.layers()[i];
            if (i) out << ',';
            out << R"({"id":)" << std::quoted(model->parts[i].id) << R"(,"backdrop":)"
                << (study.back()[i] ? "true" : "false") << R"(,"seen":)" << layer.seen << R"(,"flat":)" << layer.flat
                << R"(,"rough":)" << layer.rough << R"(,"judged":)" << (layer.judged ? "true" : "false")
                << R"(,"pieces":)" << layer.pieces << R"(,"inked":)" << layer.inked
                << R"(,"largest":)" << layer.largest << '}';
        }
        out << R"(],"poses":[)";
        for (std::size_t i = 0; i < poses; ++i) {
            if (i) out << ',';
            report(out, study, *model, study.trace(pose(i)), *settings, marks.data() + i * pixels);
        }
        out << "]}";
        receive(out.str().c_str(), marks.data(), marks.size());
        return 0;
    } catch (const Diagnostic& d) {
        std::ostringstream error;
        error << R"({"error":{"code":)" << std::quoted(d.code) << R"(,"target":)" << std::quoted(d.target)
              << R"(,"path":)" << std::quoted(d.path) << R"(,"actual":)" << std::quoted(d.actual)
              << R"(,"expected":)" << std::quoted(d.expected) << "}}";
        receive(error.str().c_str(), nullptr, 0);
        return 0;
    } catch (...) {
        return -1;
    }
}
