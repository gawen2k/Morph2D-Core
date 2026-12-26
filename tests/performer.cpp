#include "morph2d/performer.hpp"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <set>
#include <stdexcept>
#include <string>

using namespace morph2d;

#define check(ok) do { if (!(ok)) throw std::runtime_error("performer mismatch in line " + std::to_string(__LINE__)); } while (0)

template<class F>
Diagnostic refused(F f) {
    try { f(); } catch (const Diagnostic& d) { return d; }
    throw std::runtime_error("accepted something invalid");
}

bool near(double a, double b, double by = 1e-6) { return std::abs(a - b) <= by; }

const char* figure = R"(morph2d 2
canvas 4 4
parameter turn -10 0 10
textures 1
texture paper 1 1
ff0000ff
parts 1
part sheet paper
vertices 3
0 0 0 0
4 0 1 0
0 4 0 1
triangles 1
0 1 2
keys 0
axes 6
axis eye -1 0 1 clamp
axis open 0 1 1 clamp
axis side -20 0 20 clamp
axis lips 0 1 1 clamp
axis round 0 0 1 clamp
axis hair -1 0 1 clamp
deformers 0
bindings 1
bind sheet . . 1 0 turn 0
)";

Action motion(std::string body) { return Action::load("morph2d_motion 1\n" + body); }

