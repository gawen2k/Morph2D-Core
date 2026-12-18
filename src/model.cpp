#include "morph2d/model.hpp"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <stdexcept>
#include <utility>

namespace morph2d {
namespace {

std::string field(std::string_view name, int index) {
    return std::string(name) + "[" + std::to_string(index) + "]";
}

class Reader {
    std::string_view rest;
    static constexpr auto whitespace = " \n\r\t";

public:
    std::string target = "model";
    explicit Reader(std::string_view input) : rest(input) {}

    [[noreturn]] void fail(std::string code, std::string path, std::string actual,
                           std::string expected) const {
        throw Diagnostic{code, target, path, actual, expected};
    }

    bool empty() const { return rest.find_first_not_of(whitespace) == rest.npos; }

    std::string next(const std::string& path) {
        auto start = rest.find_first_not_of(whitespace);
        if (start == rest.npos) fail("unexpected_end", path, "EOF", "token");
        rest.remove_prefix(start);
        auto token = rest.substr(0, rest.find_first_of(whitespace));
        if (token.size() > 64 || token.find_first_not_of(
                "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.+-") != token.npos)
            fail("invalid_token", path, "invalid", "ASCII token up to 64 characters");
        rest.remove_prefix(token.size());
        return std::string(token);
    }

    void expect(const std::string& keyword) {
        auto token = next(keyword);
        if (token != keyword) fail("syntax", keyword, token, keyword);
    }

    std::string id(const std::string& path) {
        auto token = next(path);
        if (token.find_first_of(".+") != token.npos)
            fail("invalid_id", path, token, "[a-zA-Z0-9_-]+");
        return token;
    }

    template<class T>
    void identify(const std::vector<T>& seen) {
        target = id("id");
        if (std::ranges::find(seen, target, &T::id) != seen.end())
            fail("duplicate_id", "id", target, "unique");
    }

    int count(const std::string& path, int low, int high, const char* code = "invalid_count") {
        auto token = next(path);
        int n;
        auto end = token.data() + token.size();
        auto [p, ec] = std::from_chars(token.data(), end, n);
        if (ec != std::errc{} || p != end || n < low || n > high)
            fail(code, path, token, std::to_string(low) + ".." + std::to_string(high));
        return n;
    }

    double number(const std::string& path, bool uv = false) {
        auto token = next(path);
        double x;
        auto end = token.data() + token.size();
        auto [p, ec] = std::from_chars(token.data(), end, x);
        if (ec != std::errc{} || p != end || !std::isfinite(x) || std::abs(x) > 1e6)
            fail("invalid_number", path, token, "finite [-1e6,1e6]");
        if (uv && (x < 0 || x > 1)) fail("invalid_uv", path, token, "[0,1]");
        return x;
    }

    template<class T>
    int index(const std::vector<T>& list, const std::string& ref, const std::string& path) {
        auto it = std::ranges::find(list, ref, &T::id);
        if (it == list.end()) fail("missing_reference", path, ref, "existing id");
        return static_cast<int>(it - list.begin());
    }

    double key_value(const Axis& axis, int i, double previous) {
        auto path = field("keys", i) + ".value";
        double x = number(path);
        if (x < axis.minimum || x > axis.maximum || (axis.periodic && x == axis.maximum)
            || (i && x <= previous))
            fail("invalid_key", path, std::to_string(x), "strictly increasing within axis");
        return x;
    }

