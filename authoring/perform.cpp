#include "bridge.hpp"
#include "morph2d/performer.hpp"

#include <charconv>
#include <cmath>
#include <iomanip>
#include <sstream>

namespace {
using namespace morph2d;

struct Quoted { std::string_view text; };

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

[[noreturn]] void refuse(std::string line) {
    throw Diagnostic{"syntax", "script", "line", std::move(line), "play, stop, set, say, hush, settle or advance with their values"};
}

void write(std::ostream& out, const Speech& speech) {
    out << R"({"text":)" << Quoted{speech.text} << R"(,"length":)" << speech.length << R"(,"cues":[)";
    for (std::size_t i = 0; i < speech.cues.size(); ++i)
        out << (i ? "," : "") << '[' << speech.cues[i].time << ',' << Quoted{speech.cues[i].shape} << ','
            << speech.cues[i].amount << ']';
    out << R"(],"marks":[)";
    for (std::size_t i = 0; i < speech.marks.size(); ++i)
        out << (i ? "," : "") << '[' << speech.marks[i].time << ',' << Quoted{speech.marks[i].action} << ']';
    for (auto [name, times] : {std::pair{"starts", &speech.starts}, std::pair{"questions", &speech.questions}}) {
        out << R"(],")" << name << R"(":[)";
        for (std::size_t i = 0; i < times->size(); ++i) out << (i ? "," : "") << (*times)[i];
    }
    out << "]}";
}
} // namespace

// Plays a script of one command per line and records the axis values after every advance:
//   play ID [STRENGTH [SPEED]] | stop NAME | set INPUT VALUE | say TEXT | hush | settle | advance SECONDS [TIMES]
extern "C" int morph2d_perform(const char* model, std::size_t model_size, const char* setup, std::size_t setup_size,
                               const char* const* motions, const std::size_t* sizes, std::size_t count,
                               const char* script, std::size_t script_size, std::uint64_t seed,
                               Receive receive) noexcept {
    if (!model || !setup || !script || !receive || (count && (!motions || !sizes))) return -1;
    std::ostringstream out;
    out << std::setprecision(8);
    try {
        const auto loaded = Model::load({model, model_size});
        Performer performer(loaded, {setup, setup_size}, seed);
        out << R"({"axes":[)";
        for (std::size_t i = 0; i < loaded->axes.size(); ++i) out << (i ? "," : "") << Quoted{loaded->axes[i].id};
        out << R"(],"missing":{)";
        bool first = true;
        for (std::size_t i = 0; i < count; ++i) {
            auto action = Action::load({motions[i], sizes[i]});
            const auto id = action.id;
            const auto missing = performer.add(std::move(action));
            if (missing.empty()) continue;
            out << (first ? "" : ",") << Quoted{id} << ":[";
            for (std::size_t j = 0; j < missing.size(); ++j) out << (j ? "," : "") << Quoted{missing[j]};
            out << ']';
            first = false;
        }
        std::ostringstream speeches;
        speeches << std::setprecision(8);
        out << R"(},"frames":[)";
        std::istringstream lines(std::string(script, script_size));
        std::size_t frames = 0, said = 0;
        for (std::string line; std::getline(lines, line);) {
            std::istringstream words(line);
            std::string verb, name;
            if (!(words >> verb)) continue;
            auto number = [&](double otherwise) {
                std::string word;
                if (!(words >> word)) return otherwise;
                double x;
                auto [p, ec] = std::from_chars(word.data(), word.data() + word.size(), x);
                if (ec != std::errc{} || p != word.data() + word.size()) refuse(verb);
                return x;
            };
            if (verb == "play") {
                if (!(words >> name)) refuse(verb);
                const double strength = number(1), speed = number(1);
                performer.play(name, strength, speed);
            } else if (verb == "stop") {
                if (!(words >> name)) refuse(verb);
                performer.stop(name);
            } else if (verb == "set") {
                if (!(words >> name)) refuse(verb);
                performer.set(name, number(NAN));
            } else if (verb == "say") {
                std::string text;
                std::getline(words >> std::ws, text);
                auto speech = speak(text);
                write(speeches << (said++ ? "," : ""), speech);
                performer.say(std::move(speech));
            } else if (verb == "hush") {
                performer.hush();
            } else if (verb == "settle") {
                performer.settle();
            } else if (verb == "advance") {
                const double seconds = number(NAN), times = number(1);
                if (!(times >= 1 && times <= 100000)) refuse(verb);
                for (int i = 0; i < static_cast<int>(times); ++i) {
                    performer.advance(seconds);
                    if (++frames > 100000) refuse(verb);
                    out << (frames > 1 ? ",[" : "[");
                    for (std::size_t j = 0; j < loaded->axes.size(); ++j)
                        out << (j ? "," : "") << performer.pose().value(loaded->axes[j].id);
                    out << ']';
                }
            } else {
                refuse(verb);
            }
        }
        out << R"(],"speeches":[)" << speeches.str() << "]}";
    } catch (const Diagnostic& d) {
        out.str("");
        out << R"({"error":{"code":)" << Quoted{d.code} << R"(,"target":)" << Quoted{d.target} << R"(,"path":)"
            << Quoted{d.path} << R"(,"actual":)" << Quoted{d.actual} << R"(,"expected":)" << Quoted{d.expected} << "}}";
    } catch (...) {
        return -1;
    }
    receive(out.str().c_str(), nullptr, 0);
    return 0;
}
