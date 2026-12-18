#pragma once

#include "model.hpp"

namespace morph2d {

struct Keyframe {
    double time, value;
};

struct Track {
    std::string axis;
    std::vector<Keyframe> keys;
    bool smooth = true;
};

struct Clip {
    std::vector<Track> tracks;
    double start = 0;
    bool loop = false;
    double fade_in = 0, fade_out = 0;
};

struct Spring {
    std::string axis;
    double rate; // critically damped angular frequency, radians per second
};

class Motion {
public:
    Motion(std::shared_ptr<const Model> model, std::vector<Clip> layers,
           std::vector<Spring> springs = {});
    void advance(double seconds);
    void seek(double seconds);
    void pause(bool paused) { paused_ = paused; }
    void stop();
    void override_value(std::string_view axis, std::optional<double> value);
    double time() const { return time_; }
    const Instance& pose() const { return pose_; }

private:
    struct State { double position, speed; };
    std::shared_ptr<const Model> model_;
    std::vector<Clip> layers_;
    std::vector<Spring> springs_;
    std::vector<State> states_;
    std::vector<std::optional<double>> overrides_;
    Instance pose_;
    double time_ = 0;
    std::int64_t tick_ = 0;
    bool paused_ = false;
    void sample(double time);
    void update(double time);
};

} // namespace morph2d
