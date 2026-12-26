#include "morph2d/performer.hpp"

#include <algorithm>
#include <charconv>
#include <cmath>

namespace morph2d {
namespace {
constexpr double tick = 1. / 120, longest = 3600;
constexpr double lead = .035;       // the mouth is on its way before a sound is heard
constexpr double early = .18;       // a face changes before the words it belongs to
constexpr double asking = 1.1;      // a question shows this long before its last word ends
constexpr double afterwards = 1.6;  // the face of the last words stays this long
constexpr std::size_t most_actions = 256, most_lines = 64, most_keys = 4096, most_cues = 4096;

double ease(double t) {
    t = std::clamp(t, 0., 1.);
    return t * t * (3 - 2 * t);
}

[[noreturn]] void refuse(std::string code, std::string target, std::string path, std::string actual,
                         std::string expected) {
    throw Diagnostic{std::move(code), std::move(target), std::move(path), std::move(actual), std::move(expected)};
}

bool plain(std::string_view token) {
    return token.size() <= 64 && token.find_first_not_of(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.+-") == token.npos;
}

// Lines of words. '#' starts a comment, empty lines are skipped.
class Lines {
    std::string_view rest_;
    std::vector<std::string_view> words_;
    std::string_view raw_;
    int number_ = 0;
    std::size_t used_ = 0;

public:
    std::string target;

    Lines(std::string_view bytes, std::string name) : rest_(bytes), target(std::move(name)) {}

    std::string where() const { return "line " + std::to_string(number_); }

    [[noreturn]] void fail(std::string code, std::string actual, std::string expected) const {
        if (!plain(actual)) actual = "invalid";
        refuse(std::move(code), target, where(), std::move(actual), std::move(expected));
    }

    bool next() {
        while (!rest_.empty()) {
            ++number_;
            auto end = rest_.find('\n');
            raw_ = rest_.substr(0, end);
            rest_.remove_prefix(end == rest_.npos ? rest_.size() : end + 1);
            raw_ = raw_.substr(0, raw_.find('#'));
            words_.clear();
            used_ = 0;
            for (std::size_t at = 0; (at = raw_.find_first_not_of(" \t\r", at)) != raw_.npos;) {
                auto stop = std::min(raw_.find_first_of(" \t\r", at), raw_.size());
                words_.push_back(raw_.substr(at, stop - at));
                at = stop;
            }
            if (!words_.empty()) return true;
        }
        return false;
    }

    bool more() const { return used_ < words_.size(); }

    std::string word(const char* expected) {
        if (!more()) fail("syntax", "nothing", expected);
        auto token = words_[used_++];
        if (!plain(token)) fail("invalid_token", "invalid", "ASCII word up to 64 characters");
        return std::string(token);
    }

    std::string id() {
        auto token = word("a name");
        if (token.find_first_of(".+") != token.npos) fail("invalid_id", token, "[a-zA-Z0-9_-]+");
        return token;
    }

    double number(double low, double high) {
        auto token = word("a number");
        double x;
        auto end = token.data() + token.size();
        auto [p, ec] = std::from_chars(token.data(), end, x);
        if (ec != std::errc{} || p != end || !std::isfinite(x) || x < low || x > high)
            fail("invalid_number", token, "a number in " + std::to_string(low) + ".." + std::to_string(high));
        return x;
    }

    // What is left of the line, any UTF-8.
    std::string text() {
        if (!more()) fail("syntax", "nothing", "text");
        auto first = words_[used_].data(), last = words_.back().data() + words_.back().size();
        used_ = words_.size();
        return {first, last};
    }

    void done() const {
        if (more()) fail("syntax", std::string(words_[used_]), "end of line");
    }
};

template<class T>
T choose(Lines& in, std::initializer_list<std::pair<const char*, T>> options) {
    std::string names;
    for (auto [name, _] : options) names += (names.empty() ? "" : ", ") + std::string(name);
    auto word = in.word(names.c_str());
    for (auto [name, value] : options)
        if (word == name) return value;
    in.fail("syntax", word, names);
}

double sample(const Action::Line& line, double t, bool round) {
    const auto& keys = line.keys;
    auto b = std::ranges::upper_bound(keys, t, {}, &Keyframe::time);
    if (b == keys.begin()) return b->value;
    auto a = b - 1;
    if (b == keys.end() || line.curve == Action::Curve::step) return a->value;
    const double span = b->time - a->time, f = (t - a->time) / span;
    if (line.curve == Action::Curve::linear) return std::lerp(a->value, b->value, f);
    if (line.curve == Action::Curve::smooth) return std::lerp(a->value, b->value, ease(f));
    // Through every key, with the slope of its two neighbours. A round line goes on where it began.
    const std::size_t n = keys.size(), i = a - keys.begin();
    const double all = keys.back().time - keys.front().time;
    auto slope = [&](std::size_t k) {
        const bool first = k == 0, last = k == n - 1;
        if ((first || last) && !round) return 0.;
        const auto& p = first ? keys[n - 2] : keys[k - 1];
        const auto& q = last ? keys[1] : keys[k + 1];
        return (q.value - p.value) / (q.time - p.time + (first || last ? all : 0));
    };
    const double m = slope(i) * span, k = slope(i + 1) * span, f2 = f * f, f3 = f2 * f;
    return (2 * f3 - 3 * f2 + 1) * a->value + (f3 - 2 * f2 + f) * m + (3 * f2 - 2 * f3) * b->value + (f3 - f2) * k;
}
} // namespace

Action Action::load(std::string_view bytes) {
    if (bytes.size() > max_bytes)
        refuse("too_large", "motion", "file", std::to_string(bytes.size()), "at most 1 MiB");
    Lines in(bytes, "motion");
    if (!in.next() || in.word("morph2d_motion") != "morph2d_motion") in.fail("syntax", "invalid", "morph2d_motion 1");
    if (in.word("1") != "1") in.fail("unsupported_version", "invalid", "1");
    in.done();
    Action a;
    std::vector<std::string> seen;
    Line* line = nullptr;
    bool mouth = false;
    while (in.next()) {
        const auto key = in.word("a keyword");
        if (key == "key") {
            if (!line) in.fail("syntax", key, "a track before its keys");
            const double time = in.number(0, longest), value = in.number(-1e6, 1e6);
            if (line->keys.empty() ? time != 0 : time <= line->keys.back().time)
                in.fail("invalid_key", "time", "0 first, then later and later");
            if (line->keys.size() == most_keys) in.fail("too_many", key, "at most 4096 keys");
            line->keys.push_back({time, value});
        } else if (key == "cue") {
            if (!mouth) in.fail("syntax", key, "mouth before its cues");
            const double time = in.number(0, longest);
            if (!a.cues.empty() && time <= a.cues.back().time) in.fail("invalid_key", "time", "later and later");
            if (a.cues.size() == most_cues) in.fail("too_many", key, "at most 4096 cues");
            auto shape = in.id();
            a.cues.push_back({time, shape, in.more() ? in.number(0, 1) : 1.});
        } else if (key == "track") {
            if (a.lines.size() == most_lines) in.fail("too_many", key, "at most 64 tracks");
            auto axis = in.id();
            if (std::ranges::find(a.lines, axis, &Line::axis) != a.lines.end()) in.fail("duplicate_id", axis, "one track per axis");
            line = &a.lines.emplace_back(Line{axis, Curve::smooth, false, {}});
            mouth = false;
            while (in.more()) {
                const int mode = choose<int>(in, {{"smooth", 0}, {"spline", 1}, {"linear", 2}, {"step", 3}, {"fixed", 4}});
                if (mode == 4) line->fixed = true;
                else line->curve = static_cast<Curve>(mode);
            }
        } else if (key == "title") {
            auto language = in.id();
            auto text = in.text();
            if (text.size() > 96 || !a.titles.emplace(language, text).second)
                in.fail("invalid_title", language, "one name per language, up to 96 bytes");
        } else {
            if (std::ranges::find(seen, key) != seen.end()) in.fail("duplicate_id", key, "one line");
            seen.push_back(key);
            line = nullptr;
            mouth = key == "mouth";
            if (key == "id") in.target = a.id = in.id();
            else if (key == "group") a.group = in.id();
            else if (key == "play") a.play = choose<Play>(in, {{"once", Play::once}, {"loop", Play::loop}, {"hold", Play::hold}});
            else if (key == "start") a.start = choose<Start>(in, {{"manual", Start::manual}, {"always", Start::always},
                                                                  {"speech", Start::speech}, {"question", Start::question}});
            else if (key == "length") a.length = in.number(tick, longest);
            else if (key == "fade") { a.fade_in = in.number(0, 60); a.fade_out = in.number(0, 60); }
            else if (key == "pause") { a.pause_low = in.number(0, longest); a.pause_high = in.number(a.pause_low, longest); }
            else if (key == "speaking") a.speaking = in.number(0, 1);
            else if (!mouth) in.fail("syntax", key, "id, title, group, play, start, length, fade, pause, speaking, track, key, mouth or cue");
        }
        in.done();
    }
    auto demand = [&](bool condition, const char* path, const char* expected) {
        if (!condition) refuse("invalid_motion", a.id.empty() ? "motion" : a.id, path, "invalid", expected);
    };
    demand(!a.id.empty(), "id", "a name");
    if (a.group.empty()) a.group = a.id;
    double end = 0;
    for (const auto& l : a.lines) {
        demand(!l.keys.empty(), "track", "at least one key");
        end = std::max(end, l.keys.back().time);
    }
    if (!a.cues.empty()) end = std::max(end, a.cues.back().time);
    if (a.length == 0) a.length = end;
    demand(end <= a.length, "length", "no key after the end");
    demand(a.play == Play::hold || a.length > 0, "length", "more than 0");
    demand(a.play == Play::loop || a.pause_high == 0, "pause", "a pause between the runs of a loop");
    demand(a.play != Play::once || a.fade_in + a.fade_out <= a.length, "fade", "fades that fit the length");
    if (a.play == Play::loop)
        for (const auto& l : a.lines)
            demand(l.curve == Curve::step || l.keys.front().value == l.keys.back().value, l.axis.c_str(),
                   "a loop that ends where it began");
    return a;
}

Performer::Performer(std::shared_ptr<const Model> model, std::string_view setup, std::uint64_t seed)
    : model_(std::move(model)), random_(seed), pose_(model_) {
    for (const auto& axis : model_->axes) inputs_.push_back({axis.id, axis.minimum - axis.initial, axis.maximum - axis.initial});
    if (!setup.empty()) read(setup);
    held_.assign(inputs_.size(), 0);
    wanted_ = current_ = held_;
    settle();
}

std::optional<std::size_t> Performer::find(std::string_view id) const {
    auto it = std::ranges::find(inputs_, id, &Input::id);
    if (it == inputs_.end()) return {};
    return it - inputs_.begin();
}

std::size_t Performer::need(std::string_view id) const {
    if (auto found = find(id)) return *found;
    refuse("missing_reference", plain(id) ? std::string(id) : "input", "input", "missing", "an axis of the model or an input of the setup");
}

std::size_t Performer::action(std::string_view id) const {
    auto it = std::ranges::find(actions_, id, &Action::id);
    if (it == actions_.end()) refuse("missing_reference", plain(id) ? std::string(id) : "action", "action", "missing", "an added action");
    return it - actions_.begin();
}

void Performer::read(std::string_view setup) {
    if (setup.size() > Action::max_bytes) refuse("too_large", "setup", "file", std::to_string(setup.size()), "at most 1 MiB");
    Lines in(setup, "setup");
    if (!in.next() || in.word("morph2d_performer") != "morph2d_performer") in.fail("syntax", "invalid", "morph2d_performer 1");
    if (in.word("1") != "1") in.fail("unsupported_version", "invalid", "1");
    in.done();
    auto axis = [&] {
        auto id = in.id();
        auto found = find(id);
        if (!found) in.fail("missing_reference", id, "an axis of the model or an input above");
        return *found;
    };
    auto own = [&] {
        const auto at = axis();
        if (at >= model_->axes.size()) in.fail("invalid_axis", inputs_[at].id, "an axis of the model");
        return at;
    };
    while (in.next()) {
        const auto key = in.word("a keyword");
        if (key == "input") {
            auto id = in.id();
            if (find(id)) in.fail("duplicate_id", id, "a new name");
            if (inputs_.size() == 256) in.fail("too_many", key, "at most 256 axes and inputs");
            const double low = in.number(-1e6, 0), high = in.number(0, 1e6);
            inputs_.push_back({id, low, high});
        } else if (key == "drive") {
            const auto target = axis(), source = axis();
            if (target == source) in.fail("invalid_axis", inputs_[target].id, "another axis");
            if (drives_.size() == 256) in.fail("too_many", key, "at most 256 drives");
            drives_.push_back({target, source, in.number(-1e6, 1e6)});
        } else if (key == "follow") {
            const auto target = axis();
            if (std::ranges::find(follows_, target, &Follow::target) != follows_.end())
                in.fail("duplicate_id", inputs_[target].id, "one spring per axis");
            follows_.push_back({target, in.number(.01, 120), 0, 0});
        } else if (key == "lag") {
            const auto target = own();
            if (lags_.size() == 32) in.fail("too_many", key, "at most 32 lags");
            const double pull = in.number(0, 3600), brake = in.number(0, 60), gain = in.number(-1e6, 1e6);
            lags_.push_back({target, pull, brake, gain, {}, 0, 0});
        } else if (key == "from") {
            if (lags_.empty()) in.fail("syntax", key, "a lag above");
            const auto source = axis();
            lags_.back().from.emplace_back(source, in.number(-1e6, 1e6));
        } else if (key == "change") {
            change_ = in.number(0, 10);
        } else if (key == "box") {
            if (!box_.empty()) in.fail("duplicate_id", key, "one box");
            while (in.more()) box_.push_back(own());
        } else if (key == "shape") {
            if (box_.empty()) in.fail("syntax", key, "a box above");
            Shape shape{in.id(), own(), {}, {}};
            if (std::ranges::find(shapes_, shape.id, &Shape::id) != shapes_.end()) in.fail("duplicate_id", shape.id, "one shape");
            for (std::size_t i = 0; i < box_.size(); ++i) shape.low.push_back(in.number(-1e6, 1e6));
            for (std::size_t i = 0; i < box_.size(); ++i) shape.full.push_back(in.number(-1e6, 1e6));
            if (std::ranges::find(pictures_, shape.picture, &Picture::axis) == pictures_.end())
                pictures_.push_back({shape.picture, shapes_.empty() ? 1. : 0.});
            shapes_.push_back(std::move(shape));
        } else {
            in.fail("syntax", key, "input, drive, follow, lag, from, change, box or shape");
        }
        in.done();
    }
}

double Performer::chance() {
    random_ += 0x9E3779B97F4A7C15ull; // splitmix64
    auto z = random_;
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return static_cast<double>((z ^ (z >> 31)) >> 11) * 0x1p-53;
}

std::vector<std::string> Performer::add(Action action) {
    std::vector<std::string> missing;
    std::vector<std::ptrdiff_t> slots;
    for (const auto& line : action.lines) {
        const auto found = find(line.axis);
        if (!found) missing.push_back(line.axis);
        slots.push_back(found ? static_cast<std::ptrdiff_t>(*found) : -1);
    }
    auto it = std::ranges::find(actions_, action.id, &Action::id);
    if (it == actions_.end()) {
        if (actions_.size() == most_actions) refuse("too_many", action.id, "actions", "257", "at most 256 actions");
        actions_.emplace_back();
        slots_.emplace_back();
        it = actions_.end() - 1;
    }
    std::erase_if(layers_, [&](const Layer& layer) { return layer.id == action.id; });
    const auto at = static_cast<std::size_t>(it - actions_.begin());
    slots_[at] = std::move(slots);
    *it = std::move(action);
    if (it->start == Action::Start::always) begin(at, 1, 1);
    return missing;
}

void Performer::begin(std::size_t at, double strength, double speed) {
    const auto& a = actions_[at];
    if (a.play != Action::Play::once)
        for (auto& layer : layers_)
            if (layer.id == a.id && !layer.stopping) { // it is on already
                layer.wanted = strength;
                layer.speed = speed;
                return;
            }
    for (auto& layer : layers_)
        if (actions_[action(layer.id)].group == a.group) layer.stopping = true;
    if (layers_.size() >= 1024) layers_.erase(layers_.begin());
    Layer layer{a.id, strength, strength, speed, 0, a.fade_in > 0 ? 0. : 1., 0, false};
    // The first run of a loop with pauses comes after a pause, or every figure would blink at once.
    if (a.pause_high > 0) layer.wait = a.pause_high * chance();
    layers_.push_back(layer);
}

void Performer::play(std::string_view id, double strength, double speed) {
    if (!(strength >= 0 && strength <= 10)) refuse("invalid_number", "play", "strength", "invalid", "0..10");
    if (!(speed >= .01 && speed <= 100)) refuse("invalid_number", "play", "speed", "invalid", "0.01..100");
    const auto at = action(id);
    before_.erase(actions_[at].group); // chosen by hand, so speech does not take it back
    begin(at, strength, speed);
}

void Performer::stop(std::string_view name) {
    before_.erase(std::string(name));
    for (auto& layer : layers_)
        if (layer.id == name || actions_[action(layer.id)].group == name) layer.stopping = true;
}

void Performer::set(std::string_view input, double value) {
    const auto at = need(input);
    if (!std::isfinite(value)) refuse("invalid_number", inputs_[at].id, "value", "invalid", "a finite number");
    held_[at] = std::clamp(value, -1e6, 1e6);
}

void Performer::say(Speech speech) {
    if (speech.cues.size() > most_cues * 4 || !(speech.length >= 0 && speech.length <= longest))
        refuse("invalid_speech", "speech", "length", "invalid", "up to an hour");
    hush();
    speech_ = std::move(speech);
    spoken_ = 0;
    mark_ = question_ = 0;
    for (std::size_t i = 0; i < actions_.size(); ++i)
        if (actions_[i].start == Action::Start::speech) begin(i, 1, 1);
}

void Performer::hush() {
    if (speech_) end_speech();
}

void Performer::speech_time(double seconds) {
    if (speech_ && std::isfinite(seconds)) spoken_ = std::clamp(seconds, 0., speech_->length);
}

void Performer::end_speech() {
    speech_.reset();
    since_ = 0;
    for (auto& layer : layers_)
        if (actions_[action(layer.id)].start == Action::Start::speech) layer.stopping = true;
}

// Follows the speech: faces named in the text, questions, and what was there before once it is over.
void Performer::listen(double dt) {
    quiet_ = std::clamp(quiet_ + (speech_ ? dt : -dt) / .4, 0., 1.);
    if (!speech_) {
        if (before_.empty() || (since_ += dt) < afterwards) return;
        for (const auto& [group, id] : before_) {
            for (auto& layer : layers_)
                if (actions_[action(layer.id)].group == group) layer.stopping = true;
            if (!id.empty()) begin(action(id), 1, 1);
        }
        before_.clear();
        return;
    }
    spoken_ += dt;
    for (; mark_ < speech_->marks.size() && speech_->marks[mark_].time <= spoken_ + early; ++mark_) {
        auto it = std::ranges::find(actions_, speech_->marks[mark_].action, &Action::id);
        if (it == actions_.end()) continue; // a line may name a face this figure does not have
        if (it->play != Action::Play::once && !before_.contains(it->group)) {
            std::string old;
            for (const auto& layer : layers_)
                if (!layer.stopping && actions_[action(layer.id)].group == it->group) old = layer.id;
            before_[it->group] = old;
        }
        begin(it - actions_.begin(), 1, 1);
    }
    for (; question_ < speech_->questions.size() && speech_->questions[question_] <= spoken_ + asking; ++question_)
        for (std::size_t i = 0; i < actions_.size(); ++i)
            if (actions_[i].start == Action::Start::question) begin(i, 1, 1);
    if (spoken_ >= speech_->length) end_speech();
}

// Adds up where every axis is heading.
void Performer::aim() {
    wanted_ = held_;
    const std::vector<Cue>* cues = nullptr;
    double when = 0, loud = 1;
    for (const auto& layer : layers_) {
        const auto at = action(layer.id);
        const auto& a = actions_[at];
        const double share = ease(layer.weight) * std::lerp(1., a.speaking, ease(quiet_));
        for (std::size_t i = 0; i < a.lines.size(); ++i) {
            if (slots_[at][i] < 0) continue;
            const auto& line = a.lines[i];
            const double value = sample(line, layer.time, a.play == Action::Play::loop && a.pause_high == 0);
            wanted_[slots_[at][i]] += line.curve == Action::Curve::step ? value
                : value * share * (line.fixed ? 1 : layer.strength);
        }
        if (!a.cues.empty() && !layer.stopping) {
            cues = &a.cues;
            when = layer.time;
            loud = std::min(1., layer.strength);
        }
    }
    for (const auto& drive : drives_) wanted_[drive.target] += drive.gain * current_[drive.source];
    if (speech_) {
        cues = &speech_->cues;
        when = spoken_ + lead;
        loud = 1;
    }
    if (shapes_.empty()) return;
    const Shape* shape = &shapes_.front();
    double amount = 0;
    if (cues) {
        auto it = std::ranges::upper_bound(*cues, when, {}, &Cue::time);
        if (it != cues->begin()) {
            const auto& cue = *(it - 1);
            auto found = std::ranges::find(shapes_, cue.shape, &Shape::id);
            if (found != shapes_.end()) {
                shape = &*found;
                amount = cue.amount * loud;
            }
        }
    }
    for (std::size_t i = 0; i < box_.size(); ++i) wanted_[box_[i]] += std::lerp(shape->low[i], shape->full[i], amount);
    for (auto& picture : pictures_) wanted_[picture.axis] = picture.axis == shape->picture ? 1 : 0;
}

void Performer::step(double dt) {
    listen(dt);
    for (auto& layer : layers_) {
        const auto& a = actions_[action(layer.id)];
        const double pace = dt * layer.speed;
        layer.strength += (layer.wanted - layer.strength) * (1 - std::exp(-8 * dt));
        if (layer.wait > 0) {
            layer.wait -= pace;
        } else if (a.play == Action::Play::loop) {
            layer.time += pace;
            if (layer.time >= a.length) {
                layer.time = a.pause_high > 0 ? 0 : std::fmod(layer.time, a.length);
                if (a.pause_high > 0) layer.wait = std::lerp(a.pause_low, a.pause_high, chance());
            }
        } else {
            layer.time = std::min(a.length, layer.time + pace);
        }
        // Fades run at the pace of the action too, so a quick nod also starts quickly.
        if (a.play == Action::Play::once && layer.time >= a.length - a.fade_out - 1e-9) layer.stopping = true;
        const double fade = layer.stopping ? -a.fade_out : a.fade_in;
        layer.weight = fade == 0 ? (layer.stopping ? 0. : 1.) : std::clamp(layer.weight + pace / fade, 0., 1.);
    }
    std::erase_if(layers_, [](const Layer& layer) { return layer.stopping && layer.weight <= 0; });
    aim();
    for (auto& picture : pictures_) {
        const double way = change_ > 0 ? dt / change_ : 1;
        picture.level = std::clamp(picture.level + (wanted_[picture.axis] > .5 ? way : -way), 0., 1.);
    }
    for (std::size_t i = 0; i < inputs_.size(); ++i) wanted_[i] = std::clamp(wanted_[i], inputs_[i].low, inputs_[i].high);
    current_ = wanted_;
    for (auto& follow : follows_) { // critically damped, solved for the step
        const double w = follow.rate, d = follow.position - wanted_[follow.target], q = (follow.speed + w * d) * dt,
                     decay = std::exp(-w * dt);
        follow.position = wanted_[follow.target] + (d + q) * decay;
        follow.speed = (follow.speed - w * q) * decay;
        current_[follow.target] = follow.position;
    }
    for (auto& lag : lags_) {
        double goal = 0;
        for (auto [source, gain] : lag.from) goal += gain * current_[source];
        lag.speed += ((goal - lag.position) * lag.pull - lag.speed * lag.brake) * dt;
        lag.position += lag.speed * dt;
        current_[lag.target] += inputs_[lag.target].high * std::tanh((lag.position - goal) * lag.gain);
    }
    time_ += dt;
}

void Performer::show() {
    // The picture on its way out keeps its full strength until the next one covers it.
    for (const auto& picture : pictures_)
        current_[picture.axis] = std::min(1., picture.level / .42) - model_->axes[picture.axis].initial;
    for (std::size_t i = 0; i < model_->axes.size(); ++i)
        pose_.set(model_->axes[i].id, model_->axes[i].initial + current_[i]);
}

void Performer::advance(double seconds) {
    if (!(seconds >= 0 && seconds <= longest)) refuse("invalid_number", "performer", "seconds", "invalid", "0..3600");
    const int count = std::max(1, static_cast<int>(std::ceil(seconds / tick - 1e-9)));
    if (seconds > 0)
        for (int i = 0; i < count; ++i) step(seconds / count);
    show();
}

void Performer::settle() {
    for (auto& layer : layers_) {
        layer.strength = layer.wanted;
        layer.weight = layer.stopping ? 0 : 1;
    }
    std::erase_if(layers_, [](const Layer& layer) { return layer.stopping; });
    // Drives read what they follow, so a chain of them needs a few rounds.
    for (int round = 0; round < 8; ++round) {
        aim();
        for (std::size_t i = 0; i < inputs_.size(); ++i) current_[i] = std::clamp(wanted_[i], inputs_[i].low, inputs_[i].high);
    }
    for (auto& picture : pictures_) picture.level = wanted_[picture.axis] > .5 ? 1 : 0;
    for (auto& follow : follows_) follow.position = current_[follow.target], follow.speed = 0;
    for (auto& lag : lags_) {
        lag.position = lag.speed = 0;
        for (auto [source, gain] : lag.from) lag.position += gain * current_[source];
    }
    show();
}

std::vector<std::string> Performer::playing() const {
    std::vector<std::string> result;
    for (const auto& layer : layers_)
        if (!layer.stopping) result.push_back(layer.id);
    return result;
}

} // namespace morph2d
