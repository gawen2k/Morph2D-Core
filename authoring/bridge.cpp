#include "frame.hpp"
#include "morph2d/dynamics.hpp"
#include "morph2d/motion.hpp"
#include "morph2d/scene.hpp"
#include "../examples/poses.hpp"

#include <cmath>

// The callback borrows both buffers until it returns. No allocator crosses the ABI.
using Receive = void (*)(const char*, const void*, std::size_t);

static int preview(const char* bytes, std::size_t size, const char* const* ids,
                   const double* values, std::size_t count, Receive receive,
                   const morph2d::Painter& paint) noexcept {
    if (!bytes || !ids || !values || !receive) return -1;
    try {
        std::vector<morph2d::Input> inputs;
        for (std::size_t i = 0; i < count; ++i) {
            if (!ids[i]) return -1;
            inputs.push_back({ids[i], values[i]});
        }
        auto frame = morph2d::preview({bytes, size}, inputs, paint);
        static_assert(sizeof(morph2d::Color) == 4);
        receive(frame.header.c_str(), frame.pixels.data(), frame.pixels.size() * 4);
        return 0;
    } catch (...) {
        return -1;
    }
}

extern "C" int morph2d_preview_many(const char* bytes, std::size_t size, const char* const* ids,
                                    const double* values, std::size_t count, Receive receive) noexcept {
    return preview(bytes,size,ids,values,count,receive,{});
}

struct LayeredBuffer {
    const std::uint8_t* data;
    std::size_t size;
    int width;
    int height;
};

extern "C" int morph2d_layered(const char* bytes, std::size_t size, const char* const* ids,
                               const double* values, std::size_t count, Receive receive,
                               bool pixel_art, const LayeredBuffer* textures, std::size_t n) noexcept {
    if (!textures || n == 0 || n > 256) return -1;
    try {
        std::vector<morph2d::ExternalTexture> ext;
        ext.reserve(n);
        for (std::size_t i = 0; i < n; ++i) {
            if (!textures[i].data) return -1;
            ext.push_back({textures[i].width, textures[i].height,
                           {textures[i].data, textures[i].size}});
        }
        return preview(bytes, size, ids, values, count, receive, [&](const morph2d::Instance& pose) {
            return morph2d::render_layered(pose, ext, {pixel_art});
        });
    } catch (...) {
        return -1;
    }
}

// Seven material coefficients and six values per 120 Hz tick.
extern "C" int morph2d_chain(const double* material, const double* samples, std::size_t count,
                             double* result) noexcept {
    if (!material || !samples || !result || count>28801) return -1;
    try {
        morph2d::Material m{material[0],material[1],material[2],material[3],
                            material[4],material[5],material[6]};
        morph2d::Chain chain;
        for (std::size_t i=0; i<count; ++i) {
            auto p = samples+6*i;
            chain.step(m,p[0],p[1],{p[2],p[3]},{p[4],p[5]});
            result[2*i] = chain.middle.x;
            result[2*i+1] = chain.tip.x;
        }
        return 0;
    } catch (...) {
        return -1;
    }
}

extern "C" int morph2d_preview(const char* bytes, std::size_t size, const char* id,
                              double value, Receive receive) noexcept {
    return morph2d_preview_many(bytes, size, &id, &value, 1, receive);
}

extern "C" int morph2d_sample_track(const char* bytes, std::size_t size, const char* id,
                                     const double* keys, std::size_t count, double rate, bool loop,
                                     const double* times, double* output, std::size_t frames,
                                     Receive receive) noexcept {
    if (!bytes || !id || !keys || !times || !output || !receive) return -1;
    try {
        auto model = morph2d::Model::load({bytes, size});
        morph2d::Track track{id, {}};
        for (std::size_t i = 0; i < count; ++i)
            track.keys.push_back({keys[2*i], keys[2*i+1]});
        std::vector<morph2d::Spring> springs;
        if (rate != 0) springs.push_back({id, rate});
        morph2d::Motion motion(model, {{{track}, 0, loop}}, springs);
        for (std::size_t i = 0; i < frames; ++i) {
            motion.advance(times[i] - motion.time());
            output[i] = motion.pose().value(id);
        }
        return 0;
    } catch (const morph2d::Diagnostic& d) {
        receive(d.code.c_str(), nullptr, 0);
        return 1;
    } catch (...) {
        return -1;
    }
}

using Parameter = void (*)(const char*, double);
extern "C" int morph2d_example(bool dialogue, double time, double heading, double aim,
                               double attack, double armor, Parameter emit) noexcept {
    if (!emit || !std::isfinite(time) || !std::isfinite(heading) || !std::isfinite(aim)
        || !std::isfinite(attack) || !std::isfinite(armor)) return -1;
    try {
        auto values = dialogue ? demo::dialogue(time) : demo::run(heading, aim, time, attack, armor);
        for (const auto& [key, value] : values) emit(key.c_str(), value);
        return 0;
    } catch (...) {
        return -1;
    }
}
