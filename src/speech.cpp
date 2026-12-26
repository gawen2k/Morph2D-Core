#include "morph2d/speech.hpp"
#include "morph2d/model.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <optional>
#include <string>

namespace morph2d {
namespace {
struct Sound {
    const char* spelling;
    const char* shape;
    double amount, seconds;
    const char* then = nullptr;
};

// Hangul vowels in the order of their code points: a shape and, for a gliding one, where it goes.
constexpr const char* vowels[21][2] = {
    {"A"}, {"E"}, {"A"}, {"E"}, {"EO"}, {"E"}, {"EO"}, {"E"}, {"O"}, {"O", "A"}, {"O", "E"}, {"O", "E"}, {"O"},
    {"U"}, {"U", "EO"}, {"U", "E"}, {"U", "I"}, {"U"}, {"EU"}, {"EU", "I"}, {"I"}};
constexpr double syllable = .165;

// Spellings of English, longer ones first where one starts with another. What they stand for is a rough guess:
// English cannot be read letter by letter, but the lips only show closed, open, wide and round.
constexpr Sound spellings[] = {
    {"tion", "U", .6, .14, "EU"}, {"ough", "O", .9, .15}, {"eigh", "E", .95, .18, "I"}, {"igh", "A", .95, .19, "I"},
    {"tch", "S", .95, .08}, {"ee", "I", 1, .14}, {"ea", "I", .95, .14}, {"oo", "U", .95, .14}, {"ou", "A", .95, .18, "U"},
    {"ow", "A", .95, .18, "U"}, {"oa", "O", 1, .17, "U"}, {"oi", "O", 1, .19, "I"}, {"oy", "O", 1, .19, "I"},
    {"ai", "E", .95, .18, "I"}, {"ay", "E", .95, .18, "I"}, {"ei", "E", .95, .18, "I"}, {"ey", "E", .95, .16, "I"},
    {"au", "O", .95, .15}, {"aw", "O", .95, .15}, {"ie", "I", .9, .13}, {"ue", "U", 1, .14}, {"ew", "U", 1, .14},
    {"er", "EO", .65, .13}, {"ir", "EO", .65, .13}, {"ur", "EO", .65, .13}, {"ar", "A", 1, .15}, {"or", "O", .95, .15},
    {"ph", "S", .35, .07}, {"sh", "U", .6, .09}, {"ch", "S", .95, .08}, {"th", "E", .4, .07}, {"wh", "U", .75, .07},
    {"qu", "U", .7, .1}, {"ng", "EU", .9, .09}, {"ck", "EU", .9, .06}, {"gh", "EU", .5, .02},
    {"a", "A", .85, .13}, {"e", "E", .9, .11}, {"i", "I", .75, .1}, {"o", "O", .85, .13}, {"u", "EO", .8, .1},
    {"y", "I", .8, .1}, {"m", "M", 1, .075}, {"b", "M", 1, .07}, {"p", "M", 1, .08}, {"f", "S", .35, .08},
    {"v", "S", .35, .065}, {"s", "S", .95, .08}, {"z", "S", .95, .07}, {"x", "S", .95, .1}, {"j", "U", .6, .08},
    {"w", "U", .75, .07}, {"r", "U", .55, .065}, {"h", "EU", .5, .04}};
// A lone vowel before one consonant and a silent e says its name.
constexpr Sound named[] = {{"a", "E", .95, .18, "I"}, {"e", "I", 1, .14}, {"i", "A", .95, .19, "I"},
                           {"o", "O", 1, .18, "U"}, {"u", "U", 1, .15}, {"y", "A", .95, .19, "I"}};
// Common words that are not said the way they are spelled, spelled the way they are said.
constexpr const char* respelled[][2] = {
    {"you", "yoo"}, {"your", "yor"}, {"to", "too"}, {"do", "doo"}, {"who", "hoo"}, {"two", "too"}, {"the", "thu"},
    {"of", "uv"}, {"one", "wun"}, {"once", "wuns"}, {"what", "wut"}, {"was", "wuz"}, {"said", "sed"}, {"are", "ar"},
    {"have", "hav"}, {"some", "sum"}, {"come", "cum"}, {"love", "luv"}, {"know", "noa"}, {"show", "shoa"},
    {"could", "cud"}, {"would", "wud"}, {"should", "shud"}, {"there", "ther"}, {"were", "wer"}, {"their", "ther"},
    {"give", "giv"}, {"live", "liv"}, {"gone", "gon"}, {"done", "dun"}, {"been", "bin"}, {"any", "eny"},
    {"many", "meny"}, {"i", "igh"}, {"ive", "ighv"}, {"ill", "ighl"}, {"im", "ighm"}, {"dont", "doant"},
    {"wont", "woant"}, {"people", "peepl"}, {"because", "becauz"}};
constexpr Sound digits[] = {{"0", "EO", .9, .17}, {"1", "I", 1, .165}, {"2", "I", 1, .165}, {"3", "A", .9, .17, "M"},
                            {"4", "A", .9, .165}, {"5", "O", 1, .165}, {"6", "U", 1, .165}, {"7", "I", .9, .17},
                            {"8", "A", .9, .17}, {"9", "U", 1, .165}};

[[noreturn]] void refuse(const char* path, const char* expected) {
    throw Diagnostic{"invalid_speech", "speech", path, "invalid", expected};
}

std::u32string decode(std::string_view text) {
    std::u32string out;
    for (std::size_t i = 0; i < text.size();) {
        const auto lead = static_cast<unsigned char>(text[i]);
        const int more = lead < 0x80 ? 0 : lead >> 5 == 6 ? 1 : lead >> 4 == 14 ? 2 : lead >> 3 == 30 ? 3 : -1;
        if (more < 0 || i + more >= text.size()) refuse("text", "UTF-8");
        char32_t c = more == 0 ? lead : lead & (0x3f >> more);
        for (int j = 1; j <= more; ++j) {
            const auto next = static_cast<unsigned char>(text[i + j]);
            if (next >> 6 != 2) refuse("text", "UTF-8");
            c = c << 6 | (next & 0x3f);
        }
        constexpr char32_t least[] = {0, 0x80, 0x800, 0x10000};
        if (c < least[more] || c > 0x10ffff || (c >= 0xd800 && c < 0xe000)) refuse("text", "UTF-8");
        out.push_back(c);
        i += more + 1;
    }
    return out;
}

void encode(std::string& out, char32_t c) {
    if (c < 0x80) out += static_cast<char>(c);
    else if (c < 0x800) out += {static_cast<char>(0xc0 | c >> 6), static_cast<char>(0x80 | (c & 0x3f))};
    else if (c < 0x10000) out += {static_cast<char>(0xe0 | c >> 12), static_cast<char>(0x80 | (c >> 6 & 0x3f)),
                                  static_cast<char>(0x80 | (c & 0x3f))};
    else out += {static_cast<char>(0xf0 | c >> 18), static_cast<char>(0x80 | (c >> 12 & 0x3f)),
                 static_cast<char>(0x80 | (c >> 6 & 0x3f)), static_cast<char>(0x80 | (c & 0x3f))};
}

bool any(char32_t c, std::u32string_view of) { return of.find(c) != of.npos; }
bool letter(char32_t c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }
bool sentence_end(char32_t c) { return any(c, U".?!\u2026\u3002\uff01\uff1f\n"); }
bool pause(char32_t c) { return any(c, U",;:\u3001\uff0c"); }

class Reader {
    Speech& out_;
    double at_ = 0;

