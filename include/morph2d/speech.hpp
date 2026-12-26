#pragma once

#include <string>
#include <string_view>
#include <vector>

namespace morph2d {

// From this time on the figure shows a mouth shape, said fully at amount 1.
struct Cue {
    double time;
    std::string shape;
    double amount;
};

// Seconds. Shapes are M (closed), A, EO, E, I, EU, S, O and U.
struct Speech {
    struct Mark { double time; std::string action; };

    std::string text;             // without the marks
    std::vector<Cue> cues;
    std::vector<Mark> marks;      // {name} in the text: the action to play from the next character on
    std::vector<double> starts;   // one per character (code point) of text
    std::vector<double> questions; // when a sentence that asks ends
    double length = 0;

    // Squeeze or draw out every time so that the speech lasts as long as a recording of it.
    void stretch(double seconds);
};

// Timed mouth shapes for a line of UTF-8 text, from its letters alone: Hangul by syllable, Latin letters by
// a few reading rules, digits as beats. Throws Diagnostic for text that is not UTF-8 or longer than 4096 bytes.
Speech speak(std::string_view text, double rate = 1);

} // namespace morph2d
