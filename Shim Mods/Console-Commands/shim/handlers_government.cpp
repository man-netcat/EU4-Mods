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


CmdResult ChangeGovernmentHandler::execute(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    const char* usage = "Usage: change_government <monarchy|republic|theocracy|tribal|native> [tag]";
    if (args.empty()) return fail(usage);
    std::string type = toLowerStr(args[0]);
    ctx_.registry.ensureApplied(ctx_.config);
    { std::string mapped;
      if (ctx_.config.govAliasFor(type, mapped)) type = mapped;
      else if (!ctx_.config.loaded() && type == "native_council") type = "native"; } // built-in default until config loads
    if (type != "monarchy" && type != "republic" && type != "theocracy" &&
        type != "tribal" && type != "native")
        return fail("Unknown government type: " + std::string(args[0].c_str()));
    void* db = ctx_.engine.government.govDBAccess();
    if (!db) return fail("Government database not ready");
    CString tname(type);
    const void* gov = ctx_.engine.government.govGetGovernment(db, tname);
    if (!gov || gov == ctx_.engine.government.getNullGovernment())
        return fail("Unknown government type: " + std::string(args[0].c_str()));
    auto tr = ctx_.engine.country.resolveTagCountry(args, 1);
    void* country = tr.country;
    if (!country) return fail("Unknown country");
    ctx_.engine.government.setGovernment(country, gov, true, true);
    res.ok = true;
    res.msg = "Changed government to " + type;
    logline("change_government: country tr.idx %d government -> %s", (int)tr.idx, type.c_str());
    return res;
}

CmdResult TurnRevolutionaryHandler::execute(const std::vector<CString>& args) {
    if (args.size() > 1) return {false, "Usage: turn_revolutionary [tag]"};
    if (!ctx_.engine.province.gameState()) return {false, "Game state not ready"};
    ctx_.registry.ensureApplied(ctx_.config);
    const auto target = ctx_.engine.country.resolveTagCountry(args, 0);
    if (!target.country) return {false, "Unknown country"};
    switch (ctx_.engine.government.enactRevolution(target.country)) {
        case RevolutionResult::Applied:
            logline("turn_revolutionary: country tr.idx %d turned revolutionary", (int)target.idx);
            return {true, "Country turned revolutionary"};
        case RevolutionResult::AlreadyRevolutionary:
            return {true, "Country is already revolutionary"};
        case RevolutionResult::EffectUnavailable:
            return {false, "Revolution scripted effect is unavailable"};
        case RevolutionResult::Unchanged:
            return {false, "Revolution effect ran, but the country did not become revolutionary"};
    }
    return {false, "Unknown revolution result"};
}

CmdResult FreeCountryHandler::execute(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    ctx_.registry.ensureApplied(ctx_.config);
    auto tr = ctx_.engine.country.resolveTagCountry(args, 0);
    void* country = tr.country;
    if (!country) return fail("Unknown country");
    uint64_t ov = *reinterpret_cast<uint64_t*>((char*)country + OFF_COUNTRY_OVERLORD);
    if ((ov >> 56) == 0) return fail("Country is not a subject");
    char ovtag[5] = {(char)(ov & 0xff), (char)((ov >> 8) & 0xff), (char)((ov >> 16) & 0xff), 0, 0};
    ctx_.engine.government.grantIndependence(country, false, true);
    uint64_t ov2 = *reinterpret_cast<uint64_t*>((char*)country + OFF_COUNTRY_OVERLORD);
    logline("free_country: country tr.idx %d overlord %s, word 0x%llx -> 0x%llx",
            (int)tr.idx, ovtag, (unsigned long long)ov, (unsigned long long)ov2);
    if ((ov2 >> 56) != 0) return fail("Still a subject after GrantIndependence");
    res.ok = true;
    res.msg = std::string("Freed country from overlord ") + ovtag;
    return res;
}

} // namespace consolecmd
