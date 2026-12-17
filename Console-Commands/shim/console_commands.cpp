// Console Commands shim for EU4 1.37.5.0 (Linux) - companion to Dynamic Names Core.
// Adds console commands by overwriting unused entries in the engine's static
// command table (160-byte entries). Commands:
//   change_culture <culture> [tag] | change_culture <province_id> <culture>
//   adm_tech <level> [tag] / dip_tech <level> [tag] / mil_tech <level> [tag]
//   change_government <type> [tag]
//   free_country [tag]
//   make_emperor [tag] / make_eoc [tag] / set_papal_controller [tag]
//   change_rank <county|duchy|kingdom|empire|0-3> [tag]
// Build: ./build.sh ; load via LD_PRELOAD (see README).
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <string>
#include <vector>
#include <sys/mman.h>
#include <unistd.h>
#include <limits.h>

struct CmdResult { bool ok; std::string msg; };

namespace {
constexpr uintptr_t ADDR_CountryDBInst     = 0x2fc52f8;
constexpr uintptr_t ADDR_GetTagHelper      = 0x19f09f8;
constexpr uintptr_t ADDR_CultureAccess     = 0xf4c518;
constexpr uintptr_t ADDR_GetCulture        = 0xf4d2de;
constexpr uintptr_t ADDR_SetPrimaryCulture = 0xfa82b2;
constexpr uintptr_t ADDR_ProvSetCulture    = 0x16115fc;
constexpr uintptr_t ADDR_GameStateInst     = 0x2fca490;
constexpr uintptr_t ADDR_TechDBAccess      = 0xdb2dbc;
constexpr uintptr_t ADDR_GetTechTable      = 0x1773a9c;
constexpr uintptr_t ADDR_TechSetLevel      = 0x1777a94;
constexpr uintptr_t ADDR_GovDBAccess       = 0x140a3ca;
constexpr uintptr_t ADDR_GovGetGovernment  = 0x140aa64;
constexpr uintptr_t ADDR_NullGovernment    = 0x140a380;
constexpr uintptr_t ADDR_SetGovernment     = 0x100f2a6;
constexpr uintptr_t ADDR_GrantIndependence = 0x10a4d76;
constexpr uintptr_t ADDR_SetGovernmentRank = 0xffd958;
constexpr size_t OFF_COUNTRY_RANK          = 0x2838;
constexpr size_t OFF_COUNTRY_OVERLORD      = 0x18d8;
constexpr uintptr_t ADDR_SetEmperorHRE     = 0x139709e;
constexpr uintptr_t ADDR_SetEmperorCelest  = 0x13a1c38;
constexpr uintptr_t ADDR_ReligionGetPapacy = 0x16aea62;
constexpr uintptr_t ADDR_PapacyCanPlay     = 0x16b093e;
constexpr uintptr_t ADDR_PapacyAccessInst  = 0x1685fde;
constexpr uintptr_t ADDR_PapacySetPope     = 0x1966584;
constexpr size_t OFF_GS_CELESTIAL_EMPIRE   = 0x1b20;
constexpr size_t OFF_GS_HRE_EMPIRE         = 0x15d8;
constexpr size_t OFF_COUNTRY_RELIGION      = 0xf10;
constexpr size_t OFF_DB_COUNTRIES          = 0xf8;
constexpr size_t OFF_DB_COUNTRYCOUNT       = 0xe0;

using CString = std::string;

FILE* g_log = nullptr;
void logline(const char* fmt, ...) {
    char buf[1024];
    va_list ap; va_start(ap, fmt);
    vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    fprintf(stderr, "[console-commands] %s\n", buf);
    if (!g_log) {
        const char* home = getenv("HOME");
        if (home) {
            std::string p = std::string(home) + "/console_commands.log";
            g_log = fopen(p.c_str(), "a");
        }
    }
    if (g_log) { fprintf(g_log, "[console-commands] %s\n", buf); fflush(g_log); }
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

// ---- change_culture console command ----
// Mirrors OnExecute_ChangeReligion: `change_culture <culture> [tag]` changes
// a country's primary culture; `change_culture <province_id> <culture>`
// changes a province's culture. Registered by overwriting the unused
// "bearhaslanded" easter-egg entry in the static console command table
// (160-byte entries: name@+0, desc@+0x28, func@+0x30, nargs@+0x38,
// arg1@+0x40, arg2@+0x48).
using Fn_GetTagHelper = uint64_t (*)(const std::vector<CString>&, int);
using Fn_CultureAccess = void* (*)();
using Fn_GetCulture = const void* (*)(const void* db, const CString& name);
using Fn_SetPrimaryCulture = void (*)(void* country, const void* culture, bool, bool);
using Fn_ProvSetCulture = void (*)(void* province, const void* culture, bool, bool);

auto* const fn_GetTagHelper = reinterpret_cast<Fn_GetTagHelper>(ADDR_GetTagHelper);
auto* const fn_CultureAccess = reinterpret_cast<Fn_CultureAccess>(ADDR_CultureAccess);
auto* const fn_GetCulture = reinterpret_cast<Fn_GetCulture>(ADDR_GetCulture);
auto* const fn_SetPrimaryCulture = reinterpret_cast<Fn_SetPrimaryCulture>(ADDR_SetPrimaryCulture);
auto* const fn_ProvSetCulture = reinterpret_cast<Fn_ProvSetCulture>(ADDR_ProvSetCulture);

static std::string toLowerStr(std::string s) {
    for (char& c : s) if (c >= 'A' && c <= 'Z') c += 32;
    return s;
}
static bool allDigits(const std::string& s) {
    if (s.empty()) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    return true;
}

// ---- command metadata config (tools/console_commands.txt) ----
// Command names/descriptions and government aliases are mod data;
// the code below only registers slots (addresses/handlers are
// binary-specific engine ABI). Missing file -> built-in defaults.
using Fn_VFSGetLoc2 = CString (*)(const CString&);
auto* const fn_VFSGetLoc2 = reinterpret_cast<Fn_VFSGetLoc2>(0x2551926);
std::map<std::string, std::string> g_cmdNames, g_cmdDescs, g_govAliases;
static bool g_cfgLoaded = false;
static void loadConsoleConfigOnce() {
    if (g_cfgLoaded) return;
    CString loc = fn_VFSGetLoc2(CString("tools/console_commands.txt"));
    if (loc.empty()) return; // VFS not ready yet; retry on next call
    std::string root = loc;
    auto slash = root.rfind('/');
    if (slash != std::string::npos && root.find(".txt") != std::string::npos) root = root.substr(0, slash);
    std::ifstream in(root + "/tools/console_commands.txt");
    if (!in) return;
    g_cfgLoaded = true;
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty() || line[0] == '#') continue;
        std::vector<std::string> f;
        size_t pos = 0;
        while (true) {
            size_t t = line.find('\t', pos);
            f.push_back(line.substr(pos, t == std::string::npos ? std::string::npos : t - pos));
            if (t == std::string::npos) break;
            pos = t + 1;
        }
        if (f.size() >= 3 && f[0] == "alias") g_govAliases[toLowerStr(f[1])] = toLowerStr(f[2]);
        else if (f.size() >= 3) { g_cmdNames[f[0]] = f[1]; g_cmdDescs[f[0]] = f[2]; }
    }
    logline("console-config: %zu commands, %zu aliases loaded", g_cmdNames.size(), g_govAliases.size());
}
static const char* cmdName(const char* id, const char* dflt) {
    auto it = g_cmdNames.find(id);
    return it == g_cmdNames.end() ? dflt : it->second.c_str();
}
static const char* cmdDesc(const char* id, const char* dflt) {
    auto it = g_cmdDescs.find(id);
    return it == g_cmdDescs.end() ? dflt : it->second.c_str();
}
// Slot registrations, for deferred config application: installs at
// constructor time must not touch the VFS (PhysFS is not initialized
// yet and VFSGetFileLocation crashes), so names/descs are written
// from config only once loadConsoleConfigOnce() succeeds (from the
// PHYSFS_init hook below, or first command execution as fallback).
struct RegRec {
    uintptr_t entry;
    const char* id;
    const char* dfltName;
    const char* dfltDesc;
};
static std::vector<RegRec> g_regs;
static bool g_cfgApplied = false;
static void ensureConsoleConfigApplied() {
    if (g_cfgApplied) return;
    loadConsoleConfigOnce();
    if (!g_cfgLoaded) return;
    g_cfgApplied = true;
    for (auto& r : g_regs) {
        const char* nm = cmdName(r.id, r.dfltName);
        const char* ds = cmdDesc(r.id, r.dfltDesc);
        uintptr_t pageBase = r.entry & ~uintptr_t(4095);
        if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE) != 0) continue;
        *reinterpret_cast<const char**>(r.entry + 0x00) = nm;
        *reinterpret_cast<const char**>(r.entry + 0x28) = ds;
        mprotect((void*)pageBase, 4096, PROT_READ);
        logline("console-config: applied %s (%s)", nm, ds);
    }
}

