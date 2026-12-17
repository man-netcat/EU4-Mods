#include "context.h"
#include "handlers.h"

namespace consolecmd {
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


CmdResult setEmperorCmd(const std::vector<CString>& args, size_t gsOff,
                        Fn_SetEmperor fn, const char* label, const char* doneMsg) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    g_ctx->registry.ensureApplied(g_ctx->config);
    void* gs = *reinterpret_cast<void**>(ADDR_GameStateInst);
    if (!gs) return fail("No game running");
    auto tr = g_ctx->engine.country.resolveTagCountry(args, 0);
    if (!tr.country) return fail("Unknown country");
    fn((char*)gs + gsOff, tr.word, 0, true, false);
    res.ok = true;
    res.msg = doneMsg;
    logline("%s: country tr.idx %d made emperor", label, (int)tr.idx);
    return res;
}

extern "C" CmdResult onExecuteMakeEmperor(const std::vector<CString>& args) {
    return setEmperorCmd(args, OFF_GS_HRE_EMPIRE, g_ctx->engine.imperial.setEmperorHRE, "make_emperor",
                         "Made country the Holy Roman Emperor");
}
extern "C" CmdResult onExecuteMakeEoc(const std::vector<CString>& args) {
    return setEmperorCmd(args, OFF_GS_CELESTIAL_EMPIRE, g_ctx->engine.imperial.setEmperorCelest, "make_eoc",
                         "Made country the Emperor of China");
}
extern "C" CmdResult onExecuteSetPapalController(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    g_ctx->registry.ensureApplied(g_ctx->config);
    auto tr = g_ctx->engine.country.resolveTagCountry(args, 0);
    void* country = tr.country;
    if (!country) return fail("Unknown country");
    const void* religion = *reinterpret_cast<const void**>((char*)country + OFF_COUNTRY_RELIGION);
    if (!religion) return fail("Country has no religion");
    const void* papacy = g_ctx->engine.imperial.religionGetPapacy(religion);
    if (!papacy || !g_ctx->engine.imperial.papacyCanPlay(papacy))
        return fail("Country's religion has no playable papacy");
    void* inst = g_ctx->engine.imperial.papacyAccessInst(papacy);
    if (!inst) return fail("Papacy instance data not ready");
    g_ctx->engine.imperial.papacySetPope(inst, tr.word, false);
    res.ok = true;
    res.msg = "Made country the Papal Controller";
    logline("set_papal_controller: country tr.idx %d made papal controller", (int)tr.idx);
    return res;
}

void installImperialCommands() {
    static const char kArgTag[] = "<tag>";
    // Slots: timer_start / timer_show / timer_restart debug entries.
    g_ctx->registry.registerCommand(0x2f9e8b8, "timer_start", g_ctx->config.name("make_emperor", "make_emperor"),
                       g_ctx->config.desc("make_emperor", "Make country the Holy Roman Emperor"),
                       (void*)&onExecuteMakeEmperor, 1, kArgTag, kArgTag, "make_emperor");
    g_ctx->registry.registerCommand(0x2f9e958, "timer_show", g_ctx->config.name("make_eoc", "make_eoc"),
                       g_ctx->config.desc("make_eoc", "Make country the Emperor of China"),
                       (void*)&onExecuteMakeEoc, 1, kArgTag, kArgTag, "make_eoc");
    g_ctx->registry.registerCommand(0x2f9e9f8, "timer_restart", g_ctx->config.name("set_papal_controller", "set_papal_controller"),
                       g_ctx->config.desc("set_papal_controller", "Make country the Papal Controller"),
                       (void*)&onExecuteSetPapalController, 1, kArgTag, kArgTag, "set_papal_controller");
}


} // namespace consolecmd
