#pragma once
#include "config.h"
#include "engine_api.h"
#include "entries.h"
#include "locdb.h"
#include "mapfit.h"
#include "rankdata.h"
#include "transliterate.h"
#include "types.h"
#include <cstdint>
#include <mutex>
#include <string>
#include <vector>

namespace dynname {
// Dynamic country-name resolution: per-tag slot cache (200 ms
// throttle) over the generic construction pipeline. Depends only on
// injected interfaces (loc, entries) and data services; all tier
// cases live in the generated customizable localisation entries.
class NameResolver {
public:
    NameResolver(const CountryApi& countries, ILocDb& loc, IEntryEvaluator& entries, ShimConfig& config,
                 RankFloors& floors, RankData& ranks, Transliterate& translit, MapFit& mapfit)
        : countries_(countries), loc_(loc), entries_(entries), config_(config), floors_(floors),
          ranks_(ranks), translit_(translit), mapfit_(mapfit) {}
    const CString* resolve(const TagObj* tag, bool wantAdj, bool mapCtx = false, bool rivalCtx = false, bool headerCtx = false);
    // Short (plain base) name for tight lists (rival selection etc.)
    // that cannot fit full constructed titles.
    const CString* resolveShortName(const TagObj* tag);
    // Full constructed name wrapped (newline at word boundary) for the
    // diplomacy header label, whose box cannot show it on one line.
    const CString* resolveWrappedName(const TagObj* tag);
    // Full UI name for a live CCountry object (tooltip contexts that
    // compose rank + name themselves; see hooks.cpp). False when the
    // tag has no dynamic name (vanilla path kept).
    bool resolveFullForCountry(const void* country, CString& out);
    // Diplomacy view title: put the full country name in the
    // window_title object (vanilla shows HEADER_DIPLOMACY there).
    // Falls back to the engine's own GetDisplayedNameAndRank
    // composition for tags without a dynamic name.
    bool applyDiplomacyTitle(void* view, Fn_GetDisplayedNameAndRank origGDNAR);
private:
    struct Slot {
        std::string key;
        std::string name;
        std::string mapName;
        std::string plain;
        std::string header;
        std::string adj;
        uint64_t lastMs = 0;
        bool valid = false;
    };
    const CString* resolveLocked(const TagObj* tag, bool wantAdj, bool mapCtx, bool rivalCtx, bool headerCtx);
    CString applyConstruction(void* country, const CString& baseName, const CString& baseAdj,
                              bool* rankTemplateUsed, const std::string& tagStr,
                              const std::string& baseKey, std::string& govNameOut);
    const CountryApi& countries_;
    ILocDb& loc_;
    IEntryEvaluator& entries_;
    ShimConfig& config_;
    RankFloors& floors_;
    RankData& ranks_;
    Transliterate& translit_;
    MapFit& mapfit_;
    std::mutex mu_;
    std::vector<Slot> slots_;
    bool swept_ = false;
    const void* constrEntry_ = nullptr;
    const void* rankEntry_ = nullptr;
    const void* prefixEntry_ = nullptr;
    const void* flavourEntry_ = nullptr;
};
} // namespace dynname
