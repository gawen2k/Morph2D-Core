#include "morph2d/model.hpp"
#include "angle.hpp"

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

struct Span {
    std::size_t a, b;
    double t;
};

// Neighbouring keys around x among count increasing values. A wrap axis also joins the last key to the first.
template<class Value>
Span span(std::size_t count, const Axis& axis, double x, Value value) {
    std::size_t upper = 0;
    while (upper < count && value(upper) <= x) ++upper;
    std::size_t a = upper ? upper - 1 : 0, b = upper < count ? upper : count - 1;
    double t = 0;
    if (axis.periodic && (upper == 0 || upper == count)) {
        a = count - 1;
        b = 0;
        const double tail = axis.maximum - value(a);
        const double gap = tail + (value(b) - axis.minimum);
        t = (upper == 0 ? tail + (x - axis.minimum) : x - value(a)) / gap;
    } else if (a != b) {
        t = (x - value(a)) / (value(b) - value(a));
    }
    return {a, b, t};
}

Transform sample(const Deformer& node, const std::vector<Axis>& axes, const std::vector<double>& values) {
    const std::size_t lines = std::max<std::size_t>(1, node.second_keys.size());
    const std::size_t count = node.keys.size() / lines;
    const auto first = span(count, axes[node.axis], values[node.axis],
                            [&](std::size_t i) { return node.keys[i].value; });
    Span second{0, 0, 0};
    if (node.second >= 0)
        second = span(lines, axes[node.second], values[node.second],
                      [&](std::size_t i) { return node.second_keys[i]; });
    // One-axis files keep the plain remainder, so their poses stay the same to the last bit.
    auto way = [&](double from, double to) {
        return node.second < 0 ? std::remainder(to - from, 360.) : shorter_way(from, to);
    };
    // Each row is mixed along the first axis, then the two rows along the second.
    const auto* a = &node.keys[second.a * count + first.a];
    const auto* b = &node.keys[second.a * count + first.b];
    const double corner = a->degrees;
    double degrees = corner + first.t * way(corner, b->degrees);
    Point pivot = mix(a->pivot, b->pivot, first.t);
    std::vector<Point> grid;
    grid.reserve(a->offsets.size());
    for (std::size_t i = 0; i < a->offsets.size(); ++i)
        grid.push_back(mix(a->offsets[i], b->offsets[i], first.t));
    if (second.a != second.b) {
        a = &node.keys[second.b * count + first.a];
        b = &node.keys[second.b * count + first.b];
        // The second row starts where the way along the edge from the first corner ends. Taking the
        // shorter way between the two mixed angles instead could change side within the cell.
        const double other = corner + way(corner, a->degrees) + first.t * way(a->degrees, b->degrees);
        degrees = std::lerp(degrees, other, second.t);
        pivot = mix(pivot, mix(a->pivot, b->pivot, first.t), second.t);
        for (std::size_t i = 0; i < grid.size(); ++i)
            grid[i] = mix(grid[i], mix(a->offsets[i], b->offsets[i], first.t), second.t);
    }
    double angle = std::remainder(degrees, 360.) * std::numbers::pi / 180.;
    return {node, pivot, std::cos(angle), std::sin(angle), std::move(grid)};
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
        transforms.push_back(sample(node, model_->axes, values_));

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
    double opacity = p.opacity;
    if (!p.fades.empty()) {
        auto [a, b, t] = span(p.fades.size(), model_->axes[p.fade_axis], values_[p.fade_axis],
                              [&](std::size_t i) { return p.fades[i].value; });
        opacity *= std::lerp(p.fades[a].opacity, p.fades[b].opacity, t);
    }
    auto it = std::ranges::upper_bound(p.switches, values_[p.axis], {}, &Switch::value);
    if (it == p.switches.begin()) {
        if (!model_->axes[p.axis].periodic || p.switches.empty()) return {index, p.texture, p.order, opacity};
        it = p.switches.end();
    }
    --it;
    return {index, it->texture, it->order, opacity};
}

std::vector<Draw> Instance::draw_order() const {
    std::vector<Draw> result;
    for (std::size_t i = 0; i < model_->parts.size(); ++i)
        if (!model_->parts[i].mask_only) result.push_back(appearance(i));
    std::stable_sort(result.begin(), result.end(), [](Draw a, Draw b) { return a.order < b.order; });
    return result;
}

} // namespace morph2d
