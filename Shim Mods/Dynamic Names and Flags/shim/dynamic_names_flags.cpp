// Dynamic Names and Flags - binary shim for EU4 1.37.5.0 (Linux, ELF EXEC non-PIE)
//
// Implements EU5-style engine-evaluated country names for EU4 WITHOUT script
// events/polling: hooks CCountryTag::GetName / GetAdjective, looks up a
// CCustomizableLocalisation entry (defined_text) named after the tag (or
// DynName_<TAG>), evaluates its triggers in a country CEventScope, and
// returns the resolved localisation string from shim-owned storage.
//
// Key design constraints (reverse-engineered from the eu4 binary):
//  - Never writes game state (no SetNameOverrideKey): returns references to
//    shim-owned per-tag CString slots. Presentation-only => MP-safe.
//  - Vanilla precedence preserved below script override: explicit
//    override_country_name, custom (CN) names and revolutionary names win
//    by returning the original function's result untouched.
//  - Re-entrancy guarded (trigger evaluation may itself fetch names).
//  - Evaluations throttled per tag (200 ms); results are a pure function
//    of synchronised state, so clients converge on the same display name.
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdarg>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <vector>
#include <sys/mman.h>
#include <unistd.h>
#include <limits.h>
#include <cmath>
#include <sys/stat.h>
#include <fstream>
#include <sstream>
#include <array>
#define STB_IMAGE_IMPLEMENTATION

// Assembly flag stubs (stubs.S) and their trampoline targets.
extern "C" {
void dynstub_GetFlag();
void dynstub_TagIndexToTextureIndex();
void dynstub_GetMatrixDimensions();
void dynstub_GetTexture();
void dynstub_HasFlag();
void* dynorig_GetFlag = nullptr;
void* dynorig_TagIndexToTextureIndex = nullptr;
void* dynorig_GetMatrixDimensions = nullptr;
void* dynorig_GetTexture = nullptr;
void* dynorig_HasFlag = nullptr;
int dynflag_g_fake = -1;
void* dynflag_g_tex = nullptr;
uint64_t dynflag_g_packed = 0;
int dynflag_resolve(int tagIdx);
}

