#pragma once

#include "model.hpp"

namespace morph2d {

// Normalized lateral deflection of two connected sections. Advance at 120 Hz.
// The rest shape already includes static sag. Gravity resists angular deflection.
struct Material {
    double mass = 1, stiffness = 100, damping = .6, drag = 1;
    double gravity = 10, bend = .5, friction = .2;
};
struct Stop {
    double low = -1, high = 1;
};
struct Chain {
    struct Section { double x = 0, velocity = 0; };
    Section middle, tip;
    void step(Material material, double wind, double root_acceleration,
              Stop middle_limit = {}, Stop tip_limit = {});
};

} // namespace morph2d
