#include "morph2d/scene.hpp"

#include <array>
#include <cmath>
#include <stdexcept>
#include <string>
#include <vector>

using namespace morph2d;

namespace {

void check(bool ok, const char* msg) {
    if (!ok) throw std::runtime_error(msg);
}

template<class F>
void reject(F f, const char* expected_code = "invalid_scene") {
    try {
        f();
    } catch (const Diagnostic& d) {
        check(d.code == expected_code, "unexpected diagnostic code");
        return;
    }
    check(false, "expected diagnostic");
}

constexpr auto kModelSource = R"(morph2d 2
canvas 16 16
parameter shift -1 0 1
textures 2
texture base 1 1 00000000
texture ribbon 1 1 00000000
parts 2
part base base
vertices 4
0 0 0 0  16 0 1 0  16 16 1 1  0 16 0 1
triangles 2 0 1 2 0 2 3
keys 0
part ribbon ribbon
vertices 4
4 4 0 0  12 4 1 0  12 12 1 1  4 12 0 1
triangles 2 0 1 2 0 2 3
keys 0
axes 1
axis sway -1 0 1 clamp
deformers 2
deformer body . shift 2 2 0 0 16 16 2
sample -1 0 0 0 -2 0 -2 0 -2 0 -2 0
sample 1 0 0 0 2 0 2 0 2 0 2 0
deformer tip body sway 2 2 4 4 8 8 2
sample -1 0 0 0 0 0 0 0 -3 0 -3 0
sample 1 0 0 0 0 0 0 0 3 0 3 0
bindings 2
bind base body . 1 0 shift 0
bind ribbon tip . 1 1 shift 0
)";

} // namespace

int main() {
    auto model = Model::load(kModelSource);
    Instance pose(model);

    // Canvas-sized opaque base (blue-gray) + custom-sized 4x4 semi-transparent ribbon (red).
    std::vector<std::uint8_t> base(16 * 16 * 4, 0);
    for (std::size_t i = 0; i < 16 * 16; ++i) {
        base[4 * i + 0] = 40;
        base[4 * i + 1] = 80;
        base[4 * i + 2] = 160;
        base[4 * i + 3] = 255;
    }
    std::vector<std::uint8_t> ribbon(4 * 4 * 4, 0);
    for (int y = 0; y < 4; ++y) {
        for (int x = 0; x < 4; ++x) {
            auto idx = std::size_t(y * 4 + x) * 4;
            if (x >= 1 && x <= 2) {
                ribbon[idx + 0] = 240;
                ribbon[idx + 1] = 20;
                ribbon[idx + 2] = 20;
                ribbon[idx + 3] = 128;
            }
        }
    }

    std::array<ExternalTexture, 2> textures{
        ExternalTexture{16, 16, base},
        ExternalTexture{4, 4, ribbon},
    };

    auto smooth = render_layered(pose, textures);
    check(smooth.size() == 16 * 16, "frame size");
    // Outside ribbon (0,0) must equal base.
    check(smooth[0] == Color{40, 80, 160, 255}, "background pixel");
    // Inside ribbon center (8,8) blends red alpha 128 over base.
    const auto center_rest = smooth[8 * 16 + 8];
    check(center_rest[0] > 120 && center_rest[2] < 100 && center_rest[3] == 255, "blended ribbon");

    // Nearest-neighbor pixel_art mode should keep sharp zero-alpha margin on column x=4 (ribbon u=0.0625 -> x=0).
    auto crisp = render_layered(pose, textures, {true});
    check(crisp[8 * 16 + 4] == Color{40, 80, 160, 255}, "pixel_art crisp margin");

    // Projected shadow from ribbon onto base.
    std::array<Shadow, 2> shadows{Shadow{}, Shadow{2, 0, 0.5}};
    auto shaded = render_layered(pose, textures, {false, shadows});
    check(shaded[8 * 16 + 11][2] < smooth[8 * 16 + 11][2], "projected shadow darkens base");

    // Moving sway shifts lower part of ribbon right.
    pose.set("sway", 1.0);
    auto moved = render_layered(pose, textures);
    check(moved[11 * 16 + 12][0] > smooth[11 * 16 + 12][0], "deformer moves ribbon");

    // Fail-closed validation for render_layered.
    reject([&] { render_layered(pose, std::span(textures).first(1)); });
    reject([&] {
        auto bad = textures;
        bad[1].width = 0;
        render_layered(pose, bad);
    });
    reject([&] {
        auto bad = textures;
        bad[1].width = 8193;
        render_layered(pose, bad);
    });
    reject([&] {
        auto bad = textures;
        bad[1].rgba = bad[1].rgba.subspan(0, 12);
        render_layered(pose, bad);
    });
    reject([&] {
        std::array<Shadow, 1> short_shadows{Shadow{}};
        render_layered(pose, textures, {false, short_shadows});
    });

    // Valid SceneClip load & playback (looping clip requires matching endpoints).
    const std::string clip_text =
        "scene 1 16 16 10 3 0 1\n"
        "shift 0.0 0.5 0.0\n"
        "sway -0.5 1.0 -0.5\n";
    auto scene = SceneClip::load(*model, clip_text);
    check(scene.width == 16 && scene.height == 16 && scene.hz == 10, "clip header");
    check(!scene.pixel_art && scene.loop && scene.clip.loop, "clip flags");
    check(scene.clip.tracks.size() == 2 && scene.clip.tracks[0].keys.size() == 3, "clip tracks");
    Motion motion(model, {scene.clip});
    motion.seek(0.1);
    check(std::abs(motion.pose().value("shift") - 0.5) < 1e-9, "seek shift");
    check(std::abs(motion.pose().value("sway") - 1.0) < 1e-9, "seek sway");
    motion.seek(0.3);
    check(std::abs(motion.pose().value("shift") - 0.5) < 1e-9, "loop wrap shift");

    // Non-looping clip allows different start/end values.
    const std::string open_clip =
        "scene 1 16 16 10 3 1 0\n"
        "shift 0.0 0.5 1.0\n"
        "sway 0.0 1.0 -0.5\n";
    auto open_scene = SceneClip::load(*model, open_clip);
    check(open_scene.pixel_art && !open_scene.loop, "open clip flags");

    // Fail-closed validation for SceneClip::load.
    reject([&] { SceneClip::load(*model, "bad 1 16 16 10 3 0 1\nshift 0 0 0\nsway 0 0 0\n"); });
    reject([&] { SceneClip::load(*model, "scene 1 32 16 10 3 0 1\nshift 0 0 0\nsway 0 0 0\n"); });
    reject([&] { SceneClip::load(*model, "scene 1 16 16 10 1 0 1\nshift 0\nsway 0\n"); });
    reject([&] { SceneClip::load(*model, "scene 1 16 16 10 3 2 1\nshift 0 0 0\nsway 0 0 0\n"); });
    reject([&] { SceneClip::load(*model, "scene 1 16 16 10 3 0 1\nsway 0 0 0\nshift 0 0 0\n"); });
    reject([&] { SceneClip::load(*model, "scene 1 16 16 10 3 0 1\nshift 0 2.0 0\nsway 0 0 0\n"); });
    reject([&] { SceneClip::load(*model, "scene 1 16 16 10 3 0 1\nshift 0 0.5 0\nsway 0 1 -0.5\n"); });
    reject([&] { SceneClip::load(*model, clip_text + "extra\n"); });
    return 0;
}
