#include "morph2d/model.hpp"

#include <cmath>
#include <fstream>
#include <iostream>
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
} // namespace

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    std::ifstream file(argv[1]);
    try {
        flag(std::string(std::istreambuf_iterator<char>(file), {}));
        direction();
        composite();
        interior();
    } catch (const Diagnostic& d) {
        std::cerr << d.code << " " << d.target << " " << d.path << " " << d.actual << '\n';
        return 1;
    }
}
