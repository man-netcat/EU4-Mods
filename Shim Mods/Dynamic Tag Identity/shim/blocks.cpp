#include "blocks.h"

namespace dynname {
namespace {
std::vector<std::string> words(const std::string& s) {
    std::vector<std::string> out;
    std::string w;
    for (char c : s) {
        if (c == ' ' || c == '\t') { if (!w.empty()) out.push_back(w); w.clear(); }
        else w.push_back(c);
    }
    if (!w.empty()) out.push_back(w);
    return out;
}
std::string join(const std::vector<std::string>& ws) {
    std::string out;
    for (const std::string& w : ws) { if (!out.empty()) out += ' '; out += w; }
    return out;
}
std::string lower(std::string s) {
    for (char& c : s) if (c >= 'A' && c <= 'Z') c = char(c - 'A' + 'a');
    return s;
}
bool same(const std::string& a, const std::string& b) { return lower(a) == lower(b); }
bool sameRoot(const std::string& a, const std::string& b) {
    const size_t root = 5; // Theocratic / Theocracy
    return same(a, b) || (a.size() >= root && b.size() >= root &&
                          same(a.substr(0, root), b.substr(0, root)));
}
} // namespace

bool isGradeKey(const std::string& key) {
    const std::string end = "_grade";
    return key.size() > end.size() && key.compare(key.size() - end.size(), end.size(), end) == 0;
}

TitleBlocks composeTitle(const std::string& prefix, bool grade, const std::string& title) {
    std::vector<std::string> t = words(title), p;
    if (t.empty()) return {join(words(prefix)), ""};
    const std::string noun = t.back();
    t.pop_back();
    for (const std::string& w : words(prefix))
        if (!sameRoot(w, noun)) p.push_back(w);
    if (t.empty()) return {join(p), noun};
    if (grade || p.empty()) return {"", title};
    std::vector<std::string> out;
    for (const std::string& q : t) {
        bool repeated = false;
        for (const std::string& w : p) repeated = repeated || same(q, w);
        if (!repeated) out.push_back(q);
    }
    // The title keeps its own grade, so only the identity's core joins it
    // ("Grand Pirate" + "Great Republic" = "Great Pirate Republic").
    if (out.size() == t.size()) p.erase(p.begin(), p.end() - 1);
    out.insert(out.end(), p.begin(), p.end());
    out.push_back(noun);
    return {"", join(out)};
}

bool repeatsTitle(const std::string& name, const std::string& title) {
    const std::vector<std::string> n = words(name), t = words(title);
    return !n.empty() && !t.empty() && sameRoot(n.back(), t.back());
}

void addTitleWord(TitleWords& out, const std::string& line) {
    const std::vector<std::string> w = words(line);
    if (w.size() == 2) (w[0] == "noun" ? out.nouns : out.others).insert(lower(w[1]));
}

std::string withoutTitle(const std::string& name, const TitleWords& titles) {
    std::vector<std::string> w = words(name);
    bool stripped = false;
    // Again for a title that was saved twice ("Duchy of Duchy of Warsaw").
    for (;;) {
        size_t of = 0;
        while (of < w.size() && (titles.nouns.count(lower(w[of])) || titles.others.count(lower(w[of])))) ++of;
        if (of == 0 || of + 1 >= w.size() || !same(w[of], "of") || !titles.nouns.count(lower(w[of - 1]))) break;
        if (of + 2 == w.size() && same(w[of + 1], "the")) break;
        w.erase(w.begin(), w.begin() + of + 1);
        stripped = true;
    }
    if (!stripped) return name;
    if (w[0] == "the") w[0] = "The";
    return join(w);
}

std::string fillTemplate(const std::string& text,
                         const std::vector<std::pair<std::string, std::string>>& blocks) {
    std::vector<std::string> out;
    for (const std::string& piece : words(text)) {
        const std::string* value = nullptr;
        if (piece.size() > 2 && piece.front() == '$' && piece.back() == '$')
            for (const auto& b : blocks)
                if (piece.compare(1, piece.size() - 2, b.first) == 0) value = &b.second;
        if (value) {
            std::vector<std::string> v = words(*value);
            size_t from = (!v.empty() && !out.empty() && same(out.back(), v[0])) ? 1 : 0;
            out.insert(out.end(), v.begin() + from, v.end());
            continue;
        }
        // A token glued to other text ("$NAME$'s") is filled in place.
        std::string w = piece;
        for (const auto& b : blocks) {
            const std::string pat = "$" + b.first + "$";
            for (size_t i = 0; (i = w.find(pat, i)) != std::string::npos; i += b.second.size())
                w.replace(i, pat.size(), b.second);
        }
        out.push_back(w);
    }
    return join(out);
}
} // namespace dynname