    void rig(Model& m) {
        expect("axes");
        int axes = count("axes", 0, 31);
        for (int i = 0; i < axes; ++i) {
            expect("axis");
            identify(m.axes);
            Axis a{target, number("min"), number("default"), number("max"), false};
            auto mode = next("mode");
            if (mode != "wrap" && mode != "clamp") fail("syntax", "mode", mode, "wrap or clamp");
            a.periodic = mode == "wrap";
            if (a.minimum >= a.maximum || a.initial < a.minimum || a.initial > a.maximum
                || (a.periodic && a.initial == a.maximum))
                fail("invalid_range", "default", std::to_string(a.initial), "inside axis");
            m.axes.push_back(a);
        }
        target = "model";
        expect("deformers");
        int nodes = count("deformers", 0, 64);
        std::vector<std::string> parents;
        for (int i = 0; i < nodes; ++i) {
            expect("deformer");
            identify(m.deformers);
            auto& node = m.deformers.emplace_back();
            node.id = target;
            parents.push_back(next("parent"));
            node.axis = index(m.axes, id("axis"), "axis");
            node.columns = count("columns", 0, 32);
            node.rows = count("rows", 0, 32);
            if (node.columns || node.rows) {
                if (node.columns < 2 || node.rows < 2)
                    fail("invalid_grid", "dimensions", "incomplete", "at least 2 by 2");
                node.origin = {number("x"), number("y")};
                node.size = {number("width"), number("height")};
                if (node.size.x <= 0 || node.size.y <= 0)
                    fail("invalid_grid", "size", "non-positive", "positive width and height");
            }
            int samples = count("samples", 1, 256);
            for (int j = 0; j < samples; ++j) {
                expect("sample");
                double x = key_value(m.axes[node.axis], j, j ? node.keys.back().value : 0);
                TransformKey key{x, number("degrees"), {number("pivot.x"), number("pivot.y")}, {}};
                for (int k = 0; k < node.columns * node.rows; ++k)
                    key.offsets.push_back({number("dx"), number("dy")});
                node.keys.push_back(std::move(key));
            }
        }
        for (int i = 0; i < nodes; ++i) {
            target = m.deformers[i].id;
            if (parents[i] != ".") m.deformers[i].parent = index(m.deformers, parents[i], "parent");
        }
        for (int i = 0; i < nodes; ++i) {
            int depth = 0;
            for (int n = i; n >= 0; n = m.deformers[n].parent) {
                if (++depth > nodes) {
                    target = m.deformers[n].id;
                    fail("parent_cycle", "parent", parents[n], "acyclic hierarchy");
                }
            }
        }
        target = "model";
        expect("bindings");
        int bindings = count("bindings", 0, static_cast<int>(m.parts.size()));
        std::vector<bool> seen(m.parts.size());
        for (int i = 0; i < bindings; ++i) {
            expect("bind");
            target = id("part");
            int n = index(m.parts, target, "part");
            if (seen[n]) fail("duplicate_id", "binding", target, "one per part");
            seen[n] = true;
            auto& p = m.parts[n];
            auto node = next("deformer");
            if (node != ".") p.deformer = index(m.deformers, node, "deformer");
            auto mask = next("mask");
            if (mask != ".") {
                p.mask = index(m.parts, mask, "mask");
                m.parts[p.mask].mask_only = true;
            }
            p.opacity = number("opacity");
            if (p.opacity < 0 || p.opacity > 1)
                fail("invalid_opacity", "opacity", std::to_string(p.opacity), "[0,1]");
            p.order = count("order", -1000000, 1000000);
            p.axis = index(m.axes, id("axis"), "axis");
            int switches = count("switches", 0, 256);
            for (int j = 0; j < switches; ++j) {
                expect("switch");
                double x = key_value(m.axes[p.axis], j, j ? p.switches.back().value : 0);
                int t = index(m.textures, id("texture"), "texture");
                p.switches.push_back({x, std::size_t(t), count("order", -1000000, 1000000)});
            }
        }
        for (auto& p : m.parts) {
            if (p.mask_only && p.mask >= 0) {
                target = p.id;
                fail("invalid_mask", "mask", m.parts[p.mask].id, "unmasked source");
            }
        }
    }

