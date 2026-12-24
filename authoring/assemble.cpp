// Turn the drawn pieces of a portrait into rig layers: cut the bald body into face, ear, neck and dress, take
// eyes, brows and mouths off the skin and close it below them, free the hair pieces from their key colour, give
// all pieces the colours of the concept picture and paint the shadows that move with the head.
//
// The ear nearest to the viewer is at the left here; the caller mirrors the pictures of the other case. Lengths
// in px were found on a face with 212 px between the irises and hold for sizes near that.

#include "bridge.hpp"
#include "raster.hpp"

#include <functional>
#include <iomanip>
#include <locale>
#include <map>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <string>

namespace {
using namespace morph2d::raster;

struct Problem : std::runtime_error { using std::runtime_error::runtime_error; };

// The pictures in the order the caller passes them. Laughing eyes, the mouths of E, I and O and the shading of the
// neck may be missing.
enum Picture { Body, Map, Concept, Closed, Laugh, MouthE, MouthI, MouthO, Back, Crown, LockL, LockR, Shading, Pictures };

// The colour map gives every place its nearest named colour.
enum Area : std::uint8_t { Face, Ear, Neck, Dress, White, Iris, Brow, LipU, LipD, Nose, Paper, Areas };
constexpr int kKey[Areas][3] = {{255, 255, 0}, {255, 0, 255}, {255, 128, 0}, {110, 0, 130}, {0, 255, 255}, {0, 0, 255},
                                {0, 0, 0}, {255, 0, 0}, {150, 0, 0}, {0, 255, 0}, {255, 255, 255}};

constexpr double kLightSkin = 233.4;  // brightness of the skin the brightness limits were found on
constexpr const char* kHair[] = {"back", "crown", "lockL", "lockR"};
constexpr const char* kSide[] = {"L", "R"};
const std::vector<std::string> kOrder{
    "paper", "back", "neck", "chin", "dress", "ear", "face", "nose", "sockR", "sockL", "mA", "mE", "mI", "mO",
    "lipLower", "lipUpper", "whiteL", "irisL", "lashL", "closedL", "joyL", "whiteR", "irisR", "lashR", "closedR",
    "joyR", "browL", "browR", "lockR", "lockL", "fly", "crown"};

using Numbers = std::vector<double>;
using Point = std::array<double, 2>;

struct Eye { double x, y, r; };

// A smooth line through the points, 14 steps from one to the next.
std::vector<Point> curve(const std::vector<Point>& p) {
    constexpr int steps = 14;
    std::vector<Point> line;
    const int last = int(p.size()) - 1;
    for (int i = 0; i < last; ++i) {
        const Point &a = p[std::max(0, i - 1)], &b = p[i], &c = p[i + 1], &d = p[std::min(last, i + 2)];
        for (int k = 0; k < steps; ++k) {
            const double t = double(k) / steps;
            Point q;
            for (int j = 0; j < 2; ++j)
                q[j] = .5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t
                             + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t * t * t);
            line.push_back(q);
        }
    }
    line.push_back(p.back());
    return line;
}

class Assembler {
public:
    Assembler(const LayeredBuffer* pictures, std::istream& settings, Receive to)
        : c(pictures[Body].width, pictures[Body].height), receive(to) {
        for (int k = 0; k < Pictures; ++k)
            if (pictures[k].data) picture[k].assign(pictures[k].data, pictures[k].data + pictures[k].size);
        for (std::string line; std::getline(settings, line);) {
            std::istringstream in(line);
            in.imbue(std::locale::classic());
            std::string name;
            in >> name;
            Numbers list;
            for (double v; in >> v;) list.push_back(v);
            if (!name.empty()) given[name].push_back(std::move(list));
        }
        b = picture[Body];
        report.imbue(std::locale::classic());
        report << std::setprecision(10);
    }

    void run() {
        read_map();
        measure_colours();
        measure_face();
        label_areas();
        shade_neck();
        cut_dress();
        cut_neck();
        cut_ear();
        take_brows_and_lips();
        take_mouths();
        for (int side : {0, 1}) take_eye(side);
        cut_face();
        cut_nose();
        close_cheek_line();
        key_hair();
        colour_hair();
        draw_strands();
        cast_shadows();
        remove_crumbs();
        write();
    }

private:
    Canvas c;
    Receive receive;
    Image picture[Pictures], b;                    // b is the body picture, cleaned step by step
    std::map<std::string, std::vector<Numbers>> given;
    std::map<std::string, Image> layer;
    std::ostringstream report;
    std::string values, shifts, pieces, notes;

    Mask area;                                     // Area per pixel
    Mask face, ear, neck, dress, out, neck_main, nose, lip_core, brow;
    Mask zone_brow, zone_lip;
    Mask brow_hair;                                // the brow with the hairs that stick out of its area
    Field rim, to_out, to_brow, plain;             // px to the edge of the face, to the paper, to a brow; skin light
    Rgb paper, skin;
    double skin_light = 0, paper_blue = 0, warm = 0;
    Grain grain;
    std::vector<Mask> openings, irises;            // left and right eye
    Box lip_box, ear_box, head_box, match, mouth_zone, mouth_box;
    double eye_gap = 0, eye_height = 0;
    int left_top = 0, right_top = 0;               // where the neck outline comes out below ear and jaw
    double left_slope = 0, right_slope = 0;
    Image base;                                    // the body without eyes, brows and lips
    std::map<char, Box> mouths;
    std::map<std::string, Image> moved;            // expression pictures laid on the body
    std::vector<Eye> eyes;
    std::map<std::string, Field> tinge;            // share of key colour that stayed in a hair pixel
    double hair_green = 0;
    bool grey = false;                             // hair without a colour of its own, black included
    Rgb strand_fill{}, strand_ink{};

    // ---------- settings and report

    // A value worked out from the pictures unless the settings give it.
    Numbers value(const std::string& name, const std::function<Numbers()>& find) {
        const auto it = given.find("value." + name);
        Numbers v = it == given.end() ? find() : it->second.front();
        std::ostringstream text;
        text.imbue(std::locale::classic());
        text << (values.empty() ? "" : ",") << '"' << name << "\":[" << std::setprecision(10);
        for (std::size_t k = 0; k < v.size(); ++k) text << (k ? "," : "") << v[k];
        values += text.str() + "]";
        return v;
    }
    double number(const std::string& name, const std::function<double()>& find) {
        return value(name, [&] { return Numbers{find()}; }).front();
    }
    Rgb tone(const std::string& name, const std::function<Rgb()>& find) {
        const auto v = value(name, [&] { const Rgb p = find(); return Numbers(p.begin(), p.end()); });
        return {v[0], v[1], v[2]};
    }
    Box region(const std::string& name, const std::function<Box()>& find) {
        const auto v = value(name, [&] {
            const Box q = find();
            return Numbers{double(q.x0), double(q.y0), double(q.x1), double(q.y1)};
        });
        return within({nearest(v[0]), nearest(v[1]), nearest(v[2]), nearest(v[3])});
    }
    Box within(Box q) const {
        return {std::clamp(q.x0, 0, c.w), std::clamp(q.y0, 0, c.h), std::clamp(q.x1, 0, c.w), std::clamp(q.y1, 0, c.h)};
    }
    std::vector<Box> boxes(const std::string& name) const {
        std::vector<Box> found;
        if (const auto it = given.find(name); it != given.end())
            for (const auto& v : it->second)
                found.push_back(within({nearest(v[0]), nearest(v[1]), nearest(v[2]), nearest(v[3])}));
        return found;
    }
    static void add(std::string& list, const std::string& item) { list += (list.empty() ? "" : ",") + item; }
    void note(const std::string& text) { add(notes, '"' + text + '"'); }

    // ---------- small helpers

    double dim(double v) const { return v * skin_light / kLightSkin; } // a brightness or a contrast, on this skin
    Image blank() const { return Image(std::size_t(c.n) * 4); }
    static int alpha(const Image& d, int i) { return d[4 * i + 3]; }
    static void fade(Image& d, int i, double share) { d[4 * i + 3] = byte(d[4 * i + 3] * share); }
    Mask is(std::initializer_list<Area> names) const {
        return c.mask([&](int i, int, int) { return std::find(names.begin(), names.end(), area[i]) != names.end(); });
    }
    Image solid(const Mask& m) const {
        Image d = blank();
        for (int i = 0; i < c.n; ++i)
            if (m[i]) put(d, i, colour(b, i), 1);
        return d;
    }
    Rgb median(const Mask& m, const Image& d) const {
        std::array<std::array<unsigned, 256>, 3> bins{};
        double count = 0;
        for (int i = 0; i < c.n; ++i)
            if (m[i]) {
                ++count;
                for (int k = 0; k < 3; ++k) ++bins[k][d[4 * i + k]];
            }
        Rgb p{};
        for (int k = 0; k < 3; ++k) {
            double sum = 0;
            int v = 0;
            while (v < 255 && (sum += bins[k][v]) < count / 2) ++v;
            p[k] = v;
        }
        return p;
    }
    // Mean colour of the darkest share of a mask.
    Rgb darkest(const Mask& m, double share) const {
        std::vector<int> q;
        for (int i = 0; i < c.n; ++i)
            if (m[i]) q.push_back(i);
        if (q.empty()) return {};
        std::stable_sort(q.begin(), q.end(), [&](int i, int j) { return light(b, i) < light(b, j); });
        q.resize(std::max<std::size_t>(1, std::size_t(double(q.size()) * share)));
        Rgb p{};
        for (int k = 0; k < 3; ++k) {
            double sum = 0;
            for (int i : q) sum += b[4 * i + k];
            p[k] = nearest(sum / double(q.size()));
        }
        return p;
    }
    // Corner and side of the calmest square inside a mask, as large as one of the sizes fits.
    Numbers calm(const Mask& m, std::initializer_list<int> sizes, const char* what) const {
        std::vector<double> inside(std::size_t(c.w + 1) * (c.h + 1)), uneven = inside;
        auto cell = [&](int x, int y) { return std::size_t(y) * (c.w + 1) + x; };
        for (int y = 0, i = 0; y < c.h; ++y)
            for (int x = 0; x < c.w; ++x, ++i) {
                const float step = y && x ? float(std::abs(light(b, i) - light(b, i - 1))
                                                  + std::abs(light(b, i) - light(b, i - c.w))) : 0;
                for (auto [sum, v] : {std::pair{&inside, double(m[i])}, std::pair{&uneven, double(step)}})
                    (*sum)[cell(x + 1, y + 1)] = v + (*sum)[cell(x + 1, y)] + (*sum)[cell(x, y + 1)] - (*sum)[cell(x, y)];
            }
        for (int side : sizes) {
            auto total = [&](const std::vector<double>& s, int x, int y) {
                return s[cell(x + side, y + side)] - s[cell(x, y + side)] - s[cell(x + side, y)] + s[cell(x, y)];
            };
            double best = -1;
            Numbers found;
            for (int y = 4; y + side + 4 < c.h; y += 6)
                for (int x = 4; x + side + 4 < c.w; x += 6)
                    if (total(inside, x, y) == double(side) * side)
                        if (const double v = total(uneven, x, y); best < 0 || v < best)
                            best = v, found = {double(x), double(y), double(side)};
            if (!found.empty()) return found;
        }
        throw Problem(std::string("No calm patch of ") + what + " to take the texture from");
    }
    Grain take_grain(const Numbers& patch) const {
        const int x = nearest(patch[0]), y = nearest(patch[1]), side = nearest(patch[2]);
        if (side < 8 || !c.holds(x, y) || !c.holds(x + side - 1, y + side - 1)) throw Problem("A texture patch lies outside the picture");
        return Grain(c, b, x, y, side);
    }