extern "C" CmdResult onExecuteChangeCulture(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    ensureConsoleConfigApplied();
    const char* usage = "You need to specify either a province ID (and possibly a culture) or just a culture. Usage: change_culture <Province ID> <Culture>";
    if (args.empty()) return fail(usage);

    void* cultDb = fn_CultureAccess();
    if (!cultDb) return fail("Culture database not ready");
    // GetCulture returns the null-culture singleton for unknown names
    // (unlike GetReligion, which returns null), so reject it explicitly.
    void* nullCulture = *reinterpret_cast<void**>(0x2fc4f70);
    auto lookupCulture = [&](const std::string& lowered) -> const void* {
        const void* c = fn_GetCulture(cultDb, lowered);
        return (c == nullCulture) ? nullptr : c;
    };

    if (allDigits(args[0])) {
        if (args.size() < 2) return fail(usage);
        int pid = atoi(args[0].c_str());
        std::string cname = toLowerStr(args[1]);
        const void* culture = lookupCulture(cname);
        if (!culture) return fail("Unknown culture: " + std::string(args[1].c_str()));
        void* gs = *reinterpret_cast<void**>(ADDR_GameStateInst);
        if (!gs) return fail("No game running");
        void** begin = *reinterpret_cast<void***>((char*)gs + 0x1c60);
        void** end = *reinterpret_cast<void***>((char*)gs + 0x1c68);
        int count = begin && end ? (int)(end - begin) : 0;
        if (pid <= 0 || pid >= count) return fail("Invalid province ID");
        char* provBase = *reinterpret_cast<char**>((char*)gs + 0x1c78);
        if (!provBase) return fail("No game running");
        void* province = provBase + (size_t)pid * 0x2d20;
        fn_ProvSetCulture(province, culture, false, false);
        res.ok = true;
        res.msg = "Changed culture to " + std::string(args[1].c_str());
        logline("change_culture: province %d culture -> %s", pid, args[1].c_str());
        return res;
    }

    std::string cname = toLowerStr(args[0]);
    const void* culture = lookupCulture(cname);
    if (!culture) return fail("Unknown culture: " + std::string(args[0].c_str()));
    uint64_t tagWord = fn_GetTagHelper(args, 1);
    int16_t idx = (int16_t)((tagWord >> 32) & 0xffff);
    void* country = countryByIndex(idx);
    if (!country) return fail("Unknown country");
    fn_SetPrimaryCulture(country, culture, false, false);
    res.ok = true;
    res.msg = "Changed culture to " + std::string(args[0].c_str());
    logline("change_culture: country idx %d culture -> %s", (int)idx, args[0].c_str());
    return res;
}

