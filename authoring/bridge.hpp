#pragma once

#include <cstddef>
#include <cstdint>

// The callback borrows both buffers until it returns. No allocator crosses the ABI.
using Receive = void (*)(const char*, const void*, std::size_t);

// A straight RGBA8 picture owned by the caller.
struct LayeredBuffer {
    const std::uint8_t* data;
    std::size_t size;
    int width;
    int height;
};