    // ---------- where things are

    void read_map() {
        const Image& s = picture[Map];
        area.resize(c.n);
        for (int i = 0; i < c.n; ++i) {
            int best = 1 << 30;
            for (int q = 0; q < Areas; ++q) {
                int d = 0;
                for (int k = 0; k < 3; ++k) d += (s[4 * i + k] - kKey[q][k]) * (s[4 * i + k] - kKey[q][k]);
                if (d < best) best = d, area[i] = std::uint8_t(q);
            }
        }
    }

    void measure_colours() {
        const auto from_figure = c.distance(c.mask([&](int i, int, int) { return area[i] != Paper; }));
        paper = tone("paper", [&] { return median(c.mask([&](int i, int, int) { return from_figure[i] > 20; }), b); });
        const auto sheet = value("paper_patch", [&] { return calm(c.shrink(is({Paper}), 12), {180, 140, 100, 70, 50}, "paper"); });
        const Mask bare = is({Face, Neck});
        skin = tone("skin", [&] { return median(c.shrink(bare, 8), b); });
        const auto patch = value("skin_patch", [&] { return calm(c.shrink(bare, 12), {120, 90, 60, 40}, "skin"); });
        grain = take_grain(sheet);
        Image page = blank();
        for (int y = 0, i = 0; y < c.h; ++y)
            for (int x = 0; x < c.w; ++x, ++i) {
                Rgb p = paper;
                for (int k = 0; k < 3; ++k) p[k] += grain.at(x, y)[k];
                put(page, i, p, 1);
            }
        layer["paper"] = std::move(page);
        grain = take_grain(patch);
        skin_light = light(skin);
        if (skin_light < 60) throw Problem("Where the colour map shows face and neck the body is darker than any skin tried");
        paper_blue = number("paper_blue", [&] { return skin[2] + .7 * (paper[2] - skin[2]); });
    }

    // The two eyes on the colour map, left one first.
    std::vector<Mask> pair_of(std::initializer_list<Area> names, const char* what) const {
        const auto found = c.pieces(is(names), 200);
        if (found.size() < 2) throw Problem(std::string("The colour map does not show two ") + what);
        std::vector<Mask> two{c.fill(found, 0, 1), c.fill(found, 1, 1)};
        if (c.box(two[1]).x0 < c.box(two[0]).x0) std::swap(two[0], two[1]);
        return two;
    }

    void measure_face() {
        openings = pair_of({White, Iris}, "eyes");
        irises = pair_of({Iris}, "irises");
        nose = c.largest(is({Nose}));
        lip_core = c.largest(is({LipU, LipD}));
        lip_box = c.box(lip_core);
        ear_box = c.box(c.largest(is({Ear})));
        head_box = c.box(c.largest(is({Face, White, Iris, Brow, LipU, LipD, Nose})));
        const std::pair<const char*, Box> need[] = {{"lips", lip_box}, {"nose", c.box(nose)}, {"ear", ear_box}, {"face", head_box}};
        for (const auto& [what, where] : need)
            if (where.empty()) throw Problem(std::string("The colour map does not show the ") + what);
        const Box l = c.box(irises[0]), r = c.box(irises[1]);
        const double lip_wide = lip_box.width();
        eye_gap = r.middle() - l.middle(), eye_height = (l.centre() + r.centre()) / 2;
        match = region("match", [&] {
            return Box{nearest(l.middle() - .4 * eye_gap), nearest(eye_height + .28 * eye_gap),
                       nearest(r.middle() + .38 * eye_gap), nearest(lip_box.y0 - 25.)};
        });
        mouth_zone = region("mouth_zone", [&] {
            return Box{nearest(lip_box.x0 - .15 * lip_wide), nearest(lip_box.y0 - .2 * lip_wide),
                       nearest(lip_box.x1 + .2 * lip_wide), nearest(lip_box.y1 + .4 * lip_wide)};
        });
        mouth_box = region("mouth_box", [&] {
            return Box{mouth_zone.x0 - 6, mouth_zone.y0 - 15, mouth_zone.x1 + 14, mouth_zone.y1 + 3};
        });
        if (match.width() < 40 || match.height() < 10) throw Problem("Too little cheek between eyes and mouth to line the pictures up");
        if (eye_gap < 170 || eye_gap > 270) {
            std::ostringstream text;
            text << "The irises are " << nearest(eye_gap) << " px apart; the lengths used here were tried on 170 to 270 px";
            note(text.str());
        }
    }

    // The outline of the neck: its pixels with paper at most 2 px to the side.
    Mask beside_paper(const Mask& of, const Mask& sheet) const {
        return c.mask([&](int i, int x, int) {
            return of[i] && ((x && sheet[i - 1]) || (x + 1 < c.w && sheet[i + 1]) || (x > 1 && sheet[i - 2]) || (x + 2 < c.w && sheet[i + 2]));
        });
    }

    // Paper is what looks like paper and is joined to the sure outside. The rest of the narrow band between two
    // areas is shared out by growing both towards the ink line between them.
    void label_areas() {
        enum : std::uint8_t { None, IsFace, IsEar, IsNeck, IsDress, IsPaper };
        const Mask sheet = is({Paper}), core = c.shrink(sheet, 8);
        const Field deep = c.distance(sheet);
        auto near = [&](int i) {
            const Rgb p = colour(b, i);
            return std::max({std::abs(p[0] - paper[0]), std::abs(p[1] - paper[1]), std::abs(p[2] - paper[2])}) <= 9;
        };
        Mask lab(c.n);
        std::vector<int> q;
        for (int i = 0; i < c.n; ++i)
            if (core[i]) lab[i] = IsPaper, q.push_back(i);
        for (std::size_t k = 0; k < q.size(); ++k)
            c.beside(q[k], [&](int j) {
                if (!lab[j] && deep[j] < 9 && near(j)) lab[j] = IsPaper, q.push_back(j);
            });
        for (int i = 0; i < c.n; ++i)
            if (!lab[i] && sheet[i] && near(i)) lab[i] = IsPaper;

        constexpr int ring = 64, dearest = 25; // a step costs 1 to 25, so a ring of 64 buckets never overlaps
        std::vector<std::vector<int>> bucket(ring);
        const Mask seeds[] = {is({Face, White, Iris, Brow, LipU, LipD, Nose}), is({Ear}), is({Neck}), is({Dress})};
        Field cost(c.n, 1e9f);
        for (int k = 0; k < 4; ++k) {
            const Mask sure = c.shrink(seeds[k], 7);
            for (int i = 0; i < c.n; ++i)
                if (sure[i] && !lab[i]) lab[i] = std::uint8_t(k + 1), cost[i] = 0, bucket[0].push_back(i);
        }
        for (int now = 0, idle = 0; now < 4000 && idle < ring; ++now) {
            std::vector<int> turn;
            turn.swap(bucket[now % ring]);
            idle = turn.empty() ? idle + 1 : 0;
            for (int i : turn) {
                if (cost[i] < now) continue;
                c.beside(i, [&](int j) {
                    if (lab[j] == IsPaper) return;
                    const int next = now + 1 + nearest((dearest - 1) * unit((dim(225) - light(b, j)) / dim(170)));
                    if (next < cost[j]) cost[j] = float(next), lab[j] = lab[i], bucket[next % ring].push_back(j);
                });
            }
        }
        auto part = [&](int k) { return c.mask([&](int i, int, int) { return lab[i] == k; }); };
        // A stroke that ran out of the ear or, where the neck begins, out of the jaw belongs to the neck.
        auto smooth = [&](int k, double shrink, double slack, const Mask& where) {
            const Mask whole = part(k), kept = c.grow(c.shrink(whole, shrink), shrink + slack);
            for (int i = 0; i < c.n; ++i)
                if (whole[i] && !kept[i] && where[i]) lab[i] = IsNeck;
        };
        smooth(IsEar, 4, 2, Mask(c.n, 1));
        smooth(IsFace, 14, .5, c.grow(beside_paper(part(IsNeck), c.mask([&](int i, int, int) { return lab[i] == IsPaper || lab[i] == None; })), 20));
        face = part(IsFace), ear = part(IsEar), neck = part(IsNeck), dress = part(IsDress);
        out = c.mask([&](int i, int, int) { return lab[i] == IsPaper || lab[i] == None; });
        to_out = c.distance(out);
        rim = c.distance(c.mask([&](int i, int, int) { return !face[i]; }));
        neck_main = c.largest(neck);
        if (c.box(neck_main).empty()) throw Problem("The colour map does not show the neck");
        if (c.box(ear).empty()) throw Problem("The ear is too thin to be cut out");
    }

    // ---------- body

    // Soft edge of an area. Its ink line is shared with the neighbour, so it is taken off the neighbour's plain
    // colour: the farthest colour nearby counts as undiluted ink.
    enum class Edge { Face, Ear, Broad }; // Broad: neck and dress
    void edge(Image& d, const Mask& own, const Mask& beside, const Rgb& ground, Edge kind, bool is_dress = false) {
        const Field e = c.distance(own);
        const Field joint = c.distance(beside_paper(neck, out));
        auto strongest = [&](int i, const Rgb& from, double limit, Rgb& ink) {
            double most = 0;
            c.around(i, 2, 2, [&](int j) {
                if (light(b, j) > limit) return;
                const Rgb p = colour(b, j);
                double k = 0;
                for (int q = 0; q < 3; ++q) k += (p[q] - from[q]) * (p[q] - from[q]);
                if (k > most) most = k, ink = p;
            });
            return most;
        };
        for (int i = 0; i < c.n; ++i) {
            if (own[i] || !beside[i] || e[i] > (kind == Edge::Broad ? 6 : joint[i] < 9 ? 1.5 : out[i] ? 6 : 4)) continue;
            const Rgb& under = out[i] ? paper : ground;
            Rgb ink{};
            if (strongest(i, under, dim(150), ink) < 900) continue;
            const auto [a, own_colour] = unmix(colour(b, i), under, ink);
            if (a > (kind == Edge::Face && !out[i] ? .16 : .06) && !alpha(d, i)) put(d, i, a < .75 ? ink : own_colour, a);
        }
        for (int i = 0; i < c.n; ++i) {
            if (!own[i] || to_out[i] > 2.5) continue;
            if (!is_dress && b[4 * i + 2] > paper_blue && light(b, i) > dim(232)) {
                d[4 * i + 3] = 0;
                continue;
            }
            Rgb ink = colour(b, i);
            if (strongest(i, paper, light(b, i), ink) <= 900) {
                double off = 0; // paper outside a corner of the dress
                for (int k = 0; k < 3; ++k) off += (b[4 * i + k] - paper[k]) * (b[4 * i + k] - paper[k]);
                if (is_dress && off < 300) d[4 * i + 3] = 0;
                continue;
            }
            const auto [a, own_colour] = unmix(colour(b, i), paper, ink);
            put(d, i, a < .75 ? ink : own_colour, a < .06 ? 0 : a);
        }
    }

