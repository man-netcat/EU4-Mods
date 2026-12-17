#include "context.h"
#include "handlers.h"
#include <cstdlib>
#include <cstring>

namespace consolecmd {
// ---- change_rank console command ----
// change_rank <county|duchy|kingdom|empire|0|1|2|3> [tag]:
// CCountry::SetGovernmentRank(rank, true, false) — records history
// and updates the government name, but skips the CalcGovernmentRank
// dev/prestige restrictions (the set_government_rank_force path), so
// it is a true cheat. Engine rank values: 0 county, 1 duchy,
// 2 kingdom, 3 empire (mirrors scripted set_government_rank).

static const char* rankName(int r) {
    switch (r) { case 0: return "county"; case 1: return "duchy";
                 case 2: return "kingdom"; case 3: return "empire"; default: return "?"; }
}

extern "C" CmdResult onExecuteChangeRank(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    g_ctx->registry.ensureApplied(g_ctx->config);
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
    auto tr = g_ctx->engine.country.resolveTagCountry(args, 1);
    void* country = tr.country;
    if (!country) return fail("Unknown country");
    int oldRank = *reinterpret_cast<int*>((char*)country + OFF_COUNTRY_RANK);
    g_ctx->engine.government.setGovernmentRank(country, rank, true, false);
    int newRank = *reinterpret_cast<int*>((char*)country + OFF_COUNTRY_RANK);
    logline("change_rank: country tr.idx %d rank %d (%s) -> %d (%s) requested %d",
            (int)tr.idx, oldRank, rankName(oldRank), newRank, rankName(newRank), rank);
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
    g_ctx->registry.registerCommand(0x2f9ea98, "timer_reset", g_ctx->config.name("change_rank", "change_rank"),
                       g_ctx->config.desc("change_rank", "Change country government rank (county/duchy/kingdom/empire)"),
                       (void*)&onExecuteChangeRank, 2, kArgRank, kArgTag, "change_rank");
}



} // namespace consolecmd
