#include "morph2d/model.hpp"

#include <array>
#include <cmath>
#include <fstream>
#include <iostream>
#include <numbers>
#include <stdexcept>

using namespace morph2d;

namespace {
void check(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

void near(Point actual, Point expected) {
    check(std::hypot(actual.x - expected.x, actual.y - expected.y) < 1e-9, "position mismatch");
}

std::string change(std::string s, std::string_view from, std::string_view to) {
    return s.replace(s.find(from), from.size(), to);
}

void reject(const std::string& data, std::string_view code) {
    try {
        Model::load(data);
        check(false, "invalid rig accepted");
    } catch (const Diagnostic& d) {
        check(d.code == code, "wrong rig diagnostic");
    }
}

void flag(const std::string& data) {
    auto model = Model::load(data);
    Instance player(model), untouched(model);
    for (int angle : {-30, 0, 30}) {
        player.set("tilt", angle);
        double c = angle ? std::sqrt(3.)/2 : 1;
        double s = angle / 60.;
        auto rotate = [&](double x, double y) {
            return Point{56 + (x-56)*c - (y-100)*s, 100 + (x-56)*s + (y-100)*c};
        };
        for (int bend : {-1, 0, 1}) {
            player.set("bend", bend);
            auto pose = player.evaluate();
            check(pose[0][4] == pose[1][0] && pose[0][7] == pose[1][5], "detached cloth");
            near(pose[1][0], rotate(56, 44));
            near(pose[1][5], rotate(56, 76));
            near(pose[1][4], rotate(120, 44 + 14*bend));
            near(pose[1][9], rotate(120, 76 + 14*bend));
            auto image = player.render();
            auto overlap = rotate(57, 48);
            check(image[int(overlap.y)*160 + int(overlap.x)] == Color{237,98,77,255}, "occlusion");
        }
    }
    check(untouched.value("tilt") == 0 && untouched.value() == 0, "instance leaked");
    auto warning = player.set("tilt", 90);
    check(warning && warning->code == "clamped" && player.value("tilt") == 30, "tilt clamp");

    auto reversed = change(change(change(data, "wave turn bend", "wave . bend"),
                                  "turn . tilt", "turn wave tilt"), "cloth wave", "cloth turn");
    Instance wrong(Model::load(reversed));
    wrong.set("tilt", 30);
    wrong.set("bend", 1);
    // Rotating first moves the upper seam into a nonzero grid column.
    check(std::abs(wrong.evaluate()[1][0].y - player.evaluate()[1][0].y) > .5, "order ignored");

    reject(change(data, "wave turn bend", "wave missing bend"), "missing_reference");
    reject(change(data, "turn . tilt", "turn wave tilt"), "parent_cycle");
    reject(change(data, "turn . tilt", "turn turn tilt"), "parent_cycle");
    reject(change(data, "axis tilt", "axis bend"), "duplicate_id");
    reject(change(data, "bend 5 2", "bend 1 2"), "invalid_grid");
    reject(change(data, "cloth wave .", "cloth wave cloth"), "invalid_mask");
    reject(change(data, "turn . 1 0", "turn . 2 0"), "invalid_opacity");
    reject(change(data, "sample 30 30", "sample 0 30"), "invalid_key");
}

void direction() {
    auto model = Model::load(R"(morph2d 2 canvas 4 4 parameter bend -1 0 1
        textures 2 texture front 1 1 ff0000ff texture back 1 1 0000ffff
        parts 2 part face front vertices 3 0 0 0 0  3 0 1 0  0 3 0 1 triangles 1 0 1 2 keys 0
        part gear front vertices 3 0 0 0 0  3 0 1 0  0 3 0 1 triangles 1 0 1 2 keys 0
        axes 1 axis heading 0 0 360 wrap
        deformers 1 deformer head . heading 0 0 2
        sample 1 1 2 0 sample 359 359 0 0
        bindings 1 bind face head . 1 0 heading 2
        switch 1 front 0 switch 180 back 2)");
    Instance player(model);
    auto zero = player.evaluate();
    near(zero[0][1], {3,0}); // midpoint of 359 and 1 degrees, never 180
    player.set("heading", 360);
    check(player.value("heading") == 0 && zero == player.evaluate(), "wrap 360");
    check(player.draw_order().back().texture == 1, "switch across seam");
    check(player.render()[0] == Color{0,0,255,255}, "back texture");
    player.set("heading", -1);
    check(player.value("heading") == 359, "negative angle");
    player.set("heading", 361);
    check(player.draw_order().front().texture == 0, "switch at key");
    player.set("heading", 180);
    // Linear pivot at (1,0), shortest rotation at zero degrees.
    near(player.evaluate()[0][1], {3,0});
}

void composite() {
    auto model = Model::load(R"(morph2d 2 canvas 3 1 parameter bend 0 0 1
        textures 2 texture paint 1 1 ff000080 texture stencil 2 1 ffffffff ffffff80
        parts 2 part fill paint vertices 4 0 0 0 0 3 0 1 0 3 1 1 1 0 1 0 1
        triangles 2 0 1 2 0 2 3 keys 0
        part cut stencil vertices 4 0 0 0 0 2 0 1 0 2 1 1 1 0 1 0 1
        triangles 2 0 1 2 0 2 3 keys 0
        axes 0 deformers 0 bindings 1 bind fill . cut 0.5 0 bend 0)");
    Instance player(model);
    auto pixels = player.render();
    check(player.draw_order().size() == 1, "mask leaked into draw list");
    check(pixels[0] == Color{255,0,0,64} && pixels[1] == Color{255,0,0,32}
          && pixels[2] == Color{}, "alpha clip boundary");
}

void interior() {
    Instance player(Model::load(R"(morph2d 2 canvas 4 4 parameter x 0 0 1
        textures 1 texture a 1 1 ffffffff parts 1 part p a
        vertices 3 1 1 0 0  2 0 1 0  0 2 0 1 triangles 1 0 1 2 keys 0
        axes 1 axis heading 0 0 360 wrap
        deformers 1 deformer g . heading 2 2 0 0 2 2 2
        sample 10 90 2 0 0 0 0 0 0 0 8 0
        sample 350 90 0 0 0 0 0 0 0 0 0 0
        bindings 1 bind p g . 1 0 x 0)"));
    // Seam midpoint: bottom-right displacement 4, center displacement 1.
    // Rotate (2,1) around interpolated pivot (1,0) by +90 degrees.
    near(player.evaluate()[0][0], {0,1});
}

// A triangle part per name over the whole canvas, each with its own 1x1 texture.
std::string parts(int canvas, std::initializer_list<std::pair<const char*, const char*>> list) {
    std::string textures, shapes, size = std::to_string(canvas);
    for (auto [name, colour] : list) {
        textures += std::string(" texture ") + name + " 1 1 " + colour;
        shapes += std::string(" part ") + name + " " + name + " vertices 4 0 0 0 0 " + size + " 0 1 0 " + size + " "
                + size + " 1 1 0 " + size + " 0 1 triangles 2 0 1 2 0 2 3 keys 0";
    }
    return "canvas " + size + " " + size + " parameter x 0 0 1 textures " + std::to_string(list.size()) + textures
         + " parts " + std::to_string(list.size()) + shapes;
}

void version3() {
    // The same rig in both versions: version 3 only adds the second axis and the fade places.
    auto body = parts(2, {{"p", "ffffffff"}});
    auto old = Model::load("morph2d 2 " + body + R"( axes 1 axis turn 0 0 90 clamp
        deformers 1 deformer spin . turn 0 0 2 sample 0 0 1 1 sample 90 90 1 1
        bindings 1 bind p spin . 0.5 0 x 0)");
    auto next = Model::load("morph2d 3 " + body + R"( axes 1 axis turn 0 0 90 clamp
        deformers 1 deformer spin . turn . 0 0 2 sample 0 0 1 1 sample 90 90 1 1
        bindings 1 bind p spin . 0.5 0 x 0 . 0)");
    check(old->version == 2 && next->version == 3, "version");
    Instance a(old), b(next);
    a.set("turn", 30);
    b.set("turn", 30);
    check(a.evaluate() == b.evaluate() && a.render() == b.render(), "version 3 changed a version 2 rig");
    reject("morph2d 2 " + body + " axes 0 deformers 0 bindings 1 bind p . . 1 0 x 0 . 0", "trailing_data");
    reject("morph2d 3 " + body + " axes 0 deformers 0 bindings 1 bind p . . 1 0 x 0", "unexpected_end");

    // Version 3 allows 256 deformers and 32 MiB; the earlier versions keep 64 and 8 MiB.
    auto chain = [&](int version, int count) {
        std::string text = "morph2d " + std::to_string(version) + " " + body + " axes 0 deformers "
                         + std::to_string(count);
        for (int i = 0; i < count; ++i)
            text += " deformer d" + std::to_string(i) + (i ? " d" + std::to_string(i - 1) : " .") + " x "
                  + (version == 3 ? ". " : "") + "0 0 1 sample 0 0 0 0";
        return text + " bindings 1 bind p d" + std::to_string(count - 1) + " . 1 0 x 0" + (version == 3 ? " . 0" : "");
    };
    check(Model::load(chain(2, 64))->deformers.size() == 64, "64 deformers");
    reject(chain(2, 65), "invalid_count");
    check(Instance(Model::load(chain(3, 256))).evaluate()[0][2] == Point{2, 2}, "256 deformers");
    reject(chain(3, 257), "invalid_count");
    std::string padding(Model::legacy_max_bytes, ' ');
    check(Model::load(chain(3, 65) + padding)->deformers.size() == 65, "large version 3 file");
    reject(chain(2, 64) + padding, "too_large");
}

void fade() {
    auto body = parts(2, {{"back", "0000ffff"}, {"front", "ff0000ff"}});
    std::string rig = R"( axes 2 axis show 0 0 1 clamp axis hue 0 0 360 wrap deformers 0
        bindings 2 bind front . . 0.5 1 x 0 show 2 fade 0 0 fade 1 1
        bind back . . 1 0 x 0 hue 2 fade 90 1 fade 270 0)";
    auto model = Model::load("morph2d 3 " + body + rig);
    Instance player(model);
    check(player.draw_order().size() == 2 && player.draw_order()[1].opacity == 0, "faded part left the draw list");
    check(player.render()[0] == Color{0,0,255,128}, "hidden front or wrap seam"); // hue 0 is halfway 270 -> 90
    player.set("hue", 90);
    check(player.render()[0] == Color{0,0,255,255}, "fade key");
    player.set("show", .5);
    check(player.draw_order()[1].opacity == .25, "constant opacity times the fade");
    check(player.render()[0] == Color{64,0,191,255}, "quarter front over back");
    player.set("show", 1);
    player.set("hue", 270);
    check(player.render()[0] == Color{255,0,0,128}, "front alone");

    reject("morph2d 3 " + change(body + rig, "fade 1 1", "fade 1 2"), "invalid_opacity");
    reject("morph2d 3 " + change(body + rig, "fade 1 1", "fade 0 1"), "invalid_key");
    reject("morph2d 3 " + change(body + rig, "show 2 fade 0 0 fade 1 1", ". 1 fade 0 0"), "invalid_count");
    reject("morph2d 3 " + change(body + rig, "show 2 fade", "gone 2 fade"), "missing_reference");
    reject("morph2d 3 " + change(body + rig, "show 2 fade 0 0 fade 1 1", "show 0"), "invalid_count");

    // A switch and a fade on different axes act together.
    Instance both(Model::load("morph2d 3 " + change(body + rig, "1 x 0 show 2 fade 0 0 fade 1 1",
                                                    "1 x 1 show 2 switch 0.5 back -1 fade 0 0 fade 1 1")));
    both.set("show", 1);
    check(both.draw_order()[1].part == 1 && both.draw_order()[1].opacity == .5, "before the switch");
    both.set("x", 1);
    check(both.draw_order()[0].part == 1 && both.draw_order()[0].opacity == .5
          && both.draw_order()[0].texture == 0, "switch with a fade");

    // A faded-out mask hides its user.
    auto clip = parts(2, {{"hole", "ffffffff"}, {"ink", "00ff00ff"}});
    Instance clipped(Model::load("morph2d 3 " + clip + R"( axes 1 axis show 0 0 1 clamp deformers 0
        bindings 2 bind hole . . 1 0 x 0 show 2 fade 0 0 fade 1 1 bind ink . hole 1 0 x 0 . 0)"));
    check(clipped.render()[0] == Color{}, "faded mask still shows its user");
    clipped.set("show", 1);
    check(clipped.render()[0] == Color{0,255,0,255}, "mask at full opacity");

    // A part that fades out to nothing is not rasterized, and neither is its mask, so it does not use
    // the sample budget. Twelve parts that alternate between two masks would spend 96 Mi on masks alone.
    std::string many = "morph2d 3 canvas 2048 2048 parameter x 0 0 1 textures 1 texture t 1 1 ffffffff parts 14";
    std::string binds = " axes 1 axis show 0 0 1 clamp deformers 0 bindings 12";
    std::string square = " t vertices 4 0 0 0 0 2048 0 1 0 2048 2048 1 1 0 2048 0 1 triangles 2 0 1 2 0 2 3 keys 0";
    many += " part m0" + square + " part m1" + square;
    for (int i = 0; i < 12; ++i) {
        auto name = "p" + std::to_string(i);
        many += " part " + name + square;
        binds += " bind " + name + " . m" + std::to_string(i % 2) + " 1 0 x 0 show 2 fade 0 0 fade 1 1";
    }
    Instance heavy(Model::load(many + binds));
    check(heavy.render()[0] == Color{}, "invisible parts drew something");
    heavy.set("show", 1);
    try {
        heavy.render();
        check(false, "render budget ignored");
    } catch (const Diagnostic& d) {
        check(d.code == "render_limit", "wrong budget diagnostic");
    }
}

// Every vertex passes every deformer of its chain, so a load bounds the product.
void budget() {
    std::string part = " t vertices 65536";
    for (int i = 0; i < 65536; ++i) part += i == 1 ? " 1 0 0 0" : i == 2 ? " 1 1 0 0" : " 0 0 0 0";
    part += " triangles 1 0 1 2 keys 0";
    std::string nodes = " axes 0 deformers 256";
    for (int i = 0; i < 256; ++i)
        nodes += " deformer d" + std::to_string(i) + (i ? " d" + std::to_string(i - 1) : " .")
               + " x . 0 0 1 sample 0 0 0 0";
    auto file = [&](int parts, const std::string& last) {
        std::string s = "morph2d 3 canvas 4 4 parameter x 0 0 1 textures 1 texture t 1 1 ffffffff parts "
                      + std::to_string(parts);
        for (int i = 0; i < parts; ++i) s += " part p" + std::to_string(i) + part;
        s += nodes + " bindings " + std::to_string(parts);
        for (int i = 0; i < parts; ++i)
            s += " bind p" + std::to_string(i) + (i < 4 ? " d255" : " " + last) + " . 1 0 x 0 . 0";
        return s;
    };
    Model::load(file(5, ".")); // 4 x 65536 vertices x 256 deformers is the limit itself
    reject(file(5, "d0"), "evaluation_limit");
}

void lattice() {
    auto body = parts(4, {{"p", "ffffffff"}});
    // Grid offsets x at the four key corners: (a0,b0)=0 (a1,b0)=4 (a0,b1)=0 (a1,b1)=12; degrees 0, 0, 0, 90.
    std::string rig = R"( axes 2 axis a 0 0 1 clamp axis b 0 0 1 clamp
        deformers 1 deformer g . a b 2 2 0 0 4 4 2 2
        sample 0 0 0 0 0  0 0 0 0 0 0 0 0
        sample 1 0 0 0 0  4 0 4 0 4 0 4 0
        sample 0 1 0 0 0  0 0 0 0 0 0 0 0
        sample 1 1 90 0 0  12 0 12 0 12 0 12 0
        bindings 1 bind p g . 1 0 x 0 . 0)";
    Instance player(Model::load("morph2d 3 " + body + rig));
    auto at = [&](double a, double b) {
        player.set("a", a);
        player.set("b", b);
        return player.evaluate()[0][0];
    };
    near(at(0, 0), {0, 0});
    near(at(1, 0), {4, 0});
    near(at(0, 1), {0, 0});
    near(at(1, 1), {0, 12}); // offset 12, then a quarter turn about the origin
    near(at(.5, 0), {2, 0});
    near(at(1, .5), {8 * std::sqrt(.5), 8 * std::sqrt(.5)}); // offset 8, 45 degrees
    near(at(.5, .5), {4 * std::cos(std::numbers::pi / 8), 4 * std::sin(std::numbers::pi / 8)});
    // Sums of one-axis effects cannot give 12 at the far corner while both edges stay at 4 and 0.

    // The second axis wraps like the first: keys 10 and 350 meet halfway at 0.
    Instance round(Model::load("morph2d 3 " + body + R"( axes 2 axis a 0 0 1 clamp axis h 0 0 360 wrap
        deformers 1 deformer g . a h 0 0 1 2 sample 0 10 90 2 0 sample 0 350 90 0 0
        bindings 1 bind p g . 1 0 x 0 . 0)"));
    near(round.evaluate()[0][0], {1, -1}); // pivot (1,0), a quarter turn

    reject("morph2d 3 " + body + change(rig, "g . a b", "g . a a"), "invalid_axis");
    reject("morph2d 3 " + body + change(rig, "g . a b", "g . a c"), "missing_reference");
    reject("morph2d 3 " + body + change(rig, "sample 1 1 90", "sample 0.5 1 90"), "invalid_key");
    reject("morph2d 3 " + body + change(rig, "sample 1 1 90", "sample 1 0.5 90"), "invalid_key");
    reject("morph2d 3 " + body + change(rig, "sample 0 1 0", "sample 0 0 0"), "invalid_key");
    reject("morph2d 3 " + body + change(rig, "4 4 2 2", "4 4 2 200"), "invalid_count");
}

// Angles at the four corners of a cell must add up to no net turn around it. Otherwise the shorter
// way between the two rows changes side inside the cell and the pose jumps.
void winding() {
    auto body = "morph2d 3 " + parts(4, {{"p", "ffffffff"}});
    auto rig = [&](const std::string& axes, const std::string& samples) {
        return body + " axes 2 " + axes + " deformers 1 deformer g . a b 0 0 " + samples
             + " bindings 1 bind p g . 1 0 x 0 . 0";
    };
    std::string clamps = "axis a 0 0 1 clamp axis b 0 0 1 clamp";
    reject(rig(clamps, "2 2 sample 0 0 0 0 0 sample 1 0 100 0 0 sample 0 1 0 0 0 sample 1 1 -100 0 0"),
           "invalid_angle");
    // The rows still differ by up to 160 degrees here, but every edge turns the same way.
    Instance player(Model::load(rig(clamps,
        "2 2 sample 0 0 0 0 0 sample 1 0 80 0 0 sample 0 1 0 0 0 sample 1 1 -80 0 0")));
    player.set("b", .5);
    for (double a : {0., .3, .7, 1.}) {
        player.set("a", a);
        near(player.evaluate()[0][1], {4, 0});
    }
    // A full turn on a wrap axis, the same in both rows, also closes over the seam.
    std::string wrap = "axis a 0 0 360 wrap axis b 0 0 1 clamp";
    std::string turn;
    for (int b : {0, 1})
        for (int a : {0, 120, 240})
            turn += " sample " + std::to_string(a) + " " + std::to_string(b) + " " + std::to_string(a + 30 * b) + " 0 0";
    Instance wheel(Model::load(rig(wrap, "3 2" + turn)));
    wheel.set("a", 300);
    wheel.set("b", .5);
    near(wheel.evaluate()[0][1], {4 * std::cos(std::numbers::pi * 315 / 180), 4 * std::sin(std::numbers::pi * 315 / 180)});
    // One row makes a full turn and the other half of one. Only the cell over the seam disagrees, so the
    // same keys load when that axis is clamped. Then the same with the axes exchanged.
    std::string seam = "3 2 sample 0 0 0 0 0 sample 120 0 120 0 0 sample 240 0 240 0 0"
                       " sample 0 1 0 0 0 sample 120 1 60 0 0 sample 240 1 120 0 0";
    reject(rig(wrap, seam), "invalid_angle");
    Model::load(rig(change(wrap, "wrap", "clamp"), seam));
    wrap = "axis a 0 0 1 clamp axis b 0 0 360 wrap";
    seam = "2 3 sample 0 0 0 0 0 sample 1 0 0 0 0 sample 0 120 120 0 0 sample 1 120 60 0 0"
           " sample 0 240 240 0 0 sample 1 240 120 0 0";
    reject(rig(wrap, seam), "invalid_angle");
    Model::load(rig(change(wrap, "wrap", "clamp"), seam));

    // The sign of an exact half turn is the way it was written. These two rows turn against each other.
    reject(rig(clamps, "2 2 sample 0 0 0 0 0 sample 1 0 -180 0 0 sample 0 1 0 0 0 sample 1 1 180 0 0"),
           "invalid_angle");

    // Rows exactly half a turn apart load, also when the decimals miss it by a rounding error, and the
    // pose moves in small steps all over the cell.
    for (auto [a, b, c, d] : {std::array{"-75", "95", "105", "275"}, {"21.7", "161.1", "201.7", "341.1"},
                              {"0", "180", "180", "0"}, {"341.1", "161.1", "161.1", "-18.9"}}) {
        Instance half(Model::load(rig(clamps, std::string("2 2 sample 0 0 ") + a + " 0 0 sample 1 0 " + b
                                              + " 0 0 sample 0 1 " + c + " 0 0 sample 1 1 " + d + " 0 0")));
        auto at = [&](int i, int j) {
            half.set("a", i / 60.);
            half.set("b", j / 60.);
            return half.evaluate()[0][1];
        };
        for (int i = 0; i < 60; ++i) {
            for (int j = 0; j < 60; ++j) {
                Point here = at(i, j), right = at(i + 1, j), down = at(i, j + 1);
                if (std::hypot(right.x - here.x, right.y - here.y) > .5
                    || std::hypot(down.x - here.x, down.y - here.y) > .5)
                    throw std::runtime_error("the pose jumps inside a cell");
            }
        }
    }
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    std::ifstream file(argv[1]);
    try {
        flag(std::string(std::istreambuf_iterator<char>(file), {}));
        direction();
        composite();
        interior();
        version3();
        fade();
        budget();
        lattice();
        winding();
    } catch (const Diagnostic& d) {
        std::cerr << d.code << " " << d.target << " " << d.path << " " << d.actual << '\n';
        return 1;
    }
}
