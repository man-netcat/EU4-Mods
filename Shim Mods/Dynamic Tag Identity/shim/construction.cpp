#include "names.h"
#include "log.h"
#include <cstdlib>
#include <cstring>
#include <cctype>

namespace dynname {

CString NameResolver::applyConstruction(void* country, const CString& baseName, const CString& baseAdj, bool* rankTemplateUsed, const std::string& tagStr, const std::string& baseKey, std::string& govNameOut) {
    // Rank comes from the EU4 country rank field as-is (inferred in-game
    // by the engine from EU4 history/reforms/decisions). The only floor
    // is the adjudicated tier floor from tools/rank_floors.txt (e.g.
    // MAM kingdom tier: no duchy-tier Mamluk rank text exists in
    // EU5-1444). Per-tag tier cases (bishoprics, county republics)
    // are encoded in the generated entries themselves.
    int crank0 = *reinterpret_cast<int*>((char*)country + OFF_COUNTRY_RANK);
    int rankFloor = floors_.floorFor(tagStr);
    struct RankGuard { void* c; int saved; ~RankGuard() { *reinterpret_cast<int*>((char*)c + 0x2838) = saved; } };
    RankGuard guard{country, crank0};
    int effRank = ranks_.virtualNameRank(country, tagStr, crank0, govNameOut);
    if (rankFloor > effRank) effRank = rankFloor;
    if (effRank != crank0) *reinterpret_cast<int*>((char*)country + OFF_COUNTRY_RANK) = effRank;
    if (!constrEntry_) constrEntry_ = entries_.find(config_.str("constr_entry", "country_name_construction"));
    if (!rankEntry_) rankEntry_ = entries_.find(config_.str("rank_entry", "country_rank_name"));
    if (!prefixEntry_) prefixEntry_ = entries_.find(config_.str("prefix_entry", "country_flavor_prefix"));
    if (!flavourEntry_) flavourEntry_ = entries_.find(config_.str("flavour_entry", "country_flavor"));
    if (!constrEntry_) return CString();
    CString ckey = entries_.eval(constrEntry_, country);
    if (ckey.empty()) return CString();
    CString text = loc_.resolveNested(loc_.rawLocalize(ckey));
    CString rankText;
    CString rkey;
    if (rankEntry_) {
        rkey = entries_.eval(rankEntry_, country);
        if (!rkey.empty()) rankText = loc_.resolveNested(loc_.rawLocalize(rkey));
    }
    // $PREFIX$ from the flavor-prefix entry (EU5 derived entry:
    // country_flavor_prefix = country_flavor texts with _prefix loc keys,
    // e.g. rank_kingdom_muslim_mamluk_prefix -> "$mamluk$" -> "Mamluk",
    // rank_empire_theocracy_prefix -> "Holy").
    CString prefixText;
    // Missing _prefix loc (e.g. rank_duchy_bishopric_prefix) means empty
    // prefix in EU5's derived entry; the engine returns the key itself for
    // missing locs, which must not leak into the display name.
    auto locOrEmpty = [&](const CString& k) -> CString {
        CString v = loc_.rawLocalize(k);
        return (v.empty() || v == k) ? CString() : loc_.resolveNested(v);
    };
    if (prefixEntry_) {
        CString pkey = entries_.eval(prefixEntry_, country);
        if (!pkey.empty()) prefixText = locOrEmpty(pkey);
    }
    // Tier-exact flavour texts (bishoprics), county-republic
    // constructions and order identities are all encoded as per-tag texts in the generated entries
    // (porter _construction_probe); no rank patching here.
    CString flavourKey;
    // Report whether this template is rank-based (for map-context rule:
    // small tags show plain names on the map, full titles in the UI).
    if (rankTemplateUsed)
        *rankTemplateUsed = (text.find("$RANK$") != std::string::npos ||
                             text.find("$ADJ$") != std::string::npos);
    // Title word comes from the engine's own government-name selection
    // (no EU5 flavour rank texts: Landgraviate/Margraviate/etc. are
    // overridden by whatever EU4's govname picker returns).
    // "nogovernmentname" is the engine fallback when no def matches
    // (e.g. FRA) - keep the EU5 rank text in that case.
    // The EU5 flavour PREFIX (dynasty adjectives: Hafsid, Nasrid,
    // Mamluk, Timurid, Sublime, Great...) is kept on top of the govname
    // rank word (so e.g. Hafsid + Empire = "Hafsid Empire of Tunis").
    // Whether the title has room for it is read off the title below.
    // Flavour override entry (dyn_country_flavor.txt): exotic govname
    // titles (Hungarian/Czech/Slovak/...) revert to generic EU5 rank
    // words there, and Timurid prince phrases keep their EU5 rank text.
    // If it fires, it wins over the govname title.
    if (flavourKey.empty() && flavourEntry_) flavourKey = entries_.eval(flavourEntry_, country);
    if (!flavourKey.empty()) {
        rankText = loc_.resolveNested(loc_.rawLocalize(flavourKey));
    } else if (!govNameOut.empty() && !ranks_.govNameIs(govNameOut, "nogovernmentname") && !ranks_.isExoticGovName(govNameOut)) {
        rankText = govNameOut;
    }
    // An EU5 prefix grades a bare title ("High" + "Sheikhdom"). A title
    // that brings its own qualifier already says it ("Holy Principality",
    // "Serene Republic", "Grand Republic", "Free City").
    if (!titleTakesPrefix(prefixText, rankText)) prefixText.clear();
    auto subst = [&](const char* token, const CString& val) {
        std::string pat = std::string("$") + token + "$";
        size_t pos = 0;
        while ((pos = text.find(pat, pos)) != std::string::npos) {
            text.replace(pos, pat.size(), val);
            pos += val.size();
        }
    };
    subst("NAME", baseName);
    subst("ADJ", baseAdj);
    subst("RANK", rankText);
    subst("PREFIX", prefixText);
    // $ARTICLE$: EU5-generic via <namekey>_THE loc (e.g. PAL_THE ->
    // "$common_string_prefix_article$" -> "the" for "Palatinate of the
    // Rhine"). Resolved through the raw loc map like other nested refs.
    {
        CString articleText;
        const std::string& bk = baseKey.empty() ? tagStr : baseKey;
        CString ak = loc_.rawLocalize(bk + "_THE");
        if (!ak.empty() && ak != bk + "_THE") articleText = loc_.resolveNested(ak);
        if (articleText.empty() && bk != tagStr) {
            CString ak2 = loc_.rawLocalize(tagStr + "_THE");
            if (!ak2.empty() && ak2 != tagStr + "_THE") articleText = loc_.resolveNested(ak2);
        }
        subst("ARTICLE", articleText);
    }
    CString out;
    bool lastSpace = true;
    for (char ch : text) {
        if (ch == ' ' || ch == '\t') { if (!lastSpace) { out.push_back(' '); lastSpace = true; } }
        else { out.push_back(ch); lastSpace = false; }
    }
    while (!out.empty() && out.back() == ' ') out.pop_back();
    // EU5-only variables ($liege$, $dali_province$, ...) cannot resolve in
    // EU4: fall back to the plain base name instead of showing "$var$".
    if (out.find('$') != std::string::npos) return CString();
    if (out == baseName) return CString();
    return out;
}


// Returns pointer to shim-owned slot string for this tag's dynamic name, or
// nullptr to fall through to the original engine result.
// Caller must hold g_mu (see resolveDynamic wrapper below).

} // namespace dynname
