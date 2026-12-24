#include "morph2d/model.hpp"
#include "../examples/poses.hpp"

#include <godot_cpp/classes/file_access.hpp>
#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/image_texture.hpp>
#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/godot.hpp>

#include <cmath>
#include <cstring>

namespace godot {
namespace {

Dictionary message(const char* kind, const morph2d::Diagnostic& d) {
    Dictionary detail;
    detail["code"] = d.code.c_str();
    detail["target"] = d.target.c_str();
    detail["path"] = d.path.c_str();
    detail["actual"] = d.actual.c_str();
    detail["expected"] = d.expected.c_str();
    Dictionary result;
    result[kind] = detail;
    return result;
}

Dictionary closed() {
    return message("error", {"closed", "model", "state", "closed", "open"});
}

PackedVector2Array points(const std::vector<morph2d::Point>& data) {
    PackedVector2Array result;
    for (auto p : data) result.push_back(Vector2(p.x, p.y));
    return result;
}

Ref<ImageTexture> make_texture(int width, int height, const std::vector<morph2d::Color>& pixels) {
    PackedByteArray rgba;
    static_assert(sizeof(morph2d::Color) == 4);
    rgba.resize(pixels.size() * 4);
    std::memcpy(rgba.ptrw(), pixels.data(), rgba.size());
    auto image = Image::create_from_data(width, height, false, Image::FORMAT_RGBA8, rgba);
    return ImageTexture::create_from_image(image);
}

class Morph2DPlayer : public RefCounted {
    GDCLASS(Morph2DPlayer, RefCounted)

    std::shared_ptr<const morph2d::Model> model;
    std::optional<morph2d::Instance> player;
    std::vector<Ref<ImageTexture>> textures;

protected:
    static void _bind_methods() {
        ClassDB::bind_method(D_METHOD("open_model", "path"), &Morph2DPlayer::open_model);
        ClassDB::bind_method(D_METHOD("set_parameter", "id", "value"), &Morph2DPlayer::set_parameter);
        ClassDB::bind_method(D_METHOD("example_pose", "dialogue", "time", "heading", "aim", "attack", "armor"),
                             &Morph2DPlayer::example_pose);
        ClassDB::bind_method(D_METHOD("capture"), &Morph2DPlayer::capture);
        ClassDB::bind_method(D_METHOD("advance", "dt"), &Morph2DPlayer::advance);
        ClassDB::bind_method(D_METHOD("close_model"), &Morph2DPlayer::close_model);
    }

public:
    Dictionary open_model(const String& path) {
        auto file = FileAccess::open(path, FileAccess::READ);
        if (file.is_null())
            return message("error", {"io", "model", "path", path.utf8().get_data(), "readable file"});
        auto length = file->get_length();
        if (length > morph2d::Model::max_bytes)
            return message("error", {"too_large", "model", "bytes", std::to_string(length), "<= " + std::to_string(morph2d::Model::max_bytes)});
        auto bytes = file->get_buffer(length);
        if (!length || uint64_t(bytes.size()) != length)
            return message("error", {"io", "model", "bytes", std::to_string(bytes.size()), "complete model"});
        try {
            auto candidate = morph2d::Model::load({reinterpret_cast<const char*>(bytes.ptr()), static_cast<std::size_t>(length)});
            std::vector<Ref<ImageTexture>> loaded;
            for (const auto& t : candidate->textures) {
                loaded.push_back(make_texture(t.width, t.height, t.pixels));
                if (loaded.back().is_null())
                    return message("error", {"texture", t.id, "pixels", "unavailable", "RGBA8"});
            }
            model = std::move(candidate);
            textures = std::move(loaded);
            player.emplace(model);
            return {};
        } catch (const morph2d::Diagnostic& d) {
            return message("error", d);
        }
    }

    Dictionary set_parameter(const String& id, double value) {
        if (!player) return closed();
        try {
            auto warning = player->set(id.utf8().get_data(), value);
            if (warning) return message("warning", *warning);
            return {};
        } catch (const morph2d::Diagnostic& d) {
            return message("error", d);
        }
    }

    Dictionary example_pose(bool dialogue, double time, double heading, double aim, double attack, double armor) {
        if (!player) return closed();
        if (!std::isfinite(time) || !std::isfinite(heading) || !std::isfinite(aim)
            || !std::isfinite(attack) || !std::isfinite(armor))
            return message("error", {"invalid_number", "example", "input", "nonfinite", "finite"});
        auto values = dialogue ? demo::dialogue(time) : demo::run(heading, aim, time, attack, armor);
        try {
            auto candidate = *player;
            for (const auto& [key, value] : values) candidate.set(key, value);
            *player = std::move(candidate);
            return {};
        } catch (const morph2d::Diagnostic& d) {
            return message("error", d);
        }
    }

    Dictionary capture() const {
        if (!player) return closed();
        try {
            auto pixels = player->render();
            PackedByteArray rgba;
            rgba.resize(pixels.size()*4);
            std::memcpy(rgba.ptrw(), pixels.data(), rgba.size());
            Dictionary result;
            result["rgba"] = rgba;
            return result;
        } catch (const morph2d::Diagnostic& d) {
            return message("error", d);
        }
    }

    Dictionary advance(double dt) const {
        if (!player) return closed();
        if (!std::isfinite(dt) || dt < 0)
            return message("error", {"invalid_number", "model", "dt", std::to_string(dt), "finite >= 0"});
        Dictionary result;
        result["value"] = player->value();
        // The probe uses the SDK's alpha compositor for masked scenes.
        for (const auto& part : model->parts) {
            if (part.mask < 0) continue;
            try {
                result["canvas"] = make_texture(model->width, model->height, player->render());
                result["parts"] = Array();
                return result;
            } catch (const morph2d::Diagnostic& d) {
                return message("error", d);
            }
        }
        auto pose = player->evaluate();
        Array parts;
        for (auto item : player->draw_order()) {
            auto i = item.part;
            const auto& part = model->parts[i];
            Dictionary draw;
            draw["id"] = part.id.c_str();
            draw["vertices"] = points(pose[i]);
            draw["uv"] = points(part.uv);
            draw["texture"] = textures[item.texture];
            draw["opacity"] = item.opacity;
            PackedInt32Array indices;
            for (auto tri : part.triangles)
                for (int j : tri) indices.push_back(j);
            draw["indices"] = indices;
            parts.push_back(draw);
        }
        result["parts"] = parts;
        return result;
    }

    void close_model() {
        player.reset();
        textures.clear();
        model.reset();
    }
};

void initialize(ModuleInitializationLevel level) {
    if (level == MODULE_INITIALIZATION_LEVEL_SCENE) GDREGISTER_CLASS(Morph2DPlayer);
}
void terminate(ModuleInitializationLevel) {}

} // namespace
} // namespace godot

extern "C" GDExtensionBool GDE_EXPORT morph2d_init(GDExtensionInterfaceGetProcAddress get_proc,
        GDExtensionClassLibraryPtr library, GDExtensionInitialization* init) {
    godot::GDExtensionBinding::InitObject binding(get_proc, library, init);
    binding.register_initializer(godot::initialize);
    binding.register_terminator(godot::terminate);
    binding.set_minimum_library_initialization_level(godot::MODULE_INITIALIZATION_LEVEL_SCENE);
    return binding.init();
}
