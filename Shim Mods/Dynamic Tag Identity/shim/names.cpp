#include "names.h"
#include "font_vic18.h"
#include "guard.h"
#include "log.h"
#include <cstdlib>
#include <cstring>

namespace dynname {
const CString* NameResolver::resolveLocked(const TagObj* tag, bool wantAdj, bool mapCtx, bool rivalCtx, bool headerCtx) {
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
        return wantAdj ? &slot.adj : (headerCtx ? &slot.header : (rivalCtx ? &slot.plain : (mapCtx ? &slot.mapName : &slot.name)));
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
        slot.key.clear(); slot.name = baseName; slot.mapName = baseName; slot.plain = baseName; slot.header = baseName; slot.adj = baseAdj;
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
    int crank = *reinterpret_cast<int*>((char*)country + OFF_COUNTRY_RANK);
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
    CString plainName = CString(translit_.apply(baseName));
    // Diplomacy-header wrap: pixel-measured word wrap (vic_18 widths).
    // Budget 124px keeps glyphs clear of the govrank icon at x=285
    // (label starts x=156); EU4 textboxes do not wrap long text.
    CString headerName = wrapToWidthVic18(finalName, 124);
    baseAdj = CString(translit_.apply(baseAdj));
    if (finalName != slot.name || mapName != slot.mapName || plainName != slot.plain || headerName != slot.header || baseAdj != slot.adj || key != slot.key) {
        slot.key = key.empty() ? tagStr : key;
        slot.name = finalName;
        slot.mapName = mapName;
        slot.plain = plainName;
        slot.header = headerName;
        slot.adj = baseAdj;
        logline("tag %s -> key %s (name '%s')", tagStr.c_str(), slot.key.c_str(), slot.name.c_str());
    }
    if (slot.key.empty()) return nullptr;
    return wantAdj ? &slot.adj : (headerCtx ? &slot.header : (rivalCtx ? &slot.plain : (mapCtx ? &slot.mapName : &slot.name)));
}

const CString* NameResolver::resolve(const TagObj* tag, bool wantAdj, bool mapCtx, bool rivalCtx, bool headerCtx) {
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
            resolveLocked(&t, false, false, false, false);
        }
        logline("verify-sweep: names done");
    }
    return resolveLocked(tag, wantAdj, mapCtx, rivalCtx, headerCtx);
}

const CString* NameResolver::resolveShortName(const TagObj* tag) {
    return resolve(tag, false, false, true);
}

const CString* NameResolver::resolveWrappedName(const TagObj* tag) {
    return resolve(tag, false, false, false, true);
}

bool NameResolver::resolveFullForCountry(const void* country, CString& out) {
    if (!country) return false;
    // CCountryTag subobject lives at CCountry+0x1c (chars + int16 index).
    TagObj t;
    memcpy(&t, (const char*)country + 0x1c, sizeof(t));
    const CString* dyn = resolve(&t, false);
    if (!dyn) return false;
    out = *dyn;
    return !out.empty();
}

bool NameResolver::applyDiplomacyTitle(void* view, Fn_GetDisplayedNameAndRank origGDNAR) {
    if (!view) return false;
    int16_t idx = *reinterpret_cast<const int16_t*>((const char*)view + OFF_DIPLOVIEW_COUNTRYIDX);
    void* country = countries_.countryByIndex(idx, nullptr);
    if (!country) return false;
    CString full;
    if (!resolveFullForCountry(country, full)) {
        if (!origGDNAR) return false;
        origGDNAR(&full, country, false); // engine constructs the sret string
    }
    if (full.empty()) return false;
    void* window = *reinterpret_cast<void**>((char*)view + OFF_DIPLOVIEW_WINDOW);
    if (!window) return false;
    auto getObj = reinterpret_cast<Fn_GetObjectByName>(
        (*reinterpret_cast<uintptr_t**>(window))[VTABLE_GETOBJECTBYNAME_OFF / sizeof(void*)]);
    void* obj = getObj(window, "window_title");
    if (!obj) return false;
    auto changeString = reinterpret_cast<Fn_ChangeString>(ADDR_InstantTextBox_ChangeString);
    changeString(obj, full, false);
    logline("diplomacy title -> '%s'", full.c_str());
    return true;
}


} // namespace dynname
