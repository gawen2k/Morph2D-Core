#pragma once

#include "morph2d/model.hpp"

namespace morph2d {
// Headless sample and authoring bridge use the same JSON header and RGBA payload.
struct Frame {
    std::string header;
    std::vector<Color> pixels;
};
struct Input {
    std::string_view id;
    double value;
};
using Painter = std::function<std::vector<Color>(const Instance&)>;
Frame preview(std::string_view bytes, const std::vector<Input>& inputs, const Painter& paint = {});
} // namespace morph2d