    // Collarbones and neck muscles often get lost with the cast shadow. An extra picture gives them back; its
    // brightness is matched on the lit skin.
    void shade_neck() {
        const Image& s = picture[Shading];
        if (s.empty()) return;
        Rgb have{}, drawn{};
        for (int i = 0; i < c.n; ++i)
            if (neck[i] && to_out[i] > 9 && light(b, i) > dim(222) && light(s, i) > dim(208))
                for (int k = 0; k < 3; ++k) have[k] += b[4 * i + k], drawn[k] += s[4 * i + k];
        if (drawn[0] * drawn[1] * drawn[2] == 0) return note("The neck picture has no lit skin in common with the body and was left out");
        for (int i = 0; i < c.n; ++i) {
            if (!neck[i] || (to_out[i] <= 6 && light(b, i) < dim(205))) continue;
            const double w = unit((to_out[i] - 3) / 5);
            for (int k = 0; k < 3; ++k) b[4 * i + k] = byte(b[4 * i + k] * (1 - w) + s[4 * i + k] * have[k] / drawn[k] * w);
        }
    }

    void cut_dress() {
        Image d = solid(dress);
        edge(d, dress, c.mask([&](int i, int, int) { return neck[i] || out[i]; }), skin, Edge::Broad, true);
        layer["dress"] = std::move(d);
    }

    struct Ink {
        Rgb colour{38, 32, 31};
        double alpha = 0;
    };
    // Mean of some rows at a column that may change with the row.
    template <class Column>
    Ink down(const Image& d, int top, int rows, Column column) const {
        double sum[4]{};
        for (int y = std::max(0, top); y < std::min(c.h, top + rows); ++y) {
            const int x = column(y);
            if (!c.holds(x, y)) continue;
            const int i = c.at(x, y);
            const double a = alpha(d, i) / 255.;
            for (int k = 0; k < 3; ++k) sum[k] += d[4 * i + k] * a;
            sum[3] += a;
        }
        return sum[3] > 0 ? Ink{{sum[0] / sum[3], sum[1] / sum[3], sum[2] / sum[3]}, sum[3] / rows} : Ink{};
    }
    static Ink between(const Ink& p, const Ink& q, double t) {
        Ink mix{{}, p.alpha * (1 - t) + q.alpha * t};
        for (int k = 0; k < 3; ++k)
            mix.colour[k] = (p.colour[k] * p.alpha * (1 - t) + q.colour[k] * q.alpha * t) / (mix.alpha ? mix.alpha : 1);
        return mix;
    }

    // First and last pixel of the neck in a row, -1 without any.
    std::pair<int, int> neck_ends(int y) const {
        int first = -1, last = -1;
        if (y >= 0 && y < c.h)
            for (int x = 0; x < c.w; ++x)
                if (neck_main[c.at(x, y)]) first = first < 0 ? x : first, last = x;
        return {first, last};
    }
    // The outline of the neck, carried on upwards behind ear and jaw.
    double neck_left(int y) const {
        if (y >= left_top) return neck_ends(y).first;
        const double up = std::max(0, left_top - 30 - y);
        return neck_ends(left_top).first + left_slope * (y - left_top) + up * up / 90;
    }
    double neck_right(int y) const {
        return y >= right_top ? neck_ends(y).second : neck_ends(right_top).second + right_slope * (y - right_top);
    }

    void cut_neck() {
        const auto from = value("neck_from", [&] { return Numbers{ear_box.y1 - 10., double(lip_box.y1)}; });
        auto paper_at = [&](int x, int y) { return c.holds(x, y) && out[c.at(x, y)]; };
        for (int y = std::max(0, nearest(from[0])); y < c.h - 60 && !left_top; ++y) {
            const int x = neck_ends(y).first;
            if (x > 1 && paper_at(x - 2, y) && paper_at(neck_ends(y + 8).first - 2, y + 8)) left_top = y + 6;
        }
        for (int y = std::max(0, nearest(from[1])); y < c.h - 60 && !right_top; ++y)
            if (const int x = neck_ends(y).second; x > 0 && paper_at(x + 2, y)) right_top = y + 6;
        if (!left_top || !right_top) throw Problem("The outline of the neck does not meet the background on both sides");
        left_slope = (neck_ends(left_top + 45).first - neck_ends(left_top).first) / 45.;
        right_slope = (neck_ends(right_top + 45).second - neck_ends(right_top).second) / 45.;

        Image d = solid(neck);
        const Field above = c.distance(c.mask([&](int i, int, int) { return face[i] || ear[i]; }));
        const Field to_dress = c.distance(dress), to_neck = c.distance(neck);
        Mask hole = c.mask([&](int i, int, int) {
            return (dress[i] && to_neck[i] <= 45 && to_out[i] > 7) || (neck[i] && to_dress[i] < 5 && to_out[i] > 7);
        });
        for (int y = std::max(0, left_top - 85); y < std::min(c.h, std::max(right_top + 4, head_box.y1 + 6)); ++y)
            for (int x = std::max(0, nearest(neck_left(y))); x <= std::min(c.w - 1, nearest(neck_right(y))); ++x)
                if (const int i = c.at(x, y); (!neck[i] || above[i] < 6) && to_neck[i] <= 90) hole[i] = 1;
        const Image filled = close(c, b, hole, c.mask([&](int i, int, int) {
            return neck[i] && !hole[i] && light(b, i) > dim(170) && to_out[i] > 7; // not where paper shines through
        }), grain);
        for (int i = 0; i < c.n; ++i)
            if (hole[i]) put(d, i, colour(filled, i), 1);
        edge(d, neck, out, paper, Edge::Broad);

        // The outline is one stroke. Skin just inside it stays, what lies outside of it goes.
        for (int i = 0; i < c.n; ++i) {
            if (to_out[i] > 6 || to_out[i] <= 0 || (!neck[i] && !alpha(d, i)) || light(b, i) <= dim(125)) continue;
            int outer = 0, inner = 0; // dark pixels between here and the paper, and on the far side
            c.around(i, 4, 3, [&](int j) {
                if (light(b, j) > dim(105) || out[j]) return;
                if (to_out[j] < to_out[i]) ++outer;
                else if (to_out[j] > to_out[i]) ++inner;
            });
            if (outer > inner && neck[i]) put(d, i, colour(b, i), 1);
            else if (inner > outer && inner > 4) d[4 * i + 3] = 0;
        }

        // Carry the outline on up behind the ear and the jaw with its average cross section.
        for (int side : {0, 1}) {
            const int top = side ? right_top : left_top, s = side ? -1 : 1;
            Ink section[15];
            for (int k = 0; k < 15; ++k)
                section[k] = down(d, top + 3, 40, [&](int y) {
                    const auto ends = neck_ends(y);
                    return (side ? ends.second : ends.first) + s * (k - 6);
                });
            for (int y = std::max(0, top - 85); y < top + 3; ++y) {
                const double line = side ? neck_right(y) : neck_left(y);
                for (int k = -9; k < 7; ++k) {
                    const int x = nearest(line) + s * k;
                    if (!c.holds(x, y)) continue;
                    const double u = std::clamp(s * (x - line) + 6, 0., 13.99), f = u - std::floor(u);
                    const Ink ink = between(section[int(u)], section[int(u) + 1], f);
                    put(d, c.at(x, y), ink.colour, k < -6 ? 0 : ink.alpha);
                }
            }
        }
        layer["neck"] = std::move(d);
    }

    // The ear reaches 34 px below the cheek. The jaw line at the lobe stays with the face.
    void cut_ear() {
        const Field e = c.distance(ear), to_neck = c.distance(neck);
        const Mask m = c.mask([&](int i, int, int) { return ear[i] || (face[i] && e[i] < 34 && to_neck[i] > 9); });
        Image d = solid(m);
        edge(d, m, c.mask([&](int i, int, int) { return neck[i] || out[i]; }), skin, Edge::Ear);
        const Field core = c.distance(c.shrink(ear, 4));
        for (int i = 0; i < c.n; ++i)
            if (!face[i] && core[i] > 6.6) d[4 * i + 3] = 0;
        for (const Box& q : boxes("cut.ear")) erase(d, q);
        layer["ear"] = std::move(d);
    }

    // soft: px over which the picture runs out at the left side of the box, below 0 at the right side.
    void erase(Image& d, const Box& q, double soft = 0) {
        for (int y = q.y0; y < q.y1; ++y)
            for (int x = q.x0; x < q.x1; ++x)
                fade(d, c.at(x, y), soft == 0 ? 0 : 1 - unit((soft > 0 ? x - q.x0 : x + 1 - q.x1) / soft));
    }

    // ---------- eyes, brows and mouth on a skin without them

    // Skin that may serve as the rim of a filled hole.
    bool sure(const Image& d, int i, double limit) const {
        return face[i] && rim[i] > 6 && light(d, i) > dim(limit) && d[4 * i + 2] < paper_blue;
    }

    static double apart(const Image& d, const Image& ground, int i) {
        double most = 0;
        for (int k = 0; k < 3; ++k) most = std::max(most, std::abs(double(d[4 * i + k]) - ground[4 * i + k]));
        return most;
    }
    // Lips are warmer than pale skin. On brown skin red minus blue is the same and red minus green tells them apart.
    double redder(const Image& d, int i) const {
        return (double(d[4 * i]) - d[4 * i + 1]) - (double(base[4 * i]) - base[4 * i + 1]);
    }
    // What was drawn on the skin: pixels that differ from the filled skin and are joined to the seed.
    Mask drawn(const Image& d, const Mask& zone, const Mask& seed, double least) const {
        Mask keep(c.n);
        std::vector<int> q;
        auto differs = [&](int i) { return zone[i] && apart(d, base, i) > least; };
        for (int i = 0; i < c.n; ++i)
            if (seed[i] && differs(i)) keep[i] = 1, q.push_back(i);
        for (std::size_t k = 0; k < q.size(); ++k)
            c.around(q[k], 1, 1, [&](int j) {
                if (!keep[j] && differs(j)) keep[j] = 1, q.push_back(j);
            });
        return keep;
    }

