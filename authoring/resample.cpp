#include "bridge.hpp"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <utility>
#include <vector>

namespace {
constexpr double kPi = 3.14159265358979323846;

double lanczos(double t) {
    t = std::abs(t);
    if (t < 1e-6) return 1;
    if (t >= 3) return 0;
    t *= kPi;
    return 3 * std::sin(t) * std::sin(t / 3) / (t * t);
}

using Weights = std::vector<std::vector<std::pair<int, double>>>;

// The input pixels behind every output pixel of one direction. Input pixel i covers
// [offset + i * scale, offset + (i + 1) * scale] of the output. Outside the input is nothing.
Weights weights(int in, int out, double scale, double offset) {
    const double narrow = std::min(1., scale), reach = 3 / narrow;
    Weights result(out);
    for (int k = 0; k < out; ++k) {
        double center = (k + .5 - offset) / scale - .5, sum = 0;
        for (int i = int(std::ceil(center - reach)); i <= center + reach; ++i) {
            double w = lanczos((i - center) * narrow);
            sum += w;
            if (w && i >= 0 && i < in) result[k].emplace_back(i, w);
        }
        for (auto& [i, w] : result[k]) w /= sum;
    }
    return result;
}
} // namespace

// Draw a picture at a scale and a place that need not fall on whole pixels, in premultiplied colour.
extern "C" int morph2d_resample(const LayeredBuffer* in, double scale, double left, double top, int width, int height,
                                std::uint8_t* out) noexcept {
    if (!in || !in->data || !out || in->width < 1 || in->height < 1 || in->width > 8192 || in->height > 8192
        || in->size != std::size_t(in->width) * in->height * 4 || width < 1 || height < 1 || width > 8192
        || height > 8192 || !(scale >= 1. / 64 && scale <= 64) || !std::isfinite(left) || !std::isfinite(top)
        || std::abs(left) > 1e6 || std::abs(top) > 1e6) return -1;
    try {
        const auto across = weights(in->width, width, scale, left), down = weights(in->height, height, scale, top);
        std::vector<float> mid(std::size_t(width) * in->height * 4);
        for (int y = 0; y < in->height; ++y) {
            const auto* row = in->data + std::size_t(y) * in->width * 4;
            for (int x = 0; x < width; ++x) {
                double sum[4]{};
                for (auto [i, w] : across[x]) {
                    const auto* p = row + 4 * i;
                    for (int c = 0; c < 3; ++c) sum[c] += w * p[c] * p[3] / 255;
                    sum[3] += w * p[3];
                }
                for (int c = 0; c < 4; ++c) mid[4 * (std::size_t(y) * width + x) + c] = float(sum[c]);
            }
        }
        for (int y = 0; y < height; ++y) {
            for (int x = 0; x < width; ++x) {
                double sum[4]{};
                for (auto [j, w] : down[y])
                    for (int c = 0; c < 4; ++c) sum[c] += w * mid[4 * (std::size_t(j) * width + x) + c];
                auto* p = out + 4 * (std::size_t(y) * width + x);
                p[3] = std::uint8_t(std::lround(std::clamp(sum[3], 0., 255.)));
                // The filter overshoots colour and alpha alike, so divide by the alpha it gave.
                for (int c = 0; c < 3; ++c)
                    p[c] = p[3] ? std::uint8_t(std::lround(std::clamp(sum[c] * 255 / sum[3], 0., 255.))) : 0;
            }
        }
        return 0;
    } catch (...) {
        return -1;
    }
}

// Undo the row filters of inflated PNG data: every row is one filter byte and stride bytes.
extern "C" int morph2d_unfilter(const std::uint8_t* raw, std::size_t size, int stride, int pixel, std::uint8_t* out) noexcept {
    if (!raw || !out || stride < 1 || pixel < 1 || pixel > 4 || size % (std::size_t(stride) + 1)) return -1;
    const std::uint8_t* above = nullptr;
    for (std::size_t row = 0; row < size / (std::size_t(stride) + 1); ++row, above = out, out += stride) {
        const int filter = *raw++;
        if (filter > 4) return -1;
        for (int i = 0; i < stride; ++i) {
            const int left = i >= pixel ? out[i - pixel] : 0, up = above ? above[i] : 0;
            const int corner = above && i >= pixel ? above[i - pixel] : 0;
            int guess = 0;
            if (filter == 1) guess = left;
            else if (filter == 2) guess = up;
            else if (filter == 3) guess = (left + up) / 2;
            else if (filter == 4) {
                const int a = std::abs(up - corner), b = std::abs(left - corner), c = std::abs(left + up - 2 * corner);
                guess = a <= b && a <= c ? left : b <= c ? up : corner;
            }
            out[i] = std::uint8_t(*raw++ + guess);
        }
    }
    return 0;
}
