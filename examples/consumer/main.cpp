#include <morph2d/motion.hpp>

#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    std::error_code error;
    if (std::filesystem::equivalent(argv[1], argv[2], error)) return 2;
    std::ifstream file(argv[1], std::ios::binary | std::ios::ate);
    auto size = file.tellg();
    if (size < 0 || size > std::streamoff(morph2d::Model::max_bytes)) return 2;
    std::string bytes(size, '\0');
    if (!file.seekg(0).read(bytes.data(), size)) return 2;
    try {
        auto model = morph2d::Model::load(bytes);
        morph2d::Clip clip{{{"bend", {{0,0},{.5,1},{1,0}}}},0,true};
        morph2d::Motion player(model, {clip}, {{"bend",12}});
        player.override_value("tilt", 15);
        player.advance(.5);
        auto pixels = player.pose().render();
        std::ofstream out(argv[2], std::ios::binary);
        out.write(reinterpret_cast<const char*>(pixels.data()), pixels.size()*4);
        out.close();
        return out ? 0 : 1;
    } catch (const morph2d::Diagnostic& d) {
        std::cerr << d.code << " " << d.target << " " << d.path << '\n';
        return 1;
    }
}