void installChangeCultureCommand() {
    constexpr uintptr_t kBearEntry = 0x2f9dd78; // 160-byte entry, name@+0
    const char* cur = *reinterpret_cast<const char* const*>(kBearEntry);
    if (!cur || strcmp(cur, "bearhaslanded") != 0) {
        logline("change_culture: bearhaslanded entry check failed (%p), skipped", (const void*)cur);
        return;
    }
    const char* kName = cmdName("change_culture", "change_culture");
    const char* kDesc = cmdDesc("change_culture", "Change primary culture of a province or the current country");
    static const char kArg2[] = "<culture>";
    uintptr_t pageBase = kBearEntry & ~uintptr_t(4095);
    if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE) != 0) {
        logline("change_culture: mprotect failed");
        return;
    }
    *reinterpret_cast<const char**>(kBearEntry + 0x00) = kName;
    *reinterpret_cast<const char**>(kBearEntry + 0x28) = kDesc;
    *reinterpret_cast<void**>(kBearEntry + 0x30) = (void*)&onExecuteChangeCulture;
    *reinterpret_cast<uint64_t*>(kBearEntry + 0x38) = 2;
    *reinterpret_cast<const char**>(kBearEntry + 0x40) = (const char*)0x2722d24; // "<province ID>"
    *reinterpret_cast<const char**>(kBearEntry + 0x48) = kArg2;
    mprotect((void*)pageBase, 4096, PROT_READ);
    g_regs.push_back({kBearEntry, "change_culture", kName, kDesc});
    logline("change_culture console command installed (bearhaslanded slot)");
}

// ---- adm_tech / dip_tech / mil_tech console commands ----
// Set a country's technology level immediately via
// CTechnologyStatus::SetLevel(table, level, true) (true applies effects).
// Args: <level> [tag] — tag resolved with the engine GetTag helper, which
// falls back to the player country. Registered by overwriting three unused
// debug entries (leak, leak_gpu, writetestentities) in the command table.
using Fn_TechDBAccess = void* (*)();
using Fn_GetTechTable = const void* (*)(const void* db, const CString& name);
using Fn_TechSetLevel = void (*)(void* status, const void* table, int level, bool apply);

