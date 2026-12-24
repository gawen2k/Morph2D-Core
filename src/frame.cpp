#include "frame.hpp"

#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>

namespace morph2d {
namespace {
void diagnostic(std::ostream& out, const Diagnostic& d) {
    // JSON strings must also tolerate control bytes in caller-supplied IDs.
    auto quote = [&](const std::string& text) {
        out << '"';
        for (unsigned char c : text) {
            if (c < 32 || c >= 127 || c == '"' || c == '\\')
                out << "\\u00" << std::hex << std::setw(2) << std::setfill('0') << int(c) << std::dec;
            else out << c;
        }
        out << '"';
    };
    out << R"({"code":)";
    quote(d.code);
    out << R"(,"target":)";
    quote(d.target);
    out << R"(,"path":)";
    quote(d.path);
    out << R"(,"actual":)";
    quote(d.actual);
    out << R"(,"expected":)";
    quote(d.expected);
    out << '}';
}
} // namespace

Frame preview(std::string_view bytes, const std::vector<Input>& inputs, const Painter& paint) {
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << std::setprecision(std::numeric_limits<double>::max_digits10);
    try {
        auto model = Model::load(bytes);
        Instance player(model);
        std::vector<Diagnostic> warnings;
        for (auto input : inputs)
            if (auto warning = player.set(input.id, input.value)) warnings.push_back(*warning);
        auto pixels = paint ? paint(player) : player.render();
        auto pose = player.evaluate();
        out << R"({"width":)" << model->width << R"(,"height":)" << model->height
            << R"(,"value":)" << player.value() << R"(,"parts":[)";
        bool first = true;
        for (auto draw : player.draw_order()) {
            auto i = draw.part;
            if (!first) out << ',';
            first = false;
            out << R"({"id":)" << std::quoted(model->parts[i].id);
            if (model->version >= 2)
                out << R"(,"texture":)" << std::quoted(model->textures[draw.texture].id);
            if (model->version >= 3) out << R"(,"opacity":)" << draw.opacity;
            out << R"(,"vertices":[)";
            for (std::size_t j = 0; j < pose[i].size(); ++j) {
                if (j) out << ',';
                out << '[' << pose[i][j].x << ',' << pose[i][j].y << ']';
            }
            out << "]}";
        }
        out << ']';
        if (model->version >= 2) {
            out << R"(,"parameters":{)";
            for (std::size_t i = 0; i < model->axes.size(); ++i) {
                if (i) out << ',';
                const auto& id = model->axes[i].id;
                out << std::quoted(id) << ':' << player.value(id);
            }
            out << '}';
        }
        if (!warnings.empty()) {
            out << R"(,"warning":)";
            diagnostic(out, warnings.front());
            if (warnings.size() > 1) {
                out << R"(,"warnings":[)";
                for (std::size_t i = 0; i < warnings.size(); ++i) {
                    if (i) out << ',';
                    diagnostic(out, warnings[i]);
                }
                out << ']';
            }
        }
        out << '}';
        return {out.str(), std::move(pixels)};
    } catch (const Diagnostic& d) {
        out << R"({"error":)";
        diagnostic(out, d);
        out << '}';
        return {out.str(), {}};
    }
}
} // namespace morph2d