namespace {

// ---- engine addresses (EU4 v1.37.5.0 Linux, verified by nm/objdump) ----
constexpr uintptr_t ADDR_GetName          = 0xf549c0; // CCountryTag::GetName(bool,bool,bool) const
constexpr uintptr_t ADDR_GetAdjective     = 0xf54ab6; // CCountryTag::GetAdjective() const
constexpr uintptr_t ADDR_GetLocKey        = 0x112a298; // CCustomizableLocalisation::GetLocalisationKey(CEventScope&) const
constexpr uintptr_t ADDR_ScopeCtor        = 0xd96534; // CEventScope::CEventScope(CCountryTag,int,int)
constexpr uintptr_t ADDR_ScopeDtor        = 0xd95756; // CEventScope::~CEventScope()
constexpr uintptr_t ADDR_ScopeSetTag      = 0x1388cf4; // CEventScope::SetCountryTag(CCountryTag)
constexpr uintptr_t ADDR_PdxLocalize      = 0x1feeaaf; // PdxLocalizeAndReplace(char const*, CPdxLocalizeKeyValuePair const*, int)
constexpr uintptr_t ADDR_ShouldUseCustom  = 0xfa5508; // CCountry::ShouldUseCustomName() const
constexpr uintptr_t ADDR_IsRevolutionary  = 0xfdfbc6; // CCountry::IsRevolutionary() const
constexpr uintptr_t ADDR_CountryDBInst    = 0x2fc52f8; // CCountryDataBase::_pInstance (void**)
constexpr uintptr_t ADDR_CustLocDBInst    = 0x2fc5770; // CCustomizableLocalisationDatabase::_pInstance (void**)
constexpr uintptr_t ADDR_GetFlag          = 0x1c45524; // CFlagTexturemap::GetFlag(int) const
constexpr uintptr_t ADDR_TagIndexToTexIdx = 0x1c4555c; // CFlagTexturemap::TagIndexToTextureIndex(int) const
constexpr uintptr_t ADDR_GetMatrixDim     = 0x1c4556a; // CFlagTexturemap::GetMatrixDimensions(int) const
constexpr uintptr_t ADDR_GetTexture       = 0x1c4558e; // CFlagTexturemap::GetTexture(int) const
constexpr uintptr_t ADDR_HasFlag          = 0x1c4b93a; // CFlagTexturemap::HasFlag(int) const
constexpr uintptr_t ADDR_NeedsUpdate      = 0x1c455a8; // CFlagTexturemap::NeedsUpdate(CString const&, CArray<CString> const&)
constexpr uintptr_t ADDR_VFSEnumFiles     = 0x2551f4a; // VFSGetEnumeratedFiles(char const*, CArray<CString>&, char const*, char const*, int)

// CCountry layout offsets (verified in CCountryTag::GetName disassembly)
constexpr size_t OFF_COUNTRY_OVERRIDEKEY  = 0x2638; // CString m_sNameOverrideKey
// CCountryDataBase layout
constexpr size_t OFF_DB_COUNTRIES         = 0xf8;   // CCountry** array
constexpr size_t OFF_DB_COUNTRYCOUNT      = 0xe0;   // int (compared against sign-extended tag index)

using CString = std::string;

struct TagObj { char chars[4]; int16_t index; };

using Fn_GetName      = const CString* (*)(const TagObj*, bool, bool, bool);
using Fn_GetAdjective = const CString* (*)(const TagObj*);
using Fn_GetLocKey    = CString (*)(const void* entry, const void* scope);
using Fn_PdxLocalize  = CString (*)(const char* key, const void* pairs, int);
using Fn_ScopeCtor    = void (*)(void* scope, uint64_t tag, int, int);
using Fn_ScopeSetTag  = void (*)(void* scope, uint64_t tag);
using Fn_ScopeDtor    = void (*)(void* scope);
using Fn_CountryBool  = bool (*)(const void* country);

auto* const fn_GetLocKey   = reinterpret_cast<Fn_GetLocKey>(ADDR_GetLocKey);
auto* const fn_PdxLocalize = reinterpret_cast<Fn_PdxLocalize>(ADDR_PdxLocalize);
auto* const fn_ScopeCtor   = reinterpret_cast<Fn_ScopeCtor>(ADDR_ScopeCtor);
auto* const fn_ScopeDtor   = reinterpret_cast<Fn_ScopeDtor>(ADDR_ScopeDtor);
auto* const fn_ScopeSetTag = reinterpret_cast<Fn_ScopeSetTag>(ADDR_ScopeSetTag);
auto* const fn_ShouldUseCustom = reinterpret_cast<Fn_CountryBool>(ADDR_ShouldUseCustom);
auto* const fn_IsRevolutionary = reinterpret_cast<Fn_CountryBool>(ADDR_IsRevolutionary);

Fn_GetName      orig_GetName = nullptr;
Fn_GetAdjective orig_GetAdjective = nullptr;

struct Slot {
    std::string key;       // last localisation key chosen by the entry ("" = none)
    std::string name;      // resolved display name for key (UI context)
    std::string mapName;   // map-context display name (small tags plain)
    std::string adj;       // resolved adjective for key + "_ADJ"
    uint64_t lastMs = 0;
    bool valid = false;
};

std::vector<Slot> g_slots;
std::mutex g_mu;
thread_local bool g_inHook = false;

FILE* g_log = nullptr;
void logline(const char* fmt, ...) {
    char buf[1024];
    va_list ap; va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    fprintf(stderr, "[dynname-core] %s\n", buf);
    if (!g_log) {
        const char* home = getenv("HOME");
        if (home) {
            std::string p = std::string(home) + "/dynamic_names_flags.log";
            g_log = fopen(p.c_str(), "a");
        }
    }
    if (g_log) { fprintf(g_log, "[dynname-core] %s\n", buf); fflush(g_log); }
}

uint64_t nowMs() {
    using namespace std::chrono;
    return duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count();
}

uint64_t tagWord(const TagObj* t) {
    uint64_t w = 0;
    memcpy(&w, t, sizeof(uint64_t) < 6 ? sizeof(uint64_t) : 6);
    return w;
}

// Find CCustomizableLocalisation* by entry name, mirroring
// CCK2Text::GetCustomizableLocalisationTarget (linear scan, name CString at +0x10).
const void* findEntry(const std::string& name) {
    void* db = *reinterpret_cast<void**>(ADDR_CustLocDBInst);
    if (!db) return nullptr;
    void** begin = *reinterpret_cast<void***>(db);
    void** end   = *reinterpret_cast<void***>((char*)db + 8);
    if (!begin || !end || end < begin) return nullptr;
    for (void** it = begin; it != end; ++it) {
        void* e = *it;
        if (!e) continue;
        const CString& n = *reinterpret_cast<const CString*>((char*)e + 0x10);
        if (n == name) return e;
    }
    return nullptr;
}

// Evaluate a CCustomizableLocalisation entry in a country scope.
// IMPORTANT: engine scopes carry the full 8 bytes at country+0x1c (tag
// chars+index plus trailing bytes). Trigger evaluation checks byte 7 of
// the tag word as a validity sentinel; a reconstructed word with zeroed
// padding makes every country trigger see an "invalid" scope. Load the
// word from the country object, exactly like
// CCK2Text::SetCustomTextContext does (mov 0x1c(%rax),%rsi).
CString evalEntry(const void* entry, void* country) {
    g_inHook = true;
    alignas(16) unsigned char scopeBuf[512];
    memset(scopeBuf, 0, sizeof(scopeBuf));
    uint64_t tw;
    memcpy(&tw, (char*)country + 0x1c, 8);
    fn_ScopeCtor(scopeBuf, tw, 0, 0);
    fn_ScopeSetTag(scopeBuf, tw);
    CString key = fn_GetLocKey(entry, scopeBuf);
    fn_ScopeDtor(scopeBuf);
    g_inHook = false;
    return key;
}

void* countryByIndex(int idx, int* countOut = nullptr) {
    void* db = *reinterpret_cast<void**>(ADDR_CountryDBInst);
    if (!db) return nullptr;
    void** countries = *reinterpret_cast<void***>((char*)db + OFF_DB_COUNTRIES);
    int count = *reinterpret_cast<int32_t*>((char*)db + OFF_DB_COUNTRYCOUNT);
    if (countOut) *countOut = count;
    if (!countries || idx < 0 || idx >= count) return nullptr;
    return countries[idx];
}

CString localizeKey(const std::string& key) {
    return fn_PdxLocalize(key.c_str(), nullptr, 0);
}

static void loadCoaDefsOnce();
extern std::string g_modRoot;
// Raw loc values for construction templates: PdxLocalizeAndReplace with
// no pairs returns "" (or worse) for values containing $VAR$ refs, so
// templates are read verbatim from our generated loc file instead.
std::map<std::string, std::string> g_rawLoc;
const std::string& rawLoc(const std::string& key) {
    static const std::string empty;
    static bool tried = false;
    if (!tried) {
        tried = true;
        loadCoaDefsOnce();
        // Load the EU5 base-name overrides first, then the dynamic loc
        // file (identical on the few overlapping keys). Base names must
        // come from this shipped map, not the engine loc table: the
        // engine returned vanilla "Candar" for CND despite zz defining
        // "Candarids" (verified in-game/logged), while HSN resolved
        // correctly through the same file.
        static const char* locFiles[] = {
            "/localisation/zz_eu5_base_names_l_english.yml",
            "/localisation/dynamic_names_flags_l_english.yml",
        };
        for (const char* locFile : locFiles) {
        std::ifstream in(g_modRoot + locFile);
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
            g_rawLoc[k2] = out;
        }
        }
    }
    auto it = g_rawLoc.find(key);
    return it != g_rawLoc.end() ? it->second : empty;
}
CString rawLocalize(const std::string& key) {
    const std::string& v = rawLoc(key);
    if (!v.empty()) return CString(v);
    return localizeKey(key);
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
CString resolveNestedRefs(CString text) {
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

// EU5 setup rank tiers per EU4 tag (tools/setup_ranks.txt, generated from
// EU5-1444 setup 10_countries.txt country_rank fields). Used only for
// bishopric rank texts: EU4's rank field does not distinguish EU5 county
// bishoprics from duchy bishoprics.
std::map<std::string, int> g_setupRanks;
void loadSetupRanksOnce() {
    static bool tried = false;
    if (tried) return;
    tried = true;
    std::ifstream in(g_modRoot + "/tools/setup_ranks.txt");
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream iss(line);
        std::string t; int r;
        if (iss >> t >> r) g_setupRanks[t] = r;
    }
}

// EU4 start ranks per tag (tools/eu4_ranks.txt, in-engine dump). Used
// with setup ranks to compute the virtual EU5 rank for flag entry
// evaluation: EU5 rank triggers were authored against EU5 setup
// tiers, but the EU4 rank field starts some tags a tier higher
// (e.g. OLD: EU5 county vs EU4 duchy), which would fire duchy+
// variants at game start. Virtual rank = setup + (live EU4 rank -
// EU4 start rank), clamped 0..3, patched into the rank field only
// for the flag entry evaluation (mirrored in the offline simulator).
std::map<std::string, int> g_eu4Ranks;
void loadEu4RanksOnce() {
    static bool tried = false;
    if (tried) return;
    tried = true;
    std::ifstream in(g_modRoot + "/tools/eu4_ranks.txt");
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream iss(line);
        std::string t; int r;
        if (iss >> t >> r) g_eu4Ranks[t] = r;
    }
}
using Fn_IsFreeCity = bool (*)(const void*);
static Fn_IsFreeCity fn_IsFreeCity = reinterpret_cast<Fn_IsFreeCity>(0xfdcda2);