    // Image generators leave a blurred seam round the corners of a mouth. Draw both corners again as one thin
    // stroke that ends within reach px.
    void clean_corners(Image& d, const Mask& zone, int reach) {
        const Mask dark = c.mask([&](int i, int, int) { return zone[i] && light(d, i) < dim(92); });
        const Box q = c.box(c.fill(c.pieces(dark, 12)));
        if (q.width() <= reach) return;
        for (int s : {1, -1}) {
            const int end = s > 0 ? q.x0 : q.x1 - 1;
            std::vector<double> line(reach + 1);
            for (int k = 0; k <= reach; ++k) {
                double sum = 0;
                int count = 0;
                for (int y = q.y0; y < q.y1; ++y)
                    if (dark[c.at(end + s * k, y)]) sum += y, ++count;
                line[k] = count ? sum / count : k ? line[k - 1] : q.centre();
            }
            for (int k = 0; k < 5; ++k) line[k] = line[5] + (line[5] - line[9]) / 4 * (5 - k) * .7;
            for (int k = -12; k <= reach; ++k)
                for (int y = nearest(line[0]) - 14; y < line[0] + 14; ++y) {
                    if (!c.holds(end + s * k, y)) continue;
                    const int i = c.at(end + s * k, y);
                    const double l = light(d, i), off = std::abs(y - line[std::clamp(k, 0, reach)]);
                    const bool lip = warmth(d, i) > warmth(base, i) + dim(21) || redder(d, i) > dim(21);
                    if (k > (reach > 10 ? 9 : 4) && lip && l > dim(105)) continue;
                    const double ink = unit((dim(122) - l) / dim(50)) * (k < 0 ? 0 : unit(1.3 + k * .32 - off + .5));
                    const double w = std::max(ink, k > 5 && off < 7 ? unit((k - reach + 4) / 4.) : 0);
                    for (int n = 0; n < 3; ++n) d[4 * i + n] = byte(d[4 * i + n] * w + base[4 * i + n] * (1 - w));
                }
        }
    }

    void take_brows_and_lips() {
        warm = number("warm", [&] { return skin[0] - skin[2] - 6; });
        brow = c.largest(is({Brow}), 2);
        to_brow = c.distance(brow);
        const Rgb ink = tone("brow_ink", [&] { return darkest(c.shrink(brow, 1), .12); });
        const Mask lips = c.grow(lip_core, 1);
        zone_brow = c.grow(brow, 7), zone_lip = c.grow(lips, 9);
        // Brightness of the skin with thin strokes taken away.
        Field l(c.n);
        for (int i = 0; i < c.n; ++i) l[i] = face[i] && rim[i] > 5 ? float(light(b, i)) : 0;
        plain = c.slide(c.slide(std::move(l), 6, [](float p, float q) { return std::max(p, q); }), 6,
                        [](float p, float q) { return std::min(p, q); });
        base = close(c, b, c.mask([&](int i, int, int) { return face[i] && rim[i] > 4 && (zone_brow[i] || zone_lip[i]); }),
                     c.mask([&](int i, int, int) { return sure(b, i, 162); }), grain);

        const double split = number("split", [&] { return (c.box(irises[0]).middle() + c.box(irises[1]).middle()) / 2; });
        for (int s : {0, 1}) {
            Image d = blank();
            for (int i = 0; i < c.n; ++i) {
                const int x = i % c.w;
                if (!zone_brow[i] || !face[i] || !(s ? x > split : x < split)) continue;
                const auto [a, own] = unmix(colour(b, i), colour(base, i), ink);
                if (a > .05) put(d, i, own, a);
            }
            layer[std::string("brow") + kSide[s]] = std::move(d);
        }
        // A hair joined to the brow is no lash: it would stay behind when the brow is raised.
        brow_hair = brow;
        std::vector<int> q;
        for (int i = 0; i < c.n; ++i)
            if (brow[i]) q.push_back(i);
        for (std::size_t k = 0; k < q.size(); ++k)
            c.around(q[k], 1, 1, [&](int j) {
                if (!brow_hair[j] && std::max(alpha(layer["browL"], j), alpha(layer["browR"], j)) > 76) brow_hair[j] = 1, q.push_back(j);
            });

        clean_corners(b, zone_lip, 14);
        const Mask mouth = drawn(b, zone_lip, lip_core, dim(9));
        const Field to_upper = c.distance(c.mask([&](int i, int, int) { return lip_core[i] && area[i] == LipU; }));
        const Field to_lower = c.distance(c.mask([&](int i, int, int) { return lip_core[i] && area[i] == LipD; }));
        Image upper = blank(), lower = blank();
        for (int i = 0; i < c.n; ++i) {
            if (!mouth[i]) continue;
            const double a = unit((apart(b, base, i) - dim(9)) / dim(25));
            const Rgb own = a > .05 ? lift(colour(b, i), colour(base, i), a) : colour(b, i);
            const bool top = to_upper[i] <= to_lower[i] || light(b, i) < dim(110); // the dark seam goes with the upper lip
            put(top ? upper : lower, i, own, a);
            // The lower lip goes on under the seam, so nothing opens when the lips part.
            if (!top || !lip_core[i] || to_lower[i] >= 4) continue;
            int below = 4;
            while (below < 10 && i + (below + 1) * c.w < c.n && light(b, i + below * c.w) < dim(110)) ++below;
            if (i + below * c.w < c.n) put(lower, i, colour(b, i + below * c.w), 1);
        }
        layer["lipUpper"] = std::move(upper), layer["lipLower"] = std::move(lower);
        mouths['M'] = c.box(mouth);
        if (mouths['M'].empty()) throw Problem("No lips are drawn where the colour map shows them");
    }

    // An expression picture laid on the body: the shift of up to 4 px that fits nose and cheeks best.
    const Image& line_up(const std::string& name, Picture which) {
        const Image& d = picture[which];
        const Box q{std::max(4, match.x0), std::max(4, match.y0), std::min(c.w - 4, match.x1), std::min(c.h - 4, match.y1)};
        double best = -1;
        int du = 0, dv = 0;
        for (int v = -4; v <= 4; ++v)
            for (int u = -4; u <= 4; ++u) {
                double sum = 0;
                for (int y = q.y0; y < q.y1; y += 2)
                    for (int x = q.x0; x < q.x1; x += 2) sum += std::abs(light(b, c.at(x, y)) - light(d, c.at(x + u, y + v)));
                if (best < 0 || sum < best) best = sum, du = u, dv = v;
            }
        Image o(d.size());
        for (int y = 0; y < c.h; ++y)
            for (int x = 0; x < c.w; ++x)
                std::copy_n(&d[4 * c.at(std::clamp(x + du, 0, c.w - 1), std::clamp(y + dv, 0, c.h - 1))], 4, &o[4 * c.at(x, y)]);
        const double mean = best * 4 / (double(q.width()) * q.height());
        std::ostringstream text;
        text.imbue(std::locale::classic());
        text << '"' << name << "\":{\"shift\":[" << du << ',' << dv << "],\"difference\":" << std::setprecision(4) << mean << '}';
        add(shifts, text.str());
        if (std::max(std::abs(du), std::abs(dv)) == 4) note(name + " fits best at the end of the searched 4 px; draw it again on the body picture");
        return moved[name] = std::move(o);
    }

    void take_mouths() {
        const Mask zone = c.mask([&](int i, int x, int y) {
            return x > mouth_zone.x0 && x < mouth_zone.x1 && y > mouth_zone.y0 && y < mouth_zone.y1 && rim[i] > 9;
        });
        const int tips = nearest(number("tips_below", [&] { return lip_box.y0 - 15.; }));
        const std::tuple<char, const char*, Picture> shapes[] = {{'A', "alt", Closed}, {'E', "m_e", MouthE}, {'I', "m_i", MouthI}, {'O', "m_o", MouthO}};
        for (const auto& [key, name, which] : shapes) {
            if (picture[which].empty()) continue;
            line_up(name, which);
            Image& d = moved[name];
            if (key != 'O') clean_corners(d, c.mask([&](int i, int, int y) { return zone[i] && y >= tips; }), 9);
            const auto strong = c.pieces(c.mask([&](int i, int, int) {
                return zone[i] && (light(d, i) < light(base, i) - dim(26) || warmth(d, i) > warmth(base, i) + dim(33)
                                   || redder(d, i) > dim(20));
            }), 20);
            if (strong.empty() || strong[0].size() < 60) throw Problem(std::string("No mouth is drawn in ") + name);
            Mask big = c.fill(strong, 0, 1);
            const Field from_big = c.distance(big); // light on a lip can look like skin and cut its rim off
            for (std::size_t k = 1; k < strong.size(); ++k)
                if (std::any_of(strong[k].begin(), strong[k].end(), [&](int i) { return from_big[i] <= 10; }))
                    for (int i : strong[k]) big[i] = 1;
            const Mask all = drawn(d, c.grow(big, 7), big, dim(12));
            // The inside of the mouth is solid whatever its colour: what the lips shut off from the skin.
            auto near = [&](int x, int y) { return x > mouth_box.x0 && x < mouth_box.x1 && y > mouth_box.y0 && y < mouth_box.y1; };
            const Mask outer = c.fill(c.pieces(c.mask([&](int i, int x, int y) { return near(x, y) && !big[i]; }), 1), 0, 1);
            Image z = blank();
            for (int y = 0, i = 0; y < c.h; ++y)
                for (int x = 0; x < c.w; ++x, ++i) {
                    const bool inside = near(x, y) && !outer[i];
                    const double a = inside ? 1 : all[i] ? unit((apart(d, base, i) - dim(12)) / dim(26)) : 0;
                    if (a >= .04) put(z, i, lift(colour(d, i), colour(base, i), a), a);
                }
            mouths[key] = c.box(c.mask([&](int i, int, int) { return alpha(z, i) > 100; }));
            layer[std::string("m") + key] = std::move(z);
        }
        if (!picture[Laugh].empty()) line_up("joy", Laugh);
    }

    // The edge of an eyelid as a smooth curve: median, then mean over a few columns.
    static Numbers even(const Numbers& v, int reach) {
        Numbers mid(v.size()), smooth(v.size());
        const int n = int(v.size());
        for (int k = 0; k < n; ++k) {
            Numbers q(v.begin() + std::max(0, k - reach), v.begin() + std::min(n, k + reach + 1));
            std::sort(q.begin(), q.end());
            mid[k] = q[q.size() / 2];
        }
        for (int k = 0; k < n; ++k) {
            const int from = std::max(0, k - 3), to = std::min(n, k + 4);
            smooth[k] = std::accumulate(mid.begin() + from, mid.begin() + to, 0.) / (to - from);
        }
        return smooth;
    }

    struct Mean {
        double sum[3]{};
        int count = 0;
        void add(const Rgb& p) {
            for (int k = 0; k < 3; ++k) sum[k] += p[k];
            ++count;
        }
        Rgb get() const {
            const double n = count ? count : 1;
            return {sum[0] / n, sum[1] / n, sum[2] / n};
        }
    };

