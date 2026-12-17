// Dynamic Names Core - binary shim for EU4 1.37.5.0 (Linux, ELF EXEC non-PIE)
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
#include <unordered_map>
#include <unordered_set>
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
constexpr uintptr_t ADDR_GameStateInst    = 0x2fca490; // CCurrentGameState::_pInstance (void**)
constexpr size_t OFF_GS_PROVINCES_BEGIN  = 0x1c60; // CProvince** begin
constexpr size_t OFF_GS_PROVINCES_END    = 0x1c68; // CProvince** end
constexpr size_t OFF_GS_PROVBASE         = 0x1c78; // CProvince array base (stride below)
constexpr size_t PROVINCE_STRIDE         = 0x2d20;
constexpr size_t OFF_PROVINCE_OWNER      = 0x448;  // CCountryTag word (chars + index)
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
    std::string mapName;   // map-context display name (plain when full title would not fit)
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
            std::string p = std::string(home) + "/dynname_core.log";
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
            "/localisation/dynamic_names_core_l_english.yml",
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
// CCountry::GetGovernmentName() const -> const CString* (loc key of the
// engine-selected government name for the country's current rank, e.g.
// "COUNTY" from hre_county, "DUCHY" from the feudal default). The engine
// evaluates EU4's own government_names triggers (has_reform
// monarchy_mechanic, is_part_of_hre, NOT total_development = 50, ...).
using Fn_GetGovernmentName = const CString* (*)(const void*);
static Fn_GetGovernmentName fn_GetGovernmentName =
    reinterpret_cast<Fn_GetGovernmentName>(0xffdf6c);

// ---- Shim configuration (tools/shim_config.txt + tools/rank_floors.txt):
// tunables, entry-name conventions and pattern lists live in mod data
// files so the shim can be reconfigured without recompiling. Defaults
// below match the shipped config files and apply until they load.
std::map<std::string, std::string> g_shimCfg;
bool g_shimCfgLoaded = false;
int g_cfgThrottleMs = 200;
int g_cfgDevTierStep = 100;
int g_cfgReligionCount = 63;
int g_cfgMapPlainBelow = 2;
double g_cfgMapMinScale = 0.30; // min engine-style font scale for the full title on the map
// Pattern lists have NO built-in defaults: they come from
// tools/shim_config.txt (reeval_patterns / plain_guard_patterns) and
// stay empty (features off, with a load warning) if unconfigured.
std::vector<std::string> g_reevalPatterns;
std::vector<std::string> g_plainGuardPatterns;
static void loadShimConfigOnce() {
    if (g_shimCfgLoaded || g_modRoot.empty()) return;
    g_shimCfgLoaded = true;
    std::ifstream in(g_modRoot + "/tools/shim_config.txt");
    if (!in) {
        logline("shim-config: no tools/shim_config.txt (patterns empty, features off)");
        return;
    }
    auto trim = [](const std::string& s) {
        size_t a = s.find_first_not_of(" \t");
        if (a == std::string::npos) return std::string();
        size_t b = s.find_last_not_of(" \t");
        return s.substr(a, b - a + 1);
    };
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        size_t hash = line.find('#');
        if (hash != std::string::npos) line = line.substr(0, hash);
        size_t eq = line.find('=');
        if (eq == std::string::npos) continue;
        g_shimCfg[trim(line.substr(0, eq))] = trim(line.substr(eq + 1));
    }
    auto cfgInt = [](const char* k, int d) {
        auto it = g_shimCfg.find(k);
        return it == g_shimCfg.end() ? d : atoi(it->second.c_str());
    };
    g_cfgThrottleMs = cfgInt("throttle_ms", g_cfgThrottleMs);
    g_cfgDevTierStep = cfgInt("dev_tier_step", g_cfgDevTierStep);
    g_cfgReligionCount = cfgInt("religion_count", g_cfgReligionCount);
    g_cfgMapPlainBelow = cfgInt("map_plain_below_rank", g_cfgMapPlainBelow);
    { auto it = g_shimCfg.find("map_min_scale");
      if (it != g_shimCfg.end()) g_cfgMapMinScale = atof(it->second.c_str()); }
    auto splitList = [](const std::string& s) {
        std::vector<std::string> out;
        size_t pos = 0;
        while (pos <= s.size()) {
            size_t comma = s.find(',', pos);
            std::string tok = s.substr(pos, comma == std::string::npos ? std::string::npos : comma - pos);
            size_t a = tok.find_first_not_of(" \t");
            if (a != std::string::npos) out.push_back(tok.substr(a, tok.find_last_not_of(" \t") - a + 1));
            if (comma == std::string::npos) break;
            pos = comma + 1;
        }
        return out;
    };
    auto itR = g_shimCfg.find("reeval_patterns");
    if (itR != g_shimCfg.end()) { auto v = splitList(itR->second); if (!v.empty()) g_reevalPatterns = v; }
    auto itP = g_shimCfg.find("plain_guard_patterns");
    if (itP != g_shimCfg.end()) { auto v = splitList(itP->second); if (!v.empty()) g_plainGuardPatterns = v; }
    if (g_reevalPatterns.empty())
        logline("shim-config: no reeval_patterns configured (setup-rank re-eval off)");
    if (g_plainGuardPatterns.empty())
        logline("shim-config: no plain_guard_patterns configured (plain guard off)");
    logline("shim-config: %zu keys loaded", g_shimCfg.size());
}
static std::string cfgStr(const char* k, const char* dflt) {
    loadShimConfigOnce();
    auto it = g_shimCfg.find(k);
    return it == g_shimCfg.end() ? std::string(dflt) : it->second;
}
// Rank floors per tag (tools/rank_floors.txt, "TAG floor" lines):
// minimum virtual rank for name evaluation (adjudicated overrides).
std::map<std::string, int> g_rankFloors;
static bool g_rankFloorsTried = false;
static void loadRankFloorsOnce() {
    if (g_rankFloorsTried || g_modRoot.empty()) return;
    g_rankFloorsTried = true;
    std::ifstream in(g_modRoot + "/tools/rank_floors.txt");
    if (!in) return;
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (!line.empty() && line[0] == '#') continue;
        std::istringstream iss(line);
        std::string t; int f;
        if (iss >> t >> f) g_rankFloors[t] = f;
    }
}
static int rankFloorFor(const std::string& tagStr) {
    loadRankFloorsOnce();
    auto it = g_rankFloors.find(tagStr);
    return it == g_rankFloors.end() ? 0 : it->second;
}
// Localized govname comparison: the engine returns the localized
// title; compare against the engine-localized form of the govname
// key (any game language), falling back to the raw key.
static bool govNameIs(const CString& gn, const char* key) {
    loadShimConfigOnce();
    static std::map<std::string, CString> cache;
    auto it = cache.find(key);
    if (it == cache.end()) it = cache.emplace(key, localizeKey(key)).first;
    return gn == it->second || gn == CString(key);
}

