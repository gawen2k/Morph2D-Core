#pragma once

#include <algorithm>
#include <cmath>
#include <numbers>
#include <string>
#include <utility>
#include <vector>

namespace demo {
using Inputs = std::vector<std::pair<std::string,double>>;

// South is 0, west is 90. Both feet move against the projected root while planted.
inline Inputs run(double heading, double aim, double phase, double attack, double armor) {
    phase -= std::floor(phase);
    heading = std::remainder(heading, 360.);
    double turn = std::clamp(std::remainder(aim-heading,360.), -60., 60.);
    double angle = heading*std::numbers::pi/180.;
    double lift = std::pow(std::sin(2*std::numbers::pi*phase),2);
    Inputs values{{"heading",heading}, {"aim",heading+turn}, {"attack",attack},
                  {"armor",armor}, {"bounce",lift}};
    for (int i=0; i<2; ++i) {
        double t = std::fmod(phase + .5*i, 1.);
        double swing = std::max(0., (t-.375)/.625);
        double stride = 24*(.1875 - t + swing*swing*(3-2*swing));
        std::string side = i ? "l" : "r";
        values.emplace_back(side+"x", -stride*std::sin(angle));
        values.emplace_back(side+"y", .5*stride*std::cos(angle)-8*std::sin(std::numbers::pi*swing));
    }
    return values;
}

inline Inputs dialogue(double t) {
    double blink = std::clamp(1-std::abs(t-.5)*8,0.,1.);
    double mouth = t >= .25 && t < 1.75 ? std::pow(std::sin(4*std::numbers::pi*t),2) : 0;
    return {{"blink",blink},{"mouth",mouth},{"smile",t>=1 && t<1.875 ? 1. : 0.},
            {"breath",.5-.5*std::cos(t*std::numbers::pi)}};
}
} // namespace demo