    void take_eye(int side) {
        const std::string name = side ? "right" : "left";
        // The opening: white and iris of the colour map without skin.
        const Mask raw = c.largest(c.mask([&](int i, int, int) {
            const double w = warmth(b, i);
            return openings[side][i] && (w < warm || (irises[side][i] && (light(b, i) < dim(185) || w > warm + 18)));
        }));
        const Box q = c.box(raw), disc = c.box(irises[side]);
        if (q.width() < 20 || q.height() < 6) throw Problem("The opening of the " + name + " eye cannot be told from the skin");
        Numbers high, low;
        for (int x = q.x0; x < q.x1; ++x) {
            double first = 1e4, last = -1;
            for (int y = q.y0; y < q.y1; ++y)
                if (raw[c.at(x, y)]) first = std::min<double>(first, y), last = y;
            high.push_back(first), low.push_back(last);
        }
        high = even(high, 4), low = even(low, 7);
        const Mask hole = c.mask([&](int, int x, int y) {
            return x >= q.x0 && x < q.x1 && y >= high[x - q.x0] - .5 && y <= low[x - q.x0] + .3;
        });
        const Eye eye = find_iris(hole, disc, name);
        eyes.push_back(eye);
        const double cx = eye.x, cy = eye.y, r = eye.r;
        auto from_centre = [&](double x, double y) { return std::hypot(x - cx, y - cy); };

        // An ellipse round the eye, 1 where the layers of the eye have faded out.
        const Box o = c.box(hole);
        const double mx = o.middle(), my = o.centre() - 6, wide = o.width() / 2. + 34, tall = o.height() / 2. + 30;
        auto ellipse = [&](int x, int y) { return std::hypot((x - mx) / wide, (y - my) / tall); };
        const Mask zone = c.mask([&](int i, int x, int y) { return face[i] && ellipse(x, y) < 1.12; });
        const Field to_hole = c.distance(hole);
        std::vector<int> lid(c.w, 10000); // upper edge of the opening
        for (int x = o.x0; x < o.x1; ++x)
            for (int y = o.y1 - 1; y >= o.y0; --y)
                if (hole[c.at(x, y)]) lid[x] = y;

        // Lashes: dark strokes round the opening. A thick one may reach a few pixels into it.
        const Mask dark = c.mask([&](int i, int x, int y) {
            if (!zone[i] || rim[i] <= 7 || to_hole[i] >= 30 || brow_hair[i]) return false;
            return hole[i] ? y < lid[x] + 7 && light(b, i) < 96 && from_centre(x, y) >= r * .55
                           : light(b, i) < std::max(dim(118), plain[i] - 15.);
        });
        const Mask by_lash = c.mask([&](int i, int, int) {
            bool found = false;
            if (zone[i] && !brow_hair[i]) c.around(i, 2, 2, [&](int j) { found |= dark[j] != 0; });
            return found;
        });
        Image mix = b;
        for (int i = 0; i < c.n; ++i)
            if (zone_brow[i]) std::copy_n(&base[4 * i], 3, &mix[4 * i]);
        const Image clean = close(c, mix, c.mask([&](int i, int, int) { return zone[i] && rim[i] > 7 && (to_hole[i] < .8 || by_lash[i]); }),
                                  c.mask([&](int i, int, int) { return sure(b, i, 140) && !by_lash[i]; }), grain);
        Image lash = blank(), socket = blank(), shut = blank(), laugh = blank();
        const Image &alt = moved["alt"], &joy = moved["joy"];
        for (int y = 0, i = 0; y < c.h; ++y)
            for (int x = 0; x < c.w; ++x, ++i) {
                if (!zone[i]) continue;
                const double f = unit((1.12 - ellipse(x, y)) / .14);
                const Rgb below = colour(clean, i);
                put(socket, i, below, f);
                if (!hole[i] && to_hole[i] < 32 && by_lash[i] && rim[i] > 7) {
                    const auto [a, own] = unmix(colour(b, i), below, {36, 28, 28});
                    if (a > .05) put(lash, i, own, a);
                } else if (dark[i]) put(lash, i, colour(b, i), 1);
                // Near the brow plain skin, so that a raised brow shows nothing of the other drawing.
                const double w = unit((to_brow[i] - 11) / 6);
                for (auto [d, from] : {std::pair{&shut, &alt}, std::pair{&laugh, &joy}}) {
                    if (from->empty()) continue;
                    Rgb p = colour(*from, i);
                    for (int k = 0; k < 3; ++k) p[k] = p[k] * w + below[k] * (1 - w);
                    put(*d, i, p, f);
                }
            }

        const Mask soft = c.mask([&](int i, int x, int y) { return hole[i] && !dark[i] && y < lid[x] + 11 && by_lash[i]; });
        const Mask clear = c.mask([&](int i, int, int) { return hole[i] && !dark[i] && !soft[i]; });
        const Image white = paint_white(eye, hole, clear, to_hole, lash, high, low, q.x0);
        const Image iris = paint_iris(eye, clear, name);
        // Lashes over the ball of the eye: taken off the whole white and the whole iris.
        for (int i = 0; i < c.n; ++i) {
            if (!soft[i]) continue;
            const double u = alpha(iris, i) / 255.;
            Rgb below;
            for (int k = 0; k < 3; ++k) below[k] = iris[4 * i + k] * u + white[4 * i + k] * (1 - u);
            const auto [a, own] = unmix(colour(b, i), below, {30, 26, 30});
            if (a > .03) put(lash, i, own, a);
        }
        base = close(c, base, c.mask([&](int i, int x, int y) { return zone[i] && rim[i] > 7 && ellipse(x, y) < .94; }),
                     c.mask([&](int i, int, int) { return sure(base, i, 195); }), grain);
        const std::string k = kSide[side];
        layer["sock" + k] = std::move(socket), layer["white" + k] = white, layer["iris" + k] = iris;
        layer["lash" + k] = std::move(lash), layer["closed" + k] = std::move(shut), layer["joy" + k] = std::move(laugh);
    }

    // The circle with the strongest step from the dark ring of the iris to the white, on the parts that are seen.
    Eye find_iris(const Mask& hole, const Box& disc, const std::string& name) const {
        constexpr int spokes = 72;
        std::array<Point, spokes> way;
        for (int t = 0; t < spokes; ++t) way[t] = {std::cos(t * std::acos(-1.) / 36), std::sin(t * std::acos(-1.) / 36)};
        const double half = disc.width() / 2., x = (disc.x0 + disc.x1 - 1) / 2.;
        double best = 0;
        bool found = false;
        Eye eye{};
        for (double r = half - 5; r <= half + 2; r += .5)
            for (double cx = x - 5; cx <= x + 5; cx += .5)
                for (double cy = disc.y1 - r - 6; cy <= disc.y1 - r + 5; cy += 1) {
                    double sum = 0;
                    int count = 0;
                    for (const auto& [u, v] : way) {
                        auto spot = [&](double reach) { return Point{double(nearest(cx + reach * u)), double(nearest(cy + reach * v))}; };
                        const Point p = spot(r + 1.5), q = spot(r - 1.5);
                        if (!c.holds(int(p[0]), int(p[1])) || !c.holds(int(q[0]), int(q[1]))) continue;
                        const int o = c.at(int(p[0]), int(p[1])), i = c.at(int(q[0]), int(q[1]));
                        if (!hole[o] || !hole[i] || light(b, o) < 100 || warmth(b, o) > warm + 4) continue;
                        sum += light(b, o) - light(b, i), ++count;
                    }
                    if (count > 12 && (!found || sum / std::sqrt(count) > best)) found = true, best = sum / std::sqrt(count), eye = {cx, cy, r};
                }
        if (!found) throw Problem("The edge of the " + name + " iris cannot be found");
        return eye;
    }

    // The whole white: what the iris and the lids hide continues the shading from lid to lid of either side.
    Image paint_white(const Eye& eye, const Mask& hole, const Mask& clear, const Field& to_hole, const Image& lash,
                      const Numbers& high, const Numbers& low, int left) const {
        constexpr int steps = 12;
        auto column = [&](int x) { return std::clamp(x - left, 0, int(high.size()) - 1); };
        auto depth = [&](int x, int y) {
            const int k = column(x);
            return unit((y - high[k]) / std::max(6., low[k] - high[k]));
        };
        auto beyond = [&](int x, int y, double gap) { return std::hypot(x - eye.x, y - eye.y) > eye.r + gap; };
        const Mask sample = c.mask([&](int i, int x, int y) {
            return clear[i] && warmth(b, i) < warm - 2 && light(b, i) > 120 && beyond(x, y, 3);
        });
        std::array<std::array<Rgb, steps + 1>, 2> shade{};
        bool usable[2]{};
        for (int side : {0, 1}) {
            std::array<Mean, steps + 1> mean;
            for (int y = 0, i = 0; y < c.h; ++y)
                for (int x = 0; x < c.w; ++x, ++i)
                    if (sample[i] && (x > eye.x) == (side == 1)) mean[nearest(depth(x, y) * steps)].add(colour(b, i));
            for (int k = 0; k <= steps; ++k) {
                int from = -1;
                for (int j = 0; j <= steps; ++j)
                    if (mean[j].count > 3 && (from < 0 || std::abs(j - k) < std::abs(from - k))) from = j;
                if (from >= 0) shade[side][k] = mean[from].get(), usable[side] = true;
            }
        }
        for (int side : {0, 1}) {
            if (usable[side]) continue;
            if (usable[1 - side]) shade[side] = shade[1 - side];
            else for (auto& p : shade[side]) p = {paper[0] * .92, paper[1] * .92, paper[2] * .92};
        }
        const Field to_skin = c.distance(c.mask([&](int i, int, int) { return !hole[i] && alpha(lash, i) <= 200; }));
        Image d = blank();
        for (int y = 0, i = 0; y < c.h; ++y)
            for (int x = 0; x < c.w; ++x, ++i) {
                if (!hole[i] && !(to_hole[i] < 2.2 && to_skin[i] > 3)) continue;
                const double t = depth(x, y) * steps, u = unit((x - eye.x + eye.r) / (2 * eye.r)), v = u * u * (3 - 2 * u);
                const int j = std::min(steps - 1, int(t));
                const double f = t - j, uneven = (noise(x, y, 2.2) - .5) * 7;
                Rgb p;
                for (int k = 0; k < 3; ++k) {
                    auto at = [&](int side) { return shade[side][j][k] * (1 - f) + shade[side][j + 1][k] * f; };
                    p[k] = at(0) * (1 - v) + at(1) * v + uneven;
                }
                // The lower edge ends half transparent, otherwise it shows steps.
                put(d, i, clear[i] && beyond(x, y, 3) ? colour(b, i) : p, unit(low[column(x)] - y + .6));
            }
        return d;
    }

    // Hue without brightness.
    static Point hue(const Rgb& p) {
        const double l = light(p) + 20;
        return {(p[0] - p[2]) / l, (p[1] - (p[0] + p[2]) / 2) / l};
    }