// Total development from the engine's cached per-religion dev array
// (CCountry+0x20c0 -> int[religion] CFixedPoint, scaled x1000: verified
// in-game OLD arr[1]=7000 for dev 7). Used only for the >100 dev tier
// step on offset tags (EU4 has no county->duchy step for them; dev is
// the reachable EU5-tier equivalent).
static int countryDev(void* country) {
    if (!country) return 0;
    const int* arr = *reinterpret_cast<const int* const*>((char*)country + 0x20c0);
    if (!arr) return 0;
    loadShimConfigOnce();
    long long sum = 0;
    for (int i = 0; i < g_cfgReligionCount; ++i) {
        int v = arr[i];
        if (v < 0) v = 0;
        if (v > 2000000) v = 2000000;
        sum += v;
    }
    return (int)(sum / 1000);
}
// Virtual EU5 rank for name rank texts. County-ness is decided by
// EU4's OWN government-name selection, asked directly in-game: the
// engine picks a definition by its triggers in
// common/government_names/01_government_names.txt (hre_county:
// monarchy_mechanic + is_part_of_hre + NOT total_development = 50) and
// returns the rank loc key for the country's current EU4 rank. If that
// key is COUNTY, the virtual rank demotes to EU5 county (0) so EU5
// county flavour titles fire; otherwise the EU4 rank passes through.
// Mirrored in the offline simulator (audit_strings.simulate_name via
// eu4_govname_key, which replays the same picker over EU4 ctx data).
static thread_local std::string g_lastGovName;
static int virtualNameRank(void* country, const std::string& tagStr, int eu4Rank) {
    if (!country) return eu4Rank;
    // Ask the engine directly, for every title: CCountry::
    // GetGovernmentName evaluates EU4's government_names triggers
    // (hre_county, feudal defaults, culture/gov-specific defs) for the
    // country's current rank and returns the LOCALIZED title string
    // ("County", "Duchy", "Kingdom", ...). County-tier key at EU4
    // rank 1 demotes to EU5 county (0); KINGDOM/EMPIRE keys confirm
    // tiers 2/3; everything else passes the EU4 rank through.
    const CString* gn = fn_GetGovernmentName(country);
    if (!gn) return eu4Rank;
    g_lastGovName = *gn;
    if (getenv("DYN_DEBUG_RANK"))
        logline("rankdebug %s eu4Rank=%d govname=%s", tagStr.c_str(), eu4Rank, gn->c_str());
    // County tier is EU4's hre_county trigger (dev < 50 inside it):
    // engine govname COUNTY at EU4 rank 1 -> virtual EU5 county (0).
    // Comparisons go through govNameIs (engine-localized govname keys).
    if (eu4Rank == 1 && govNameIs(*gn, "COUNTY")) return 0;
    if (govNameIs(*gn, "KINGDOM")) return 2;
    if (govNameIs(*gn, "EMPIRE")) return 3;
    return eu4Rank;
}

