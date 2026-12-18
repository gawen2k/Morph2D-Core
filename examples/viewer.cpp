// Offline sample. JavaScript supplies model bytes and reads a borrowed RGBA buffer.
#include "poses.hpp"
#include "morph2d/motion.hpp"
#include <emscripten/emscripten.h>

namespace {
std::shared_ptr<const morph2d::Model> model;
std::vector<morph2d::Color> pixels;
}

extern "C" EMSCRIPTEN_KEEPALIVE int open_asset(const char* data, int size) {
    try {
        model = morph2d::Model::load({data, static_cast<std::size_t>(size)});
        return model->width;
    } catch (...) {
        return 0;
    }
}

extern "C" EMSCRIPTEN_KEEPALIVE const void* draw_pose(int scene, double time, double heading,
        double aim, double attack, double armor, double wind) {
    if (!model) return nullptr;
    try {
        morph2d::Instance actor(model);
        if (scene < 2) {
            auto inputs = scene == 0 ? demo::run(heading, aim, time, attack, armor) : demo::dialogue(time);
            for (auto& [name, value] : inputs) actor.set(name, value);
        } else if (scene == 2) {
            morph2d::Clip clip{{{"tilt", {{0,0},{.5,30},{1,30},{1.5,0},{2,0}}},
                                {"bend", {{0,0},{.5,wind},{1,wind},{1.5,0},{2,0}}}}};
            morph2d::Motion flag(model, {clip}, {{"bend",12}});
            flag.seek(time);
            actor = flag.pose();
        } else if (scene == 3) {
            std::vector<morph2d::Track> tracks;
            for (auto id : {"root","mid","tip"})
                tracks.push_back({id, {{0,0},{.5,1},{1,0},{1.5,-1},{2,0}}});
            morph2d::Motion tail(model, {{tracks,0,true}}, {{"mid",20},{"tip",10}});
            tail.seek(time+2);
            actor = tail.pose();
        } else actor.set("press", .5-.5*std::cos(time*std::numbers::pi));
        pixels = actor.render();
        return pixels.data();
    } catch (...) {
        return nullptr;
    }
}
