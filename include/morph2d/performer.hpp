#pragma once

#include "motion.hpp"
#include "speech.hpp"

#include <map>

namespace morph2d {

// One motion file: values added to the rest values of a model's axes.
struct Action {
    static constexpr std::size_t max_bytes = 1024 * 1024;
    enum class Play { once, loop, hold };
    enum class Start { manual, always, speech, question };
    enum class Curve { smooth, spline, linear, step };
    struct Line {
        std::string axis;
        Curve curve = Curve::smooth;
        bool fixed = false; // the strength an action is played with leaves it alone
        std::vector<Keyframe> keys;
    };

    std::string id, group;
    Play play = Play::once;
    Start start = Start::manual;
    double length = 0, fade_in = 0, fade_out = 0;
    double pause_low = 0, pause_high = 0; // a loop waits this long between two runs
    double speaking = 1;                  // share left while the figure speaks
    std::map<std::string, std::string> titles; // language to a name for people
    std::vector<Line> lines;
    std::vector<Cue> cues;

    static Action load(std::string_view bytes);
};

// Plays actions, speech and host inputs on one model. Actions of one group replace each other, groups add up.
// The same calls in the same order give the same poses.
class Performer {
public:
    // A setup names what the model cannot say itself: inputs without an axis, axes that follow others,
    // springs, and the mouth shapes. Without one, actions move the axes directly.
    explicit Performer(std::shared_ptr<const Model> model, std::string_view setup = {}, std::uint64_t seed = 1);

    // Takes an action in, instead of one with the same id. Returns the axes it names and this model lacks.
    std::vector<std::string> add(Action action);
    void play(std::string_view id, double strength = 1, double speed = 1);
    void stop(std::string_view name); // an action or a group
    // A lasting offset on an axis or input, on top of the actions.
    void set(std::string_view input, double value);
    void say(Speech speech);
    void hush();
    bool speaking() const { return speech_.has_value(); }
    double speech_time() const { return speech_ ? spoken_ : 0; }
    void speech_time(double seconds); // keep to a recording that plays
    void advance(double seconds);
    void settle(); // put every spring where it is heading
    double time() const { return time_; }
    const Instance& pose() const { return pose_; }
    const std::vector<Action>& actions() const { return actions_; }
    std::vector<std::string> playing() const;

private:
    struct Input { std::string id; double low, high; };
    struct Drive { std::size_t target, source; double gain; };
    struct Follow { std::size_t target; double rate, position, speed; };
    struct Lag {
        std::size_t target;
        double pull, brake, gain;
        std::vector<std::pair<std::size_t, double>> from;
        double position, speed;
    };
    struct Shape { std::string id; std::size_t picture; std::vector<double> low, full; };
    struct Picture { std::size_t axis; double level; };
    struct Layer {
        std::string id;
        double strength, wanted, speed, time, weight, wait;
        bool stopping;
    };

    std::shared_ptr<const Model> model_;
    std::vector<Input> inputs_; // the model's axes, then the inputs of the setup
    std::vector<Drive> drives_;
    std::vector<Follow> follows_;
    std::vector<Lag> lags_;
    std::vector<std::size_t> box_; // axes a mouth shape sets
    std::vector<Shape> shapes_;
    std::vector<Picture> pictures_;
    double change_ = .075; // seconds one mouth picture takes to give way to another
    std::vector<Action> actions_;
    std::vector<std::vector<std::ptrdiff_t>> slots_; // input per line of each action, -1 for none
    std::vector<Layer> layers_;
    std::vector<double> held_, wanted_, current_;
    std::optional<Speech> speech_;
    std::size_t mark_ = 0, question_ = 0;
    std::map<std::string, std::string> before_; // group to the action a mark replaced, "" for none
    double spoken_ = 0, quiet_ = 0, since_ = 0;
    std::uint64_t random_;
    Instance pose_;
    double time_ = 0;

    std::optional<std::size_t> find(std::string_view id) const;
    std::size_t need(std::string_view id) const;
    void read(std::string_view setup);
    double chance();
    std::size_t action(std::string_view id) const;
    void begin(std::size_t action, double strength, double speed);
    void listen(double dt);
    void end_speech();
    void step(double dt);
    void aim();
    void show();
};

} // namespace morph2d
