#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace morph2d {

struct Diagnostic {
    std::string code, target, path, actual, expected;
    bool operator==(const Diagnostic&) const = default;
};

struct Point {
    double x, y;
    bool operator==(const Point&) const = default;
};

using Color = std::array<std::uint8_t, 4>;
using Triangle = std::array<int, 3>;
using Pose = std::vector<std::vector<Point>>;

struct Texture {
    std::string id;
    int width, height;
    std::vector<Color> pixels;
};

struct Key {
    double value;
    std::vector<Point> offsets;
};

struct Axis {
    std::string id;
    double minimum, initial, maximum;
    bool periodic;
};

struct TransformKey {
    double value, degrees;
    Point pivot;
    std::vector<Point> offsets;
};

struct Deformer {
    std::string id;
    int parent = -1;
    int axis = 0;
    int columns = 0, rows = 0;
    Point origin{}, size{};
    std::vector<TransformKey> keys;
};

struct Switch {
    double value;
    std::size_t texture;
    int order;
};

struct Draw {
    std::size_t part, texture;
    int order;
};

struct Part {
    std::string id;
    std::size_t texture;
    std::vector<Point> positions, uv;
    std::vector<Triangle> triangles;
    std::vector<Key> keys;
    int deformer = -1, mask = -1;
    bool mask_only = false;
    double opacity = 1;
    int order = 0, axis = 0;
    std::vector<Switch> switches;
};

// Published only after validation. Parse and parameter failures throw Diagnostic.
class Model final {
    Model() = default;
    Model(const Model&) = delete;

public:
    static constexpr std::size_t max_bytes = 8 * 1024 * 1024;
    static std::shared_ptr<const Model> load(std::string_view bytes);

    int version = 1;
    int width, height;
    std::string parameter;
    double minimum, initial, maximum;
    std::vector<Axis> axes; // Axis zero mirrors the v1 parameter.
    std::vector<Deformer> deformers;
    std::vector<Texture> textures;
    std::vector<Part> parts;
};

class Instance {
public:
    explicit Instance(std::shared_ptr<const Model> model);
    // A successful clamped update returns a warning.
    std::optional<Diagnostic> set(std::string_view id, double value);
    double value() const { return values_.front(); }
    double value(std::string_view id) const;
    Draw appearance(std::size_t index) const;
    std::vector<Draw> draw_order() const;
    Pose evaluate() const;
    std::vector<Color> render() const;

private:
    std::shared_ptr<const Model> model_;
    std::vector<double> values_;
    std::size_t axis_index(std::string_view id) const;
};

} // namespace morph2d