std::set<std::string> g_hreTags;
void loadHreTagsOnce() {
    static bool tried = false;
    if (tried) return;
    tried = true;
    std::ifstream in(g_modRoot + "/tools/hre_tags.txt");
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream iss(line);
        std::string t;
        if (iss >> t) g_hreTags.insert(t);
    }
}

// Total development from the engine's cached per-religion dev array
// (CCountry+0x20c0 -> int[religion]; 63 EU4 religions). Used only for
// the >100 dev tier step on offset tags (EU4 has no county->duchy
// step for them; dev is the reachable EU5-tier equivalent).
static int countryDev(void* country) {
    if (!country) return 0;
    const int* arr = *reinterpret_cast<const int* const*>((char*)country + 0x20c0);
    if (!arr) return 0;
    int sum = 0;
    for (int i = 0; i < 63; ++i) {
        int v = arr[i];
        if (v < 0) v = 0;
        if (v > 5000) v = 5000;
        sum += v;
    }
    return sum;
}
// County-flavor demotion for name rank texts: tags whose EU5 setup
// rank is county (0) but EU4 start rank is duchy (1) - mostly HRE
// OPMs - pick their EU5 county flavor titles (Margraviate, County,
// Domain...) at virtual rank = setup + EU4 rank delta, clamped to
// [0, EU4 rank]. Free cities keep Free City duchy flavor; FRI keeps
// duchy tier (Frisian Freedom is a duchy text). Mirrored in the
// offline simulator (audit_strings.simulate_name).
static int virtualNameRank(void* country, const std::string& tagStr, int eu4Rank) {
    loadSetupRanksOnce();
    loadEu4RanksOnce();
    loadHreTagsOnce();
    auto itS = g_setupRanks.find(tagStr);
    auto itE = g_eu4Ranks.find(tagStr);
    if (itS == g_setupRanks.end() || itE == g_eu4Ranks.end()) return eu4Rank;
    if (itS->second != 0 || itE->second != 1) return eu4Rank;
    // County flavor titles are HRE-only; free-city status is dynamic
    // (EU4 reform stack), not a tag list: a tag that becomes a free
    // city keeps its Free City duchy title. FRI keeps duchy tier
    // (Frisian Freedom is a duchy text).
    if (tagStr == "FRI" || !g_hreTags.count(tagStr)) return eu4Rank;
    if (country && fn_IsFreeCity(country)) return eu4Rank;
    int v = itS->second + (eu4Rank - itE->second);
    if (countryDev(country) > 100) v += 1;
    if (v < 0) v = 0;
    if (v > eu4Rank) v = eu4Rank;
    return v;
}

static int virtualFlagRank(void* country, const std::string& tagStr, int eu4Rank) {
    loadSetupRanksOnce();
    loadEu4RanksOnce();
    auto itS = g_setupRanks.find(tagStr);
    auto itE = g_eu4Ranks.find(tagStr);
    if (itS == g_setupRanks.end() || itE == g_eu4Ranks.end()) return eu4Rank;
    int v = itS->second + (eu4Rank - itE->second);
    if (itS->second != itE->second && countryDev(country) > 100) v += 1;
    if (v < 0) v = 0;
    if (v > 3) v = 3;
    return v;
}