    void texture(Model& model) {
        expect("texture");
        identify(model.textures);
        Texture t{target, count("width", 1, 2048), count("height", 1, 2048), {}};
        for (int i = 0; i < t.width * t.height; ++i) {
            auto path = field("pixels", i);
            auto hex = next(path);
            std::uint32_t rgba;
            auto end = hex.data() + hex.size();
            auto [p, ec] = std::from_chars(hex.data(), end, rgba, 16);
            if (hex.size() != 8 || ec != std::errc{} || p != end)
                fail("invalid_pixel", path, hex, "RRGGBBAA");
            t.pixels.push_back({std::uint8_t(rgba >> 24), std::uint8_t(rgba >> 16),
                                std::uint8_t(rgba >> 8), std::uint8_t(rgba)});
        }
        model.textures.push_back(std::move(t));
    }

    void part(Model& model) {
        expect("part");
        identify(model.parts);
        Part part;
        part.id = target;
        part.order = static_cast<int>(model.parts.size());
        auto ref = id("texture");
        auto found = std::ranges::find(model.textures, ref, &Texture::id);
        if (found == model.textures.end()) fail("missing_reference", "texture", ref, "texture id");
        part.texture = found - model.textures.begin();

        expect("vertices");
        int vertices = count("vertices", 3, 65536);
        for (int i = 0; i < vertices; ++i) {
            auto path = field("vertices", i);
            part.positions.push_back({number(path + ".x"), number(path + ".y")});
            part.uv.push_back({number(path + ".u", true), number(path + ".v", true)});
        }
        expect("triangles");
        int triangles = count("triangles", 1, 65536);
        for (int i = 0; i < triangles; ++i) {
            Triangle tri;
            for (int j = 0; j < 3; ++j)
                tri[j] = count(field(field("triangles", i), j), 0, vertices - 1, "invalid_index");
            part.triangles.push_back(tri);
        }
        expect("keys");
        int keys = count("keys", 0, 256);
        if (keys == 1) fail("invalid_count", "keys", "1", "0 or 2..256");
        for (int i = 0; i < keys; ++i) {
            auto path = field("keys", i);
            expect("key");
            Key key{number(path + ".value"), {}};
            if ((i == 0 && key.value != model.minimum) ||
                (i > 0 && key.value <= part.keys.back().value) ||
                (i == keys - 1 && key.value != model.maximum))
                fail("invalid_key", path + ".value", std::to_string(key.value),
                     "strictly increasing from min to max");
            for (int j = 0; j < vertices; ++j) {
                auto offset = field(path + ".offsets", j);
                key.offsets.push_back({number(offset + ".x"), number(offset + ".y")});
            }
            part.keys.push_back(std::move(key));
        }
        model.parts.push_back(std::move(part));
    }
};

} // namespace

std::shared_ptr<const Model> Model::load(std::string_view bytes) {
    Reader r(bytes);
    if (bytes.size() > max_bytes)
        r.fail("too_large", "bytes", std::to_string(bytes.size()), "<= 8388608");
    r.expect("morph2d");
    auto version = r.next("version");
    if (version != "1" && version != "2") r.fail("unsupported_version", "version", version, "1 or 2");
    auto m = std::shared_ptr<Model>(new Model);
    r.expect("canvas");
    m->width = r.count("width", 1, 2048);
    m->height = r.count("height", 1, 2048);
    r.expect("parameter");
    m->parameter = r.target = r.id("parameter");
    m->minimum = r.number("min");
    m->initial = r.number("default");
    m->maximum = r.number("max");
    if (m->minimum >= m->maximum || m->initial < m->minimum || m->initial > m->maximum)
        r.fail("invalid_range", "default", std::to_string(m->initial), "min <= default <= max, min < max");
    r.target = "model";
    r.expect("textures");
    int textures = r.count("textures", 1, 256);
    for (int i = 0; i < textures; ++i) r.texture(*m);
    r.target = "model";
    r.expect("parts");
    int parts = r.count("parts", 1, 256);
    for (int i = 0; i < parts; ++i) r.part(*m);
    r.target = "model";
    m->axes.push_back({m->parameter, m->minimum, m->initial, m->maximum, false});
    if (version == "2") {
        m->version = 2;
        r.rig(*m);
    }
    r.target = "model";
    if (!r.empty()) r.fail("trailing_data", "end", r.next("end"), "EOF");
    return m;
}

} // namespace morph2d
