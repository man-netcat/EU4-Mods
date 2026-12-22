#include "transliterate.h"
#include "log.h"
#include <cstdlib>
#include <fstream>

namespace dynname {
// EU4 bitmap fonts ([256] glyph table, parser rejects id > 255)
// cannot represent codepoints above U+00FF: wide chars in our computed
// names would render as white squares. Transliterate them to their
// base Latin letter (or drop when unmapped) so every returned string
// is representable in the shipped Mapfont (and UI fonts). Codepoints
// <= 255 pass through untouched.
// Wide-codepoint transliteration table (tools/translit.txt, loaded
// once): "<codepoint>\t<replacement>" per line. Unmapped codepoints
// are dropped (never tofu).
void Transliterate::ensureLoaded() {
    std::lock_guard<std::mutex> lock(mu_);
    if (tried_) return;
    const std::string& root = root_.root();
    if (root.empty()) return;
    std::ifstream in(root + "/tools/translit.txt");
    if (!in) {
        if (!missingLogged_) { missingLogged_ = true; logline("translit: no table (root=%s)", root.c_str()); }
        return;
    }
    tried_ = true;
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        size_t tab = line.find('\t');
        if (tab == std::string::npos) continue;
        int cp = atoi(line.substr(0, tab).c_str());
        if (cp > 255) table_[cp] = line.substr(tab + 1);
    }
    logline("translit: %zu entries loaded", table_.size());
}
std::string Transliterate::apply(const std::string& in) {
    std::string out;
    out.reserve(in.size());
    for (size_t i = 0; i < in.size();) {
        unsigned char c = (unsigned char)in[i];
        if (c < 0x80) { out.push_back(in[i]); ++i; continue; }
        uint32_t cp = 0; size_t len = 0;
        if ((c & 0xe0) == 0xc0) { cp = c & 0x1f; len = 2; }
        else if ((c & 0xf0) == 0xe0) { cp = c & 0x0f; len = 3; }
        else if ((c & 0xf8) == 0xf0) { cp = c & 0x07; len = 4; }
        // Not UTF-8: a name that the engine has converted already ("M\xfcnster").
        else { out.push_back(in[i]); ++i; continue; }
        if (i + len > in.size()) { out.push_back(in[i]); ++i; continue; }
        bool okUtf8 = true;
        for (size_t k = 1; k < len; ++k) {
            unsigned char cc = (unsigned char)in[i + k];
            if ((cc & 0xc0) != 0x80) { okUtf8 = false; break; }
            cp = (cp << 6) | (cc & 0x3f);
        }
        if (!okUtf8) { out.push_back(in[i]); ++i; continue; }
        i += len;
        // EU4 strings are latin-1 internally (bitmap font glyph ids are
        // single bytes): emit codepoints <= 0xFF as ONE latin-1 byte,
        // not their UTF-8 encoding (which renders as mojibake Ã­ etc.).
        if (cp <= 0xff) { out.push_back((char)cp); continue; }
        ensureLoaded();
        const char* rep = "";
        auto itT = table_.find((int)cp);
        if (itT != table_.end()) rep = itT->second.c_str();
        out += rep;
    }
    return out;
}


} // namespace dynname
