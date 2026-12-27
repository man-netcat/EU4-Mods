#pragma once
#include "config.h"
#include "engine_api.h"
#include "entries.h"
#include "live_rank.h"
#include "locdb.h"
#include "mapfit.h"
#include "rankdata.h"
#include "transliterate.h"
#include "types.h"
#include <array>
#include <cstdint>
#include <mutex>
#include <set>
#include <string>
#include <vector>

namespace dynname {
// Where a name is shown decides which form of it fits.
enum class NameForm {
    Full,      // "Kingdom of France"
    Adjective, // "French"
    Map,       // the full name if it is large enough there, else EU5's map label
    Short,     // "France": tight lists such as the rival selection and the declare-war entries
    Header,    // the full name with line breaks, for the diplomacy header
    Count
};

// Dynamic country names: one cached set of forms per tag (throttled) over the
// generic construction pipeline. All cases live in the generated customizable
// localisation entries.
class NameResolver {
public:
    NameResolver(const CountryApi& countries, ILocDb& loc, IEntryEvaluator& entries, ShimConfig& config,
                 RankFloors& floors, RankData& ranks, Transliterate& translit, MapFit& mapfit)
        : countries_(countries), loc_(loc), entries_(entries), config_(config), floors_(floors),
          ranks_(ranks), translit_(translit), mapfit_(mapfit) {}
    // nullptr keeps the engine's own name. The string is never changed or
    // freed: engine code holds on to the reference that GetName returns.
    const CString* resolve(const TagObj* tag, NameForm form);
    // Full name for a live CCountry (tooltips that put rank and name together
    // themselves; see hooks.cpp). False when the engine's name stays.
    bool resolveFullForCountry(const void* country, CString& out);
    // What the game stores as the name of a country made up while playing.
    CString shortName(const CString& name) { return ranks_.shortName(name); }
    // The engine's name-and-rank text has a second line for a subject:
    // "Tributary State of Lan Na". Our own names have none, so it goes.
    static void dropSubjectLine(CString& nameAndRank);
    // Puts the full country name in the diplomacy view's window_title (vanilla
    // shows HEADER_DIPLOMACY there). Without a dynamic name it uses the
    // engine's own rank-and-name text.
    bool applyDiplomacyTitle(void* view, Fn_GetDisplayedNameAndRank origGDNAR);
private:
    struct Slot {
        std::string key; // empty: the engine's name stays
        std::array<const CString*, (size_t)NameForm::Count> forms{};
        uint64_t lastMs = 0;
        bool valid = false;
    };
    // EU5 builds a title from country_name_construction and labels the map
    // with the "<construction>_map" text of the same construction.
    struct Construction {
        CString full;        // empty: just the base name
        CString map;         // empty: just the base name
        bool ranked = false; // the title carries a rank or adjective
    };
    const CString* resolveLocked(const TagObj* tag, NameForm form);
    bool evaluate(const TagObj& tag, const std::string& tagStr, void* country, Slot& slot);
    Construction construct(void* country, LiveRank& rank, const std::string& tagStr, const std::string& baseKey,
                           const CString& baseName, const CString& baseAdj, bool madeUp);
    bool fitsOnMap(int tagIdx, const std::string& tagStr, const CString& fullName, int rank);
    CString evalConfigured(const char* setting, const char* entryName, void* country);
    CString locOrEmpty(const std::string& key);
    bool isEyaletName(const CString& overrideKey);
    const CString* intern(const CString& s) { return &*strings_.insert(s).first; }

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
    std::set<CString> strings_;
    std::map<std::string, const void*> configured_;
    bool swept_ = false;
};
} // namespace dynname
