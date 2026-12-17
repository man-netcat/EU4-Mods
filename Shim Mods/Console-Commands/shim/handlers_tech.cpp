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


CmdResult TechHandler::execute(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    ctx_.registry.ensureApplied(ctx_.config);
    if (args.empty() || !allDigits(args[0]))
        return fail(std::string("Usage: ") + label_ + " <level> [tag]");
    int level = atoi(args[0].c_str());
    if (level < 0 || level > 32) return fail("Level must be 0-32");
    auto tr = ctx_.engine.country.resolveTagCountry(args, 1);
    void* country = tr.country;
    if (!country) return fail("Unknown country");
    void* status = *reinterpret_cast<void**>((char*)country + OFF_COUNTRY_TECHSTATUS);
    void* db = ctx_.engine.tech.techDBAccess();
    if (!status || !db) return fail("Technology data not ready");
    CString tname(tableName_);
    const void* table = ctx_.engine.tech.getTechTable(db, tname);
    if (!table) return fail("Unknown technology table");
    ctx_.engine.tech.techSetLevel(status, table, level, true);
    res.ok = true;
    res.msg = std::string("Set ") + label_ + " to " + std::to_string(level);
    logline("%s: country tr.idx %d level -> %d", label_, (int)tr.idx, level);
    return res;
}

} // namespace consolecmd
