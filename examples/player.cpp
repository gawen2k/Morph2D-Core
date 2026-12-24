#include "frame.hpp"

#include <charconv>
#include <filesystem>
#include <fstream>
#include <iostream>

int main(int argc, char** argv) {
    if (argc < 5 || argc % 2 == 0) {
        std::cerr << "usage: morph2d_player MODEL PARAMETER VALUE [PARAMETER VALUE ...] OUTPUT.rgba\n";
        return 2;
    }
    std::vector<morph2d::Input> inputs;
    for (int i = 2; i < argc - 1; i += 2) {
        double value;
        std::string_view input(argv[i+1]);
        auto end = input.data() + input.size();
        auto [p, ec] = std::from_chars(input.data(), end, value);
        if (ec != std::errc{} || p != end) {
            std::cerr << "invalid parameter value\n";
            return 2;
        }
        inputs.push_back({argv[i], value});
    }
    std::ifstream file(argv[1], std::ios::binary | std::ios::ate);
    auto length = file.tellg();
    if (length < 0 || length > std::streamoff(morph2d::Model::max_bytes)) {
        std::cerr << "unreadable model or size exceeds " << morph2d::Model::max_bytes / (1024 * 1024) << " MiB\n";
        return 2;
    }
    std::string bytes(length, '\0');
    if (!file.seekg(0).read(bytes.data(), length)) return 2;
    auto frame = morph2d::preview(bytes, inputs);
    std::cout << frame.header << '\n';
    if (frame.pixels.empty()) return 1;
    std::error_code error;
    if (std::filesystem::equivalent(argv[1], argv[argc-1], error)) {
        std::cerr << "refusing to overwrite input model\n";
        return 2;
    }
    std::ofstream output(argv[argc-1], std::ios::binary);
    static_assert(sizeof(morph2d::Color) == 4);
    output.write(reinterpret_cast<const char*>(frame.pixels.data()), frame.pixels.size() * 4);
    output.close();
    if (!output) {
        std::cerr << "cannot write RGBA output\n";
        return 2;
    }
}
