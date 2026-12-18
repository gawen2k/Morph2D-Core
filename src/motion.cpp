#include "morph2d/motion.hpp"

#include <algorithm>
#include <cmath>
#include <set>

namespace morph2d {
namespace {
constexpr double hz = 120;

double blend(const Axis& axis, double a, double b, double weight) {
    if (!axis.periodic) return std::lerp(a, b, weight);
    return a + weight * std::remainder(b-a, axis.maximum-axis.minimum);
}

double curve(const Track& track, const Axis& axis, double t) {
    const auto& keys = track.keys;
    auto b = std::ranges::upper_bound(keys, t, {}, &Keyframe::time);
    if (b == keys.end()) return keys.back().value;
    if (b == keys.begin()) return b->value;
    auto a = b-1;
    double f = (t-a->time)/(b->time-a->time);
    if (track.smooth) f = f*f*(3-2*f);
    return blend(axis, a->value, b->value, f);
}

void require(bool condition, const std::string& target, const char* field) {
    if (!condition) throw Diagnostic{"invalid_motion", target, field, "invalid", "valid motion value"};
}
} // namespace

Motion::Motion(std::shared_ptr<const Model> model, std::vector<Clip> layers, std::vector<Spring> springs)
    : model_(std::move(model)), layers_(std::move(layers)), springs_(std::move(springs)), pose_(model_) {
    overrides_.resize(model_->axes.size());
    for (const auto& clip : layers_) {
        require(!clip.tracks.empty() && clip.start >= 0 && clip.fade_in >= 0 && clip.fade_out >= 0
                && std::isfinite(clip.start + clip.fade_in + clip.fade_out)
                && (!clip.loop || clip.fade_out == 0), "clip", "timing");
        std::set<std::string> names;
        double duration = 0;
        for (const auto& track : clip.tracks) {
            pose_.value(track.axis);
            const auto& keys = track.keys;
            require(names.insert(track.axis).second && keys.size() >= 2 && keys.front().time == 0,
                    track.axis, "keys");
            double last = -1;
            for (auto [time, value] : keys) {
                require(time > last && std::isfinite(time) && std::isfinite(value)
                        && std::abs(value) <= 1e6, track.axis, "key");
                last = time;
            }
            require((duration == 0 || last == duration) && clip.fade_in + clip.fade_out <= last
                    && (!clip.loop || keys.front().value == keys.back().value), track.axis, "duration");
            duration = last;
        }
    }
    std::set<std::string> names;
    for (const auto& [axis, rate] : springs_) {
        pose_.value(axis);
        require(names.insert(axis).second && rate > 0 && rate <= hz
                && !std::ranges::find(model_->axes, axis, &Axis::id)->periodic, axis, "spring");
    }
    seek(0);
}

void Motion::sample(double t) {
    for (const auto& axis : model_->axes) pose_.set(axis.id, axis.initial);
    for (const auto& clip : layers_) {
        double local = t - clip.start;
        if (local < 0) continue;
        double duration = clip.tracks.front().keys.back().time;
        double weight = clip.fade_in ? std::min(1., local / clip.fade_in) : 1;
        if (clip.loop) local = std::fmod(local, duration);
        if (clip.fade_out) {
            if (local >= duration) continue;
            weight = std::min(weight, (duration-local)/clip.fade_out);
        }
        for (const auto& track : clip.tracks) {
            const auto& axis = *std::ranges::find(model_->axes, track.axis, &Axis::id);
            pose_.set(track.axis, blend(axis, pose_.value(track.axis), curve(track, axis, local), weight));
        }
    }
}

void Motion::update(double time) {
    require(time >= 0 && time <= 86400, "motion", "seconds");
    // Preserve exact authored boundaries across sums of 1/30 and 1/60.
    const double tick_time = std::round(time*hz)/hz;
    if (std::abs(time - tick_time) < 1e-12) time = tick_time;
    time_ = time;
    const auto end = static_cast<std::int64_t>(std::floor(time*hz + 1e-10));
    if (!springs_.empty()) {
        while (tick_ < end) {
            sample(++tick_/hz);
            for (std::size_t i = 0; i < springs_.size(); ++i) {
                auto& [x, v] = states_[i];
                const auto& [axis, w] = springs_[i];
                double target = pose_.value(axis);
                double d = x - target, q = (v + w*d)/hz, decay = std::exp(-w/hz);
                x = target + (d+q)*decay;
                v = (v-w*q)*decay;
            }
        }
    }
    sample(time);
    for (std::size_t i = 0; i < springs_.size(); ++i)
        pose_.set(springs_[i].axis, states_[i].position);
    for (std::size_t i = 0; i < overrides_.size(); ++i)
        if (overrides_[i]) pose_.set(model_->axes[i].id, *overrides_[i]);
}

void Motion::seek(double seconds) {
    require(seconds >= 0 && seconds <= 86400, "motion", "seconds");
    tick_ = 0;
    sample(0);
    states_.clear();
    for (const auto& spring : springs_) states_.push_back({pose_.value(spring.axis), 0});
    update(seconds);
}

void Motion::advance(double dt) {
    require(dt >= 0 && std::isfinite(dt), "motion", "delta");
    if (!paused_) update(time_ + dt);
}

void Motion::stop() {
    paused_ = true;
    seek(0);
}

void Motion::override_value(std::string_view id, std::optional<double> value) {
    pose_.value(id);
    if (value) require(std::isfinite(*value), std::string(id), "override");
    auto it = std::ranges::find(model_->axes, id, &Axis::id);
    overrides_[it - model_->axes.begin()] = value;
    update(time_);
}

} // namespace morph2d