auto* const fn_TechDBAccess = reinterpret_cast<Fn_TechDBAccess>(0xdb2dbc);
auto* const fn_GetTechTable = reinterpret_cast<Fn_GetTechTable>(0x1773a9c);
auto* const fn_TechSetLevel = reinterpret_cast<Fn_TechSetLevel>(0x1777a94);

CmdResult setTechCmd(const std::vector<CString>& args, const char* tableName, const char* label) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    ensureConsoleConfigApplied();
    if (args.empty() || !allDigits(args[0]))
        return fail(std::string("Usage: ") + label + " <level> [tag]");
    int level = atoi(args[0].c_str());
    if (level < 0 || level > 32) return fail("Level must be 0-32");
    uint64_t tagWord = fn_GetTagHelper(args, 1);
    int16_t idx = (int16_t)((tagWord >> 32) & 0xffff);
    void* country = countryByIndex(idx);
    if (!country) return fail("Unknown country");
    void* status = *reinterpret_cast<void**>((char*)country + 0x2448);
    void* db = fn_TechDBAccess();
    if (!status || !db) return fail("Technology data not ready");
    CString tname(tableName);
    const void* table = fn_GetTechTable(db, tname);
    if (!table) return fail("Unknown technology table");
    fn_TechSetLevel(status, table, level, true);
    res.ok = true;
    res.msg = std::string("Set ") + label + " to " + std::to_string(level);
    logline("%s: country idx %d level -> %d", label, (int)idx, level);
    return res;
}

extern "C" CmdResult onExecuteAdmTech(const std::vector<CString>& args) { return setTechCmd(args, "adm_tech", "adm_tech"); }
extern "C" CmdResult onExecuteDipTech(const std::vector<CString>& args) { return setTechCmd(args, "dip_tech", "dip_tech"); }
extern "C" CmdResult onExecuteMilTech(const std::vector<CString>& args) { return setTechCmd(args, "mil_tech", "mil_tech"); }

void overwriteCommand(uintptr_t entry, const char* expectName, const char* newName,
                      const char* newDesc, void* func, const char* arg2, const char* id) {
    const char* cur = *reinterpret_cast<const char* const*>(entry);
    if (!cur || strcmp(cur, expectName) != 0) {
        logline("tech cmd: entry %s check failed (%p), skipped", expectName, (const void*)cur);
        return;
    }
    static const char kArg1[] = "<level>";
    uintptr_t pageBase = entry & ~uintptr_t(4095);
    if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE) != 0) {
        logline("tech cmd: mprotect failed for %s", expectName);
        return;
    }
    *reinterpret_cast<const char**>(entry + 0x00) = newName;
    *reinterpret_cast<const char**>(entry + 0x28) = newDesc;
    *reinterpret_cast<void**>(entry + 0x30) = func;
    *reinterpret_cast<uint64_t*>(entry + 0x38) = 2;
    *reinterpret_cast<const char**>(entry + 0x40) = kArg1;
    *reinterpret_cast<const char**>(entry + 0x48) = arg2;
    mprotect((void*)pageBase, 4096, PROT_READ);
    g_regs.push_back({entry, id, newName, newDesc});
    logline("tech cmd: %s installed over %s", newName, expectName);
}

void installTechCommands() {
    static const char kArgTag[] = "<tag>";
    overwriteCommand(0x2f9e138, "leak", cmdName("adm_tech", "adm_tech"),
                     cmdDesc("adm_tech", "Set administrative technology level"), (void*)&onExecuteAdmTech, kArgTag, "adm_tech");
    overwriteCommand(0x2f9e1d8, "leak_gpu", cmdName("dip_tech", "dip_tech"),
                     cmdDesc("dip_tech", "Set diplomatic technology level"), (void*)&onExecuteDipTech, kArgTag, "dip_tech");
    overwriteCommand(0x2fa2238, "writetestentities", cmdName("mil_tech", "mil_tech"),
                     cmdDesc("mil_tech", "Set military technology level"), (void*)&onExecuteMilTech, kArgTag, "mil_tech");
}

