#include "names.h"
#include "colony_flags.h"
#include "font_vic18.h"
#include "guard.h"
#include "log.h"
#include <algorithm>
#include <cstdlib>

namespace dynname {
namespace {
// Pixels before the government rank icon in the diplomacy header (the label
// starts at x=156, the icon at x=285). EU4 text boxes do not wrap.
constexpr int HEADER_WIDTH = 124;
} // namespace

// The full title is shown on the map only when the country is large enough to
// read it, by the engine's own label sizing (see MapFit).
bool NameResolver::fitsOnMap(int tagIdx, const std::string& tagStr, const CString& fullName, int rank) {
    int bw = 0, bh = 0; long px = 0, tw = 0; double scale = 0;
    if (!mapfit_.fitScale(tagIdx, fullName, scale, bw, bh, px, tw)) return rank >= config_.mapPlainBelow();
    const bool fits = scale >= config_.mapMinScale();
    if (getenv("DYN_DEBUG_MAP"))
        logline("mapfit %s bw=%d bh=%d px=%ld tw=%ld scale=%.3f -> %s", tagStr.c_str(),
                bw, bh, px, tw, scale, fits ? "full" : "label");
    return fits;
}

// The game renames some eyalets itself ("Eyalet-i Tunus") and puts the title in
// front once more. The entries have those names too (eyalet_names.tsv).
bool NameResolver::isEyaletName(const CString& overrideKey) {
    const CString title = locOrEmpty("EYALET");
    return !title.empty() && loc_.rawLocalize(overrideKey).rfind(title + "-i ", 0) == 0;
}

// Fills the slot for a country. False: the engine's own name stays.
bool NameResolver::evaluate(const TagObj& tag, const std::string& tagStr, void* country, Slot& slot) {
    // The game's own names come first: set by a script or by the player. A
    // revolution has none; its title comes from the construction, as in EU5.
    const auto& overrideKey = *reinterpret_cast<const CString*>(static_cast<char*>(country) + OFF_COUNTRY_OVERRIDEKEY);
    if ((!overrideKey.empty() && !isEyaletName(overrideKey)) || countries_.shouldUseCustom(country)) return false;

    LiveRank rank(country);
    const void* entry = entries_.find(tagStr);
    if (!entry) entry = entries_.find("DynName_" + tagStr);
    // Colonies share one entry: a historical name for those that broke away.
    if (!entry && isColonyTag(tagStr)) entry = entries_.find("former_colony");
    const CString key = entry ? entries_.eval(entry, country) : CString();

    // Base names come from the shipped files, not from the engine: it returned
    // vanilla "Candar" for CND although the mod defines "Candarids".
    const std::string baseKey = key.empty() ? tagStr : key;
    CString baseName = locOrEmpty(baseKey);
    CString baseAdj = loc_.resolveNested(loc_.rawLocalize(baseKey + "_ADJ"));
    // No text at all: a country that the game made up while playing ("C01").
    const bool madeUp = baseName.empty();
    if (madeUp) {
        baseName = countries_.tableName(tag);
        baseAdj = countries_.tableAdjective(tag);
        if (baseName.empty() || baseName == tagStr) return false;
    }
    const Construction made = construct(country, rank, tagStr, baseKey, baseName, baseAdj, madeUp);
    if (key.empty() && made.full.empty() && !madeUp) return false;
    const CString& full = made.full.empty() ? baseName : made.full;
    if (full.find('$') != std::string::npos) return false;

    const int tier = std::max(rank.actual(), floors_.floorFor(tagStr));
    const bool label = made.ranked && !fitsOnMap(tag.index, tagStr, full, tier);
    const CString& map = !label ? full : made.map.empty() ? baseName : made.map;

    auto show = [&](const CString& s) { return intern(translit_.apply(s)); };
    // A <base>_SHORT text overrides the short form only (PAL: "Palatinate",
    // not its base element "Rhine"); constructions still use the base name.
    const CString shortOverride = locOrEmpty(baseKey + "_SHORT");
    decltype(slot.forms) forms{};
    forms[(size_t)NameForm::Full] = show(full);
    forms[(size_t)NameForm::Adjective] = show(baseAdj);
    forms[(size_t)NameForm::Map] = show(map);
    forms[(size_t)NameForm::Short] = show(shortOverride.empty() ? baseName : shortOverride);
    forms[(size_t)NameForm::Header] = intern(wrapToWidthVic18(*forms[(size_t)NameForm::Full], HEADER_WIDTH));
    if (forms != slot.forms || slot.key != baseKey)
        logline("tag %s -> key %s (name '%s')", tagStr.c_str(), baseKey.c_str(),
                forms[(size_t)NameForm::Full]->c_str());
    slot.forms = forms;
    slot.key = baseKey;
    return true;
}

const CString* NameResolver::resolveLocked(const TagObj* tag, NameForm form) {
    if ((size_t)tag->index >= slots_.size()) slots_.resize(tag->index + 1);
    Slot& slot = slots_[tag->index];
    const uint64_t now = nowMs();
    if (!slot.valid || now - slot.lastMs >= (uint64_t)config_.throttleMs()) {
        void* country = countries_.countryByIndex(tag->index, nullptr);
        if (!country || !evaluate(*tag, tagString(*tag), country, slot)) slot.key.clear();
        slot.valid = true;
        slot.lastMs = now;
    }
    return slot.key.empty() ? nullptr : slot.forms[(size_t)form];
}

const CString* NameResolver::resolve(const TagObj* tag, NameForm form) {
    if (HookGuard::inHook || tag->index < 0) return nullptr;
    std::lock_guard<std::mutex> lock(mu_);
    if (!swept_ && getenv("DYN_VERIFY_ALL")) {
        swept_ = true;
        int count = 0;
        (void)countries_.countryByIndex(0, &count);
        logline("verify-sweep: names for %d tags", count);
        for (int i = 0; i < count; ++i) {
            void* c = countries_.countryByIndex(i, nullptr);
            if (!c) continue;
            TagObj t = tagOf(c);
            t.index = (int16_t)i;
            resolveLocked(&t, NameForm::Full);
        }
        logline("verify-sweep: names done");
    }
    return resolveLocked(tag, form);
}

bool NameResolver::resolveFullForCountry(const void* country, CString& out) {
    if (!country) return false;
    const TagObj t = tagOf(country);
    const CString* dyn = resolve(&t, NameForm::Full);
    if (!dyn) return false;
    out = *dyn;
    return !out.empty();
}

void NameResolver::dropSubjectLine(CString& nameAndRank) {
    const size_t end = nameAndRank.find('\n');
    if (end != std::string::npos) nameAndRank.resize(end);
}

bool NameResolver::applyDiplomacyTitle(void* view, Fn_GetDisplayedNameAndRank origGDNAR) {
    if (!view) return false;
    int16_t idx = *reinterpret_cast<const int16_t*>((const char*)view + OFF_DIPLOVIEW_COUNTRYIDX);
    void* country = countries_.countryByIndex(idx, nullptr);
    if (!country) return false;
    CString full;
    if (!resolveFullForCountry(country, full)) {
        if (!origGDNAR) return false;
        // The engine constructs its result in raw storage, never over a live string.
        union Raw { CString s; Raw() {} ~Raw() {} } raw;
        origGDNAR(&raw.s, country, false);
        full = std::move(raw.s);
        raw.s.~CString();
        dropSubjectLine(full);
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
    return true;
}

} // namespace dynname