    void put(const char* shape, double when, double amount = 1) {
        // A later sound wins over one that was to come after it.
        when = std::max(0., when);
        while (!out_.cues.empty() && out_.cues.back().time >= when - 1e-9) out_.cues.pop_back();
        out_.cues.push_back({when, shape, amount});
    }

    void hangul(char32_t c, std::size_t index, bool last) {
        const int code = static_cast<int>(c - 0xAC00), first = code / 588, coda = code % 28;
        const auto& vowel = vowels[code % 588 / 28];
        const double length = syllable * (vowel[1] ? 1.18 : 1) * (last ? 1.45 : 1);
        double onset = .02;
        if (first == 6 || first == 7 || first == 8 || first == 17) { // the lips close for m, b and p
            put("M", at_ - .05);
            onset = .05;
        } else if (first == 9 || first == 10 || (first >= 12 && first <= 14)) { // the teeth close for s and j
            put("EU", at_ - .01, .8);
            onset = .045;
        }
        const double amount = std::array{.82, 1., .9}[index % 3]; // or every syllable would look the same
        put(vowel[0], at_ + onset, amount);
        if (vowel[1]) put(vowel[1], at_ + onset + length * .36, amount);
        if (coda == 16 || coda == 17 || coda == 18 || coda == 26) put("M", at_ + length - .05);
        else if (coda) put(vowel[1] ? vowel[1] : vowel[0], at_ + length - .05, amount * .6);
        at_ += length;
    }

    void sound(const Sound& s, double stretch) {
        const double length = s.seconds * stretch;
        put(s.shape, at_, s.amount);
        if (s.then) put(s.then, at_ + length * .55, s.amount * .8);
        at_ += length;
    }

    static bool vowel(char c) { return std::string_view("aeiou").find(c) != std::string_view::npos; }