// ---- change_government / free_country console commands ----
// change_government <type> [tag]: CCountry::SetGovernment(gov, true, true)
// (the same call CCountry::ChangeGovernment tail-uses). GetGovernment
// returns the null-government singleton for unknown names, so the type
// is whitelist-validated first (like change_culture).
// free_country [tag]: CCountry::GrantIndependence(false, true) on the
// subject country — the exact sever call CCountry::ReleaseAllSubjects
// makes per subject. Overlord CCountryTag word lives at country+0x18d8
// (top byte nonzero while a subject relationship exists).
using Fn_GovDBAccess = void* (*)();
using Fn_GovGetGovernment = const void* (*)(const void* db, const CString& name);
using Fn_GetNullGovernment = const void* (*)();
using Fn_SetGovernment = void (*)(void* country, const void* gov, bool, bool);
using Fn_GrantIndependence = void (*)(void* country, bool, bool);

auto* const fn_GovDBAccess = reinterpret_cast<Fn_GovDBAccess>(ADDR_GovDBAccess);
auto* const fn_GovGetGovernment = reinterpret_cast<Fn_GovGetGovernment>(ADDR_GovGetGovernment);
auto* const fn_GetNullGovernment = reinterpret_cast<Fn_GetNullGovernment>(ADDR_NullGovernment);
auto* const fn_SetGovernment = reinterpret_cast<Fn_SetGovernment>(ADDR_SetGovernment);
auto* const fn_GrantIndependence = reinterpret_cast<Fn_GrantIndependence>(ADDR_GrantIndependence);

extern "C" CmdResult onExecuteChangeGovernment(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    const char* usage = "Usage: change_government <monarchy|republic|theocracy|tribal|native> [tag]";
    if (args.empty()) return fail(usage);
    std::string type = toLowerStr(args[0]);
    ensureConsoleConfigApplied();
    auto ait = g_govAliases.find(type);
    if (ait != g_govAliases.end()) type = ait->second;
    else if (!g_cfgLoaded && type == "native_council") type = "native"; // built-in default until config loads
    if (type != "monarchy" && type != "republic" && type != "theocracy" &&
        type != "tribal" && type != "native")
        return fail("Unknown government type: " + std::string(args[0].c_str()));
    void* db = fn_GovDBAccess();
    if (!db) return fail("Government database not ready");
    CString tname(type);
    const void* gov = fn_GovGetGovernment(db, tname);
    if (!gov || gov == fn_GetNullGovernment())
        return fail("Unknown government type: " + std::string(args[0].c_str()));
    uint64_t tagWord = fn_GetTagHelper(args, 1);
    int16_t idx = (int16_t)((tagWord >> 32) & 0xffff);
    void* country = countryByIndex(idx);
    if (!country) return fail("Unknown country");
    fn_SetGovernment(country, gov, true, true);
    res.ok = true;
    res.msg = "Changed government to " + type;
    logline("change_government: country idx %d government -> %s", (int)idx, type.c_str());
    return res;
}

extern "C" CmdResult onExecuteFreeCountry(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    ensureConsoleConfigApplied();
    uint64_t tagWord = fn_GetTagHelper(args, 0);
    int16_t idx = (int16_t)((tagWord >> 32) & 0xffff);
    void* country = countryByIndex(idx);
    if (!country) return fail("Unknown country");
    uint64_t ov = *reinterpret_cast<uint64_t*>((char*)country + OFF_COUNTRY_OVERLORD);
    if ((ov >> 56) == 0) return fail("Country is not a subject");
    char ovtag[5] = {(char)(ov & 0xff), (char)((ov >> 8) & 0xff), (char)((ov >> 16) & 0xff), 0, 0};
    fn_GrantIndependence(country, false, true);
    uint64_t ov2 = *reinterpret_cast<uint64_t*>((char*)country + OFF_COUNTRY_OVERLORD);
    logline("free_country: country idx %d overlord %s, word 0x%llx -> 0x%llx",
            (int)idx, ovtag, (unsigned long long)ov, (unsigned long long)ov2);
    if ((ov2 >> 56) != 0) return fail("Still a subject after GrantIndependence");
    res.ok = true;
    res.msg = std::string("Freed country from overlord ") + ovtag;
    return res;
}

void overwriteCommandEx(uintptr_t entry, const char* expectName, const char* newName,
                        const char* newDesc, void* func, uint64_t nargs,
                        const char* arg1, const char* arg2, const char* id) {
    const char* cur = *reinterpret_cast<const char* const*>(entry);
    if (!cur || strcmp(cur, expectName) != 0) {
        logline("cmd install: entry %s check failed (%p), skipped", expectName, (const void*)cur);
        return;
    }
    uintptr_t pageBase = entry & ~uintptr_t(4095);
    if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE) != 0) {
        logline("cmd install: mprotect failed for %s", expectName);
        return;
    }
    *reinterpret_cast<const char**>(entry + 0x00) = newName;
    *reinterpret_cast<const char**>(entry + 0x28) = newDesc;
    *reinterpret_cast<void**>(entry + 0x30) = func;
    *reinterpret_cast<uint64_t*>(entry + 0x38) = nargs;
    *reinterpret_cast<const char**>(entry + 0x40) = arg1;
    *reinterpret_cast<const char**>(entry + 0x48) = arg2;
    mprotect((void*)pageBase, 4096, PROT_READ);
    g_regs.push_back({entry, id, newName, newDesc});
    logline("cmd install: %s installed over %s", newName, expectName);
}

