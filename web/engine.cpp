// Plays one character in a page. JavaScript unzips the file, passes the texts in and draws what `frame` lists.
#include "morph2d/performer.hpp"

#include <cmath>
#include <cstdint>
#include <emscripten/emscripten.h>
#include <iomanip>
#include <sstream>

namespace {
using namespace morph2d;

struct Quoted { std::string_view text; };
// A part to draw: its texture and opacity, then the same for the part whose alpha clips it, -1 for none.
struct Command { float part, texture, opacity, mask, mask_texture, mask_opacity; };

std::shared_ptr<const Model> model;
std::unique_ptr<Performer> figure;
std::vector<float> positions, uv;
std::vector<std::uint32_t> triangles;
std::vector<Command> commands;
std::string text;

std::ostream& operator<<(std::ostream& out, Quoted q) {
    out << '"';
    for (const char c : q.text) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else if (static_cast<unsigned char>(c) < 0x20)
            out << "\\u" << std::hex << std::setw(4) << std::setfill('0') << static_cast<int>(c) << std::dec;
        else out << c;
    }
    return out << '"';
}

template <class T> std::ostream& list(std::ostream& out, const std::vector<T>& values, auto write) {
    out << '[';
    for (std::size_t i = 0; i < values.size(); ++i) {
        if (i) out << ',';
        write(values[i]);
    }
    return out << ']';
}

// Runs a call and leaves its answer, or what went wrong, as JSON.
const char* answer(auto call) {
    std::ostringstream out;
    out << std::setprecision(9);
    try {
        call(out);
    } catch (const Diagnostic& d) {
        out.str("");
        out << R"({"error":{"code":)" << Quoted{d.code} << R"(,"target":)" << Quoted{d.target} << R"(,"path":)"
            << Quoted{d.path} << R"(,"actual":)" << Quoted{d.actual} << R"(,"expected":)" << Quoted{d.expected} << "}}";
    } catch (...) {
        out.str("");
        out << R"({"error":{"code":"memory","target":"","path":"","actual":"","expected":""}})";
    }
    text = std::move(out).str();
    return text.c_str();
}

Performer& actor() {
    if (!figure) throw Diagnostic{"closed", "figure", "", "", "a character"};
    return *figure;
}

template <class T> void place(std::ostream& out, std::string_view name, const std::vector<T>& values) {
    out << ',' << Quoted{name} << ":[" << reinterpret_cast<std::uintptr_t>(values.data()) << ',' << values.size() << ']';
}
} // namespace

extern "C" {
EMSCRIPTEN_KEEPALIVE const char* m2d_open(const char* bytes, std::size_t size, const char* setup, std::size_t setup_size,
                                      double seed) {
    return answer([&](std::ostream& out) {
        auto next = Model::load({bytes, size});
        auto performer = std::make_unique<Performer>(next, std::string_view{setup, setup_size},
                                                     static_cast<std::uint64_t>(seed));
        model = std::move(next);
        figure = std::move(performer);
        uv.clear();
        triangles.clear();
        commands.assign(model->parts.size(), {});
        out << R"({"width":)" << model->width << R"(,"height":)" << model->height << R"(,"axes":)";
        list(out, model->axes, [&](const Axis& a) {
            out << '[' << Quoted{a.id} << ',' << a.minimum << ',' << a.initial << ',' << a.maximum << ']';
        });
        out << R"(,"textures":)";
        list(out, model->textures, [&](const Texture& t) { out << Quoted{t.id}; });
        // Every part takes its run of triangles from one shared buffer.
        out << R"(,"parts":)";
        list(out, model->parts, [&](const Part& p) {
            const auto first = static_cast<std::uint32_t>(uv.size() / 2);
            out << '[' << triangles.size() << ',' << p.triangles.size() * 3 << ']';
            for (const auto& q : p.uv) uv.insert(uv.end(), {static_cast<float>(q.x), static_cast<float>(q.y)});
            for (const auto& t : p.triangles)
                for (const int corner : t) triangles.push_back(first + static_cast<std::uint32_t>(corner));
        });
        positions.assign(uv.size(), 0);
        place(out, "uv", uv);
        place(out, "triangles", triangles);
        place(out, "positions", positions);
        place(out, "commands", commands);
        out << '}';
    });
}

EMSCRIPTEN_KEEPALIVE const char* m2d_add(const char* bytes, std::size_t size) {
    return answer([&](std::ostream& out) {
        auto action = Action::load({bytes, size});
        static constexpr const char* starts[] = {"manual", "always", "speech", "question"};
        static constexpr const char* plays[] = {"once", "loop", "hold"};
        out << R"({"id":)" << Quoted{action.id} << R"(,"group":)" << Quoted{action.group} << R"(,"play":")"
            << plays[static_cast<int>(action.play)] << R"(","start":")" << starts[static_cast<int>(action.start)]
            << R"(","titles":{)";
        bool first = true;
        for (const auto& [language, title] : action.titles) {
            out << (first ? "" : ",") << Quoted{language} << ':' << Quoted{title};
            first = false;
        }
        out << R"(},"missing":)";
        list(out, actor().add(std::move(action)), [&](const std::string& axis) { out << Quoted{axis}; });
        out << '}';
    });
}