static int virtualFlagRank(void* country, const std::string& tagStr, int eu4Rank) {
    loadSetupRanksOnce();
    loadEu4RanksOnce();
    auto itS = g_setupRanks.find(tagStr);
    auto itE = g_eu4Ranks.find(tagStr);
    if (itS == g_setupRanks.end() || itE == g_eu4Ranks.end()) return eu4Rank;
    int v = itS->second + (eu4Rank - itE->second);
    loadShimConfigOnce();
    if (itS->second != itE->second && countryDev(country) > g_cfgDevTierStep) v += 1;
    if (v < 0) v = 0;
    if (v > 3) v = 3;
    return v;
}

CString applyConstruction(void* country, const CString& baseName, const CString& baseAdj, bool* rankTemplateUsed = nullptr, const std::string& tagStr = "", const std::string& baseKey = "") {
    // Rank comes from the EU4 country rank field as-is (inferred in-game
    // by the engine from EU4 history/reforms/decisions). The only floor
    // is the adjudicated tier floor from tools/rank_floors.txt (e.g.
    // MAM kingdom tier: no duchy-tier Mamluk rank text exists in
    // EU5-1444). EU5 setup ranks are used ONLY for bishopric
    // tier re-evaluation below (EU4's field cannot distinguish them).
    int crank0 = *reinterpret_cast<int*>((char*)country + 0x2838);
    int rankFloor = rankFloorFor(tagStr);
    struct RankGuard { void* c; int saved; ~RankGuard() { *reinterpret_cast<int*>((char*)c + 0x2838) = saved; } };
    RankGuard guard{country, crank0};
    int effRank = virtualNameRank(country, tagStr, crank0);
    if (rankFloor > effRank) effRank = rankFloor;
    if (effRank != crank0) *reinterpret_cast<int*>((char*)country + 0x2838) = effRank;
    static const void* constrEntry = nullptr;
    static const void* rankEntry = nullptr;
    static const void* prefixEntry = nullptr;
    if (!constrEntry) constrEntry = findEntry(cfgStr("constr_entry", "country_name_construction"));
    if (!rankEntry) rankEntry = findEntry(cfgStr("rank_entry", "country_rank_name"));
    if (!prefixEntry) prefixEntry = findEntry(cfgStr("prefix_entry", "country_flavor_prefix"));
    static const void* flavourEntry = nullptr;
    if (!flavourEntry) flavourEntry = findEntry(cfgStr("flavour_entry", "country_flavor"));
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
    CString prefixKey;
    // Missing _prefix loc (e.g. rank_duchy_bishopric_prefix) means empty
    // prefix in EU5's derived entry; the engine returns the key itself for
    // missing locs, which must not leak into the display name.
    auto locOrEmpty = [&](const CString& k) -> CString {
        CString v = rawLocalize(k);
        return (v.empty() || v == k) ? CString() : resolveNestedRefs(v);
    };
    if (prefixEntry) {
        CString pkey = evalEntry(prefixEntry, country);
        if (!pkey.empty()) { prefixKey = pkey; prefixText = locOrEmpty(pkey); }
    }
    // Bishopric tier from EU5 setup rank: if the rank entry chose a
    // bishopric text under the EU4 rank field, re-evaluate all three
    // entries with the EU5 setup rank patched in (Strasbourg county vs
    // Trier duchy). Data: tools/setup_ranks.txt (EU5 setup 10_countries).
    // Same re-evaluation for setup-county republics (EU5 rank1 = EU4
    // rank0 virtual county: setup tier 0 with "Republic" govname,
    // e.g. FRI/EFR/DTT): at county tier the construction is
    // "Republic of X", not the EU4-duchy adjective forms
    // ("East Frisian Republic", "Frisian Freedom").
    // Both use the virtual rank (setup tier shifted by live-rank
    // progress from the EU4 start rank, as in flags), so a later rank
    // change (event, decision, change_rank) moves the title too:
    // AUG promoted duchy->kingdom becomes a duchy-tier
    // Prince-Archbishopric, not a frozen Prince-Bishopric.
    CString flavourKey;
    loadShimConfigOnce();
    bool isBishop = false;
    for (auto& p : g_reevalPatterns)
        if (rkey.find(p) != std::string::npos) { isBishop = true; break; }
    loadSetupRanksOnce();
    auto itR0 = g_setupRanks.find(tagStr);
    bool isCountyRep = itR0 != g_setupRanks.end() && itR0->second == 0 &&
                       govNameIs(g_lastGovName, "REPUBLIC");
    if (isBishop || isCountyRep) {
        auto itR = g_setupRanks.find(tagStr);
        if (itR != g_setupRanks.end()) {
            int* rankField = reinterpret_cast<int*>((char*)country + 0x2838);
            int savedRank = *rankField;
            int targetRank = itR->second;
            // Virtual rank: setup tier shifted by live-rank progress
            // from the EU4 start rank (as in flags). At game start
            // live == start, so this is exactly the setup tier.
            loadEu4RanksOnce();
            auto itE = g_eu4Ranks.find(tagStr);
            if (itE != g_eu4Ranks.end()) targetRank += (crank0 - itE->second);
            if (targetRank < 0) targetRank = 0;
            if (targetRank > 3) targetRank = 3;
            if (targetRank != savedRank) {
                *rankField = targetRank;
                CString c2 = evalEntry(constrEntry, country);
                if (!c2.empty()) { ckey = c2; text = resolveNestedRefs(rawLocalize(ckey)); }
                if (rankEntry) {
                    CString r2 = evalEntry(rankEntry, country);
                    if (!r2.empty()) { rkey = r2; rankText = resolveNestedRefs(rawLocalize(rkey)); }
                }
                if (prefixEntry) {
                    CString p2 = evalEntry(prefixEntry, country);
                    prefixKey = p2;
                    prefixText = p2.empty() ? CString() : locOrEmpty(p2);
                }
                // Flavour entry also tiered by setup rank (bishopric
                // flavour texts are tier-exact): evaluate it here, at
                // the patched setup rank, not at the EU4 rank.
                if (flavourEntry) flavourKey = evalEntry(flavourEntry, country);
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
    for (auto& p : g_plainGuardPatterns)
        if (rkey.find(p) != std::string::npos) return CString();
    // Title word comes from the engine's own government-name selection
    // (no EU5 flavour rank texts: Landgraviate/Margraviate/etc. are
    // overridden by whatever EU4's govname picker returns).
    // "nogovernmentname" is the engine fallback when no def matches
    // (e.g. FRA) - keep the EU5 rank text in that case.
    // The EU5 flavour PREFIX (dynasty adjectives: Hafsid, Nasrid,
    // Mamluk, Timurid, Sublime, Great...) is kept on top of the govname
    // rank word (so e.g. Hafsid + Empire = "Hafsid Empire of Tunis"),
    // unless the govname already starts with it ("Free" + "Free City",
    // "Grand" + "Grand Republic").
    // Flavour override entry (dyn_country_flavor.txt): exotic govname
    // titles (Hungarian/Czech/Slovak/...) revert to generic EU5 rank
    // words there, and Timurid prince phrases keep their EU5 rank text.
    // If it fires, it wins over the govname title.
    if (flavourKey.empty() && flavourEntry) flavourKey = evalEntry(flavourEntry, country);
    if (!flavourKey.empty()) {
        rankText = resolveNestedRefs(rawLocalize(flavourKey));
    } else if (!g_lastGovName.empty() && !govNameIs(g_lastGovName, "nogovernmentname")) {
        rankText = g_lastGovName;
        if (!prefixText.empty() && prefixText.size() <= g_lastGovName.size() &&
            strncasecmp(g_lastGovName.c_str(), prefixText.c_str(), prefixText.size()) == 0)
            prefixText = CString();
        // Higher-tier EU5 flavour prefix on a lower-tier setup country
        // must not stack on the EU4 govname. EU5 rank2 (duchy) = EU4
        // rank1, EU5 rank3 (kingdom) = EU4 rank2, EU5 rank4 (empire) =
        // EU4 rank3, EU5 rank1 (county) = EU4 rank0 (<50 dev). The
        // kingdom-tier republic prefixes ("Superb" Genoa, "Most
        // Serene" Venice) fire via EU5 duchy-section texts reusing
        // kingdom keys, but these are duchy setups: at duchy tier the
        // govname alone is the title ("Republic of Genoa", "Serene
        // Republic of Venice"). Setup tiers in tools/setup_ranks.txt.
        if (!prefixText.empty() && !prefixKey.empty()) {
            int ptier = -1;
            if (prefixKey.rfind("rank_empire_", 0) == 0) ptier = 3;
            else if (prefixKey.rfind("rank_kingdom_", 0) == 0) ptier = 2;
            else if (prefixKey.rfind("rank_duchy_", 0) == 0) ptier = 1;
            else if (prefixKey.rfind("rank_county_", 0) == 0) ptier = 0;
            if (ptier >= 0) {
                loadSetupRanksOnce();
                loadEu4RanksOnce();
                auto itP = g_setupRanks.find(tagStr);
                if (itP != g_setupRanks.end()) {
                    // Virtual EU5 rank: setup tier shifted by live-rank
                    // progress from the EU4 start rank (as in flags).
                    // Empire-tier prefixes at empire rank stay (Great
                    // Castile, Mamluk); at the duchy start tier they drop.
                    int virt = itP->second;
                    auto itE = g_eu4Ranks.find(tagStr);
                    if (itE != g_eu4Ranks.end()) virt += (crank0 - itE->second);
                    if (virt < 0) virt = 0;
                    if (virt > 3) virt = 3;
                    if (ptier > virt) prefixText = CString();
                }
            }
        }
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
// is representable in the shipped Mapfont (and UI fonts). Codepoints
// <= 255 pass through untouched.
// Wide-codepoint transliteration table (tools/translit.txt, loaded
// once): "<codepoint>\t<replacement>" per line. Unmapped codepoints
// are dropped (never tofu).
std::map<int, std::string> g_translit;
static bool g_translitTried = false;
static void loadTranslitOnce() {
    if (g_translitTried) return;
    loadCoaDefsOnce();
    if (g_modRoot.empty()) return;
    g_translitTried = true;
    std::ifstream in(g_modRoot + "/tools/translit.txt");
    if (!in) { logline("translit: no table (root=%s)", g_modRoot.c_str()); return; }
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        size_t tab = line.find('\t');
        if (tab == std::string::npos) continue;
        int cp = atoi(line.substr(0, tab).c_str());
        if (cp > 255) g_translit[cp] = line.substr(tab + 1);
    }
    logline("translit: %zu entries loaded", g_translit.size());
}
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
        // EU4 strings are latin-1 internally (bitmap font glyph ids are
        // single bytes): emit codepoints <= 0xFF as ONE latin-1 byte,
        // not their UTF-8 encoding (which renders as mojibake Ã­ etc.).
        if (cp <= 0xff) { out.push_back((char)cp); continue; }
        loadTranslitOnce();
        const char* rep = "";
        auto itT = g_translit.find((int)cp);
        if (itT != g_translit.end()) rep = itT->second.c_str();
        out += rep;
    }
    return out;
}

// ---- Map-name fit: province geometry + mapfont metrics -------------------
// The map label choice (full title vs plain base name) is based on how
// large the rendered text would be against the country's actual map
// footprint, mirroring the engine's own sizing in
// CGenerateNamesWork::AddNameArea (text scaled to the blob's principal
// axis, height limited by its average thickness). Geometry comes from
// the game's map/provinces.bmp + definition.csv (per-province pixel
// bbox/count and border adjacency); the owned blob is the largest
// connected component of the tag's provinces, re-derived from live
// province owners (cached 2 s). Text width uses glyph advances and
// kerning from the shipped gfx/fonts/Mapfont.fnt at native size.
struct ProvGeom { int minx = INT_MAX, miny = INT_MAX, maxx = -1, maxy = -1; long count = 0; };
static std::vector<ProvGeom> g_provGeom;
static std::vector<std::vector<int>> g_provAdj;
static bool g_provGeomTried = false, g_provGeomOk = false;
static std::array<int, 256> g_glyphAdv;
static std::map<uint32_t, int> g_glyphKern;
static int g_lineHeight = 100;
static bool g_fontTried = false, g_fontOk = false;

static std::string exeDirPath() {
    char buf[4096] = {0};
    ssize_t n = readlink("/proc/self/exe", buf, sizeof(buf) - 1);
    if (n <= 0) return "";
    std::string p(buf, (size_t)n);
    auto s = p.rfind('/');
    return s == std::string::npos ? "" : p.substr(0, s);
}

static void loadProvinceGeomOnce() {
    if (g_provGeomTried) return;
    g_provGeomTried = true;
    std::string mapDir;
    for (const std::string& cand : {exeDirPath() + "/map/", std::string("map/")}) {
        std::ifstream probe(cand + "definition.csv");
        if (probe) { mapDir = cand; break; }
    }
    if (mapDir.empty()) { logline("map-geom: definition.csv not found, rank fallback"); return; }
    // colour -> province id (open-addressing hash, packed RGB key)
    const int HSIZE = 1 << 15;
    std::vector<uint32_t> hkeys(HSIZE, UINT32_MAX);
    std::vector<int> hvals(HSIZE, 0);
    auto hinsert = [&](uint32_t key, int val) {
        uint32_t h = (key * 2654435761u) >> (32 - 15);
        while (hkeys[h] != UINT32_MAX && hkeys[h] != key) h = (h + 1) & (HSIZE - 1);
        hkeys[h] = key; hvals[h] = val;
    };
    auto hlookup = [&](uint32_t key) -> int {
        uint32_t h = (key * 2654435761u) >> (32 - 15);
        while (hkeys[h] != UINT32_MAX) {
            if (hkeys[h] == key) return hvals[h];
            h = (h + 1) & (HSIZE - 1);
        }
        return 0;
    };
    int maxId = 0;
    {
        std::ifstream in(mapDir + "definition.csv");
        std::string line;
        while (std::getline(in, line)) {
            std::vector<std::string> f;
            size_t pos = 0;
            while (true) {
                size_t t = line.find(';', pos);
                f.push_back(line.substr(pos, t == std::string::npos ? std::string::npos : t - pos));
                if (t == std::string::npos) break;
                pos = t + 1;
            }
            if (f.size() < 4 || f[0].empty() || !isdigit((unsigned char)f[0][0])) continue;
            int id = atoi(f[0].c_str());
            uint32_t key = ((uint32_t)atoi(f[1].c_str()) << 16) | ((uint32_t)atoi(f[2].c_str()) << 8) |
                           (uint32_t)atoi(f[3].c_str());
            hinsert(key, id);
            if (id > maxId) maxId = id;
        }
    }
    std::ifstream bin(mapDir + "provinces.bmp", std::ios::binary);
    if (!bin || maxId <= 0) { logline("map-geom: provinces.bmp missing, rank fallback"); return; }
    std::vector<char> data((std::istreambuf_iterator<char>(bin)), std::istreambuf_iterator<char>());
    auto u32 = [&](size_t o) { return (uint32_t)(unsigned char)data[o] | ((uint32_t)(unsigned char)data[o+1] << 8) |
                                     ((uint32_t)(unsigned char)data[o+2] << 16) | ((uint32_t)(unsigned char)data[o+3] << 24); };
    auto i32 = [&](size_t o) { return (int32_t)u32(o); };
    auto u16 = [&](size_t o) { return (uint16_t)((unsigned char)data[o] | ((unsigned char)data[o+1] << 8)); };
    if (data.size() < 54) return;
    uint32_t dataOff = u32(10);
    int W = i32(18), Hraw = i32(22);
    if (u16(28) != 24 || u32(30) != 0 || W <= 0 || Hraw == 0) {
        logline("map-geom: unsupported bmp (bpp=%u comp=%u), rank fallback", u16(28), u32(30));
        return;
    }
    int H = Hraw < 0 ? -Hraw : Hraw;
    bool bottomUp = Hraw > 0;
    size_t stride = ((size_t)W * 3 + 3) / 4 * 4;
    g_provGeom.assign(maxId + 1, ProvGeom());
    std::unordered_set<uint64_t> edges;
    edges.reserve(1 << 15);
    std::vector<int> prevRow(W, -1), curRow(W, -1);
    for (int row = 0; row < H; ++row) {
        int y = bottomUp ? (H - 1 - row) : row;
        const unsigned char* rp = (const unsigned char*)data.data() + dataOff + (size_t)row * stride;
        if (rp + (size_t)W * 3 > (const unsigned char*)data.data() + data.size()) break;
        for (int x = 0; x < W; ++x) {
            uint32_t key = ((uint32_t)rp[x*3+2] << 16) | ((uint32_t)rp[x*3+1] << 8) | rp[x*3];
            int id = hlookup(key);
            curRow[x] = id;
            if (id > 0 && id <= maxId) {
                ProvGeom& g = g_provGeom[id];
                if (x < g.minx) g.minx = x;
                if (x > g.maxx) g.maxx = x;
                if (y < g.miny) g.miny = y;
                if (y > g.maxy) g.maxy = y;
                ++g.count;
                if (x > 0 && curRow[x-1] > 0 && curRow[x-1] != id)
                    edges.insert(((uint64_t)std::min(curRow[x-1], id) << 32) | (uint32_t)std::max(curRow[x-1], id));
                if (prevRow[x] > 0 && prevRow[x] != id)
                    edges.insert(((uint64_t)std::min(prevRow[x], id) << 32) | (uint32_t)std::max(prevRow[x], id));
            }
        }
        prevRow.swap(curRow);
    }
    g_provAdj.assign(maxId + 1, {});
    for (uint64_t e : edges) {
        int a = (int)(e >> 32), b = (int)(e & 0xffffffffu);
        if (a > 0 && a <= maxId && b > 0 && b <= maxId) { g_provAdj[a].push_back(b); g_provAdj[b].push_back(a); }
    }
    long seen = 0;
    for (auto& g : g_provGeom) if (g.count > 0) ++seen;
    g_provGeomOk = seen > 0;
    logline("map-geom: provinces.bmp %dx%d, %ld provinces, %zu adjacency edges", W, H, seen, edges.size());
}

extern std::string g_modRoot; // defined in the coa section below
static void loadCoaDefsOnce(); // defined in the coa section below

static void loadMapFontOnce() {
    if (g_fontTried) return;
    g_fontTried = true;
    g_glyphAdv.fill(-1);
    loadCoaDefsOnce();
    if (g_modRoot.empty()) return;
    std::ifstream in(g_modRoot + "/gfx/fonts/Mapfont.fnt");
    if (!in) { logline("map-font: no Mapfont.fnt (root=%s), rank fallback", g_modRoot.c_str()); return; }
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
            if (id >= 0 && id < 256 && adv != INT_MIN) g_glyphAdv[id] = adv;
        } else if (kind == "kerning") {
            int a = INT_MIN, b = INT_MIN, amt = 0;
            for (std::string t; ss >> t;) { int v; if ((v = kv(t, "first")) != INT_MIN) a = v; else if ((v = kv(t, "second")) != INT_MIN) b = v; else if ((v = kv(t, "amount")) != INT_MIN) amt = v; }
            if (a >= 0 && a < 256 && b >= 0 && b < 256) g_glyphKern[((uint32_t)a << 8) | b] = amt;
        } else if (kind == "common") {
            for (std::string t; ss >> t;) { int v = kv(t, "lineHeight"); if (v != INT_MIN) g_lineHeight = v; }
        }
    }
    int n = 0;
    for (int a : g_glyphAdv) if (a >= 0) ++n;
    g_fontOk = n > 0 && g_lineHeight > 0;
    logline("map-font: %d glyphs, lineHeight=%d", n, g_lineHeight);
}