// ---- make_emperor / make_eoc / set_papal_controller ----
// Mirror the engine's own script-effect Execute bodies:
//   HRE:  CEmpire embedded at gameState+0x15d8;
//         SetEmperor(tag, 0, true, false)  (CEmperorEffect path)
//   EoC:  CCelestialEmpire embedded at gameState+0x1b20;
//         SetEmperor(tag, 0, true, false)  (CSetCelestialEmperorEffect)
//   Papal: religion at country+0xf10 -> GetPapacy -> CanPlayWithPapacy
//          -> CPapacy::AccessInstanceData -> SetPope(tag, false)
//          (CSetPapalControllerEffect path)
// Args: [tag] — resolved with the engine GetTag helper at index 0,
// falling back to the player country.
using Fn_SetEmperor = void (*)(void* empire, uint64_t tag, int reformStatus, bool, bool);
using Fn_ReligionGetPapacy = const void* (*)(const void* religion);
using Fn_PapacyCanPlay = bool (*)(const void* papacy);
using Fn_PapacyAccessInst = void* (*)(const void* papacy);
using Fn_PapacySetPope = void (*)(void* instData, uint64_t tag, bool);

auto* const fn_SetEmperorHRE = reinterpret_cast<Fn_SetEmperor>(ADDR_SetEmperorHRE);
auto* const fn_SetEmperorCelest = reinterpret_cast<Fn_SetEmperor>(ADDR_SetEmperorCelest);
auto* const fn_ReligionGetPapacy = reinterpret_cast<Fn_ReligionGetPapacy>(ADDR_ReligionGetPapacy);
auto* const fn_PapacyCanPlay = reinterpret_cast<Fn_PapacyCanPlay>(ADDR_PapacyCanPlay);
auto* const fn_PapacyAccessInst = reinterpret_cast<Fn_PapacyAccessInst>(ADDR_PapacyAccessInst);
auto* const fn_PapacySetPope = reinterpret_cast<Fn_PapacySetPope>(ADDR_PapacySetPope);

CmdResult setEmperorCmd(const std::vector<CString>& args, size_t gsOff,
                        Fn_SetEmperor fn, const char* label, const char* doneMsg) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    ensureConsoleConfigApplied();
    void* gs = *reinterpret_cast<void**>(ADDR_GameStateInst);
    if (!gs) return fail("No game running");
    uint64_t tagWord = fn_GetTagHelper(args, 0);
    int16_t idx = (int16_t)((tagWord >> 32) & 0xffff);
    if (!countryByIndex(idx)) return fail("Unknown country");
    fn((char*)gs + gsOff, tagWord, 0, true, false);
    res.ok = true;
    res.msg = doneMsg;
    logline("%s: country idx %d made emperor", label, (int)idx);
    return res;
}

extern "C" CmdResult onExecuteMakeEmperor(const std::vector<CString>& args) {
    return setEmperorCmd(args, OFF_GS_HRE_EMPIRE, fn_SetEmperorHRE, "make_emperor",
                         "Made country the Holy Roman Emperor");
}
extern "C" CmdResult onExecuteMakeEoc(const std::vector<CString>& args) {
    return setEmperorCmd(args, OFF_GS_CELESTIAL_EMPIRE, fn_SetEmperorCelest, "make_eoc",
                         "Made country the Emperor of China");
}
extern "C" CmdResult onExecuteSetPapalController(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    ensureConsoleConfigApplied();
    uint64_t tagWord = fn_GetTagHelper(args, 0);
    int16_t idx = (int16_t)((tagWord >> 32) & 0xffff);
    void* country = countryByIndex(idx);
    if (!country) return fail("Unknown country");
    const void* religion = *reinterpret_cast<const void**>((char*)country + OFF_COUNTRY_RELIGION);
    if (!religion) return fail("Country has no religion");
    const void* papacy = fn_ReligionGetPapacy(religion);
    if (!papacy || !fn_PapacyCanPlay(papacy))
        return fail("Country's religion has no playable papacy");
    void* inst = fn_PapacyAccessInst(papacy);
    if (!inst) return fail("Papacy instance data not ready");
    fn_PapacySetPope(inst, tagWord, false);
    res.ok = true;
    res.msg = "Made country the Papal Controller";
    logline("set_papal_controller: country idx %d made papal controller", (int)idx);
    return res;
}

