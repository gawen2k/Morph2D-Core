#include "morph2d/model.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <stdexcept>

namespace morph2d {
namespace {

Point mix(Point a, Point b, double t) {
    return {std::lerp(a.x, b.x, t), std::lerp(a.y, b.y, t)};
}

struct Transform {
    const Deformer& node;
    Point pivot;
    double cosine, sine;
    std::vector<Point> grid;

    Point apply(Point p) const {
        if (!grid.empty()) {
            auto cell = [](double x, double origin, double length, int count) {
                double u = std::clamp((x - origin) / length, 0., 1.) * (count - 1);
                int i = std::min(int(u), count - 2);
                return std::pair{i, u - i};
            };
            auto [x, u] = cell(p.x, node.origin.x, node.size.x, node.columns);
            auto [y, v] = cell(p.y, node.origin.y, node.size.y, node.rows);
            int i = y * node.columns + x, j = i + node.columns;
            Point offset = mix(mix(grid[i], grid[i+1], u), mix(grid[j], grid[j+1], u), v);
            p.x += offset.x;
            p.y += offset.y;
        }
        if (sine == 0 && cosine == 1) return p;
        double dx = p.x - pivot.x, dy = p.y - pivot.y;
        return {pivot.x + cosine * dx - sine * dy, pivot.y + sine * dx + cosine * dy};
    }
};

Transform sample(const Deformer& node, const Axis& axis, double x) {
    const auto& keys = node.keys;
    auto it = std::ranges::upper_bound(keys, x, {}, &TransformKey::value);
    auto* a = it == keys.begin() ? &keys.front() : &*(it - 1);
    auto* b = it == keys.end() ? &keys.back() : &*it;
    double t = 0;
    if (axis.periodic && (it == keys.begin() || it == keys.end())) {
        a = &keys.back();
        b = &keys.front();
        const double tail = axis.maximum - a->value;
        const double gap = tail + (b->value - axis.minimum);
        t = (it == keys.begin() ? tail + (x - axis.minimum) : x - a->value) / gap;
    } else if (a != b) {
        t = (x - a->value) / (b->value - a->value);
    }
    double degrees = a->degrees + t * std::remainder(b->degrees - a->degrees, 360.);
    double angle = std::remainder(degrees, 360.) * std::numbers::pi / 180.;
    Transform result{node, mix(a->pivot, b->pivot, t), std::cos(angle), std::sin(angle), {}};
    result.grid.reserve(a->offsets.size());
    for (std::size_t i = 0; i < a->offsets.size(); ++i)
        result.grid.push_back(mix(a->offsets[i], b->offsets[i], t));
    return result;
}

} // namespace

Instance::Instance(std::shared_ptr<const Model> model) : model_(std::move(model)) {
    if (!model_) throw std::invalid_argument("null model");
    for (const auto& axis : model_->axes) values_.push_back(axis.initial);
}

std::size_t Instance::axis_index(std::string_view id) const {
    auto it = std::ranges::find(model_->axes, id, &Axis::id);
    if (it == model_->axes.end())
        throw Diagnostic{"unknown_parameter", std::string(id), "id", std::string(id),
                         model_->version == 1 ? model_->parameter : "declared axis"};
    return it - model_->axes.begin();
}

double Instance::value(std::string_view id) const {
    return values_[axis_index(id)];
}

std::optional<Diagnostic> Instance::set(std::string_view id, double value) {
    const auto i = axis_index(id);
    const auto& axis = model_->axes[i];
    if (!std::isfinite(value))
        throw Diagnostic{"invalid_number", std::string(id), "value", std::to_string(value), "finite"};
    if (axis.periodic) {
        double period = axis.maximum - axis.minimum;
        double v = std::fmod(value - axis.minimum, period);
        if (v < 0) v += period;
        values_[i] = axis.minimum + v;
        if (values_[i] >= axis.maximum) values_[i] = axis.minimum;
        return {};
    }
    values_[i] = std::clamp(value, axis.minimum, axis.maximum);
    if (values_[i] != value)
        return Diagnostic{"clamped", std::string(id), "value", std::to_string(value),
                          std::to_string(axis.minimum) + ".." + std::to_string(axis.maximum)};
    return {};
}

Pose Instance::evaluate() const {
    std::vector<Transform> transforms;
    for (const auto& node : model_->deformers)
        transforms.push_back(sample(node, model_->axes[node.axis], values_[node.axis]));

    Pose pose;
    for (const auto& part : model_->parts) {
        auto& points = pose.emplace_back(part.positions);
        if (!part.keys.empty()) {
            auto upper = std::lower_bound(part.keys.begin() + 1, part.keys.end(), value(),
                                          [](const Key& k, double x) { return k.value < x; });
            const auto& a = *(upper - 1);
            const auto& b = *upper;
            double t = (value() - a.value) / (b.value - a.value);
            for (std::size_t i = 0; i < points.size(); ++i) {
                auto offset = mix(a.offsets[i], b.offsets[i], t);
                points[i].x += offset.x;
                points[i].y += offset.y;
            }
        }
        // Both mesh and grid use the undeformed canvas as their rest space.
        for (int i = part.deformer; i >= 0; i = transforms[i].node.parent)
            for (auto& p : points) p = transforms[i].apply(p);
    }
    return pose;
}

Draw Instance::appearance(std::size_t index) const {
    const auto& p = model_->parts.at(index);
    auto it = std::ranges::upper_bound(p.switches, values_[p.axis], {}, &Switch::value);
    if (it == p.switches.begin()) {
        if (!model_->axes[p.axis].periodic || p.switches.empty()) return {index, p.texture, p.order};
        it = p.switches.end();
    }
    --it;
    return {index, it->texture, it->order};
}

std::vector<Draw> Instance::draw_order() const {
    std::vector<Draw> result;
    for (std::size_t i = 0; i < model_->parts.size(); ++i)
        if (!model_->parts[i].mask_only) result.push_back(appearance(i));
    std::stable_sort(result.begin(), result.end(), [](Draw a, Draw b) { return a.order < b.order; });
    return result;
}

} // namespace morph2d