    // The whole disc of the iris: what is seen stays. Under the upper lid the visible streaks go on, darker the
    // higher they are; elsewhere the mean colour of the ring is mixed with the mirrored side.
    Image paint_iris(const Eye& eye, const Mask& clear, const std::string& name) {
        const double cx = eye.x, cy = eye.y, r = eye.r;
        auto from_centre = [&](double x, double y) { return std::hypot(x - cx, y - cy); };
        auto seen = [&](int x, int y) { return c.holds(x, y) && clear[c.at(x, y)]; };
        const Point own = hue(median(c.mask([&](int i, int x, int y) {
            const double h = from_centre(x, y);
            return clear[i] && h > r * .45 && h < r * .9 && y > cy - 2 && light(b, i) < 200;
        }), b)), bare = hue(skin);
        auto good = [&](int x, int y) {
            if (!seen(x, y)) return false;
            const int i = c.at(x, y);
            const double l = light(b, i);
            if (l >= 215) return false;
            if (l < 88 || from_centre(x, y) < r * .9) return true;
            const Point p = hue(colour(b, i));
            return std::hypot(p[0] - own[0], p[1] - own[1]) < std::hypot(p[0] - bare[0], p[1] - bare[1]);
        };
        const int span = int(std::ceil(r * 1.6)) + 4;
        std::vector<Mean> whole(span), upper(span); // mean colour by distance from the centre
        for (int y = int(std::floor(cy - r)); y <= cy + r; ++y)
            for (int x = int(std::floor(cx - r)); x <= cx + r; ++x) {
                if (!good(x, y)) continue;
                const int k = nearest(from_centre(x, y));
                whole[k].add(colour(b, c.at(x, y)));
                if (y < cy + 4) upper[k].add(colour(b, c.at(x, y)));
            }
        auto ring = [&](double h) {
            int k = std::min(span - 1, nearest(h));
            if (upper[k].count > 5) return upper[k].get();
            while (k > 0 && whole[k].count < 6) --k;
            return whole[k].get();
        };
        const auto inks = value("iris_ink_" + name, [&] {
            auto ink = [&](double from, double to, double share) {
                return darkest(c.mask([&](int i, int x, int y) {
                    const double h = from_centre(x, y);
                    return clear[i] && h >= from * r && h <= to * r;
                }), share);
            };
            const Rgb edge = ink(.88, 1, .3), pupil = ink(0, .33, .5);
            return Numbers{edge[0], edge[1], edge[2], pupil[0], pupil[1], pupil[2]};
        });
        Image d = blank();
        for (int y = int(std::floor(cy - r - 1)); y <= cy + r + 1; ++y)
            for (int x = int(std::floor(cx - r - 1)); x <= cx + r + 1; ++x) {
                const double h = from_centre(x, y), a = unit(r + .5 - h);
                if (a <= 0 || !c.holds(x, y)) continue;
                const int i = c.at(x, y);
                const Rgb mean = ring(h);
                Rgb p;
                if (good(x, y) || (light(b, i) >= 215 && seen(x, y) && h < r * .8)) p = colour(b, i); // or a highlight
                else if (y < cy && h > 4) {
                    int from = y; // the first row below that is seen
                    while (from < cy + 4 && !good(x, from)) ++from;
                    Mean streak;
                    for (int v = from; v < from + 8; ++v)
                        for (int u = x - 10; u <= x + 10; ++u) {
                            if (!good(u, v)) continue;
                            const double l = light(b, c.at(u, v)), away = from_centre(u, v);
                            if (l > 48 && l < 170 && away < r - 3 && away > r * .42) streak.add(colour(b, c.at(u, v)));
                        }
                    const double shadow = 1 - .35 * unit((from - y) / r), uneven = (noise(x + 9, y * .3, 2) - .5) * 16;
                    const double to_edge = unit((h - r + 4.5) / 3);
                    const Rgb middle = streak.get();
                    for (int k = 0; k < 3; ++k) {
                        const double body = streak.count ? middle[k] * shadow + uneven : mean[k] * shadow;
                        p[k] = h < r * .33 ? inks[3 + k] : body * (1 - to_edge) + inks[k] * to_edge;
                    }
                } else {
                    const int across = nearest(2 * cy - y);
                    const Rgb other = good(x, across) ? colour(b, c.at(x, across)) : mean;
                    const double shadow = y < cy ? 1 - .3 * unit((cy - y) / r) : 1;
                    for (int k = 0; k < 3; ++k) p[k] = (.7 * mean[k] + .3 * other[k]) * (.15 + .85 * shadow);
                }
                put(d, i, p, a);
            }
        return d;
    }

    // ---------- face

    void cut_face() {
        const Field to_ear = c.distance(ear);
        Image d = solid(face);
        for (int i = 0; i < c.n; ++i)
            if (face[i]) put(d, i, colour(base, i), unit((to_ear[i] - .5) / 6));
        edge(d, face, c.mask([&](int i, int, int) { return neck[i] || out[i]; }), skin, Edge::Face);
        // Nothing drawn for the eyes may reach over the outline of the cheek.
        for (int i = 0; i < c.n; ++i) {
            if (rim[i] >= 24) continue;
            for (const char* k : kSide) {
                fade(layer[std::string("sock") + k], i, unit((rim[i] - 11) / 12));
                for (const char* name : {"closed", "joy"}) fade(layer[std::string(name) + k], i, alpha(d, i) / 255.);
            }
        }
        layer["face"] = std::move(d);
    }

    void cut_nose() {
        const Field to_nose = c.distance(nose);
        Image d = blank();
        for (int i = 0; i < c.n; ++i)
            if (const double a = unit(1 - (to_nose[i] - 6) / 16); a > 0 && face[i] && !zone_lip[i]) put(d, i, colour(b, i), a);
        layer["nose"] = std::move(d);
    }

    // Where a lash crosses the outline of the far cheek, the outline is closed below and the lash gets the stroke.
    void close_cheek_line() {
        auto cheek = [&](int y) {
            int x = c.w - 1;
            while (x > 0 && !face[c.at(x, y)]) --x;
            return x;
        };
        auto width = [&](int y) { // of the dark line at the edge
            const int x = std::max(0, cheek(y) - 2);
            int from = x, to = x;
            while (from > 0 && light(b, c.at(from, y)) < dim(140)) --from;
            while (to + 1 < c.w && light(b, c.at(to, y)) < dim(140)) ++to;
            return to - from;
        };
        std::vector<std::pair<int, int>> rows;
        for (int y = std::max(12, nearest(eyes[1].y - 34)); y < std::min(c.h - 12., eyes[1].y + 34); ++y) rows.push_back({y, width(y)});
        if (rows.empty()) return;
        std::vector<int> widths;
        for (const auto& row : rows) widths.push_back(row.second);
        std::sort(widths.begin(), widths.end());
        const double usual = widths[widths.size() / 2] * 1.7;
        int first = -1, last = -1;
        for (const auto& [y, w] : rows)
            if (w > usual) first = first < 0 ? y : first, last = y;
        if (first < 0) return;
        first = std::max(12, first - 3), last = std::min(c.h - 12, last + 3);
        Image &d = layer["face"], &lash = layer["lashR"];
        std::vector<Ink> above, below; // from 9 px inside the edge of the face to 26 px outside
        for (int k = -9; k <= 26; ++k) {
            auto line = [&](int y) { return cheek(y) + k; };
            above.push_back(down(d, first - 9, 8, line)), below.push_back(down(d, last + 1, 8, line));
        }
        const int from = cheek(first - 1), to = cheek(last + 1);
        for (int y = first; y <= last; ++y) {
            const double f = double(y - first + 1) / (last - first + 2);
            for (int k = -12; k <= 26; ++k) {
                const int x = nearest(from + (to - from) * f) + k;
                if (!c.holds(x, y)) continue;
                const int i = c.at(x, y);
                const bool deep = face[i] && rim[i] > 7;
                if (deep && k < -7) continue;
                if (!deep) {
                    const auto [s, own] = unmix(colour(b, i), k <= 0 ? skin : paper, {34, 27, 27});
                    if (s > .12 && light(b, i) < dim(205)) put(lash, i, own, s);
                }
                if (k < -7) continue;
                const Ink ink = between(above[k + 9], below[k + 9], f);
                put(d, i, ink.colour, ink.alpha > .04 ? ink.alpha : 0);
            }
        }
    }

    // ---------- hair

    static Picture hair_picture(const std::string& name) {
        return name == "back" ? Back : name == "crown" ? Crown : name == "lockL" ? LockL : LockR;
    }

    static constexpr double kWarm = 25; // red minus blue above which a pixel has a colour

    // How green the hair itself is, as (G - B) / (R - B), from the hair seen in the concept picture.
    double find_hair_green() {
        Mask m(c.n);
        for (const char* name : kHair) {
            const Image& d = picture[hair_picture(name)];
            for (int i = 0; i < c.n; ++i)
                if (d[4 * i + 1] < std::max(d[4 * i], d[4 * i + 2]) + 4) m[i] = 1;
        }
        const Mask inside = c.shrink(m, 6);
        const Image& s = picture[Concept];
        Numbers v, faint; // of the pixels with a colour and of those with a trace of one
        double all = 0;
        for (int i = 0; i < c.n; ++i) {
            if (!inside[i] || face[i] || ear[i] || neck[i] || dress[i] || light(s, i) >= 200) continue;
            ++all;
            if (const double w = warmth(s, i); w > 5) (w > kWarm ? v : faint).push_back((double(s[4 * i + 1]) - s[4 * i + 2]) / w);
        }
        // A few coloured pixels in black or grey hair are skin at the parting.
        grey = v.size() <= 2000 || double(v.size()) < .2 * all;
        if (grey) v.swap(faint);
        if (v.size() <= 2000) return .5;
        std::nth_element(v.begin(), v.begin() + std::ptrdiff_t(v.size() / 2), v.end());
        return v[v.size() / 2];
    }

