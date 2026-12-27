// Dynamic Names Core - binary shim for EU4 1.37.5.0 (Linux, ELF EXEC non-PIE)
//
// Composition root only: owns the service instances and wires them
// into the hook installer. All behaviour lives in the module files
// (config, locdb, entries, rankdata, transliterate, mapfit, names,
// flags, hooks) over the EngineApi anti-corruption layer.
//
// Key design constraints (reverse-engineered from the eu4 binary):
//  - Leaves the game state as it was (no SetNameOverrideKey): returns
//    references to shim-owned strings. Presentation-only => MP-safe. Only the
//    rank field changes while a country's conditions are read (live_rank.h).
//  - Vanilla precedence preserved for every country: override_country_name
//    and custom (CN) names win by returning the original function's result
//    untouched. Only its "Eyalet-i Tunus" gives way to our own eyalet names.
//  - Re-entrancy guarded (trigger evaluation may itself fetch names).
//  - Evaluations throttled per tag (200 ms); results are a pure function
//    of synchronised state, so clients converge on the same display name.
#include "config.h"
#include "engine_api.h"
#include "entries.h"
#include "flags.h"
#include "hooks.h"
#include "locdb.h"
#include "log.h"
#include "mapfit.h"
#include "modroot.h"
#include "names.h"
#include "rankdata.h"
#include "transliterate.h"
#include <mutex>
#include <string>
#include <unistd.h>
#include <limits.h>
#include <cstring>

namespace dynname {
struct Services {
    EngineApi engine;
    ModRootProvider root{engine.vfs};
    ShimConfig config{root};
    RankFloors floors{root};
    LocDb loc{engine.loc, root};
    EntryDb entries{engine.scope};
    RankData ranks{engine.ranks, engine.country, config, root, loc};
    Transliterate translit{root};
    MapFit mapfit{root};
    NameResolver names{engine.country, loc, entries, config, floors, ranks, translit, mapfit};
    DynRuntime runtime;
    FlagResolver flags{runtime, engine.country, engine.textures, entries, config, ranks, root};
};
} // namespace dynname

__attribute__((constructor)) static void init() {
    char exe[PATH_MAX] = {0};
    ssize_t n = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
    if (n <= 0 || !strstr(exe, "eu4")) return; // only when preloaded into eu4 itself
    shimlog::init("[dynname-core]", "dynname_core.log");
    try {
        static dynname::Services svc;
        dynname::dynflag_runtimePtr = &svc.runtime;
        svc.runtime.flags = &svc.flags;
        dynname::installAll(exe, svc.runtime, svc.names, svc.flags);
    } catch (...) {
        logline("init: exception during service setup (shim inactive)");
    }
}