static long mapTextWidthNative(const CString& s) {
    long w = 0;
    int prev = -1;
    for (char ch : s) {
        int c = (unsigned char)ch;
        int a = g_glyphAdv[c];
        if (a < 0) a = g_glyphAdv['?'] >= 0 ? g_glyphAdv['?'] : 12;
        w += a;
        if (prev >= 0) {
            auto it = g_glyphKern.find(((uint32_t)prev << 8) | c);
            if (it != g_glyphKern.end()) w += it->second;
        }
        prev = c;
    }
    return w;
}

struct BlobStat { int bw = 0, bh = 0; long pixels = 0; uint64_t lastMs = 0; bool valid = false; };
static std::map<int, BlobStat> g_blobCache;

// Largest connected component (by pixels) of the tag's owned provinces:
// bbox size + pixel count. False when geometry/owners unavailable.
static bool blobStatForTag(int tagIdx, int& bwOut, int& bhOut, long& pxOut) {
    loadProvinceGeomOnce();
    if (!g_provGeomOk) return false;
    uint64_t now = nowMs();
    auto cit = g_blobCache.find(tagIdx);
    if (cit != g_blobCache.end() && cit->second.valid && now - cit->second.lastMs < 2000) {
        bwOut = cit->second.bw; bhOut = cit->second.bh; pxOut = cit->second.pixels;
        return true;
    }
    void* gs = *reinterpret_cast<void**>(ADDR_GameStateInst);
    if (!gs) return false;
    void** begin = *reinterpret_cast<void***>((char*)gs + OFF_GS_PROVINCES_BEGIN);
    void** end = *reinterpret_cast<void***>((char*)gs + OFF_GS_PROVINCES_END);
    char* provBase = *reinterpret_cast<char**>((char*)gs + OFF_GS_PROVBASE);
    if (!begin || !end || !provBase) return false;
    long count = (long)(end - begin);
    if (count <= 0 || count > 200000) return false;
    std::unordered_set<int> owned;
    for (long pid = 0; pid < count && pid < (long)g_provGeom.size(); ++pid) {
        const char* prov = provBase + (size_t)pid * PROVINCE_STRIDE;
        uint64_t word = *reinterpret_cast<const uint64_t*>(prov + OFF_PROVINCE_OWNER);
        int idx = (int16_t)((word >> 32) & 0xffff);
        if (idx == tagIdx && g_provGeom[pid].count > 0) owned.insert((int)pid);
    }
    if (owned.empty()) return false;
    std::unordered_set<int> seen;
    long bestPx = -1; int bw = 0, bh = 0;
    std::vector<int> stack;
    for (int s : owned) {
        if (seen.count(s)) continue;
        std::vector<int> comp;
        stack.clear(); stack.push_back(s); seen.insert(s);
        while (!stack.empty()) {
            int u = stack.back(); stack.pop_back();
            comp.push_back(u);
            if (u >= (int)g_provAdj.size()) continue;
            for (int v : g_provAdj[u])
                if (owned.count(v) && !seen.count(v)) { seen.insert(v); stack.push_back(v); }
        }
        long px = 0; int mnx = INT_MAX, mny = INT_MAX, mxx = -1, mxy = -1;
        for (int c : comp) {
            const ProvGeom& g = g_provGeom[c];
            px += g.count;
            mnx = std::min(mnx, g.minx); mxx = std::max(mxx, g.maxx);
            mny = std::min(mny, g.miny); mxy = std::max(mxy, g.maxy);
        }
        if (px > bestPx) { bestPx = px; bw = mxx - mnx + 1; bh = mxy - mny + 1; }
    }
    if (bestPx <= 0) return false;
    BlobStat st; st.bw = bw; st.bh = bh; st.pixels = bestPx; st.lastMs = now; st.valid = true;
    g_blobCache[tagIdx] = st;
    bwOut = bw; bhOut = bh; pxOut = bestPx;
    return true;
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
    if (slot.valid && now - slot.lastMs < (uint64_t)g_cfgThrottleMs) {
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
    // Map context: the plain name is used only when the full title
    // would render too small against the country's actual map
    // footprint (engine-style fit scale, see map-geom section above).
    // UI context always shows the full name. Falls back to the old
    // below-kingdom rule when geometry/font data is unavailable.
    int crank = *reinterpret_cast<int*>((char*)country + 0x2838);
    loadShimConfigOnce();
    int fl = rankFloorFor(tagStr);
    if (crank < fl) crank = fl; // effective rank (see applyConstruction)
    CString mapName = finalName;
    if (rankTemplate) {
        bool plain = false;
        loadMapFontOnce();
        int bw = 0, bh = 0; long px = 0;
        if (g_fontOk && blobStatForTag(tag->index, bw, bh, px)) {
            double axis = std::sqrt((double)bw * bw + (double)bh * bh);
            double minor = axis > 0 ? (double)px / axis : 0;
            long tw = mapTextWidthNative(finalName);
            double scale = tw > 0 ? std::min(axis / (double)tw, minor / (double)g_lineHeight) : 0;
            plain = scale < g_cfgMapMinScale;
            if (getenv("DYN_DEBUG_MAP"))
                logline("mapfit %s bw=%d bh=%d px=%ld tw=%ld scale=%.3f -> %s", tagStr.c_str(),
                        bw, bh, px, tw, scale, plain ? "plain" : "full");
        } else {
            plain = crank < g_cfgMapPlainBelow;
        }
        if (plain) mapName = baseName;
    }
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
    loadShimConfigOnce();
    loadRankFloorsOnce();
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
    if (slot.valid && now - slot.lastMs < (uint64_t)g_cfgThrottleMs) {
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
    const void* entry = findEntry(cfgStr("flag_entry_prefix", "flag_") + tagStr);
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
        std::string tsuffix = cfgStr("template_suffix", "_template");
        if (resolvedDef.size() > tsuffix.size() &&
            resolvedDef.compare(resolvedDef.size() - tsuffix.size(), tsuffix.size(), tsuffix) == 0)
            resolvedDef = resolvedDef.substr(0, resolvedDef.size() - tsuffix.size());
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

    // Map names: EU4 uppercases them in CGenerateNamesWork::AddNameArea
    // (CString::ToUpper call at 0x1b5dcd4 on a temp CString). NOP the call
    // so map text keeps the constructed mixed-case name (EU5-style with
    // our Cormorant map font). DYN_MAP_UPPER=1 keeps vanilla behavior.
    {
        const char* keepUpper = getenv("DYN_MAP_UPPER");
        bool skip = keepUpper && strcmp(keepUpper, "1") == 0;
        unsigned char* p = reinterpret_cast<unsigned char*>(0x1b5dcd4);
        static const unsigned char expectCall[] = {0xe8, 0x25, 0xf2, 0x9e, 0x00};
        if (skip) {
            logline("mapname ToUpper patch: disabled by DYN_MAP_UPPER=1");
        } else if (memcmp(p, expectCall, sizeof(expectCall)) != 0) {
            logline("mapname ToUpper patch: call bytes mismatch at 0x1b5dcd4, skipped");
        } else {
            uintptr_t pageBase = 0x1b5dcd4 & ~uintptr_t(4095);
            if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) == 0) {
                memset(p, 0x90, 5);
                __builtin___clear_cache((char*)p, (char*)p + 5);
                mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
                logline("mapname ToUpper patch: NOPed call in AddNameArea");
            }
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
