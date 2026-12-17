#include "context.h"
#include "handlers.h"

namespace consolecmd {
// ---- change_government / free_country console commands ----
// change_government <type> [tag]: CCountry::SetGovernment(gov, true, true)
// (the same call CCountry::ChangeGovernment tail-uses). GetGovernment
// returns the null-government singleton for unknown names, so the type
// is whitelist-validated first (like change_culture).
// free_country [tag]: CCountry::GrantIndependence(false, true) on the
// subject country — the exact sever call CCountry::ReleaseAllSubjects
// makes per subject. Overlord CCountryTag word lives at country+0x18d8
// (top byte nonzero while a subject relationship exists).


extern "C" CmdResult onExecuteChangeGovernment(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    const char* usage = "Usage: change_government <monarchy|republic|theocracy|tribal|native> [tag]";
    if (args.empty()) return fail(usage);
    std::string type = toLowerStr(args[0]);
    g_ctx->registry.ensureApplied(g_ctx->config);
    { std::string mapped;
      if (g_ctx->config.govAliasFor(type, mapped)) type = mapped;
      else if (!g_ctx->config.loaded() && type == "native_council") type = "native"; } // built-in default until config loads
    if (type != "monarchy" && type != "republic" && type != "theocracy" &&
        type != "tribal" && type != "native")
        return fail("Unknown government type: " + std::string(args[0].c_str()));
    void* db = g_ctx->engine.government.govDBAccess();
    if (!db) return fail("Government database not ready");
    CString tname(type);
    const void* gov = g_ctx->engine.government.govGetGovernment(db, tname);
    if (!gov || gov == g_ctx->engine.government.getNullGovernment())
        return fail("Unknown government type: " + std::string(args[0].c_str()));
    auto tr = g_ctx->engine.country.resolveTagCountry(args, 1);
    void* country = tr.country;
    if (!country) return fail("Unknown country");
    g_ctx->engine.government.setGovernment(country, gov, true, true);
    res.ok = true;
    res.msg = "Changed government to " + type;
    logline("change_government: country tr.idx %d government -> %s", (int)tr.idx, type.c_str());
    return res;
}

extern "C" CmdResult onExecuteFreeCountry(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    g_ctx->registry.ensureApplied(g_ctx->config);
    auto tr = g_ctx->engine.country.resolveTagCountry(args, 0);
    void* country = tr.country;
    if (!country) return fail("Unknown country");
    uint64_t ov = *reinterpret_cast<uint64_t*>((char*)country + OFF_COUNTRY_OVERLORD);
    if ((ov >> 56) == 0) return fail("Country is not a subject");
    char ovtag[5] = {(char)(ov & 0xff), (char)((ov >> 8) & 0xff), (char)((ov >> 16) & 0xff), 0, 0};
    g_ctx->engine.government.grantIndependence(country, false, true);
    uint64_t ov2 = *reinterpret_cast<uint64_t*>((char*)country + OFF_COUNTRY_OVERLORD);
    logline("free_country: country tr.idx %d overlord %s, word 0x%llx -> 0x%llx",
            (int)tr.idx, ovtag, (unsigned long long)ov, (unsigned long long)ov2);
    if ((ov2 >> 56) != 0) return fail("Still a subject after GrantIndependence");
    res.ok = true;
    res.msg = std::string("Freed country from overlord ") + ovtag;
    return res;
}

void installGovernmentCommands() {
    static const char kArgGov[] = "<government type>";
    static const char kArgTag[] = "<tag>";
    // Slots: the "helphelp" joke entry and the timer_dump debug entry.
    g_ctx->registry.registerCommand(0x2fa0078, "helphelp", g_ctx->config.name("change_government", "change_government"),
                       g_ctx->config.desc("change_government", "Change government type (monarchy/republic/theocracy/tribal/native)"),
                       (void*)&onExecuteChangeGovernment, 2, kArgGov, kArgTag, "change_government");
    g_ctx->registry.registerCommand(0x2f9ebd8, "timer_dump", g_ctx->config.name("free_country", "free_country"),
                       g_ctx->config.desc("free_country", "Free country from its overlord (break subject relationship)"),
                       (void*)&onExecuteFreeCountry, 1, kArgTag, kArgTag, "free_country");
}


} // namespace consolecmd
