#include "locdb.h"
#include <fstream>

namespace dynname {
CString LocDb::localized(const std::string& key) {
    return loc_.pdxLocalize(key.c_str(), nullptr, 0);
}

// Raw loc values for construction templates: PdxLocalizeAndReplace with
// no pairs returns "" (or worse) for values containing $VAR$ refs, so
// templates are read verbatim from our generated loc file instead.
void LocDb::ensureLoaded() {
    std::lock_guard<std::mutex> lock(mu_);
    if (tried_) return;
    const std::string& root = root_.root();
    if (root.empty()) return;
    bool anyOpened = false;
    {
        // Load the EU5 base-name overrides first, then the dynamic loc
        // file (identical on the few overlapping keys). Base names must
        // come from this shipped map, not the engine loc table: the
        // engine returned vanilla "Candar" for CND despite zz defining
        // "Candarids" (verified in-game/logged), while HSN resolved
        // correctly through the same file.
        static const char* locFiles[] = {
            "/localisation/zz_eu5_base_names_l_english.yml",
            "/localisation/dynamic_names_core_l_english.yml",
        };
        for (const char* locFile : locFiles) {
        std::ifstream in(root + locFile);
        if (!in) continue;
        anyOpened = true;
        std::string line;
        while (std::getline(in, line)) {
            size_t colon = line.find(':');
            if (colon == std::string::npos) continue;
            std::string k2 = line.substr(0, colon);
            size_t b = k2.find_first_not_of(" \t\r");
            if (b == std::string::npos) continue;
            k2 = k2.substr(b);
            size_t q1 = line.find('"', colon);
            if (q1 == std::string::npos) continue;
            size_t q2 = line.rfind('"');
            if (q2 <= q1) continue;
            std::string val = line.substr(q1 + 1, q2 - q1 - 1);
            std::string out;
            for (size_t i = 0; i < val.size(); ++i) {
                if (val[i] == '\\' && i + 1 < val.size() && (val[i + 1] == '"' || val[i + 1] == '\\')) { out.push_back(val[i + 1]); ++i; }
                else out.push_back(val[i]);
            }
            rawMap_[k2] = out;
        }
        }
    }
    if (anyOpened) tried_ = true;
}
CString LocDb::rawLocalize(const std::string& key) {
    ensureLoaded();
    auto it = rawMap_.find(key);
    if (it != rawMap_.end() && !it->second.empty()) return CString(it->second);
    return localized(key);
}

// EU5 country-name construction: evaluate the country_name_construction
// entry (rank/prefix templates), the country_rank_name entry and the
// country_flavor_prefix entry in country scope, then substitute
// $NAME$/$ADJ$/$RANK$/$PREFIX$ (ARTICLE -> empty).
// Nested $loc_key$ references are resolved iteratively (EU5 templates like
// country_name_construction_crown -> "$..._prefix_rank_of_name$").
// Returns "" when no construction applies (plain base name).
// Resolve nested $loc_key$ references in a template/value via the raw
// loc map (NAME/ADJ/RANK/PREFIX/ARTICLE tokens are left for substitution).
CString LocDb::resolveNested(CString text) {
    for (int iter = 0; iter < 4; ++iter) {
        bool changed = false;
        size_t i = 0;
        while (true) {
            size_t a = text.find('$', i);
            if (a == std::string::npos) break;
            size_t b = text.find('$', a + 1);
            if (b == std::string::npos) break;
            std::string tok = text.substr(a + 1, b - a - 1);
            if (tok == "NAME" || tok == "ADJ" || tok == "RANK" || tok == "PREFIX" || tok == "ARTICLE") { i = b + 1; continue; }
            CString sub = rawLocalize(tok);
            if (sub.empty() || sub == tok) { i = b + 1; continue; }
            text.replace(a, b - a + 1, sub);
            changed = true;
            i = a + sub.size();
        }
        if (!changed) break;
    }
    return text;
}


} // namespace dynname