    void key_hair() {
        const Mask frame = c.mask([&](int, int x, int y) { return x < 12 || y < 12 || x >= c.w - 12; });
        std::map<std::string, Rgb> key;
        for (const char* name : kHair) {
            const Rgb k = key[name] = median(frame, picture[hair_picture(name)]);
            if (k[1] < 150 || k[0] > 110 || k[2] > 110) throw Problem(std::string("The background of ") + name + " is not green");
        }
        hair_green = number("hair_green", [&] { return find_hair_green(); });
        const double hair_blue = number("hair_blue", [] { return 8; }), slope = hair_green + .106;
        for (const std::string name : kHair) {
            const Image& s = picture[hair_picture(name)];
            const Rgb k = key[name];
            auto excess = [&](const Rgb& p) { return p[1] - (p[2] + slope * (p[0] - p[2])); }; // green the hair cannot have
            const double span = excess(k) - 3;
            const Field to_ground = c.distance(c.mask([&](int i, int, int) { return 1 - excess(colour(s, i)) / span < .05; }));
            const auto painted = boxes("solid." + name); // strands the generator painted in the key colour, found by looking
            Image d = blank();
            Field& left = tinge[name] = Field(c.n);
            for (int y = 0, i = 0; y < c.h; ++y)
                for (int x = 0; x < c.w; ++x, ++i) {
                    const Rgb p = colour(s, i);
                    const double green = excess(p);
                    double a = 1 - green / span;
                    const bool deep = to_ground[i] > 3;
                    if (a > .94 || (deep && a > .55)
                        || (deep && a > .12 && std::any_of(painted.begin(), painted.end(), [&](const Box& q) { return q.holds(x, y); }))) a = 1;
                    else if (a < .05) continue;
                    left[i] = float(unit((green - 2) / 22));
                    Rgb own = lift(p, k, a);
                    own[1] = std::min({own[1], own[2] + (hair_green + .096) * std::max(0., own[0] - own[2]) + 2, (own[0] + own[2]) / 2 + 3});
                    own[2] = std::min(own[2], own[0] + hair_blue);
                    put(d, i, own, a);
                }
            // Pinholes are paint the key took for background.
            for (const Piece& hole : c.pieces(c.mask([&](int i, int, int) { return alpha(d, i) < 150; }), 1)) {
                if (hole.size() >= 26) continue;
                for (int i : hole) {
                    Mean mean;
                    c.around(i, 4, 4, [&](int j) {
                        if (alpha(d, j) > 240) mean.add(colour(d, j));
                    });
                    if (mean.count) put(d, i, mean.get(), 1);
                }
            }
            const Mask keep = c.fill(c.pieces(c.mask([&](int i, int, int) { return alpha(d, i) > 20; }), 40));
            for (int i = 0; i < c.n; ++i)
                if (!keep[i]) d[4 * i + 3] = 0;
            const auto parts = c.pieces(c.mask([&](int i, int, int) { return alpha(d, i) > 128; }), 6);
            if (parts.empty()) throw Problem("No hair is drawn in " + name);
            add(pieces, '"' + name + "\":" + std::to_string(parts.size()));
            layer[name] = std::move(d);
        }
        // A drawn front strand ends in a horn at its root. Only the crown may show there.
        const Mask top = c.mask([&](int i, int, int) { return alpha(layer["crown"], i) > 200; });
        const double root = number("root_line", [&] {
            const int y = c.box(top).y0;
            return double(nearest(y + .35 * (eye_height - y)));
        });
        const Mask under = c.shrink(top, 12);
        for (const char* name : {"lockL", "lockR"}) {
            Image& d = layer[name];
            for (int y = 0, i = 0; y < c.h && y < root; ++y)
                for (int x = 0; x < c.w; ++x, ++i)
                    if (!under[i]) d[4 * i + 3] = 0;
        }
    }

    // One brightness curve for all pieces, then the tint of every piece follows the concept at every brightness.
    // The concept gives statistics only, never pixels.
    void colour_hair() {
        constexpr int bins = 26;
        using Tint = std::array<Mean, bins>;
        Mask shown(c.n);
        Field value_of(c.n);
        for (const std::string name : {"back", "lockR", "lockL", "crown"}) {
            const Image& d = layer[name];
            for (int i = 0; i < c.n; ++i) {
                if (alpha(d, i) > 250) shown[i] = 1, value_of[i] = float(light(d, i));
                else if (alpha(d, i) > 10) shown[i] = 0;
                if (name == "back" && (face[i] || ear[i] || neck[i] || dress[i])) shown[i] = 0;
            }
        }
        const Mask sample = c.shrink(shown, 5);
        const Image& s = picture[Concept];
        std::array<double, 256> have{}, want{};
        Tint goal;
        for (int i = 0; i < c.n; ++i) {
            if (!sample[i]) continue;
            const Rgb p = colour(s, i);
            const double l = light(p);
            // Paper between the strands, and skin that shows at the parting or beside a strand drawn elsewhere.
            if (l > 205 || (grey ? p[0] - p[2] > kWarm : p[0] - p[2] < 6 && l > 90)) continue;
            ++have[nearest(value_of[i])], ++want[nearest(l)];
            goal[int(l / 10)].add({p[0] - l, p[1] - l, p[2] - l});
        }
        auto share = [](std::array<double, 256> a) {
            const double all = std::accumulate(a.begin(), a.end(), 0.);
            double sum = 0;
            for (double& v : a) v = (sum += v) / all;
            return a;
        };
        if (std::accumulate(have.begin(), have.end(), 0.) < 2000) throw Problem("The drawn hair and the hair of the concept hardly overlap");
        const auto from = share(have), to = share(want);
        std::array<double, 256> map{}, smooth{};
        for (int l = 0; l < 256; ++l) {
            int k = 0;
            while (k < 255 && to[k] < from[l]) ++k;
            map[l] = std::max<double>(k, l ? map[l - 1] : 0);
        }
        for (int l = 0; l < 256; ++l) {
            double sum = 0;
            const int a = std::max(0, l - 6), z = std::min(255, l + 6);
            for (int k = a; k <= z; ++k) sum += map[k];
            smooth[l] = sum / (z - a + 1);
        }
        auto tint = [](const Tint& t, double l) { // between two steps of brightness
            auto at = [&](int j) {
                j = std::clamp(j, 0, bins - 1);
                while (j > 0 && t[j].count < 150) --j;
                return t[j].count ? t[j].get() : Rgb{};
            };
            const double x = l / 10 - .5;
            const int j = int(std::floor(x));
            Rgb p = at(j), q = at(j + 1);
            for (int k = 0; k < 3; ++k) p[k] += (q[k] - p[k]) * (x - j);
            return p;
        };
        for (const std::string name : kHair) {
            Image& d = layer[name];
            const Field& left = tinge[name];
            Tint own;
            for (int i = 0; i < c.n; ++i)
                if (alpha(d, i) > 250 && left[i] == 0) {
                    const Rgb p = colour(d, i);
                    const double l = light(p);
                    own[int(l / 10)].add({p[0] - l, p[1] - l, p[2] - l});
                }
            for (int i = 0; i < c.n; ++i) {
                if (!alpha(d, i)) continue;
                const Rgb p = colour(d, i);
                const double l = light(p), t = smooth[nearest(l)];
                const Rgb usual = tint(own, l), wanted = tint(goal, t);
                for (int k = 0; k < 3; ++k) d[4 * i + k] = byte(t + (1 - left[i]) * (p[k] - l - usual[k]) + wanted[k]);
                const double red = d[4 * i], blue = d[4 * i + 2];
                d[4 * i + 1] = byte(std::max<double>(d[4 * i + 1], blue + (hair_green - .074) * (red - blue)));
                d[4 * i + 1] = byte(std::min({double(d[4 * i + 1]), blue + (hair_green + .056) * std::max(0., red - blue) + 2, (red + blue) / 2 + 3}));
            }
        }
        // A single strand has the colours of the lit and of the shaded hair.
        for (auto [paint, part] : {std::pair{&strand_fill, .75}, std::pair{&strand_ink, .33}}) {
            const int l = int(std::lower_bound(to.begin(), to.end(), part) - to.begin());
            *paint = tint(goal, l);
            for (double& v : *paint) v = std::clamp(v + l, 0., 255.);
        }
    }

    // Width and colour depend on the way along the stroke, 0 to 1.
    void stroke(Image& d, const std::vector<Point>& points, const std::function<double(double)>& width,
                const std::function<Rgb(int, int)>& ink, double strength) const {
        const auto line = curve(points);
        double x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
        for (const auto& [x, y] : line) x0 = std::min(x0, x), x1 = std::max(x1, x), y0 = std::min(y0, y), y1 = std::max(y1, y);
        for (int y = std::max(0, int(std::floor(y0)) - 8); y < std::min<double>(c.h, y1 + 8); ++y)
            for (int x = std::max(0, int(std::floor(x0)) - 8); x < std::min<double>(c.w, x1 + 8); ++x) {
                double away = 1e9, t = 0;
                for (std::size_t k = 0; k + 1 < line.size(); ++k) {
                    const double ax = line[k][0], ay = line[k][1], bx = line[k + 1][0] - ax, by = line[k + 1][1] - ay;
                    const double length = bx * bx + by * by, u = unit(((x - ax) * bx + (y - ay) * by) / (length ? length : 1));
                    if (const double q = std::hypot(x - ax - u * bx, y - ay - u * by); q < away)
                        away = q, t = (double(k) + u) / double(line.size() - 1);
                }
                const double a = strength * unit(width(t) / 2 - away + .5);
                if (a <= .01) continue;
                const int i = c.at(x, y);
                const double below = alpha(d, i) / 255., sum = a + below * (1 - a);
                const Rgb p = ink(x, y);
                for (int k = 0; k < 3; ++k) d[4 * i + k] = byte((p[k] * a + d[4 * i + k] * below * (1 - a)) / sum);
                d[4 * i + 3] = byte(sum * 255);
            }
    }

    // Single thin strands on the forehead, given as their two outlines from root to tip.
    void draw_strands() {
        Image d = blank();
        const auto it = given.find("strand");
        for (const Numbers& v : it == given.end() ? std::vector<Numbers>{} : it->second) {
            const std::size_t count = v.size() / 4;
            std::vector<Point> a, z, middle;
            Numbers wide;
            for (std::size_t k = 0; k < count; ++k) {
                a.push_back({v[2 * k], v[2 * k + 1]}), z.push_back({v[2 * (count + k)], v[2 * (count + k) + 1]});
                middle.push_back({(a[k][0] + z[k][0]) / 2, (a[k][1] + z[k][1]) / 2});
                wide.push_back(std::hypot(a[k][0] - z[k][0], a[k][1] - z[k][1]));
            }
            auto tone = [&](const Rgb& p, double strength, double size) {
                return [=](int x, int y) {
                    const double uneven = strength * noise(x, y, size);
                    return Rgb{p[0] + uneven, p[1] + uneven, p[2] + uneven};
                };
            };
            stroke(d, middle, [&](double t) {
                const double u = t * double(count - 1);
                const std::size_t k = std::min(count - 2, std::size_t(u));
                return (wide[k] + (wide[k + 1] - wide[k]) * (u - double(k))) * unit((t - .12) * 3.2) * .8;
            }, tone(strand_fill, 12, 5), .8);
            const double turn = std::acos(-1.);
            stroke(d, a, [&](double t) { return 1.5 + 1.1 * std::sin(turn * std::min(1., t * 1.1)) + .4 * noise(t * 60, 1, 3); },
                   tone(strand_ink, 14, 7), .95);
            stroke(d, z, [&](double t) { return 1.3 + .8 * std::sin(turn * t) + .4 * noise(t * 60, 9, 3); }, tone(strand_ink, 14, 7), .9);
        }
        layer["fly"] = std::move(d);
    }

    // ---------- shadows and clean-up