static void run(const char* folder) {
    const auto model = Model::load(figure);
    auto at = [](const Performer& p, const char* axis) { return p.pose().value(axis); };

    // One action after another in a group, sums across groups, strength and a fixed line.
    {
        Performer p(model);
        check(p.add(motion("id left\ngroup face\nplay hold\nfade 0.5 0.5\ntrack turn\nkey 0 -4\ntrack tail\nkey 0 1\n"))
              == std::vector<std::string>{"tail"});
        check(p.add(motion("id right\ngroup face\nplay hold\nfade 0.5 0.5\ntrack turn\nkey 0 6\ntrack open fixed\nkey 0 -0.5\n")).empty());
        p.add(motion("id nod\nplay once\nlength 1\nfade 0.1 0.1\ntrack turn linear\nkey 0 0\nkey 0.5 2\nkey 1 0\n"));
        p.play("left");
        p.advance(.25);
        check(near(at(p, "turn"), -2));
        p.advance(.25);
        check(near(at(p, "turn"), -4));
        p.play("right", .5);
        p.advance(1);
        check(near(at(p, "turn"), 3) && near(at(p, "open"), .5) && p.playing() == std::vector<std::string>{"right"});
        p.play("nod");
        p.advance(.5);
        check(near(at(p, "turn"), 5, .02));
        p.advance(.6);
        check(near(at(p, "turn"), 3) && p.playing().size() == 1);
        p.play("right", 2);
        p.advance(3);
        check(near(at(p, "turn"), 10) && near(at(p, "open"), .5)); // the axis ends there; a fixed line stays
        p.set("turn", -9);
        p.advance(0);
        check(near(at(p, "turn"), 10)); // nothing moves without time
        p.advance(.1);
        check(near(at(p, "turn"), 3));
        p.stop("face");
        p.advance(.6);
        check(near(at(p, "turn"), -9) && p.playing().empty());
    }

    // Loops repeat, pauses are drawn from the seed, a spline goes round without a stop.
    {
        const auto blink = motion("id blink\nstart always\nplay loop\nlength 0.4\npause 1 3\ntrack eye\nkey 0 0\nkey 0.2 1\nkey 0.4 0\n");
        auto starts = [&](std::uint64_t seed) {
            Performer p(model, {}, seed);
            p.add(blink);
            std::vector<int> result;
            bool shut = false;
            for (int i = 0; i < 3600; ++i) {
                p.advance(1. / 120);
                const bool now = at(p, "eye") > 0;
                if (now && !shut) result.push_back(i);
                shut = now;
            }
            return result;
        };
        const auto a = starts(1), b = starts(2);
        check(a == starts(1) && a != b && a.size() >= 8 && a.size() <= 22);
        for (std::size_t i = 1; i < a.size(); ++i) check(a[i] - a[i - 1] >= 1.39 * 120 && a[i] - a[i - 1] <= 3.41 * 120);

        Performer p(model);
        p.add(motion("id wave\nstart always\nplay loop\ntrack turn spline\nkey 0 0\nkey 0.5 5\nkey 1.5 -5\nkey 2 0\n"));
        double last = 0, slowest = 1e9;
        for (int i = 0; i < 720; ++i) {
            p.advance(1. / 120);
            const double x = at(p, "turn");
            check(std::abs(x - last) < .15); // no jump at the seam
            if (std::abs(x) < 1) slowest = std::min(slowest, std::abs(x - last));
            last = x;
        }
        check(slowest > .05);
    }

    // The setup: an input over two axes, an axis that follows another, springs, a lag that swings and comes to rest.
    const char* setup = R"(morph2d_performer 1  # with a comment
input width -1 1
drive side width 10
drive eye turn -0.05
follow side 30
lag hair 60 6 0.2
from turn 1
box side
shape shut lips 0 0
shape wide lips 0 8
shape ring round 4 6
change 0.1
)";
    {
        Performer p(model, setup);
        p.set("width", .5);
        p.set("turn", 8);
        double least = 0, most = 0;
        for (int i = 0; i < 60; ++i) {
            p.advance(1. / 60);
            least = std::min(least, at(p, "hair"));
            most = std::max(most, at(p, "hair"));
        }
        check(least < -.5 && most > .1); // it trails first, then swings past
        p.advance(5);
        check(near(at(p, "side"), 5) && near(at(p, "eye"), -.4) && near(at(p, "hair"), 0, 1e-3));
        Performer q(model, setup);
        q.set("width", .5);
        q.set("turn", 8);
        q.settle();
        check(near(at(q, "side"), 5) && near(at(q, "eye"), -.4) && near(at(q, "hair"), 0));
        q.set("width", 5); // more than the input takes
        q.settle();
        check(near(at(q, "side"), 10));
    }

    // Pictures change over without a gap, and the way does not depend on how time is cut.
    {
        Performer p(model, setup), q(model, setup);
        for (auto* one : {&p, &q}) {
            one->add(motion("id oh\nplay hold\nmouth\ncue 0 ring 0.5\n"));
            one->play("oh");
        }
        for (int i = 0; i < 24; ++i) {
            p.advance(1. / 60);
            q.advance(1. / 120);
            q.advance(1. / 120);
            check(at(p, "lips") == 1 || at(p, "round") == 1);
            check(near(at(p, "side"), at(q, "side"), 1e-9));
        }
        check(at(p, "lips") == 0 && at(p, "round") == 1);
        p.advance(1);
        check(near(at(p, "side"), 5));
        p.stop("oh");
        p.advance(1);
        check(at(p, "lips") == 1 && at(p, "round") == 0 && near(at(p, "side"), 0));
    }

    // Speech: Hangul syllables, rounded and closed lips, marks, questions and English letters.
    {
        const auto s = speak("{joy}오, 밥? {calm}ab");
        check(s.text == "오, 밥? ab" && s.starts.size() == 8 && s.marks.size() == 2 && s.questions.size() == 1);
        check(s.marks[0].time == 0 && s.marks[1].time == s.starts[6] && s.marks[1].action == "calm");
        check(s.cues[0].shape == "O" && s.cues.back().shape == "M" && s.length > s.cues.back().time);
        auto shape = [](const Speech& speech, double time) {
            auto it = std::ranges::upper_bound(speech.cues, time, {}, &Cue::time);
            return it == speech.cues.begin() ? std::string() : (it - 1)->shape;
        };
        check(shape(s, s.starts[3] - .01) == "M" && shape(s, s.starts[3] + .1) == "A" && shape(s, s.starts[4]) == "M");
        for (const auto& line : {s, speak("안녕하세요. 반갑습니다!"), speak("Thank you, I really like the weather today.")})
            for (std::size_t i = 1; i < line.cues.size(); ++i) check(line.cues[i].time > line.cues[i - 1].time);
        check(shape(speak("home"), .1) == "O" && shape(speak("me"), .15) == "I" && shape(speak("{no mark"), .06) == "EU");
        auto t = s;
        t.stretch(2 * s.length);
        check(near(t.cues[1].time, 2 * s.cues[1].time) && near(speak("오, 밥? ab", 2).length, s.length / 2));
        check(speak("").length > 0);
        check(refused([] { speak("\xff"); }).code == "invalid_speech");
        check(refused([] { speak("\xc0\xaf"); }).code == "invalid_speech");
        check(refused([] { speak(std::string(5000, 'a')); }).code == "invalid_speech");
    }

    // While it speaks: the actions of speech, the faces the line names, and the old face again afterwards.
    {
        Performer p(model, setup);
        p.add(motion("id sway\nstart speech\nplay loop\nfade 0.2 0.2\ntrack turn\nkey 0 1\nkey 1 1\n"));
        p.add(motion("id idle\nstart always\nplay loop\nspeaking 0.5\ntrack eye\nkey 0 0.4\nkey 1 0.4\n"));
        p.add(motion("id sad\ngroup face\nplay hold\ntrack open\nkey 0 -0.2\n"));
        p.add(motion("id glad\ngroup face\nplay hold\ntrack open\nkey 0 -0.6\n"));
        p.add(motion("id ask\nstart question\nplay once\nlength 0.5\ntrack hair\nkey 0 1\n"));
        p.play("sad");
        p.advance(.5);
        check(near(at(p, "open"), .8) && near(at(p, "eye"), .4));
        auto line = speak("{glad}아아아아아아아아아아아?");
        const double length = line.length;
        for (auto& cue : line.cues) if (cue.shape != "M") cue.shape = "ring";
        p.say(line);
        bool asked = false, rounded = false;
        while (p.speaking()) {
            p.advance(1. / 60);
            asked = asked || at(p, "hair") > .5;
            rounded = rounded || (at(p, "round") == 1 && at(p, "side") > 3);
            if (p.speech_time() > .5) check(near(at(p, "open"), .4) && near(at(p, "eye"), .4 * .5 - .05 * at(p, "turn"), .01));
        }
        check(asked && rounded && near(p.time(), .5 + length, .02));
        p.advance(1);
        check(near(at(p, "open"), .4) && near(at(p, "turn"), 0) && at(p, "lips") == 1);
        p.advance(1);
        check(near(at(p, "open"), .8));
        p.say(speak("{nobody}아"));
        p.speech_time(10);
        p.advance(.01);
        check(!p.speaking());
    }

    // Files that make no sense are turned away with the line they fail on.
    for (auto [body, code] : std::vector<std::pair<std::string, std::string>>{
             {"", "invalid_motion"}, {"id a\n", "invalid_motion"}, {"id a\nkey 0 1\n", "syntax"},
             {"id a\ntrack b\nkey 1 1\n", "invalid_key"}, {"id a\ntrack b\nkey 0 1\nkey 0 2\n", "invalid_key"},
             {"id a\nid b\n", "duplicate_id"}, {"id a\ntrack b\nkey 0 1\nkey 1 1\ntrack b\n", "duplicate_id"},
             {"id a\nplay often\n", "syntax"}, {"id a\nlength nan\n", "invalid_number"}, {"id a b\n", "syntax"},
             {"id a\nplay loop\ntrack b\nkey 0 1\nkey 1 2\n", "invalid_motion"},
             {"id a\nlength 1\nfade 0.6 0.6\ntrack b\nkey 0 1\n", "invalid_motion"},
             {"id a\nlength 1\ntrack b\nkey 0 1\nkey 2 1\n", "invalid_motion"},
             {"id a\nlength 1\npause 1 2\n", "invalid_motion"}, {"id a\nmouth\ncue 1 A\ncue 0.5 A\n", "invalid_key"},
             {"id \"a\"\n", "invalid_token"}, {"colour red\n", "syntax"}})
        check(refused([&] { motion(body); }).code == code);
    check(refused([] { motion("id a\nlength 1\ntrack b\nkey 0 x\n"); }).path == "line 5");
    check(refused([] { Action::load("morph2d_motion 2\nid a\n"); }).code == "unsupported_version");
    for (const char* line : {"input turn 0 1", "drive tail turn 1", "drive turn turn 1", "follow turn 0", "from turn 1",
                             "shape a lips 1", "box nothing", "lag tail 1 1 1", "spin turn"})
        refused([&] { Performer(model, std::string("morph2d_performer 1\n") + line); });
    {
        Performer p(model);
        check(refused([&] { p.play("nobody"); }).code == "missing_reference");
        check(refused([&] { p.set("tail", 1); }).code == "missing_reference");
        refused([&] { p.set("turn", NAN); });
        refused([&] { p.advance(-1); });
        refused([&] { p.advance(1e9); });
    }

    // Every file of the standard set loads, says what it is, and has a name of its own.
    std::set<std::string> names;
    for (const auto& entry : std::filesystem::recursive_directory_iterator(folder)) {
        if (entry.path().extension() != ".motion") continue;
        std::ifstream file(entry.path());
        const auto action = Action::load(std::string(std::istreambuf_iterator<char>(file), {}));
        check(action.id == entry.path().stem() && names.insert(action.id).second);
        check(action.titles.contains("ko") && action.titles.contains("en"));
    }
    check(names.size() >= 20);
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    try {
        run(argv[1]);
    } catch (const Diagnostic& d) {
        std::cerr << d.code << ' ' << d.target << ' ' << d.path << ' ' << d.actual << ", expected " << d.expected << '\n';
        return 1;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
