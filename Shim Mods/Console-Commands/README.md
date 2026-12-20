# Console Commands (binary shim)

Extra EU4 console commands, implemented in the binary via a small
`LD_PRELOAD` shim. Companion mod to Dynamic Tag Identity — load both `.so`
files to get names/flags plus these commands; either works alone. Shared
low-level code lives in `../shim_common/` (compiled into each `.so`
separately; see `../README.md`).

## Commands

- `change_culture <culture> [tag]` — set a country's primary culture.
  `change_culture <province_id> <culture>` — set a province's culture.
  Unknown culture names are rejected (like `change_religion`).
- `adm_tech <level> [tag]` / `dip_tech <level> [tag]` / `mil_tech <level> [tag]`
  — set that technology level immediately (effects applied). Level 0-32.
- `change_government <type> [tag]` — set government type immediately.
  Types: `monarchy`, `republic`, `theocracy`, `tribal`, `native`
  (`native_council` accepted as alias). Unknown types are rejected.
- `turn_revolutionary [tag]` — run the game's `enact_revolution_effect` on
  the target country. This includes the usual ruler removal and revolutionary
  reforms. If a Revolution Target already exists, the effect uses the junior
  revolutionary republic reform. Replaces the `ideadump` console entry.
- `free_country [tag]` — free the country from its overlord (breaks any
  subject relationship incl. PU junior, vassal, march, tributary).
  Default target is your current country.
- `make_emperor [tag]` — make the country Holy Roman Emperor.
- `make_eoc [tag]` — make the country Emperor of China.
- `set_papal_controller [tag]` — make the country Papal Controller
  (target's religion must have a playable papacy, i.e. be Catholic
  in practice). Default target is your current country for all three.
- `change_rank <county|duchy|kingdom|empire> [tag]` — set government
  rank immediately, bypassing development/prestige requirements
  (like `set_government_rank_force`). Numeric values also accepted:
  `0`=county, `1`=duchy, `2`=kingdom, `3`=empire. Default target is
  your current country.
- `own_area <area> [tag]` / `own_core_area <area> [tag]` — take ownership
  of every province in a map area, optionally adding cores.
- `own_region <region> [tag]` / `own_core_region <region> [tag]` — same,
  resolving the region to its areas via `map/region.txt`.

`[tag]` is optional; omitted means your current country. Unknown names,
bad levels and out-of-range province IDs are reported, not applied.

## Install

```sh
cd shim && ./build.sh
cp libconsole_commands.so ~/libconsole_commands.so
```

Then preload it alongside Dynamic Tag Identity. With the anvil-linux launcher
script (`~/Paradox/tools/anvil-linux/tools/run-eu4.sh`), append
`~/libconsole_commands.so` to its `LD_PRELOAD` chain (paths must contain no
spaces). Via Steam: launch options
`LD_PRELOAD=$HOME/libdynname_core.so:$HOME/libconsole_commands.so %command%`.

Note: `change_culture` overwrites the unused `bearhaslanded` easter-egg
command entry; `adm_tech`/`dip_tech`/`mil_tech` overwrite `leak`,
`leak_gpu` and `writetestentities`; `change_government` overwrites the
`helphelp` joke entry and `free_country` overwrites `timer_dump`;
`make_emperor`/`make_eoc`/`set_papal_controller` overwrite `timer_start`,
`timer_show` and `timer_restart`; `change_rank` overwrites `timer_reset`;
`own_area`/`own_core_area`/`own_region`/`own_core_region` overwrite
`timer_stop`, `ct`, `popup_pause_all` and `guibounds`. Those debug commands
stop working. There are 14 registered commands (slots 0-13).

## Files

- `shim/console_commands.cpp` — explicit registration table / composition root.
- `shim/command_table.cpp|h` — entry overwrite, per-slot trampolines
  (`cmdTrampoline<0..13>`), dispatch firewall.
- `shim/console_config.cpp|h` — lazy TSV metadata/aliases loader.
- `shim/engine_api.h|cpp` — all engine addresses and domain facades.
- `shim/handlers_culture.cpp`, `handlers_tech.cpp`, `handlers_government.cpp`,
  `handlers_imperial.cpp`, `handlers_rank.cpp`, `handlers_own.cpp` — handlers.
- `shim/build.sh` — build.
- `shim/test.sh` — 18 native tests (currently pass).
- `tools/console_commands.txt` — command metadata (names/descriptions)
  and `change_government` aliases, loaded at first command execution
  (the VFS is not safe to touch during startup). Missing file or keys
  fall back to built-in defaults; renames in this file take effect
  after the first command is used.
- The `.mod` descriptor exists
  so Irony Mod Manager / the launcher can list it; enabling it in a playset
  is optional (the shim loads via `LD_PRELOAD`, not via the mod system).

Logs go to stderr and `~/console_commands.log`. The shim runs on the engine
command thread only (no locks).

## Current state (2026-12-18)

- All 14 commands and their slot overwrites are registered in
  `console_commands.cpp`; `tools/console_commands.txt` also lists them.
- `shim/test.sh` passes 18/18; live behavior is verified manually in-game.
- `shim/ARCHITECTURE.md` now matches the 14-slot range (0-13).

Linux + EU4 v1.37.5.0 only (hardcoded addresses, prologue-checked).