    void cast_shadows() {
        for (const char* name : {"neck", "ear", "face"}) { // paper that stayed at the outline would light up over dark hair
            Image& d = layer[name];
            for (int i = 0; i < c.n; ++i)
                if (alpha(d, i) && to_out[i] <= 2.5 && light(d, i) > dim(185)) d[4 * i + 3] = 0;
        }
        // Under the jaw: a layer of its own, which the converter clips by the neck. Where from, where to, how deep.
        const auto jaw = value("jaw", [&] {
            const double l = neck_left(left_top), r = neck_right(right_top);
            return Numbers{double(nearest(l) + 7), double(nearest(1.15 * r - .15 * l)), double(nearest(.168 * head_box.height()))};
        });
        const double from = jaw[0], wide = jaw[1] - jaw[0];
        if (wide < 20) throw Problem("The jaw has no width to cast a shadow");
        Mask inside(c.n);
        for (int x = std::max(0, nearest(from)); x < std::min<double>(c.w, jaw[1]); ++x) {
            int edge = c.h - 1;
            while (edge > 0 && !face[c.at(x, edge)]) --edge;
            const double end = edge + std::clamp((x - from - 10) / (.8 * wide), 0., 1.15) * jaw[2] + 4 * noise(x, 3, 26) + 2 * noise(x, 7, 7);
            for (int y = std::max(0, edge - 90); y < std::min<double>(c.h, end); ++y) inside[c.at(x, y)] = 1;
        }
        const Field soft = c.blur(Field(inside.begin(), inside.end()), 1);
        const Field depth = c.distance(c.mask([&](int i, int, int) { return !inside[i]; }));
        // The share of the skin's red, green and blue the shadow takes: as in the concept, where its neck is seen.
        const auto shade = value("jaw_shade", [&] {
            const Numbers most{.255, .301, .327}, least{.08, .1, .12};
            const Mask bare = c.shrink(c.mask([&](int i, int, int) {
                return neck[i] && !alpha(layer["lockL"], i) && !alpha(layer["lockR"], i) && !alpha(layer["crown"], i);
            }), 6);
            Numbers found;
            for (int k = 0; k < 3; ++k) {
                Numbers left;
                for (int i = 0; i < c.n; ++i)
                    if (bare[i] && depth[i] > 6 && light(b, i) > dim(200)) left.push_back(picture[Concept][4 * i + k] / double(b[4 * i + k]));
                if (left.size() < 1000) return most;
                // The darker quarter, as the shadow of the concept has another outline.
                const auto quarter = left.begin() + std::ptrdiff_t(left.size() / 4);
                std::nth_element(left.begin(), quarter, left.end());
                found.push_back(std::clamp(.65 * (1 - *quarter), least[k], most[k]));
            }
            return found;
        });
        const double opacity = std::clamp(*std::max_element(shade.begin(), shade.end()) / .743, .01, 1.); // opacity of the layer
        Image chin = blank();
        for (int y = 0, i = 0; y < c.h; ++y)
            for (int x = 0; x < c.w; ++x, ++i) {
                if (soft[i] <= .02f) continue;
                const double n = .5 * noise(x, y, 2.2) + .6 * noise(x, y, 7) + .7 * noise(x, y, 34);
                Rgb p{};
                for (int k = 0; k < 3; ++k) p[k] = skin[k] * (1 - shade[k] / opacity) + 8 * n;
                put(chin, i, p, soft[i] * unit(opacity + .05 * n + .05 * unit(1 - depth[i] / 5) + .05 * unit((x - from - .52 * wide) / (.39 * wide))));
            }
        layer["chin"] = std::move(chin);

        // Below the hairline: part of the skin, moved towards the middle of the face.
        const Image &crown = layer["crown"], &fly = layer["fly"];
        const double middle = (eyes[0].x + eyes[1].x) / 2 - 8;
        Field cover(c.n);
        for (int y = 20; y < c.h; ++y)
            for (int x = 20; x < c.w - 20; ++x) {
                const double u = std::clamp((middle - x) / 70, -1., 1.);
                const int j = c.at(nearest(x - u * 14 + 1.5 * noise(x, y, 9)), nearest(y - 4 - 1.2 * noise(y, x, 8)));
                const int k = c.at(nearest(x - u * 8 + noise(x, y, 9)), y - 3); // a single strand casts a close, faint one
                cover[c.at(x, y)] = float(std::max<double>(alpha(crown, j), .5 * alpha(fly, k)) / 255);
            }
        cover = c.blur(std::move(cover), 1);
        for (const char* name : {"face", "ear"}) {
            Image& d = layer[name];
            for (int y = 0, i = 0; y < c.h; ++y)
                for (int x = 0; x < c.w; ++x, ++i) {
                    if (!alpha(d, i) || cover[i] <= .01f) continue;
                    const double strength = cover[i] * (1 + .16 * noise(x, y, 6) + .14 * noise(x, y, 28));
                    const double share[] = {.2, .27, .31};
                    for (int k = 0; k < 3; ++k) d[4 * i + k] = byte(d[4 * i + k] * (1 - strength * share[k]));
                }
        }
    }

    void remove_crumbs() {
        for (const char* name : {"neck", "ear", "face", "dress"}) {
            Image& d = layer[name];
            for (const Piece& q : c.pieces(c.mask([&](int i, int, int) { return alpha(d, i) > 12; }), 1))
                if (q.size() < 20)
                    for (int i : q) d[4 * i + 3] = 0;
        }
        // Crumbs outside the jaw line under the lobe show against dark hair as soon as the head turns.
        Image& d = layer["face"];
        const Box lobe = region("lobe", [&] {
            const int top = std::max(0, ear_box.y1 - 14), end = std::min(c.h, ear_box.y1 + 42);
            int left = c.w;
            for (int y = top; y < end; ++y)
                for (int x = 0; x < left; ++x)
                    if (alpha(d, c.at(x, y)) > 12) left = x;
            return Box{left, top, left + 40, end};
        });
        for (int y = lobe.y0; y < lobe.y1; ++y) {
            int line = -1;
            for (int x = lobe.x0 + 4; x < lobe.x1 && line < 0; ++x)
                if (const int i = c.at(x, y); alpha(d, i) > 200 && light(d, i) < 78) line = x;
            for (int x = lobe.x0; x < line; ++x) {
                const int i = c.at(x, y);
                if (x < line - 1) d[4 * i + 3] = 0;
                else {
                    d[4 * i + 3] = std::min<std::uint8_t>(d[4 * i + 3], 110);
                    std::copy_n(&d[4 * (i + 1)], 3, &d[4 * i]);
                }
            }
        }
        for (const Box& q : boxes("cut.face")) erase(d, q);
        for (const auto& [name, list] : given)
            if (name.rfind("erase.", 0) == 0)
                for (const Numbers& v : list)
                    if (const auto it = layer.find(name.substr(6)); it != layer.end())
                        erase(it->second, within({nearest(v[0]), nearest(v[1]), nearest(v[2]), nearest(v[3])}), v[4]);
    }

    // ---------- output

    void send(const std::string& header, const Image& pixels) { receive(header.c_str(), pixels.data(), pixels.size()); }
    static std::string text(const Box& q) {
        return '[' + std::to_string(q.x0) + ',' + std::to_string(q.y0) + ',' + std::to_string(q.x1) + ',' + std::to_string(q.y1) + ']';
    }

    void write() {
        Image rest = blank();
        const std::string size = "\"box\":[0,0," + std::to_string(c.w) + ',' + std::to_string(c.h) + "]}";
        for (const std::string& name : kOrder) {
            Image& d = layer[name];
            if (d.empty()) d = blank();
            Box q = c.box(c.mask([&](int i, int, int) { return alpha(d, i) > 5; }));
            if (q.empty()) {
                const bool asked = name != "fly" && !(name.rfind("joy", 0) == 0 && picture[Laugh].empty())
                                   && !(name.size() == 2 && name[0] == 'm' && !mouths.count(name[1]));
                if (asked) note("Layer " + name + " is empty and was left out");
                continue;
            }
            q = name == "paper" ? Box{0, 0, c.w, c.h} : within({q.x0 - 2, q.y0 - 2, q.x1 + 2, q.y1 + 2});
            Image part(std::size_t(q.width()) * q.height() * 4);
            for (int y = q.y0; y < q.y1; ++y)
                std::copy_n(&d[4 * std::size_t(c.at(q.x0, y))], 4 * std::size_t(q.width()), &part[4 * std::size_t(y - q.y0) * q.width()]);
            send("{\"layer\":\"" + name + "\",\"box\":[" + std::to_string(q.x0) + ',' + std::to_string(q.y0) + ','
                 + std::to_string(q.width()) + ',' + std::to_string(q.height()) + "]}", part);
            // Composite of the rest pose, clipped the way the converter clips.
            const bool hidden = (name.size() == 2 && name[0] == 'm') || name.rfind("closed", 0) == 0 || name.rfind("joy", 0) == 0;
            if (hidden) continue;
            const std::string clip = name == "chin" ? "neck" : name.rfind("iris", 0) == 0 ? "white" + name.substr(4) : "";
            if (clip.empty()) over(rest, d);
            else {
                Image cut = d;
                for (int i = 0; i < c.n; ++i) fade(cut, i, alpha(layer[clip], i) / 255.);
                over(rest, cut);
            }
            if (name == "browR") send("{\"picture\":\"bald\"," + size, rest);
        }
        send("{\"picture\":\"rest\"," + size, rest);

        const double hem = number("dress_top", [&] { return double(c.box(c.largest(dress)).y0); });
        const Box tip = c.box(nose);
        report << "{\"report\":{\"stats\":{\"head\":" << text(c.box(face)) << ",\"eyes\":[";
        for (std::size_t k = 0; k < eyes.size(); ++k)
            report << (k ? "," : "") << "{\"cx\":" << eyes[k].x << ",\"cy\":" << eyes[k].y << ",\"r\":" << eyes[k].r << '}';
        report << "],\"ear\":" << text(c.box(ear)) << ",\"nose\":[" << tip.middle() + 8 << ',' << tip.y1 - 14
               << "],\"mouth\":" << text(mouths['M']) << ",\"mouths\":{";
        for (const char* sign = ""; const auto& [key, where] : mouths) report << sign << '"' << key << "\":" << text(where), sign = ",";
        report << "},\"dressTop\":" << hem << "},\"eye_gap\":" << eye_gap << ",\"values\":{" << values << "},\"fit\":{" << shifts
               << "},\"pieces\":{" << pieces << "},\"notes\":[" << notes << "]}}";
        receive(report.str().c_str(), nullptr, 0);
    }
};
} // namespace

// Cut a set of drawn pieces into layers. The callback gets every layer cropped to its box, back to front, the
// composite without hair, the composite, then a report, or a single error the caller can act on.
extern "C" int morph2d_assemble(const LayeredBuffer* pictures, std::size_t count, const char* settings, Receive receive) noexcept {
    if (!pictures || count != Pictures || !settings || !receive) return -1;
    const int w = pictures[0].width, h = pictures[0].height;
    if (w < 256 || h < 256 || w > 4096 || h > 4096) return -1;
    for (std::size_t k = 0; k < count; ++k) {
        if (!pictures[k].data && (k == Laugh || k == MouthE || k == MouthI || k == MouthO || k == Shading)) continue;
        if (!pictures[k].data || pictures[k].width != w || pictures[k].height != h || pictures[k].size != std::size_t(w) * h * 4) return -1;
    }
    try {
        std::istringstream in(settings);
        try {
            Assembler(pictures, in, receive).run();
        } catch (const Problem& problem) {
            receive(("{\"error\":\"" + std::string(problem.what()) + "\"}").c_str(), nullptr, 0);
        }
        return 0;
    } catch (...) {
        return -1;
    }
}