void installImperialCommands() {
    static const char kArgTag[] = "<tag>";
    // Slots: timer_start / timer_show / timer_restart debug entries.
    overwriteCommandEx(0x2f9e8b8, "timer_start", cmdName("make_emperor", "make_emperor"),
                       cmdDesc("make_emperor", "Make country the Holy Roman Emperor"),
                       (void*)&onExecuteMakeEmperor, 1, kArgTag, kArgTag, "make_emperor");
    overwriteCommandEx(0x2f9e958, "timer_show", cmdName("make_eoc", "make_eoc"),
                       cmdDesc("make_eoc", "Make country the Emperor of China"),
                       (void*)&onExecuteMakeEoc, 1, kArgTag, kArgTag, "make_eoc");
    overwriteCommandEx(0x2f9e9f8, "timer_restart", cmdName("set_papal_controller", "set_papal_controller"),
                       cmdDesc("set_papal_controller", "Make country the Papal Controller"),
                       (void*)&onExecuteSetPapalController, 1, kArgTag, kArgTag, "set_papal_controller");
}

void installGovernmentCommands() {
    static const char kArgGov[] = "<government type>";
    static const char kArgTag[] = "<tag>";
    // Slots: the "helphelp" joke entry and the timer_dump debug entry.
    overwriteCommandEx(0x2fa0078, "helphelp", cmdName("change_government", "change_government"),
                       cmdDesc("change_government", "Change government type (monarchy/republic/theocracy/tribal/native)"),
                       (void*)&onExecuteChangeGovernment, 2, kArgGov, kArgTag, "change_government");
    overwriteCommandEx(0x2f9ebd8, "timer_dump", cmdName("free_country", "free_country"),
                       cmdDesc("free_country", "Free country from its overlord (break subject relationship)"),
                       (void*)&onExecuteFreeCountry, 1, kArgTag, kArgTag, "free_country");
}

// ---- change_rank console command ----
// change_rank <county|duchy|kingdom|empire|0|1|2|3> [tag]:
// CCountry::SetGovernmentRank(rank, true, false) — records history
// and updates the government name, but skips the CalcGovernmentRank
// dev/prestige restrictions (the set_government_rank_force path), so
// it is a true cheat. Engine rank values: 0 county, 1 duchy,
// 2 kingdom, 3 empire (mirrors scripted set_government_rank).
using Fn_SetGovernmentRank = void (*)(void* country, int rank, bool, bool);
auto* const fn_SetGovernmentRank = reinterpret_cast<Fn_SetGovernmentRank>(ADDR_SetGovernmentRank);

static const char* rankName(int r) {
    switch (r) { case 0: return "county"; case 1: return "duchy";
                 case 2: return "kingdom"; case 3: return "empire"; default: return "?"; }
}

extern "C" CmdResult onExecuteChangeRank(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    ensureConsoleConfigApplied();
    const char* usage = "Usage: change_rank <county|duchy|kingdom|empire> [tag]";
    if (args.empty()) return fail(usage);
    std::string a0 = toLowerStr(args[0]);
    int rank = -1;
    if (a0 == "county") rank = 0;
    else if (a0 == "duchy") rank = 1;
    else if (a0 == "kingdom") rank = 2;
    else if (a0 == "empire") rank = 3;
    else if (allDigits(args[0])) {
        rank = atoi(args[0].c_str());
        if (rank < 0 || rank > 3) rank = -1;
    }
    if (rank < 0) return fail("Unknown rank '" + std::string(args[0].c_str()) + "'. " + usage);
    uint64_t tagWord = fn_GetTagHelper(args, 1);
    int16_t idx = (int16_t)((tagWord >> 32) & 0xffff);
    void* country = countryByIndex(idx);
    if (!country) return fail("Unknown country");
    int oldRank = *reinterpret_cast<int*>((char*)country + OFF_COUNTRY_RANK);
    fn_SetGovernmentRank(country, rank, true, false);
    int newRank = *reinterpret_cast<int*>((char*)country + OFF_COUNTRY_RANK);
    logline("change_rank: country idx %d rank %d (%s) -> %d (%s) requested %d",
            (int)idx, oldRank, rankName(oldRank), newRank, rankName(newRank), rank);
    if (newRank != rank)
        return fail("Rank set to " + std::to_string(newRank) + " (" + rankName(newRank) +
                    "), not requested " + std::to_string(rank) + " (" + rankName(rank) + ")");
    res.ok = true;
    res.msg = "Changed rank to " + std::string(rankName(rank)) + " (" + std::to_string(rank) + ")";
    return res;
}

