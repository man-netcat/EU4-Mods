#include "context.h"
#include "handlers.h"
#include <cstdlib>
#include <cstring>
#include <sys/mman.h>

namespace consolecmd {
// ---- change_culture console command ----
// Mirrors OnExecute_ChangeReligion: `change_culture <culture> [tag]` changes
// a country's primary culture; `change_culture <province_id> <culture>`
// changes a province's culture. Registered by overwriting the unused
// "bearhaslanded" easter-egg entry in the static console command table
// (160-byte entries: name@+0, desc@+0x28, func@+0x30, nargs@+0x38,
// arg1@+0x40, arg2@+0x48).


extern "C" CmdResult onExecuteChangeCulture(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    g_ctx->registry.ensureApplied(g_ctx->config);
    const char* usage = "You need to specify either a province ID (and possibly a culture) or just a culture. Usage: change_culture <Province ID> <Culture>";
    if (args.empty()) return fail(usage);

    void* cultDb = g_ctx->engine.culture.cultureAccess();
    if (!cultDb) return fail("Culture database not ready");
    // GetCulture returns the null-culture singleton for unknown names
    // (unlike GetReligion, which returns null), so reject it explicitly.
    void* nullCulture = *reinterpret_cast<void**>(ADDR_NullCultureInst);
    auto lookupCulture = [&](const std::string& lowered) -> const void* {
        const void* c = g_ctx->engine.culture.getCulture(cultDb, lowered);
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
        void** begin = *reinterpret_cast<void***>((char*)gs + OFF_GS_PROVINCES_BEGIN);
        void** end = *reinterpret_cast<void***>((char*)gs + OFF_GS_PROVINCES_END);
        int count = begin && end ? (int)(end - begin) : 0;
        if (pid <= 0 || pid >= count) return fail("Invalid province ID");
        char* provBase = *reinterpret_cast<char**>((char*)gs + OFF_GS_PROVBASE);
        if (!provBase) return fail("No game running");
        void* province = provBase + (size_t)pid * PROVINCE_STRIDE;
        g_ctx->engine.culture.provSetCulture(province, culture, false, false);
        res.ok = true;
        res.msg = "Changed culture to " + std::string(args[1].c_str());
        logline("change_culture: province %d culture -> %s", pid, args[1].c_str());
        return res;
    }

    std::string cname = toLowerStr(args[0]);
    const void* culture = lookupCulture(cname);
    if (!culture) return fail("Unknown culture: " + std::string(args[0].c_str()));
    auto tr = g_ctx->engine.country.resolveTagCountry(args, 1);
    void* country = tr.country;
    if (!country) return fail("Unknown country");
    g_ctx->engine.culture.setPrimaryCulture(country, culture, false, false);
    res.ok = true;
    res.msg = "Changed culture to " + std::string(args[0].c_str());
    logline("change_culture: country tr.idx %d culture -> %s", (int)tr.idx, args[0].c_str());
    return res;
}

void installChangeCultureCommand() {
    constexpr uintptr_t kBearEntry = ADDR_BearHasLandedEntry; // 160-byte entry, name@+0
    const char* cur = *reinterpret_cast<const char* const*>(kBearEntry);
    if (!cur || strcmp(cur, "bearhaslanded") != 0) {
        logline("change_culture: bearhaslanded entry check failed (%p), skipped", (const void*)cur);
        return;
    }
    const char* kName = g_ctx->config.name("change_culture", "change_culture");
    const char* kDesc = g_ctx->config.desc("change_culture", "Change primary culture of a province or the current country");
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
    *reinterpret_cast<const char**>(kBearEntry + 0x40) = (const char*)ADDR_BearArgString; // "<province ID>"
    *reinterpret_cast<const char**>(kBearEntry + 0x48) = kArg2;
    mprotect((void*)pageBase, 4096, PROT_READ);
    g_ctx->registry.addRecord(kBearEntry, "change_culture", kName, kDesc);
    logline("change_culture console command installed (bearhaslanded slot)");
}


} // namespace consolecmd
