#include "context.h"
#include "handlers.h"
#include <cstdlib>
#include <cstring>

namespace consolecmd {
// ---- adm_tech / dip_tech / mil_tech console commands ----
// Set a country's technology level immediately via
// CTechnologyStatus::SetLevel(table, level, true) (true applies effects).
// Args: <level> [tag] — tag resolved with the engine GetTag helper, which
// falls back to the player country. Registered by overwriting three unused
// debug entries (leak, leak_gpu, writetestentities) in the command table.


CmdResult setTechCmd(const std::vector<CString>& args, const char* tableName, const char* label) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    g_ctx->registry.ensureApplied(g_ctx->config);
    if (args.empty() || !allDigits(args[0]))
        return fail(std::string("Usage: ") + label + " <level> [tag]");
    int level = atoi(args[0].c_str());
    if (level < 0 || level > 32) return fail("Level must be 0-32");
    auto tr = g_ctx->engine.country.resolveTagCountry(args, 1);
    void* country = tr.country;
    if (!country) return fail("Unknown country");
    void* status = *reinterpret_cast<void**>((char*)country + OFF_COUNTRY_TECHSTATUS);
    void* db = g_ctx->engine.tech.techDBAccess();
    if (!status || !db) return fail("Technology data not ready");
    CString tname(tableName);
    const void* table = g_ctx->engine.tech.getTechTable(db, tname);
    if (!table) return fail("Unknown technology table");
    g_ctx->engine.tech.techSetLevel(status, table, level, true);
    res.ok = true;
    res.msg = std::string("Set ") + label + " to " + std::to_string(level);
    logline("%s: country tr.idx %d level -> %d", label, (int)tr.idx, level);
    return res;
}

extern "C" CmdResult onExecuteAdmTech(const std::vector<CString>& args) { return setTechCmd(args, "adm_tech", "adm_tech"); }
extern "C" CmdResult onExecuteDipTech(const std::vector<CString>& args) { return setTechCmd(args, "dip_tech", "dip_tech"); }
extern "C" CmdResult onExecuteMilTech(const std::vector<CString>& args) { return setTechCmd(args, "mil_tech", "mil_tech"); }

void installTechCommands() {
    static const char kArgTag[] = "<tag>";
    g_ctx->registry.registerCommand(0x2f9e138, "leak", g_ctx->config.name("adm_tech", "adm_tech"),
                     g_ctx->config.desc("adm_tech", "Set administrative technology level"), (void*)&onExecuteAdmTech, 2, "<level>", kArgTag, "adm_tech");
    g_ctx->registry.registerCommand(0x2f9e1d8, "leak_gpu", g_ctx->config.name("dip_tech", "dip_tech"),
                     g_ctx->config.desc("dip_tech", "Set diplomatic technology level"), (void*)&onExecuteDipTech, 2, "<level>", kArgTag, "dip_tech");
    g_ctx->registry.registerCommand(0x2fa2238, "writetestentities", g_ctx->config.name("mil_tech", "mil_tech"),
                     g_ctx->config.desc("mil_tech", "Set military technology level"), (void*)&onExecuteMilTech, 2, "<level>", kArgTag, "mil_tech");
}


} // namespace consolecmd
