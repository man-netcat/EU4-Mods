#include "mapfit.h"
#include "log.h"
#include <climits>
#include <cstdlib>
#include <fstream>
#include <sstream>

namespace dynname {

void MapFit::ensureFontLoaded() {
    std::lock_guard<std::mutex> lock(mu_);
    if (fontTried_) return;
    const std::string& root = root_.root();
    if (root.empty()) return;
    std::ifstream in(root + "/gfx/fonts/Mapfont.fnt");
    if (!in) {
        if (!fontMissingLogged_) { fontMissingLogged_ = true; logline("map-font: no Mapfont.fnt (root=%s), rank fallback", root.c_str()); }
        return;
    }
    fontTried_ = true;
    glyphAdv_.fill(-1);
    auto kv = [](const std::string& tok, const char* key) -> int {
        std::string pat = std::string(key) + "=";
        auto p = tok.find(pat);
        return p == std::string::npos ? INT_MIN : atoi(tok.c_str() + p + pat.size());
    };
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream ss(line);
        std::string kind; ss >> kind;
        if (kind == "char") {
            int id = INT_MIN, adv = INT_MIN;
            for (std::string t; ss >> t;) { if (id == INT_MIN) id = kv(t, "id"); if (adv == INT_MIN) adv = kv(t, "xadvance"); }
            if (id >= 0 && id < 256 && adv != INT_MIN) glyphAdv_[id] = adv;
        } else if (kind == "kerning") {
            int a = INT_MIN, b = INT_MIN, amt = 0;
            for (std::string t; ss >> t;) { int v; if ((v = kv(t, "first")) != INT_MIN) a = v; else if ((v = kv(t, "second")) != INT_MIN) b = v; else if ((v = kv(t, "amount")) != INT_MIN) amt = v; }
            if (a >= 0 && a < 256 && b >= 0 && b < 256) glyphKern_[((uint32_t)a << 8) | b] = amt;
        } else if (kind == "common") {
            for (std::string t; ss >> t;) { int v = kv(t, "lineHeight"); if (v != INT_MIN) lineHeight_ = v; }
        }
    }
    int n = 0;
    for (int a : glyphAdv_) if (a >= 0) ++n;
    fontOk_ = n > 0 && lineHeight_ > 0;
    logline("map-font: %d glyphs, lineHeight=%d", n, lineHeight_);
}

long MapFit::textWidthNative(const CString& s) {
    long w = 0;
    int prev = -1;
    for (char ch : s) {
        int c = (unsigned char)ch;
        int a = glyphAdv_[c];
        if (a < 0) a = glyphAdv_['?'] >= 0 ? glyphAdv_['?'] : 12;
        w += a;
        if (prev >= 0) {
            auto it = glyphKern_.find(((uint32_t)prev << 8) | c);
            if (it != glyphKern_.end()) w += it->second;
        }
        prev = c;
    }
    return w;
}


// Largest connected component (by pixels) of the tag's owned provinces:
// bbox size + pixel count. False when geometry/owners unavailable.

} // namespace dynname
