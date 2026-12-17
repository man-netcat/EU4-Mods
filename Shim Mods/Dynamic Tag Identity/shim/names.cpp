#include "names.h"
#include "guard.h"
#include "log.h"
#include <cstdlib>
#include <cstring>

namespace dynname {
CString NameResolver::applyConstruction(void* country, const CString& baseName, const CString& baseAdj, bool* rankTemplateUsed, const std::string& tagStr, const std::string& baseKey, std::string& govNameOut) {
    // Rank comes from the EU4 country rank field as-is (inferred in-game
    // by the engine from EU4 history/reforms/decisions). The only floor
    // is the adjudicated tier floor from tools/rank_floors.txt (e.g.
    // MAM kingdom tier: no duchy-tier Mamluk rank text exists in
    // EU5-1444). Per-tag tier cases (bishoprics, county republics)
    // are encoded in the generated entries themselves.
    int crank0 = *reinterpret_cast<int*>((char*)country + 0x2838);
    int rankFloor = floors_.floorFor(tagStr);
    struct RankGuard { void* c; int saved; ~RankGuard() { *reinterpret_cast<int*>((char*)c + 0x2838) = saved; } };
    RankGuard guard{country, crank0};
    int effRank = ranks_.virtualNameRank(country, tagStr, crank0, govNameOut);
    if (rankFloor > effRank) effRank = rankFloor;
    if (effRank != crank0) *reinterpret_cast<int*>((char*)country + 0x2838) = effRank;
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
    // constructions, order identities and prefix tier-drops are
    // all encoded as per-tag texts in the generated entries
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
    // Prefix tier-drops and govname-startswith dedupes are per-tag
    // empty-prefix texts in country_flavor_prefix (porter-generated).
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
const CString* NameResolver::resolveLocked(const TagObj* tag, bool wantAdj, bool mapCtx) {
    if (HookGuard::inHook) return nullptr;
    if (tag->index < 0) return nullptr;

    char tagbuf[5] = {0, 0, 0, 0, 0};
    memcpy(tagbuf, tag->chars, 4);
    std::string tagStr(tagbuf);
    if (slots_.capacity() < 8192) slots_.reserve(8192);
    if ((size_t)tag->index >= slots_.size()) slots_.resize(tag->index + 1);
    Slot& slot = slots_[tag->index];
    uint64_t now = nowMs();
    if (slot.valid && now - slot.lastMs < (uint64_t)config_.throttleMs()) {
        if (slot.key.empty()) return nullptr;
        return wantAdj ? &slot.adj : (mapCtx ? &slot.mapName : &slot.name);
    }
    auto negative = [&]() {
        slot.key.clear(); slot.valid = true; slot.lastMs = now; return nullptr;
    };

    const void* entry = entries_.find(tagStr);
    if (!entry) entry = entries_.find("DynName_" + tagStr);

    void* country = countries_.countryByIndex(tag->index, nullptr);
    if (!country) return negative();

    CString key;
    if (entry) {
        // Vanilla precedence: script override, custom CN names, revolutionary names.
        // (Only when a dynamic entry exists - avoids touching guard functions
        // in contexts the original code would short-circuit.)
        const CString& ovk = *reinterpret_cast<const CString*>((char*)country + OFF_COUNTRY_OVERRIDEKEY);
        if (!ovk.empty()) return negative();
        if (countries_.shouldUseCustom(country)) return negative();
        if (countries_.isRevolutionary(country)) return negative();
        key = entries_.eval(entry, country);
    }

    slot.lastMs = now;
    slot.valid = true;
    // Base name: dynamic entry result if any, else the tag's own loc key.
    // Resolved through the shipped raw loc map first (zz EU5 base names
    // + dynamic loc): the engine loc table returned vanilla "Candar"
    // for CND even though zz defines "Candarids".
    CString baseName = key.empty() ? loc_.rawLocalize(tagStr) : loc_.rawLocalize(key);
    CString baseAdj = key.empty() ? loc_.rawLocalize(tagStr + "_ADJ") : loc_.rawLocalize(key + "_ADJ");
    // Lone $loc_key$ base values (EU5 scripted loc, e.g. ILK -> "$ilkhanate$"):
    // resolve through the raw loc map; unresolved ones fall back below.
    if (baseName.find('$') != std::string::npos) baseName = loc_.resolveNested(baseName);
    if (baseAdj.find('$') != std::string::npos) baseAdj = loc_.resolveNested(baseAdj);
    // EU5 rank construction on top ("Kingdom of X" etc.), picked by the
    // construction/rank entries from live country state (rank, gov, ...).
    bool rankTemplate = false;
    std::string govName;
    CString constructed = applyConstruction(country, baseName, baseAdj, &rankTemplate, tagStr, key.empty() ? tagStr : key, govName);
    if (key.empty() && constructed.empty()) {
        slot.key.clear(); slot.name = baseName; slot.mapName = baseName; slot.adj = baseAdj;
        return nullptr; // vanilla path, unchanged
    }
    CString finalName = constructed.empty() ? baseName : constructed;
    // Never display an unresolved $var$: fall back to the vanilla path.
    if (finalName.find('$') != std::string::npos) return negative();
    // Map context: the plain name is used only when the full title
    // would render too small against the country's actual map
    // footprint (engine-style fit scale, see map-geom section above).
    // UI context always shows the full name. Falls back to the old
    // below-kingdom rule when geometry/font data is unavailable.
    int crank = *reinterpret_cast<int*>((char*)country + 0x2838);
    int fl = floors_.floorFor(tagStr);
    if (crank < fl) crank = fl; // effective rank (see applyConstruction)
    CString mapName = finalName;
    if (rankTemplate) {
        bool plain = false;
        int bw = 0, bh = 0; long px = 0, tw = 0; double scale = 0;
        if (mapfit_.fitScale(tag->index, finalName, scale, bw, bh, px, tw)) {
            plain = scale < config_.mapMinScale();
            if (getenv("DYN_DEBUG_MAP"))
                logline("mapfit %s bw=%d bh=%d px=%ld tw=%ld scale=%.3f -> %s", tagStr.c_str(),
                        bw, bh, px, tw, scale, plain ? "plain" : "full");
        } else {
            plain = crank < config_.mapPlainBelow();
        }
        if (plain) mapName = baseName;
    }
    finalName = CString(translit_.apply(finalName));
    mapName = CString(translit_.apply(mapName));
    baseAdj = CString(translit_.apply(baseAdj));
    if (finalName != slot.name || mapName != slot.mapName || baseAdj != slot.adj || key != slot.key) {
        slot.key = key.empty() ? tagStr : key;
        slot.name = finalName;
        slot.mapName = mapName;
        slot.adj = baseAdj;
        logline("tag %s -> key %s (name '%s')", tagStr.c_str(), slot.key.c_str(), slot.name.c_str());
    }
    if (slot.key.empty()) return nullptr;
    return wantAdj ? &slot.adj : (mapCtx ? &slot.mapName : &slot.name);
}

const CString* NameResolver::resolve(const TagObj* tag, bool wantAdj, bool mapCtx) {
    if (HookGuard::inHook) return nullptr;
    if (tag->index < 0) return nullptr;
    std::lock_guard<std::mutex> lock(mu_);
    if (!swept_ && getenv("DYN_VERIFY_ALL")) {
        swept_ = true;
        int count = 0;
        (void)countries_.countryByIndex(0, &count);
        logline("verify-sweep: names for %d tags", count);
        for (int i = 0; i < count; ++i) {
            void* c = countries_.countryByIndex(i, nullptr);
            if (!c) continue;
            TagObj t;
            memcpy(t.chars, (char*)c + 0x1c, 4);
            t.index = (int16_t)i;
            resolveLocked(&t, false, false);
        }
        logline("verify-sweep: names done");
    }
    return resolveLocked(tag, wantAdj, mapCtx);
}


} // namespace dynname
