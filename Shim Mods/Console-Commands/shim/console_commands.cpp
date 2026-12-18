// Console Commands shim for EU4 1.37.5.0 (Linux) - companion to Dynamic Tag Identity.
// Adds console commands by overwriting unused entries in the engine's static
// command table (160-byte entries). Commands:
//   change_culture <culture> [tag] | change_culture <province_id> <culture>
//   adm_tech <level> [tag] / dip_tech <level> [tag] / mil_tech <level> [tag]
//   change_government <type> [tag]
//   free_country [tag]
//   make_emperor [tag] / make_eoc [tag] / set_papal_controller [tag]
//   change_rank <county|duchy|kingdom|empire|0-3> [tag]
// Build: ./build.sh ; load via LD_PRELOAD (see README).
//
// Composition root only: owns the ConsoleContext (engine API +
// config + command registry) and registers every command handler
// in one explicit table below. To add a command: write an ICommand
// implementation in a handlers_*.cpp, then add one registerHandler
// line here.
#include "context.h"
#include "handlers.h"
#include <cstring>
#include <limits.h>
#include <memory>
#include <unistd.h>

namespace consolecmd {
ConsoleContext* g_ctx = nullptr;
} // namespace consolecmd

__attribute__((constructor)) static void init() {
    char exe[PATH_MAX] = {0};
    ssize_t n = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
    if (n <= 0 || !strstr(exe, "eu4")) return;
    shimlog::init("[console-commands]", "console_commands.log");
    using namespace consolecmd;
    try {
        static consolecmd::ConsoleContext ctx;
        consolecmd::g_ctx = &ctx;
        consolecmd::logline("loaded into %s", exe);
        auto& reg = ctx.registry;
        static const char kArgTag[] = "<tag>";
        static const char kArgRank[] = "<rank>";
        static const char kArgGov[] = "<government type>";
        // Overwrites the unused "bearhaslanded" entry; arg1 keeps the
        // engine's own "<province ID>" string for the province form.
        reg.registerHandler(ADDR_BearHasLandedEntry, "bearhaslanded",
            ctx.config.name("change_culture", "change_culture"),
            ctx.config.desc("change_culture", "Change primary culture of a province or the current country"),
            std::make_unique<consolecmd::ChangeCultureHandler>(ctx), 2,
            (const char*)ADDR_BearArgString, "<culture>", "change_culture");
        reg.registerHandler(ADDR_CmdEntryLeak, "leak",
            ctx.config.name("adm_tech", "adm_tech"),
            ctx.config.desc("adm_tech", "Set administrative technology level"),
            std::make_unique<consolecmd::TechHandler>(ctx, "adm_tech", "adm_tech"), 2,
            "<level>", kArgTag, "adm_tech");
        reg.registerHandler(ADDR_CmdEntryLeakGpu, "leak_gpu",
            ctx.config.name("dip_tech", "dip_tech"),
            ctx.config.desc("dip_tech", "Set diplomatic technology level"),
            std::make_unique<consolecmd::TechHandler>(ctx, "dip_tech", "dip_tech"), 2,
            "<level>", kArgTag, "dip_tech");
        reg.registerHandler(ADDR_CmdEntryWriteTest, "writetestentities",
            ctx.config.name("mil_tech", "mil_tech"),
            ctx.config.desc("mil_tech", "Set military technology level"),
            std::make_unique<consolecmd::TechHandler>(ctx, "mil_tech", "mil_tech"), 2,
            "<level>", kArgTag, "mil_tech");
        reg.registerHandler(ADDR_CmdEntryHelpHelp, "helphelp",
            ctx.config.name("change_government", "change_government"),
            ctx.config.desc("change_government", "Change government type (monarchy/republic/theocracy/tribal/native)"),
            std::make_unique<consolecmd::ChangeGovernmentHandler>(ctx), 2,
            kArgGov, kArgTag, "change_government");
        reg.registerHandler(ADDR_CmdEntryTimerDump, "timer_dump",
            ctx.config.name("free_country", "free_country"),
            ctx.config.desc("free_country", "Free country from its overlord (break subject relationship)"),
            std::make_unique<consolecmd::FreeCountryHandler>(ctx), 1,
            kArgTag, kArgTag, "free_country");
        reg.registerHandler(ADDR_CmdEntryTimerStart, "timer_start",
            ctx.config.name("make_emperor", "make_emperor"),
            ctx.config.desc("make_emperor", "Make country the Holy Roman Emperor"),
            std::make_unique<consolecmd::EmperorHandler>(ctx, OFF_GS_HRE_EMPIRE,
                ctx.engine.imperial.setEmperorHRE, "make_emperor",
                "Made country the Holy Roman Emperor"), 1,
            kArgTag, kArgTag, "make_emperor");
        reg.registerHandler(ADDR_CmdEntryTimerShow, "timer_show",
            ctx.config.name("make_eoc", "make_eoc"),
            ctx.config.desc("make_eoc", "Make country the Emperor of China"),
            std::make_unique<consolecmd::EmperorHandler>(ctx, OFF_GS_CELESTIAL_EMPIRE,
                ctx.engine.imperial.setEmperorCelest, "make_eoc",
                "Made country the Emperor of China"), 1,
            kArgTag, kArgTag, "make_eoc");
        reg.registerHandler(ADDR_CmdEntryTimerRestart, "timer_restart",
            ctx.config.name("set_papal_controller", "set_papal_controller"),
            ctx.config.desc("set_papal_controller", "Make country the Papal Controller"),
            std::make_unique<consolecmd::PapalControllerHandler>(ctx), 1,
            kArgTag, kArgTag, "set_papal_controller");
        reg.registerHandler(ADDR_CmdEntryTimerReset, "timer_reset",
            ctx.config.name("change_rank", "change_rank"),
            ctx.config.desc("change_rank", "Change country government rank (county/duchy/kingdom/empire)"),
            std::make_unique<consolecmd::ChangeRankHandler>(ctx), 2,
            kArgRank, kArgTag, "change_rank");
        reg.registerHandler(ADDR_CmdEntryTimerStop, "timer_stop",
            ctx.config.name("own_area", "own_area"),
            ctx.config.desc("own_area", "Take ownership of all provinces in an area"),
            std::make_unique<consolecmd::OwnHandler>(ctx, false, false, "own_area"), 2,
            "<area>", kArgTag, "own_area");
        reg.registerHandler(ADDR_CmdEntryCt, "ct",
            ctx.config.name("own_core_area", "own_core_area"),
            ctx.config.desc("own_core_area", "Take ownership of all provinces in an area and add cores"),
            std::make_unique<consolecmd::OwnHandler>(ctx, true, false, "own_core_area"), 2,
            "<area>", kArgTag, "own_core_area");
        reg.registerHandler(ADDR_CmdEntryPopupPauseAll, "popup_pause_all",
            ctx.config.name("own_region", "own_region"),
            ctx.config.desc("own_region", "Take ownership of all provinces in a region"),
            std::make_unique<consolecmd::OwnHandler>(ctx, false, true, "own_region"), 2,
            "<region>", kArgTag, "own_region");
        reg.registerHandler(ADDR_CmdEntryGuibounds, "guibounds",
            ctx.config.name("own_core_region", "own_core_region"),
            ctx.config.desc("own_core_region", "Take ownership of all provinces in a region and add cores"),
            std::make_unique<consolecmd::OwnHandler>(ctx, true, true, "own_core_region"), 2,
            "<region>", kArgTag, "own_core_region");
    } catch (...) {
        consolecmd::logline("init: exception during command install (shim inactive)");
    }
}