EMSCRIPTEN_KEEPALIVE const char* m2d_play(const char* id, double strength, double speed) {
    return answer([&](std::ostream& out) { actor().play(id, strength, speed); out << "{}"; });
}
EMSCRIPTEN_KEEPALIVE const char* m2d_stop(const char* name) {
    return answer([&](std::ostream& out) { actor().stop(name); out << "{}"; });
}
EMSCRIPTEN_KEEPALIVE const char* m2d_set(const char* input, double value) {
    return answer([&](std::ostream& out) { actor().set(input, value); out << "{}"; });
}
EMSCRIPTEN_KEEPALIVE const char* m2d_settle() {
    return answer([&](std::ostream& out) { actor().settle(); out << "{}"; });
}

// Speaks a line. With seconds above zero it lasts as long as the recording that goes with it.
EMSCRIPTEN_KEEPALIVE const char* m2d_say(const char* line, std::size_t size, double seconds) {
    return answer([&](std::ostream& out) {
        auto speech = speak({line, size});
        if (seconds > 0) speech.stretch(seconds);
        out << R"({"text":)" << Quoted{speech.text} << R"(,"length":)" << speech.length << R"(,"starts":)";
        list(out, speech.starts, [&](double t) { out << t; });
        out << '}';
        actor().say(std::move(speech));
    });
}
EMSCRIPTEN_KEEPALIVE void m2d_hush() { if (figure) figure->hush(); }
EMSCRIPTEN_KEEPALIVE int m2d_speaking() { return figure && figure->speaking(); }
EMSCRIPTEN_KEEPALIVE double m2d_speech_time() { return figure ? figure->speech_time() : 0; }
EMSCRIPTEN_KEEPALIVE void m2d_keep_to(double seconds) { if (figure && figure->speaking()) figure->speech_time(seconds); }

EMSCRIPTEN_KEEPALIVE const char* m2d_state() {
    return answer([&](std::ostream& out) {
        out << R"({"time":)" << actor().time() << R"(,"playing":)";
        list(out, actor().playing(), [&](const std::string& id) { out << Quoted{id}; });
        out << R"(,"axes":)";
        list(out, model->axes, [&](const Axis& a) { out << actor().pose().value(a.id); });
        out << '}';
    });
}

// Moves on and leaves positions and commands ready. Returns how many commands there are, below zero after a failure.
EMSCRIPTEN_KEEPALIVE int m2d_frame(double seconds) {
    if (!figure) return -1;
    try {
        figure->advance(seconds);
        const auto& pose = figure->pose();
        std::size_t at = 0, count = 0;
        for (const auto& part : pose.evaluate())
            for (const auto& p : part) {
                positions[at++] = static_cast<float>(p.x);
                positions[at++] = static_cast<float>(p.y);
            }
        for (const auto& draw : pose.draw_order()) {
            if (draw.opacity <= 0) continue;
            const int mask = model->parts[draw.part].mask;
            auto& c = commands[count++];
            c = {static_cast<float>(draw.part), static_cast<float>(draw.texture), static_cast<float>(draw.opacity), -1, 0, 0};
            if (mask < 0) continue;
            const auto shape = pose.appearance(static_cast<std::size_t>(mask));
            c.mask = static_cast<float>(mask);
            c.mask_texture = static_cast<float>(shape.texture);
            c.mask_opacity = static_cast<float>(shape.opacity);
        }
        return static_cast<int>(count);
    } catch (...) {
        return -1;
    }
}
}
