# Console-Commands shim — architecture

LD_PRELOAD shim (`libconsole_commands.so`) for EU4 v1.37.5.0 (Linux).
It overwrites unused entries in the engine's static console command
table (160-byte entries) with its own commands. Command names,
descriptions and government aliases are data
(`tools/console_commands.txt`); the C++ is registration + execution.

## Module map

```
console_commands.cpp  composition root: ConsoleContext ownership + explicit registration table
  command_table.cpp   CommandRegistry: entry writes (mprotect), handler dispatch,
                      per-index trampolines (cmdTrampoline<N> in command_table.h)
  handlers.h          ICommand interface + handler class declarations
  handlers_culture.cpp    ChangeCultureHandler::execute
  handlers_tech.cpp       TechHandler::execute (adm/dip/mil via tableName/label params)
  handlers_government.cpp ChangeGovernmentHandler / FreeCountryHandler
  handlers_imperial.cpp   EmperorHandler / PapalControllerHandler
  handlers_rank.cpp       ChangeRankHandler::execute
  handlers_own.cpp        OwnHandler (own_area/own_core_area/own_region/own_core_region)
  console_config.cpp  ConsoleConfig: TSV metadata (names/descs/gov aliases), lazy load
  context.h           ConsoleContext { EngineApi; ConsoleConfig; CommandRegistry; } + g_ctx
  engine_api.h        ALL engine addresses/offsets + domain facades (see below)
  common.h            CmdResult, string helpers, shared CString/log (shim_common wrappers)
```

Shared with the Dynamic Tag Identity shim (`Shim Mods/shim_common/`,
compiled into each .so separately): `shim_log`, `shim_types`,
`shim_country` (country-DB walk).

## Runtime & dispatch

`ConsoleContext` is the single runtime object, owned by the composition
root and published through the set-once `g_ctx` pointer at preload init.
Handler objects receive `ConsoleContext&` by constructor injection and
never dereference `g_ctx` themselves. The engine stores a raw function
pointer per command entry, so `CommandRegistry` installs one trampoline
per registered handler index (`cmdTrampoline<N>`); trampolines forward
through `dispatchViaRuntime` (command_table.cpp) to the handler object.
Trampolines are also the exception firewall: handler execution exceptions
become `{false, "Internal error"}` instead of unwinding into engine
frames. The preload init body has the same catch-all.

## Engine facades

`EngineApi` is an aggregate of domain facades; handlers use only theirs:

- `CountryApi` — GetTag helper, countryByIndex, resolveTagCountry
- `CultureApi` — culture DB access/lookup, primary + province setters
- `TechApi` — technology DB/table/level setter
- `GovApi` — government DB/lookup/setter, GrantIndependence, SetGovernmentRank,
  and `enact_revolution_effect` in a country-scoped event context
- `ImperialApi` — SetEmperor (HRE/EoC), papacy accessors/setter
- `VfsApi` — VFSGetFileLocation2 (config file location)

Hard rule: every engine address/offset literal (including command-slot
addresses) lives in `engine_api.h`; logic files use named constants.

## Loading

`ConsoleConfig` loads `tools/console_commands.txt` under a uniform
load-once-when-ready policy: stays on built-in defaults while VFS/files
aren't ready, retries until loaded, logs once when data lands. One
init-safety exception: `name()`/`desc()` never trigger a load, because
installers call them from the preload constructor before the engine VFS
is safe to touch (that ordering previously crashed startup). Loading is
triggered at first command execution (`ensureApplied` / `govAliasFor`),
which reapplies config names/descriptions over the built-in defaults.
This shim runs on the engine's command thread only — no locking
anywhere by design.

## Extending: adding a command

1. Implement execution as a method on an `ICommand` subclass in a
   `handlers_*.cpp` (hold `ConsoleContext&` from the constructor; use
   only your domain facade + `ctx_.registry.ensureApplied(ctx_.config)`
   at execute entry; return `CmdResult{ok, msg}`).
2. Add the command's name/description/aliases to
   `tools/console_commands.txt` (built-in defaults in code are the
   fallback until the file loads).
3. Add the slot address as a named constant in `engine_api.h`
   (find an unused debug/easter-egg entry: verify its current name
   string at that address in the binary).
4. Add one `registerHandler(...)` line to the explicit table in
   `console_commands.cpp` — that's the only registration site.
   Slot count limit: trampolines are instantiated for indices 0–13 in
   `CommandRegistry::trampolineFor` (14 commands today); add case 14
   when adding a 15th command.

## Tests

`shim/test.sh` — 18 native unit tests (config TSV parsing incl. lazy-load
triggering, string helpers, registry dispatch/trampoline forwarding to
an empty registry). Currently pass. Zero dependencies. Live verification
of actual command behaviour is manual (user operates the game console).
