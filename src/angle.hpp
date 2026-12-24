#pragma once

#include <cmath>

namespace morph2d {

// Shorter way in degrees between the angles of two keys in a two-axis deformer. Loading checks that
// these ways agree around every cell and evaluation follows the same ones, so both must use this.
// Half a turn goes the way it is written: +180 or -180. Decimal angles can miss it by a rounding
// error and the remainder would then pick a side at random, so such differences are rounded first.
inline double shorter_way(double from, double to) {
    const double way = std::remainder(to - from, 360.);
    return std::abs(std::abs(way) - 180) < 1e-9 ? std::remainder(std::round(to - from), 360.) : way;
}

} // namespace morph2d
