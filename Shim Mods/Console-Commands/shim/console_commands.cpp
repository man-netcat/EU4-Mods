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
//
// Composition root only: owns the ConsoleContext (engine API +
// config + command registry) and installs the handler modules.
#include "context.h"
#include "handlers.h"
#include <cstring>
#include <limits.h>
#include <unistd.h>

namespace consolecmd {
ConsoleContext* g_ctx = nullptr;
} // namespace consolecmd

__attribute__((constructor)) static void init() {
    char exe[PATH_MAX] = {0};
    ssize_t n = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
    if (n <= 0 || !strstr(exe, "eu4")) return;
    shimlog::init("[console-commands]", "console_commands.log");
    try {
        static consolecmd::ConsoleContext ctx;
        consolecmd::g_ctx = &ctx;
        consolecmd::logline("loaded into %s", exe);
        consolecmd::installChangeCultureCommand();
        consolecmd::installTechCommands();
        consolecmd::installGovernmentCommands();
        consolecmd::installImperialCommands();
        consolecmd::installRankCommand();
    } catch (...) {
        consolecmd::logline("init: exception during command install (shim inactive)");
    }
}
