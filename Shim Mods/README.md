# Shim Mods — research overview (2026-12-18)

Shared umbrella documentation. The three mods here are independent binary
shims for EU4 v1.37.5.0 (Linux, non-PIE). They load via `LD_PRELOAD` and
fail safe when function prologues do not match.

## Contents

| Folder | Shim / data | What it does |
|---|---|---|
| `Dynamic Tag Identity/` | `libdynname_core.so` + generated data | EU5-style dynamic country names, adjectives, ranks, titles, map-label fitting, and pre-rendered dynamic flags. |
| `Console-Commands/` | `libconsole_commands.so` + `tools/console_commands.txt` | Adds 14 console commands by overwriting unused engine command slots. |
| `EU5 Map Font/` | `libeu5_mapfont.so` + `gfx/fonts/Mapfont.{dds,fnt}` | EU5-style Cormorant map font and a NOP patch that keeps map names in mixed case. |
| `shim_common/` | C++ sources compiled into each `.so` | Shared logging (`shim_log`), `CString` alias (`shim_types`), and country-DB walk (`shim_country`). No shared-library dependency. |

## Descriptors and paths

- Mods live in `~/.local/share/Paradox Interactive/Europa Universalis IV/mod/Shim Mods/`.
  In this workspace that path is also reachable through
  `~/Paradox/Documents/Europa Universalis IV` (symlink).
- The git repository root is `~/.local/share/Paradox Interactive/Europa Universalis IV/mod`.
- Root descriptors: `Dynamic Tag Identity.mod`, `Console-Commands.mod`,
  `EU5 Map Font.mod` (all relative to `mod/`).
- `Console-Commands/` and `EU5 Map Font/` also contain `descriptor.mod` inside
  the folder; Dynamic Tag Identity does not.
- Stale/confusing descriptors: `Shim Mods/EU5 Map Font.mod` points to a
  nonexistent `mod/EU5 Map Font`; `Shim Mods.mod` points to the whole
  `Shim Mods/` directory but is named `EU5 Map Font`.
- Machine paths for the Dynamic Tag Identity offline tools are in
  `Dynamic Tag Identity/paths.ini` (env overrides: `EU5_GAME`, `EU5_1444_MOD`,
  `EU4_GAME`, `EU5FLAGS_DIR`, `LOC2PROV`, `ICONIC_DIR`). Current installs:
  EU5 = `/mnt/data/SteamLibrary/steamapps/common/Europa Universalis V/game`,
  EU5-1444 = `/home/rick/Paradox/EU5-1444-Start-Date`,
  EU4 = `/mnt/data/SteamLibrary/steamapps/common/Europa Universalis IV`.

## Loading / launching

- Dynamic Tag Identity: `LD_PRELOAD=$HOME/libdynname_core.so` (see its README,
  `run.sh`, or the anvil-linux `run-eu4.sh`).
- Console Commands: `LD_PRELOAD=$HOME/libconsole_commands.so` (same path, plus
  `run-eu4.sh`).
- EU5 Map Font: `LD_PRELOAD=$HOME/libeu5_mapfont.so`; `EU5_MAPFONT_UPPER=1`
  disables the uppercase patch.
- The `.so` files must live at paths without spaces.
- Logs: `~/dynname_core.log`, `~/console_commands.log`, `~/eu5_mapfont.log`
  (also mirrored to stderr).

## Testing baseline (2026-12-18)

| Suite | Command | Result |
|---|---|---|
| DTI native | `cd "Dynamic Tag Identity/shim" && ./test.sh` | 53 passed |
| Console Commands native | `cd Console-Commands/shim && ./test.sh` | 18 passed |
| DTI Python | `cd "Dynamic Tag Identity" && python3 -m unittest discover -s tests -q` | 1110 run, 42 failed |

All 42 Python failures are uncommitted golden/test expectations for
`HAI_wittelsbach`, `HOL_wittelsbach`, `PAL_wittelsbach`. The EU5-1444 flag
definitions and `coa_compose.py` defs exist. The generated
`dynamic_flags_eu5.txt`, `flag_keys.txt`, and `flag_manifest.txt` are stale
and still map these tags to plain `HAI`/`HOL`/`PAL`. Re-run the flag porter
and TGA builder, then review/regenerate golden files and reports.

## Current working-tree findings

- Intended uncommitted changes: `tests/test_simulator_cases.py` (adds
  `FRI_monarchy` test), `tests/test_verify_all_tags.py` (HAI/HOL/PAL
  Wittelsbach expectations), `tools/bookmark_picks.tsv`,
  `tools/expected_picks.tsv`, `tools/test_report.txt`.
- Untracked flag files: `gfx/flags/HAI_wittelsbach.tga`,
  `gfx/flags/HOL_wittelsbach.tga`; `PAL_wittelsbach.tga` is tracked.
- An interrupted `build_flag_tgas.py --force` run touched about 1254 flag TGAs
  and left `EFR_monarchy.tga` modified against HEAD. The cache
  (`.flag_cache.json`) was not updated because the process was stopped before
  completion. Re-run the builder before committing.
- `gfx/flags/` holds 1809 TGAs vs 1806 manifest stems; the 3 extras are the
  Wittelsbach files above.
- `Dynamic Tag Identity` also ships `interface/*.gui` (39 files),
  `gfx/interface/*` masked-flag sprites, and a copy of `gfx/fonts/Mapfont.*`
  (different bytes from `EU5 Map Font/gfx/fonts/Mapfont.*`).
- `EU5FLAGS_DIR` (`/tmp/opencode/eu5flags`) is missing; the flag porter logs
  `MISSING-RENDER skipped` for PNG-only definitions.

## Documentation drift found and fixed

- DTI Python test count in `shim/ARCHITECTURE.md` was 1082; actual is 1110.
- Console Commands README omitted the four `own_*` commands and did not list
  the extra overwritten slots (`timer_stop`, `ct`, `popup_pause_all`,
  `guibounds`) or `handlers_own.cpp`; ARCHITECTURE said trampolines 0-9 and
  extend at 11th, actual range is 0-13 (14 commands).
- `port_eu5_flags.py` docstring/tail comments mention runtime composition and
  `export_coa_blocks.py`; actual pipeline is pre-rendered TGAs through
  `build_flag_tgas.py` + `coa_compose.py`.