    void word(std::string w, bool last) {
        for (auto [written, said] : respelled)
            if (w == written) { w = said; break; }
        std::vector<Sound> sounds;
        std::size_t spoken = std::string::npos; // the last vowel, which is drawn out at the end of a sentence
        const bool silent = w.size() > 2 && w.ends_with('e') && !vowel(w[w.size() - 2])
                            && w.find_first_of("aeiouy") < w.size() - 2;
        const std::size_t end = w.size() - silent;
        for (std::size_t i = 0; i < end;) {
            if (i && w[i] == w[i - 1] && !vowel(w[i])) { ++i; continue; } // a double consonant is one sound
            if (i == 0 && (w.starts_with("kn") || w.starts_with("wr"))) { ++i; continue; }
            Sound found{"", "EU", .9, .06};
            std::size_t used = 1;
            const Sound* named_one = nullptr;
            // The vowel before a silent e, and the only vowel of a word that ends with it: home, go, me.
            if ((silent && i + 2 == end) || (i && i + 1 == w.size() && w.find_first_of("aeiouy") == i && w[i] != 'u' && w[i] != 'a'))
                for (const auto& s : named) if (w[i] == s.spelling[0]) named_one = &s;
            if (named_one) {
                found = *named_one;
            } else {
                const auto rest = std::string_view(w).substr(i, end - i);
                for (const auto& s : spellings)
                    if (rest.starts_with(s.spelling)) {
                        found = s;
                        used = std::string_view(s.spelling).size();
                        break;
                    }
                const char next = i + 1 < w.size() ? w[i + 1] : ' ';
                if (w[i] == 'c' && used == 1 && (next == 'e' || next == 'i' || next == 'y')) found = {"", "S", .95, .08};
                if (w[i] == 'y' && i == 0) found = {"", "I", .6, .05};
            }
            if (vowel(w[i]) || (w[i] == 'y' && i)) spoken = sounds.size();
            sounds.push_back(found);
            i += used;
        }
        for (std::size_t i = 0; i < sounds.size(); ++i) sound(sounds[i], last && i == spoken ? 1.45 : 1);
    }

public:
    explicit Reader(Speech& out) : out_(out) {}

    void read(const std::u32string& text) {
        out_.starts.resize(text.size());
        for (std::size_t i = 0; i < text.size(); ++i) {
            const auto c = text[i];
            out_.starts[i] = at_;
            const bool last = i + 1 == text.size() || sentence_end(text[i + 1]) || pause(text[i + 1]);
            if (c >= 0xAC00 && c <= 0xD7A3) {
                hangul(c, i, last);
            } else if (letter(c)) {
                std::size_t end = i;
                std::string w;
                for (; end < text.size() && (letter(text[end]) || (any(text[end], U"'\u2019") && end + 1 < text.size()
                                                                   && letter(text[end + 1]))); ++end)
                    if (letter(text[end])) w += static_cast<char>(text[end] | 0x20);
                const double from = at_;
                word(w, end == text.size() || sentence_end(text[end]) || pause(text[end]));
                for (std::size_t j = i; j < end; ++j) out_.starts[j] = from + (at_ - from) * (j - i) / (end - i);
                i = end - 1;
            } else if (c >= '0' && c <= '9') {
                sound(digits[c - '0'], last ? 1.45 : 1);
            } else if (sentence_end(c) || pause(c)) {
                if (any(c, U"?\uff1f")) out_.questions.push_back(at_);
                put("M", at_ + .03);
                at_ += sentence_end(c) ? .42 : .26;
            } else {
                at_ += .045;
            }
        }
        put("M", at_);
        out_.length = at_ + .12;
    }
};
} // namespace

void Speech::stretch(double seconds) {
    if (!(seconds > 0 && seconds <= 3600)) refuse("length", "more than 0, up to an hour");
    if (length <= 0) return;
    const double by = seconds / length;
    for (auto& cue : cues) cue.time *= by;
    for (auto& mark : marks) mark.time *= by;
    for (auto& time : starts) time *= by;
    for (auto& time : questions) time *= by;
    length = seconds;
}

Speech speak(std::string_view text, double rate) {
    if (text.size() > 4096) refuse("text", "at most 4096 bytes");
    if (!(rate >= .1 && rate <= 10)) refuse("rate", "0.1..10");
    Speech speech;
    std::u32string said;
    std::vector<std::pair<std::size_t, std::string>> marks;
    const auto all = decode(text);
    for (std::size_t i = 0; i < all.size(); ++i) {
        if (all[i] == '{') {
            std::string name;
            std::size_t end = i + 1;
            for (; end < all.size() && (letter(all[end]) || (all[end] >= '0' && all[end] <= '9') || any(all[end], U"_-"));
                 ++end)
                name += static_cast<char>(all[end]);
            if (end < all.size() && all[end] == '}' && !name.empty() && name.size() <= 64) {
                marks.emplace_back(said.size(), name);
                i = end;
                continue;
            }
        }
        said += all[i];
    }
    for (auto c : said) encode(speech.text, c);
    Reader(speech).read(said);
    for (const auto& [at, name] : marks)
        speech.marks.push_back({at < speech.starts.size() ? speech.starts[at] : speech.length, name});
    if (rate != 1) speech.stretch(speech.length / rate);
    return speech;
}

} // namespace morph2d