CString applyConstruction(void* country, const CString& baseName, const CString& baseAdj, bool* rankTemplateUsed = nullptr, const std::string& tagStr = "", const std::string& baseKey = "") {
    // Rank comes from the EU4 country rank field as-is (inferred in-game
    // by the engine from EU4 history/reforms/decisions). The only floor
    // is the adjudicated MAM kingdom tier (no duchy-tier Mamluk rank text
    // exists in EU5-1444). EU5 setup ranks are used ONLY for bishopric
    // tier re-evaluation below (EU4's field cannot distinguish them).
    int crank0 = *reinterpret_cast<int*>((char*)country + 0x2838);
    int rankFloor = (tagStr == "MAM") ? 2 : 0;
    struct RankGuard { void* c; int saved; ~RankGuard() { *reinterpret_cast<int*>((char*)c + 0x2838) = saved; } };
    RankGuard guard{country, crank0};
    int effRank = virtualNameRank(country, tagStr, crank0);
    if (rankFloor > effRank) effRank = rankFloor;
    if (effRank != crank0) *reinterpret_cast<int*>((char*)country + 0x2838) = effRank;
    static const void* constrEntry = nullptr;
    static const void* rankEntry = nullptr;
    static const void* prefixEntry = nullptr;
    if (!constrEntry) constrEntry = findEntry("country_name_construction");
    if (!rankEntry) rankEntry = findEntry("country_rank_name");
    if (!prefixEntry) prefixEntry = findEntry("country_flavor_prefix");
    if (!constrEntry) return CString();
    CString ckey = evalEntry(constrEntry, country);
    if (ckey.empty()) return CString();
    CString text = resolveNestedRefs(rawLocalize(ckey));
    CString rankText;
    CString rkey;
    if (rankEntry) {
        rkey = evalEntry(rankEntry, country);
        if (!rkey.empty()) rankText = resolveNestedRefs(rawLocalize(rkey));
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
        CString v = rawLocalize(k);
        return (v.empty() || v == k) ? CString() : resolveNestedRefs(v);
    };
    if (prefixEntry) {
        CString pkey = evalEntry(prefixEntry, country);
        if (!pkey.empty()) prefixText = locOrEmpty(pkey);
    }
    // Bishopric tier from EU5 setup rank: if the rank entry chose a
    // bishopric text under the EU4 rank field, re-evaluate all three
    // entries with the EU5 setup rank patched in (Strasbourg county vs
    // Trier duchy). Data: tools/setup_ranks.txt (EU5 setup 10_countries).
    if (rkey.find("_bishopric") != std::string::npos) {
        loadSetupRanksOnce();
        auto itR = g_setupRanks.find(tagStr);
        if (itR != g_setupRanks.end()) {
            int* rankField = reinterpret_cast<int*>((char*)country + 0x2838);
            int savedRank = *rankField;
            if (itR->second != savedRank) {
                *rankField = itR->second;
                CString c2 = evalEntry(constrEntry, country);
                if (!c2.empty()) { ckey = c2; text = resolveNestedRefs(rawLocalize(ckey)); }
                if (rankEntry) {
                    CString r2 = evalEntry(rankEntry, country);
                    if (!r2.empty()) { rkey = r2; rankText = resolveNestedRefs(rawLocalize(rkey)); }
                }
                if (prefixEntry) {
                    CString p2 = evalEntry(prefixEntry, country);
                    prefixText = p2.empty() ? CString() : locOrEmpty(p2);
                }
                *rankField = savedRank;
            }
        }
    }
    // Report whether this template is rank-based (for map-context rule:
    // small tags show plain names on the map, full titles in the UI).
    if (rankTemplateUsed)
        *rankTemplateUsed = (text.find("$RANK$") != std::string::npos ||
                             text.find("$ADJ$") != std::string::npos);
    // Guard: military-order ranks stay plain (their EU4 base names already
    // carry the order title: Teutonic Order, Livonian Order). Names
    // already carrying a rank word are handled EU5-style via identity
    // construction texts (country_name_construction_name) in the entry.
    if (rkey.find("_order") != std::string::npos) return CString();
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
        CString ak = rawLocalize(bk + "_THE");
        if (!ak.empty() && ak != bk + "_THE") articleText = resolveNestedRefs(ak);
        if (articleText.empty() && bk != tagStr) {
            CString ak2 = rawLocalize(tagStr + "_THE");
            if (!ak2.empty() && ak2 != tagStr + "_THE") articleText = resolveNestedRefs(ak2);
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

// EU4 bitmap fonts ([256] glyph table, parser rejects id > 255)
// cannot represent codepoints above U+00FF: wide chars in our computed
// names would render as white squares. Transliterate them to their
// base Latin letter (or drop when unmapped) so every returned string
// is representable in EU4's bitmap fonts (map and UI). Codepoints
// <= 255 pass through untouched.
static std::string transliterateWide(const std::string& in) {
    std::string out;
    out.reserve(in.size());
    for (size_t i = 0; i < in.size();) {
        unsigned char c = (unsigned char)in[i];
        if (c < 0x80) { out.push_back(in[i]); ++i; continue; }
        uint32_t cp = 0; size_t len = 0;
        if ((c & 0xe0) == 0xc0) { cp = c & 0x1f; len = 2; }
        else if ((c & 0xf0) == 0xe0) { cp = c & 0x0f; len = 3; }
        else if ((c & 0xf8) == 0xf0) { cp = c & 0x07; len = 4; }
        else { ++i; continue; } // stray continuation byte: drop
        if (i + len > in.size()) break;
        bool okUtf8 = true;
        for (size_t k = 1; k < len; ++k) {
            unsigned char cc = (unsigned char)in[i + k];
            if ((cc & 0xc0) != 0x80) { okUtf8 = false; break; }
            cp = (cp << 6) | (cc & 0x3f);
        }
        if (!okUtf8) { ++i; continue; }
        i += len;
        if (cp <= 0xff) { out.append(in.substr(i - len, len)); continue; }
        const char* rep = nullptr;
        switch (cp) {
            case 256: case 258: case 260: rep = "A"; break;
            case 257: case 259: case 261: rep = "a"; break;
            case 262: case 264: case 266: case 268: rep = "C"; break;
            case 263: case 265: case 267: case 269: rep = "c"; break;
            case 270: case 272: rep = "D"; break;
            case 271: case 273: rep = "d"; break;
            case 274: case 276: case 278: case 280: case 282: rep = "E"; break;
            case 275: case 277: case 279: case 281: case 283: rep = "e"; break;
            case 284: case 286: case 288: case 290: rep = "G"; break;
            case 285: case 287: case 289: case 291: rep = "g"; break;
            case 292: case 294: rep = "H"; break;
            case 293: case 295: rep = "h"; break;
            case 296: case 298: case 300: case 302: case 304: rep = "I"; break;
            case 297: case 299: case 301: case 303: case 305: rep = "i"; break;
            case 306: rep = "IJ"; break;
            case 307: rep = "ij"; break;
            case 308: rep = "J"; break;
            case 309: rep = "j"; break;
            case 310: case 312: rep = "K"; break;
            case 311: rep = "k"; break;
            case 313: case 315: case 317: case 319: case 321: rep = "L"; break;
            case 314: case 316: case 318: case 320: case 322: rep = "l"; break;
            case 323: case 325: case 327: case 330: rep = "N"; break;
            case 324: case 326: case 328: case 329: case 331: rep = "n"; break;
            case 332: case 334: case 336: rep = "O"; break;
            case 333: case 335: case 337: rep = "o"; break;
            case 338: rep = "OE"; break;
            case 339: rep = "oe"; break;
            case 340: case 342: case 344: rep = "R"; break;
            case 341: case 343: case 345: rep = "r"; break;
            case 346: case 348: case 350: case 352: rep = "S"; break;
            case 347: case 349: case 351: case 353: rep = "s"; break;
            case 354: case 356: case 358: rep = "T"; break;
            case 355: case 357: case 359: rep = "t"; break;
            case 360: case 362: case 364: case 366: case 368: case 370: rep = "U"; break;
            case 361: case 363: case 365: case 367: case 369: case 371: rep = "u"; break;
            case 372: rep = "W"; break;
            case 373: rep = "w"; break;
            case 374: rep = "Y"; break;
            case 375: rep = "y"; break;
            case 376: rep = "Y"; break;
            case 377: case 379: case 381: rep = "Z"; break;
            case 378: case 380: case 382: rep = "z"; break;
            case 383: rep = "s"; break;
            case 464: rep = "I"; break;
            case 465: rep = "i"; break;
            case 466: rep = "U"; break;
            case 467: rep = "u"; break;
            case 699: case 8216: case 8217: rep = "'"; break;
            case 7693: rep = "d"; break;
            case 7841: rep = "a"; break;
            case 7879: rep = "e"; break;
            case 8211: case 8212: rep = "-"; break;
            case 8220: case 8221: rep = "\""; break;
            case 8230: rep = "..."; break;
            default: rep = ""; break; // unmapped wide char: drop, never tofu
        }
        out += rep;
    }
    return out;
}

// Returns pointer to shim-owned slot string for this tag's dynamic name, or
// nullptr to fall through to the original engine result.
// Caller must hold g_mu (see resolveDynamic wrapper below).
const CString* resolveDynamicLocked(const TagObj* tag, bool wantAdj, bool mapCtx = false) {
    if (g_inHook) return nullptr;
    if (tag->index < 0) return nullptr;

    char tagbuf[5] = {0, 0, 0, 0, 0};
    memcpy(tagbuf, tag->chars, 4);
    std::string tagStr(tagbuf);
    if (g_slots.capacity() < 8192) g_slots.reserve(8192);
    if ((size_t)tag->index >= g_slots.size()) g_slots.resize(tag->index + 1);
    Slot& slot = g_slots[tag->index];
    uint64_t now = nowMs();
    if (slot.valid && now - slot.lastMs < 200) {
        if (slot.key.empty()) return nullptr;
        return wantAdj ? &slot.adj : (mapCtx ? &slot.mapName : &slot.name);
    }
    auto negative = [&]() {
        slot.key.clear(); slot.valid = true; slot.lastMs = now; return nullptr;
    };

    const void* entry = findEntry(tagStr);
    if (!entry) entry = findEntry("DynName_" + tagStr);

    void* country = countryByIndex(tag->index);
    if (!country) return negative();

    CString key;
    if (entry) {
        // Vanilla precedence: script override, custom CN names, revolutionary names.
        // (Only when a dynamic entry exists - avoids touching guard functions
        // in contexts the original code would short-circuit.)
        const CString& ovk = *reinterpret_cast<const CString*>((char*)country + OFF_COUNTRY_OVERRIDEKEY);
        if (!ovk.empty()) return negative();
        if (fn_ShouldUseCustom(country)) return negative();
        if (fn_IsRevolutionary(country)) return negative();
        key = evalEntry(entry, country);
    }

    slot.lastMs = now;
    slot.valid = true;
    // Base name: dynamic entry result if any, else the tag's own loc key.
    // Resolved through the shipped raw loc map first (zz EU5 base names
    // + dynamic loc): the engine loc table returned vanilla "Candar"
    // for CND even though zz defines "Candarids".
    CString baseName = key.empty() ? rawLocalize(tagStr) : rawLocalize(key);
    CString baseAdj = key.empty() ? rawLocalize(tagStr + "_ADJ") : rawLocalize(key + "_ADJ");
    // Lone $loc_key$ base values (EU5 scripted loc, e.g. ILK -> "$ilkhanate$"):
    // resolve through the raw loc map; unresolved ones fall back below.
    if (baseName.find('$') != std::string::npos) baseName = resolveNestedRefs(baseName);
    if (baseAdj.find('$') != std::string::npos) baseAdj = resolveNestedRefs(baseAdj);
    // EU5 rank construction on top ("Kingdom of X" etc.), picked by the
    // construction/rank entries from live country state (rank, gov, ...).
    bool rankTemplate = false;
    CString constructed = applyConstruction(country, baseName, baseAdj, &rankTemplate, tagStr, key.empty() ? tagStr : key);
    if (key.empty() && constructed.empty()) {
        slot.key.clear(); slot.name = baseName; slot.mapName = baseName; slot.adj = baseAdj;
        return nullptr; // vanilla path, unchanged
    }
    CString finalName = constructed.empty() ? baseName : constructed;
    // Never display an unresolved $var$: fall back to the vanilla path.
    if (finalName.find('$') != std::string::npos) return negative();
    // Map context: small tags (below kingdom tier) show the plain name;
    // big tags show the full title. UI context always shows the full name.
    int crank = *reinterpret_cast<int*>((char*)country + 0x2838);
    if (tagStr == "MAM" && crank < 2) crank = 2; // effective rank (see applyConstruction)
    CString mapName = (crank < 2 && rankTemplate) ? baseName : finalName;
    finalName = CString(transliterateWide(finalName));
    mapName = CString(transliterateWide(mapName));
    baseAdj = CString(transliterateWide(baseAdj));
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

const CString* resolveDynamic(const TagObj* tag, bool wantAdj, bool mapCtx = false) {
    if (g_inHook) return nullptr;
    if (tag->index < 0) return nullptr;
    std::lock_guard<std::mutex> lock(g_mu);
    static bool s_swept = false;
    if (!s_swept && getenv("DYN_VERIFY_ALL")) {
        s_swept = true;
        int count = 0;
        (void)countryByIndex(0, &count);
        logline("verify-sweep: names for %d tags", count);
        for (int i = 0; i < count; ++i) {
            void* c = countryByIndex(i);
            if (!c) continue;
            TagObj t;
            memcpy(t.chars, (char*)c + 0x1c, 4);
            t.index = (int16_t)i;
            resolveDynamicLocked(&t, false, false);
        }
        logline("verify-sweep: names done");
    }
    return resolveDynamicLocked(tag, wantAdj, mapCtx);
}

const CString* hook_GetName(const TagObj* self, bool a, bool b, bool c) {
    // Map-name generation lives in CEU3GraphicalMap::SetMapNameMode
    // (0x1c29bd0-0x1c2c3b4): calls from there are map context.
    uintptr_t ra = (uintptr_t)__builtin_return_address(0);
    bool isMap = (ra >= 0x1c29bd0 && ra < 0x1c2c3b4);
    if (const CString* dyn = resolveDynamic(self, false, isMap)) return dyn;
    return orig_GetName(self, a, b, c);
}
const CString* hook_GetAdjective(const TagObj* self) {
    if (const CString* dyn = resolveDynamic(self, true)) return dyn;
    return orig_GetAdjective(self);
}

// ---- dynamic flags ----
// EU5 flag_definitions equivalent, EU4-asset edition:
//  * Registration (components-only): no flag files are shipped or packed.
//    The wanted def is composed in memory from gfx/coa_blocks/ components
//    and uploaded as its own TextureGFX (see getOrCreateCustomTexture).
//    The variant key is the def key, e.g. WLS_welsh.
//  * Selection (trigger-driven): a defined_text entry named flag_<TAG>
//    whose texts' localisation_key values are variant keys (same keys as
//    the name entry, e.g. WLS_welsh). First matching text wins (priority
//    order = EU5 priority), last text (conventionally the tag itself) is
//    the fallback. Evaluated live in dynflag_resolve (called from asm
//    stubs); -1 = keep original tag index.
struct FlagSlot {
    std::string key;     // chosen flag key ("" = no dynamic flag this eval)
    int fakeIdx = -1;    // extended slot-array index of the variant, or -1
    void* custTex = nullptr; // composed custom texture for custKey, or nullptr
    std::string custKey;
    uint64_t lastMs = 0;
    bool valid = false;
};
// Set by resolvers, read by asm stubs after register restore.
// (Defined at file scope below: inside the anonymous namespace these
// would get internal linkage and fail to link from stubs.o.)
std::vector<FlagSlot> g_flagSlots;
std::map<std::string, int> g_variantRegistry; // stem -> fake slot-array index
thread_local bool g_inFlagHook = false;

using Fn_VFSEnum = void (*)(const char* dir, std::vector<CString>& out, const char* ext, const char* sub, int flags);
auto* const fn_VFSEnum = reinterpret_cast<Fn_VFSEnum>(ADDR_VFSEnumFiles);
using Fn_VFSGetLoc2 = CString (*)(const CString&);
auto* const fn_VFSGetLoc2 = reinterpret_cast<Fn_VFSGetLoc2>(0x2551926);

// ---- Pre-rendered flags (no runtime composition) -------------------------
// The mod ships only pre-rendered gfx/flags/<stem>.tga files (generated
// offline by tools/build_flag_tgas.py from EU5/EU5-1444 defs). At runtime
// the shim loads the wanted per-def/stem file through the engine texture
// handler (AddTexture + GetTexture, the 566525d route): variant picks
// load gfx/flags/<defkey>.tga, base picks load gfx/flags/<tag>.tga (the
// stem file, whose artwork may differ from the plain defkey file for
// force-template codes -- e.g. SZO loads SZO.tga with scripted SAL art,
// while SAL.tga holds the Salish template art for the disc atlas).
std::string g_modRoot;
static bool g_coaGenerated = false;
std::map<std::string, std::string> g_coaManifest; // file stem -> resolution def key
std::map<std::string, void*> g_coaGpuCache;       // file key -> TextureGFX*
std::set<std::string> g_eu4ctxStems;              // stems keeping vanilla EU4 disc art
std::mutex g_coaMu;

// Load manifest + EU4ctx list once (runtime lookups only).
static void loadCoaDefsOnce() {
    if (g_coaGenerated) return;
    g_coaGenerated = true;
    CString loc = fn_VFSGetLoc2(CString("tools/flag_manifest.txt"));
    std::string root = loc;
    auto slash = root.rfind('/');
    if (slash != std::string::npos && root.find(".txt") != std::string::npos) root = root.substr(0, slash);
    g_modRoot = root;
    std::ifstream man(root + "/tools/flag_manifest.txt");
    if (!man) { logline("coa-compose: no manifest (root=%s)", root.c_str()); return; }
    std::string line;
    while (std::getline(man, line)) {
        std::istringstream ss(line);
        std::string stem, defkey;
        if (ss >> stem >> defkey) g_coaManifest[stem] = defkey;
    }
    {
        std::ifstream ex(root + "/tools/eu4ctx_stems.txt");
        std::string s2;
        while (std::getline(ex, s2)) {
            if (!s2.empty() && s2.back() == '\r') s2.pop_back();
            if (!s2.empty()) g_eu4ctxStems.insert(s2);
        }
    }
    logline("coa-compose: manifest=%zu eu4ctx=%zu", g_coaManifest.size(), g_eu4ctxStems.size());
}

// Load a pre-rendered flag file through the engine texture handler
// (cached per file key; failures NOT cached, disc atlas is fallback).
// texmap embedded in CEU3Graphics at +0x32608; handler at graphics+0x458.
static void* getOrCreateCustomTexture(const std::string& fileKey, void* texmap, const std::string& stem = "") {
    (void)stem;
    if (!texmap || fileKey.empty()) return nullptr;
    std::lock_guard<std::mutex> lock(g_coaMu);
    auto it = g_coaGpuCache.find(fileKey);
    if (it != g_coaGpuCache.end()) return it->second;
    void* graphics = (char*)texmap - 0x32608;
    void* handler = *reinterpret_cast<void**>((char*)graphics + 0x458);
    if (!handler) {
        logline("coa-compose: no texture handler for %s (retry later)", fileKey.c_str());
        return nullptr;
    }
    const std::string rel = "gfx/flags/" + fileKey + ".tga";
    using Fn_AddTex = int (*)(void*, const CString&, bool, bool, bool, bool, bool, bool, bool, unsigned int);
    auto fnAdd = reinterpret_cast<Fn_AddTex>(0x22a8504);
    int idx = fnAdd(handler, CString(rel), true, true, false, false, false, true, false, 0);
    void* tex = nullptr;
    if (idx >= 0) {
        using Fn_GetTexH = void* (*)(void*, int);
        auto fnGet = reinterpret_cast<Fn_GetTexH>(0x22a8a2e);
        tex = fnGet(handler, idx);
    }
    logline("coa-compose: AddTexture %s -> idx %d tex %p", fileKey.c_str(), idx, tex);
    if (!tex) {
        logline("coa-compose: texture creation failed for %s", fileKey.c_str());
        return nullptr;
    }
    g_coaGpuCache[fileKey] = tex;
    return tex;
}

// Called from hook_NeedsUpdate (before the original runs). Pre-rendered
// flag files were written at load (before the engine enumerated mods),
// so the engine packs them itself; dynamic flags are served by loading
// the pre-rendered per-def file through the texture handler.
void registerVariants(void* texmap, std::vector<CString>* files) {
    (void)texmap; (void)files;
    loadCoaDefsOnce();
}

using Fn_NeedsUpdate = bool (*)(void* self, const CString& folder, std::vector<CString>* files);
Fn_NeedsUpdate orig_NeedsUpdate = nullptr;
bool hook_NeedsUpdate(void* self, const CString& folder, std::vector<CString>* files) {
    if (folder.find("flags") != std::string::npos) registerVariants(self, files);
    return orig_NeedsUpdate(self, folder, files);
}

struct ResolvedFlag {
    int fake = -1;
    void* tex = nullptr;
    std::string key;
};

// Caller must hold g_mu (see resolveFlag wrapper below).
static ResolvedFlag resolveFlagLocked(void* texmap, int tagIdx) {
    dynflag_g_tex = nullptr;
    dynflag_g_fake = -1;
    dynflag_g_packed = 0;
    ResolvedFlag r;
    if (g_inFlagHook || g_inHook || tagIdx < 0) return r;
    loadCoaDefsOnce();
    if (g_flagSlots.capacity() < 8192) g_flagSlots.reserve(8192);
    if ((size_t)tagIdx >= g_flagSlots.size()) g_flagSlots.resize(tagIdx + 1);
    FlagSlot& slot = g_flagSlots[tagIdx];
    uint64_t now = nowMs();
    if (slot.valid && now - slot.lastMs < 200) {
        r.fake = slot.fakeIdx; r.tex = slot.custTex; r.key = slot.key;
        dynflag_g_fake = r.fake; dynflag_g_tex = r.tex;
        dynflag_g_packed = r.tex ? (1ULL << 63) : 0;
        return r;
    }
    auto finish = [&](ResolvedFlag rr) {
        slot.key = rr.key; slot.fakeIdx = rr.fake; slot.custTex = rr.tex;
        slot.custKey = rr.tex ? rr.key : std::string();
        slot.valid = true; slot.lastMs = now;
        dynflag_g_fake = rr.fake; dynflag_g_tex = rr.tex;
        dynflag_g_packed = rr.tex ? (1ULL << 63) : 0;
        return rr;
    };
    void* country = countryByIndex(tagIdx);
    if (!country) return finish(r);
    char tagbuf[5] = {0, 0, 0, 0, 0};
    memcpy(tagbuf, (char*)country + 0x1c, 4);
    std::string tagStr(tagbuf);

    std::string dynKey;
    const void* entry = findEntry("flag_" + tagStr);
    if (entry && !fn_IsRevolutionary(country)) {
        int* rankField = reinterpret_cast<int*>((char*)country + 0x2838);
        int savedRank = *rankField;
        int virtRank = virtualFlagRank(country, tagStr, savedRank);
        if (virtRank != savedRank) *rankField = virtRank;
        g_inFlagHook = true;
        dynKey = evalEntry(entry, country);
        g_inFlagHook = false;
        *rankField = savedRank;
    }
    if (getenv("DYN_RANK_DUMP")) {
        static std::set<std::string> s_dumped;
        if (!s_dumped.count(tagStr)) {
            s_dumped.insert(tagStr);
            logline("rank-dump: %s %d", tagStr.c_str(), *reinterpret_cast<int*>((char*)country + 0x2838));
        }
    }
    // Pre-rendered files first: a variant dynKey loads its own per-def
    // file; the base pick (dynKey empty, == tag, or == the manifest's
    // resolved def for this tag) loads the tag stem file (correct
    // per-stem artwork, e.g. SZO.tga holds scripted SAL art for Saluzzo
    // while SAL.tga holds Salish template art). EU4ctx stems keep their
    // pre-rendered vanilla-art disc files.
    std::string want;
    {
        std::string resolvedDef = g_coaManifest.count(tagStr) ? g_coaManifest[tagStr] : "";
        if (resolvedDef.size() > 9 && resolvedDef.substr(resolvedDef.size() - 9) == "_template")
            resolvedDef = resolvedDef.substr(0, resolvedDef.size() - 9);
        if (!dynKey.empty() && dynKey != tagStr && dynKey != resolvedDef) want = dynKey;
        else if (g_coaManifest.count(tagStr)) want = tagStr;
        else if (!dynKey.empty() && dynKey != tagStr) want = dynKey;
    }
    int rank = *reinterpret_cast<int*>((char*)country + 0x2838);
    if (!want.empty() && texmap && !g_eu4ctxStems.count(tagStr)) {
        void* tex = getOrCreateCustomTexture(want, texmap, tagStr);
        if (tex) {
            r.tex = tex; r.key = want;
            logline("flag tag %s -> custom %s (rank %d)", tagStr.c_str(), want.c_str(), rank);
            return finish(r);
        }
    }
    // Disc fallback (engine wide atlas of pre-rendered files): used when
    // the handler texture is unavailable (no texmap/handler yet), for
    // EU4ctx stems, and for tags with no manifest entry.
    r.key = dynKey;
    if (!dynKey.empty() && dynKey != tagStr && dynKey != slot.key)
        logline("flag tag %s -> key %s: keeping disc flag (rank %d)", tagStr.c_str(), dynKey.c_str(), rank);
    return finish(r);
}

static ResolvedFlag resolveFlag(void* texmap, int tagIdx) {
    if (g_inFlagHook || g_inHook || tagIdx < 0) {
        dynflag_g_tex = nullptr;
        dynflag_g_fake = -1;
        dynflag_g_packed = 0;
        return ResolvedFlag();
    }
    std::lock_guard<std::mutex> lock(g_mu);
    static bool s_swept = false;
    if (!s_swept && texmap && getenv("DYN_VERIFY_ALL")) {
        s_swept = true;
        int count = 0;
        (void)countryByIndex(0, &count);
        logline("verify-sweep: flags for %d tags", count);
        for (int i = 0; i < count; ++i) resolveFlagLocked(texmap, i);
        logline("verify-sweep: flags done");
    }
    return resolveFlagLocked(texmap, tagIdx);
}

extern "C" void* dynflag_getTexture(void* texmap, int tagIdx) {
    auto r = resolveFlag(texmap, tagIdx);
    return r.tex;
}
extern "C" uint64_t dynflag_getFlagPacked(void* texmap, int tagIdx) {
    resolveFlag(texmap, tagIdx);
    return dynflag_g_packed;
}
extern "C" int dynflag_resolve(int tagIdx) {
    auto r = resolveFlag(nullptr, tagIdx);
    return r.fake;
}



// ---- inline hook machinery ----
unsigned char* g_lowPage = nullptr;

bool rel32Fits(uintptr_t from, uintptr_t to) {
    int64_t d = (int64_t)to - (int64_t)(from + 5);
    return d >= INT32_MIN && d <= INT32_MAX;
}

bool installHook(uintptr_t target, void* hookFunc, int stolenLen, void** trampolineOut, unsigned char* page) {
    unsigned char* t = page;
    // entry stub (jumped to from target): movabs rax, hookFunc ; jmp rax
    unsigned char* p = t;
    *p++ = 0x48; *p++ = 0xB8; memcpy(p, &hookFunc, 8); p += 8;
    *p++ = 0xFF; *p++ = 0xE0;
    // alignment pad
    while ((uintptr_t)p % 16) *p++ = 0xCC;
    unsigned char* origStub = p;
    memcpy(p, (void*)target, stolenLen); p += stolenLen;
    *p++ = 0xE9;
    // rel32 is relative to the end of the jmp instruction (disp field + 4)
    int32_t back = (int32_t)((int64_t)(target + stolenLen) - (int64_t)((uintptr_t)p + 4));
    memcpy(p, &back, 4); p += 4;
    __builtin___clear_cache((char*)t, (char*)p);

    if (!rel32Fits(target, (uintptr_t)t)) { logline("rel32 overflow for target %p", (void*)target); return false; }

    uintptr_t pageBase = target & ~uintptr_t(4095);
    if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        logline("mprotect failed for %p", (void*)target); return false;
    }
    unsigned char* dst = (unsigned char*)target;
    int32_t rel = (int32_t)((int64_t)(uintptr_t)t - (int64_t)(target + 5));
    dst[0] = 0xE9; memcpy(dst + 1, &rel, 4);
    for (int i = 5; i < stolenLen; ++i) dst[i] = 0x90;
    __builtin___clear_cache((char*)target, (char*)target + stolenLen);
    mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
    *trampolineOut = origStub;
    return true;
}

bool allocLowPage() {
    const uintptr_t hints[] = {0x08000000, 0x10000000, 0x20000000, 0x30000000, 0x01000000};
    for (uintptr_t h : hints) {
        void* m = mmap((void*)h, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                       MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (m == MAP_FAILED) continue;
        if (rel32Fits(ADDR_GetName, (uintptr_t)m) && rel32Fits(ADDR_GetAdjective, (uintptr_t)m)) {
            g_lowPage = (unsigned char*)m;
            logline("trampoline page at %p", m);
            return true;
        }
        munmap(m, 4096);
    }
    logline("could not allocate low trampoline page");
    return false;
}

__attribute__((constructor)) void init() {
    char exe[PATH_MAX] = {0};
    ssize_t n = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
    if (n <= 0 || !strstr(exe, "eu4")) return; // only when preloaded into eu4 itself

    static const unsigned char expectGetName[] = {0x55,0x41,0x57,0x41,0x56,0x41,0x54,0x53};
    static const unsigned char expectGetAdj[]  = {0x41,0x57,0x41,0x56,0x53};
    bool okName = memcmp((void*)ADDR_GetName, expectGetName, sizeof(expectGetName)) == 0;
    bool okAdj  = memcmp((void*)ADDR_GetAdjective, expectGetAdj, sizeof(expectGetAdj)) == 0;
    logline("loaded into %s; GetName bytes %s, GetAdjective bytes %s", exe,
            okName ? "OK" : "MISMATCH", okAdj ? "OK" : "MISMATCH");
    if (!okName && !okAdj) return;
    if (!allocLowPage()) return;

    unsigned char* firstPage = g_lowPage;
    void* m2 = mmap((void*)0x09000000, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                    MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (m2 == MAP_FAILED || !rel32Fits(ADDR_GetAdjective, (uintptr_t)m2)) m2 = nullptr;

    if (okName) {
        if (installHook(ADDR_GetName, (void*)&hook_GetName, 8, (void**)&orig_GetName, firstPage))
            logline("hooked CCountryTag::GetName");
    }
    if (okAdj && m2) {
        if (installHook(ADDR_GetAdjective, (void*)&hook_GetAdjective, 5, (void**)&orig_GetAdjective, (unsigned char*)m2))
            logline("hooked CCountryTag::GetAdjective");
    }

    // --- dynamic flag hooks (CFlagTexturemap) ---
    struct FlagHook { uintptr_t addr; void* stub; void** orig; int stolen; unsigned char expect[6]; const char* name; };
    static const FlagHook flagHooks[] = {
        {ADDR_GetFlag,          (void*)&dynstub_GetFlag,          &dynorig_GetFlag,          6, {0x89,0xf0,0x48,0x8b,0x4f,0x18}, "GetFlag"},
        {ADDR_TagIndexToTexIdx, (void*)&dynstub_TagIndexToTextureIndex, &dynorig_TagIndexToTextureIndex, 6, {0x89,0xf0,0x48,0x8b,0x4f,0x30}, "TagIndexToTextureIndex"},
        {ADDR_GetMatrixDim,     (void*)&dynstub_GetMatrixDimensions, &dynorig_GetMatrixDimensions, 6, {0x89,0xf0,0x48,0x8b,0x4f,0x18}, "GetMatrixDimensions"},
        {ADDR_GetTexture,       (void*)&dynstub_GetTexture,       &dynorig_GetTexture,       6, {0x89,0xf0,0x48,0x8b,0x4f,0x18}, "GetTexture"},
        {ADDR_HasFlag,          (void*)&dynstub_HasFlag,          &dynorig_HasFlag,          5, {0x89,0xf0,0x48,0x8b,0x0f,0x00}, "HasFlag"},
    };
    uintptr_t hints[] = {0x0a000000, 0x0b000000, 0x0c000000, 0x0d000000, 0x0e000000};
    for (int i = 0; i < 5; ++i) {
        const FlagHook& h = flagHooks[i];
        if (memcmp((void*)h.addr, h.expect, h.stolen) != 0) {
            logline("flag hook %s: prologue MISMATCH, skipped", h.name);
            continue;
        }
        void* pg = mmap((void*)hints[i], 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (pg == MAP_FAILED || !rel32Fits(h.addr, (uintptr_t)pg)) {
            logline("flag hook %s: no trampoline page", h.name);
            continue;
        }
        if (installHook(h.addr, h.stub, h.stolen, h.orig, (unsigned char*)pg))
            logline("hooked CFlagTexturemap::%s", h.name);
    }


    // NeedsUpdate hook: registers variant flag files into the atlas build.
    {
        static const unsigned char expectNU[] = {0x55,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53};
        void* pg = mmap((void*)0x0f000000, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (memcmp((void*)ADDR_NeedsUpdate, expectNU, sizeof(expectNU)) != 0) {
            logline("NeedsUpdate: prologue MISMATCH, skipped");
        } else if (pg == MAP_FAILED || !rel32Fits(ADDR_NeedsUpdate, (uintptr_t)pg)) {
            logline("NeedsUpdate: no trampoline page");
        } else if (installHook(ADDR_NeedsUpdate, (void*)&hook_NeedsUpdate, 10, (void**)&orig_NeedsUpdate, (unsigned char*)pg)) {
            logline("hooked CFlagTexturemap::NeedsUpdate");
        }
    }

    // Wide flag atlas (EU5 3:2 banners): widen CFlagTexturemap cells
    // 128x128 -> 192x128 and atlas page width 2048 -> 4096. OFF by default:
    // Pre-rendered flag files are 192x128 wide (EU5 3:2 banners), so the
    // disc atlas must be wide for them (and EU4ctx conversions) to pack
    // correctly. Opt out with DYNFLAGS_WIDE=0 (vanilla square cells; only
    // sensible if the pre-rendered files are absent).
    // (CEU3Graphics ctor passes flagWidth=0x80 in %esi at 0x1c333d6 and
    // texWidth=0x800 in %ecx at 0x1c333e0.) Per-page counts, POT page
    // sizes and grid UVs derive from these parameters.
    // One extra patch fixes an engine bug the square cells hid: in
    // CreateTexturesFromDisc the TextureData row count is computed as
    // POTheight/flagWidth (idiv %r15d at 0x1c49403, correct only when
    // flagWidth==flagHeight). With wide cells that yields 10 rows for a
    // 16-row page and the packing loop writes row 10 out of bounds.
    // Patch the divisor register to flagHeight (%r13d): 41 f7 ff -> 41 f7 fd.
    // Wide cells by default (pre-rendered 192x128 files); DYNFLAGS_WIDE=0
    // restores vanilla square cells.
    {
        const char* wideEnv = getenv("DYNFLAGS_WIDE");
        bool wide = !(wideEnv && strcmp(wideEnv, "0") == 0);
        auto patchByte = [&](uintptr_t addr, unsigned char expect, unsigned char value, const char* what) {
            unsigned char* p = reinterpret_cast<unsigned char*>(addr);
            if (*p != expect) {
                logline("wide flag atlas: %s byte mismatch at 0x%lx (0x%02x), skipped", what, (unsigned long)addr, *p);
                return;
            }
            uintptr_t pageBase = addr & ~uintptr_t(4095);
            if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) return;
            *p = value;
            __builtin___clear_cache((char*)addr, (char*)addr + 1);
            mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
            logline("wide flag atlas: patched %s", what);
        };
        if (wide) {
            patchByte(0x1c333d7, 0x80, 0xc0, "flagWidth 128->192");
            patchByte(0x1c333e2, 0x08, 0x10, "texWidth 2048->4096");
            patchByte(0x1c49405, 0xff, 0xfd, "row-count divisor flagW->flagH");
        }
    }
}

} // namespace
