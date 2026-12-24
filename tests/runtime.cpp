#include "morph2d/model.hpp"

#include <algorithm>
#include <chrono>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>

using namespace morph2d;

void check(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

std::string replace(std::string s, std::string_view from, std::string_view to) {
    return s.replace(s.rfind(from), from.size(), to);
}

void test_model(const std::string& bytes) {
    auto model = Model::load(bytes);
    Instance first(model), second(model);
    check(first.value() == 0 && second.value() == 0, "default");
    auto base = first.evaluate();
    check(base.size() == 2 && model->parts[0].id == "pole" && model->parts[1].id == "cloth", "order");
    check(base[0] == std::vector<Point>{{12,8},{18,8},{18,88},{12,88}}, "pole");
    second.set("bend", -.25);
    int top = 8;
    for (double x : {-1., -.5, 0., .5, 1.}) {
        check(!first.set("bend", x), "unexpected warning");
        auto pose = first.evaluate();
        check(pose[0] == base[0], "pole moved");
        check(pose[1] == std::vector<Point>{{16,16},{80,double(top)},{80,double(top+32)},{16,48}},
              "cloth vertices");
        check(second.evaluate()[1][1].y == 14, "shared state");
        top += 4;
    }
    for (double x : {-2., 2.}) {
        auto warning = first.set("bend", x);
        check(warning && warning->code == "clamped" && first.value() == x / 2, "clamp");
    }
    for (double x : {std::numeric_limits<double>::infinity(), std::numeric_limits<double>::quiet_NaN()}) {
        try {
            first.set("bend", x);
            check(false, "nonfinite accepted");
        } catch (const Diagnostic& d) {
            check(d.code == "invalid_number" && first.value() == 1, "update not atomic");
        }
    }
    try {
        first.set("missing", 0);
        check(false, "missing parameter accepted");
    } catch (const Diagnostic& d) {
        check(d.code == "unknown_parameter" && d.expected == "bend" && first.value() == 1, "unknown parameter");
    }

    auto reject = [&](const std::string& bad, const Diagnostic& expected) {
        auto old = model;
        try {
            model = Model::load(bad);
            check(false, "invalid asset accepted");
        } catch (const Diagnostic& d) {
            check(expected == d && model == old, "diagnostic or preservation mismatch");
        }
    };
    reject(std::string(Model::legacy_max_bytes+1, 'x'),
           {"too_large","model","bytes","8388609","<= 8388608"});
    reject("morph2d 3 " + std::string(Model::max_bytes, ' '),
           {"too_large","model","bytes","33554442","<= 33554432"});
    reject(bytes + std::string(Model::legacy_max_bytes, ' '),
           {"too_large","model","bytes",std::to_string(bytes.size() + Model::legacy_max_bytes),"<= 8388608"});
    reject(replace(bytes, "part cloth", "part pole"), {"duplicate_id","pole","id","pole","unique"});
    reject(replace(bytes, "cloth banner", "cloth lost"),
           {"missing_reference","cloth","texture","lost","texture id"});
    reject(replace(bytes, "0 1 2", "0 1 4"),
           {"invalid_index","cloth","triangles[0][2]","4","0..3"});
    reject(replace(bytes, "80 16 1 0", "80 nan 1 0"),
           {"invalid_number","cloth","vertices[1].y","nan","finite [-1e6,1e6]"});
    reject(replace(bytes, "morph2d 1", "morph2d 4"),
           {"unsupported_version","model","version","4","1, 2 or 3"});
    for (auto bad : {bytes.substr(0, bytes.size()/2), bytes + "trailing",
                     replace(bytes, "key 0", "key -1"), replace(bytes, "keys 3", "keys 1"),
                     replace(bytes, "vertices 4", "vertices 99999999999999999"),
                     replace(bytes, "80 16 1 0", "80 16 2 0"), replace(bytes, "ed624dff", "zzzzzzzz")}) {
        try {
            Model::load(bad);
            check(false, "bad input accepted");
        } catch (const Diagnostic&) {}
    }
}

void test_render(const std::string& bytes) {
    auto pixels = Instance(Model::load(bytes)).render();
    check(pixels.size() == 96 * 96 && pixels[0] == Color{}, "canvas");
    check(pixels[10*96+13] == Color{82,97,122,255}, "pole texture");
    check(pixels[16*96+16] == Color{237,98,77,255}, "overlap");
    check(pixels[47*96+16] == Color{22,126,136,255}, "UV orientation");

    // Opposite winding, shared diagonal through pixel centers, clipped bottom edge.
    std::string tiny = R"(morph2d 1 canvas 2 2 parameter mix 0 0 2
        textures 2 texture a 1 1 ff000080 texture b 1 1 0000ff80
        parts 2 part back a vertices 4 0 0 0 0  3 0 0 0  3 3 0 0  0 3 0 0
        triangles 2 0 1 2  3 2 0 keys 0
        part front b vertices 3 0 0 0 0  2 0 0 0  0 2 0 0
        triangles 1 0 1 2 keys 2 key 0 0 0 0 0 0 0 key 2 4 2 4 2 4 2)";
    Instance other(Model::load(tiny));
    auto image = other.render();
    check(image[0] == Color{85,0,170,192}, "source over");
    for (int i : {1,2,3}) check(image[i] == Color{255,0,0,128}, "seam");
    other.set("mix", .5);
    check(other.evaluate()[1][0] == Point{1,.5}, "two-axis offset");
}

template<class F>
void measure(const char* name, F operation) {
    using namespace std::chrono;
    std::vector<double> samples;
    for (int i = 0; i < 500; ++i) {
        auto start = steady_clock::now();
        [[maybe_unused]] auto result = operation();
        samples.push_back(duration<double, std::micro>(steady_clock::now() - start).count());
    }
    std::sort(samples.begin(), samples.end());
    std::cout << name << " median_us=" << samples[249] << " p95_us=" << samples[474] << '\n';
}

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    std::ifstream file(argv[1], std::ios::binary);
    std::string bytes(std::istreambuf_iterator<char>{file}, {});
    check(!bytes.empty(), "missing fixture");
    try {
        if (argc == 2) {
            test_model(bytes);
            test_render(bytes);
        } else if (argc == 3 && std::string_view(argv[2]) == "--measure") {
            Instance instance(Model::load(bytes));
            measure("load", [&] { return Model::load(bytes); });
            measure("evaluate", [&] { return instance.evaluate(); });
            measure("render_including_evaluate", [&] { return instance.render(); });
            std::vector<Instance> players(8, instance);
            measure("render_eight", [&] {
                std::size_t size = 0;
                for (auto& actor : players) size += actor.render().size();
                return size;
            });
        } else {
            return 2;
        }
    } catch (const Diagnostic& d) {
        std::cerr << d.code << " " << d.target << " " << d.path << " " << d.actual << '\n';
        return 1;
    }
}
