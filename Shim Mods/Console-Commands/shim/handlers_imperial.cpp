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


CmdResult EmperorHandler::execute(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    ctx_.registry.ensureApplied(ctx_.config);
    void* gs = *reinterpret_cast<void**>(ADDR_GameStateInst);
    if (!gs) return fail("No game running");
    auto tr = ctx_.engine.country.resolveTagCountry(args, 0);
    if (!tr.country) return fail("Unknown country");
    fn_((char*)gs + gsOff_, tr.word, 0, true, false);
    res.ok = true;
    res.msg = doneMsg_;
    logline("%s: country tr.idx %d made emperor", label_, (int)tr.idx);
    return res;
}

CmdResult PapalControllerHandler::execute(const std::vector<CString>& args) {
    CmdResult res{false, ""};
    auto fail = [&](const std::string& m) { res.msg = m; return res; };
    ctx_.registry.ensureApplied(ctx_.config);
    auto tr = ctx_.engine.country.resolveTagCountry(args, 0);
    void* country = tr.country;
    if (!country) return fail("Unknown country");
    const void* religion = *reinterpret_cast<const void**>((char*)country + OFF_COUNTRY_RELIGION);
    if (!religion) return fail("Country has no religion");
    const void* papacy = ctx_.engine.imperial.religionGetPapacy(religion);
    if (!papacy || !ctx_.engine.imperial.papacyCanPlay(papacy))
        return fail("Country's religion has no playable papacy");
    void* inst = ctx_.engine.imperial.papacyAccessInst(papacy);
    if (!inst) return fail("Papacy instance data not ready");
    ctx_.engine.imperial.papacySetPope(inst, tr.word, false);
    res.ok = true;
    res.msg = "Made country the Papal Controller";
    logline("set_papal_controller: country tr.idx %d made papal controller", (int)tr.idx);
    return res;
}

} // namespace consolecmd