void installRankCommand() {
    static const char kArgRank[] = "<rank>";
    static const char kArgTag[] = "<tag>";
    // Slot: the timer_reset debug entry.
    overwriteCommandEx(0x2f9ea98, "timer_reset", cmdName("change_rank", "change_rank"),
                       cmdDesc("change_rank", "Change country government rank (county/duchy/kingdom/empire)"),
                       (void*)&onExecuteChangeRank, 2, kArgRank, kArgTag, "change_rank");
}


// ---- Deferred config application via PHYSFS_init hook ----
// VFS/PhysFS is not initialized at constructor time (calling
// VFSGetFileLocation then crashes), so config application is
// deferred to just after the engine's PHYSFS_init returns. Slot
// registration above writes built-in defaults immediately; the hook
// (or first command execution) rewrites names/descs from config.
using Fn_PhysfsInit = int (*)(const char*);
static Fn_PhysfsInit orig_PhysfsInit = nullptr;
static int hook_PhysfsInit(const char* a) {
    int r = orig_PhysfsInit(a);
    ensureConsoleConfigApplied();
    return r;
}
static bool rel32FitsPhysfs(uintptr_t from, uintptr_t to) {
    int64_t d = (int64_t)to - (int64_t)(from + 5);
    return d >= INT32_MIN && d <= INT32_MAX;
}
static bool installPhysfsHook() {
    constexpr uintptr_t kPhysfsInit = 0x2568d10;
    static const unsigned char expect[] = {0x55, 0x41, 0x57, 0x41, 0x56, 0x53};
    if (memcmp((void*)kPhysfsInit, expect, sizeof(expect)) != 0) {
        logline("physfs hook: prologue mismatch, skipped (config applies on first command)");
        return false;
    }
    unsigned char* page = nullptr;
    const uintptr_t hints[] = {0x08000000, 0x10000000, 0x20000000, 0x30000000, 0x01000000};
    for (uintptr_t h : hints) {
        void* m = mmap((void*)h, 4096, PROT_READ | PROT_WRITE | PROT_EXEC,
                       MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (m == MAP_FAILED) continue;
        if (rel32FitsPhysfs(kPhysfsInit, (uintptr_t)m)) { page = (unsigned char*)m; break; }
        munmap(m, 4096);
    }
    if (!page) { logline("physfs hook: no trampoline page"); return false; }
    unsigned char* p = page;
    *p++ = 0x48; *p++ = 0xB8;
    void* hf = (void*)&hook_PhysfsInit;
    memcpy(p, &hf, 8); p += 8;
    while ((uintptr_t)p % 16) *p++ = 0x90;
    unsigned char* origStub = p;
    constexpr int stolen = 7;
    memcpy(p, (void*)kPhysfsInit, stolen); p += stolen;
    *p++ = 0xE9;
    int32_t back = (int32_t)((int64_t)(kPhysfsInit + stolen) - (int64_t)((uintptr_t)p + 4));
    memcpy(p, &back, 4); p += 4;
    __builtin___clear_cache((char*)page, (char*)p);
    uintptr_t pageBase = kPhysfsInit & ~uintptr_t(4095);
    if (mprotect((void*)pageBase, 4096, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) return false;
    int32_t rel = (int32_t)((int64_t)(uintptr_t)page - (int64_t)(kPhysfsInit + 5));
    unsigned char* dst = (unsigned char*)kPhysfsInit;
    dst[0] = 0xE9; memcpy(dst + 1, &rel, 4);
    for (int i = 5; i < stolen; ++i) dst[i] = 0x90;
    __builtin___clear_cache((char*)kPhysfsInit, (char*)kPhysfsInit + stolen);
    mprotect((void*)pageBase, 4096, PROT_READ | PROT_EXEC);
    orig_PhysfsInit = reinterpret_cast<Fn_PhysfsInit>(origStub);
    logline("physfs hook installed (deferred console config)");
    return true;
}

__attribute__((constructor)) void init() {
    char exe[PATH_MAX] = {0};
    ssize_t n = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
    if (n <= 0 || !strstr(exe, "eu4")) return;
    logline("loaded into %s", exe);
    installChangeCultureCommand();
    installTechCommands();
    installGovernmentCommands();
    installImperialCommands();
    installRankCommand();
    // No PHYSFS hook: config applies on first command execution
    // (VFS is not safe to touch during startup init).
}

} // namespace
