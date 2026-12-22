# Dynamic Tag Identity (EU4 binary shim)

EU5-style dynamic country names and flags for EU4 v1.37.5.0 (Linux), implemented
in the binary via an `LD_PRELOAD` shim. No script events, no polling: the engine
evaluates data-defined triggers live when a name or flag is requested, exactly
like EU5's `customizable_localization` + `flag_definitions` systems.

Works already, verified in-game:

- `WLS` with `primary_culture = welsh` displays as **Cymru** (name + adjective).
- `WLS_welsh.tga` variant flag shows for Welsh-culture Wales. All other flags
  unaffected.

## Install

0. Set your install paths in `paths.ini` (mod root) if they differ from the
   defaults there — only the offline tools/porters need them; the shim and
   the game itself never read that file.

1. Build the shim:

   ```sh
   cd shim && ./build.sh
   ```

2. Copy the `.so` to a path **without spaces** (the mod folder path contains
   spaces, and `ld.so` splits `LD_PRELOAD` on spaces):

   ```sh
   cp shim/libdynname_core.so ~/libdynname_core.so
   ```

3. Steam launch options for EU4:

   ```
   LD_PRELOAD=$HOME/libdynname_core.so %command%
   ```

   (or just run `./run.sh` from the mod root, which builds, copies and
   launches with your enabled mod set.)

4. Enable mod **Dynamic Tag Identity** in the launcher playset (needed for the
   data files: `customizable_localization/`, `localisation/`, `gfx/flags/`).

The shim only activates when preloaded into the `eu4` binary itself and checks
function prologue bytes before hooking, so a game update fails safe (no hooks)
instead of crashing. If that happens, re-derive the addresses in
`shim/dynname_core.cpp` with `nm -C --defined-only eu4` / `objdump`.

## Data format

### Names (EU5 `customizable_localization/countries.txt` equivalent)

In `customizable_localization/*.txt`:

```
defined_text = {
	name = WLS

	text = {
		localisation_key = WLS_welsh
		trigger = {
			primary_culture = welsh
		}
	}
	text = {
		localisation_key = WLS
	}
}
```

Entry name = tag (or `DynName_<TAG>`). First matching text wins; a triggerless
last text is the fallback (= EU5 `fallback = yes`). Adjective = `<KEY>_ADJ`.
Triggers are ordinary EU4 country-scope triggers evaluated live.

Note: EU5 triggers may use concepts EU4 lacks (court language). Translate to
EU4-native triggers (`primary_culture`, `culture_group`, `religion`,
`government`, `has_reform`, `capital_scope`, `tag`, ...).

Scripted overrides and custom nation names take precedence over dynamic
entries. Names are put together from blocks (`shim/blocks.cpp`, mirrored by
`tools/name_blocks.py`). An EU5 prefix is either a **grade** (Grand, High,
Holy, Imperial: how big) or an **identity** (Peasant, Hafsid, Most Serene:
who); `name_blocks.py` tells them apart by their conditions and ends the key
in `_grade` or `_prefix`. A name has one grade, keeps its identity ("Grand
Peasant Republic") and never repeats a word. Add cases for both versions to
`tests/name_blocks.tsv`.
English localisation removes the automatic revolutionary prefix
from country names and country titles. Results are cached per tag for 200 ms
in shim memory only.

### Flags (EU5 `flag_definitions` equivalent)

```
defined_text = {
	name = flag_WLS

	text = {
		localisation_key = WLS_welsh
		trigger = {
			primary_culture = welsh
		}
	}
	text = {
		localisation_key = WLS
	}
}
```

Flags ship ONLY as pre-rendered `gfx/flags/<stem>.tga` files (192x128,
wide atlas), generated offline by `tools/build_flag_tgas.py` from EU5 /
EU5-1444 CoA definitions (`tools/coa_compose.py`, EU5 document layer
order). There is no runtime composition and no component blocks in the
mod. Rules:

- Variant key = EU5 CoA def key, e.g. `WLS_welsh` (its own pre-rendered
  file `gfx/flags/WLS_welsh.tga`).
- Texts are priority-ordered (first match wins); fallback key = the tag
  itself. The country interface and inline flags use a revolutionary banner
  when its entry in `dynamic_flags_revolutionary.txt` matches and its asset
  exists. EU4 supplies the other revolutionary flags, including 3D map flags.
- Tags in `tools/eu4ctx_stems.txt` have no EU5 def: their shipped file
  is the vanilla EU4 art converted to 192x128, packed by the wide disc
  atlas (`DYNFLAGS_WIDE=0` restores vanilla square cells).
- Machine paths (EU5 / EU5-1444 / EU4 installs) live in `paths.ini` at the
  mod root — tools read it via `tools/modpaths.py` (env vars override).
  Nothing machine-specific is hardcoded in tool code.

EU4 builds its country and rebel flag atlas at startup. The shim uses the
wide atlas for base flags and loads each dynamic variant through the engine
texture handler on its first render lookup. Subsequent requests reuse the
cached texture. Flag existence checks use the atlas when a base cell exists.
Tags without a base cell can still resolve a standalone flag. Failed variant
loads fall back to the atlas. With `DYNFLAGS_WIDE=0`, base flags can still
use standalone wide textures.

Regenerate flags after CoA/porter changes with
`python3 tools/port_eu5_flags.py && python3 tools/build_flag_tgas.py`.
Notes on the generator:
- `port_eu5_flags.py` reads the EU5 vanilla and EU5-1444 `flag_definitions`,
  writes `customizable_localization/dynamic_flags_eu5.txt`, `tools/flag_keys.txt`,
  `tools/force_template.txt`, `tools/tag_sources.txt`, and `tools/port_report.txt`.
  Its end-of-file comments about runtime composition and
  `export_coa_blocks.py` are old: the renderer is `build_flag_tgas.py` /
  `coa_compose.py`.
- Repeated conditions are EU4 scripted triggers in
  `common/scripted_triggers/dti_triggers.txt`, generated by
  `tools/shared_triggers.py`. Both porters run it last. It names a trigger
  after the EU5 trigger it was ported from; repeats without one are named in
  its `NAMED` and `COMBINED` tables (`--report` lists what is still unnamed).
  Houses (`dti_habsburg_dynasty_trigger`), EU5 age dates
  (`dti_discovery_age_3_trigger`) and arms such as `dti_three_fleurs_trigger`
  are shared the same way.
  Conditions that differ only in a country or province take arguments
  (`dti_holds_land_trigger = { tag = ARA province = 213 }`, table `PARAMS`).
  Texts with the same key that differ only in their tag are joined into one.
  This folder changes EU4's checksum, so all multiplayer players need the mod.
- Guelph and Ghibelline flags use `dti_guelphs_trigger` and
  `dti_ghibellines_trigger`; edit `GUELPH_TRIGGER` and `GHIBELLINE_TRIGGER`
  in `port_eu5_flags.py` to change them. A Christian Italian country
  is Ghibelline through ties to the emperor (subject, ally, 150 opinion, or
  reined in by war before the Shadow Kingdom) and otherwise Guelph through
  ties to the Papal State (subject, ally, 150 opinion, papal controller).
- `build_flag_tgas.py` renders every stem in `tools/flag_keys.txt` to
  `gfx/flags/<stem>.tga` (192x128, 24-bit) and writes `tools/flag_manifest.txt`.
  Pass stems to rebuild only those files, or `--force` to ignore the cache.
  A full `--force` rebuild is slow (roughly a few stems per second; run it in
  the background and check the log).
- `EU5FLAGS_DIR` (`paths.ini` `eu5flags_dir`, default `/tmp/opencode/eu5flags`)
  is optional in code but currently absent. Entries that need an EU5 PNG and
  have no scripted CoA def are logged as `MISSING-RENDER skipped` in
  `tools/port_report.txt`.

## Known limits

- Localisation strings that insert a tag key directly (`[WLS]` in event
  text, etc.) bypass the name hook; only `CCountryTag::GetName/GetAdjective`
  paths (map names, GUI, diplomacy, ledger) are dynamic. `GetDisplayedNameAndRank`
  goes through `GetName`, so rank wrappers still apply.
- With **Dynamic Names Redux** also enabled, its script `override_country_name`
  wins over dynamic entries by design (vanilla precedence). Disable Redux, or
  move its rules into `defined_text` entries here.
- Colonial `scripted_country_names` (EU5) is not ported as a separate system;
  equivalent results are expressible with `capital_scope` / `overlord` triggers
  inside a `defined_text` entry.
- Linux + EU4 v1.37.5.0 only. Addresses are hardcoded for that build.

## Files

- `shim/dynname_core.cpp` — hooks, resolvers, variant registration.
- `shim/stubs.S` — register-preserving asm stubs for flag remapping.
- `shim/build.sh` — build (`g++ -shared`).
- `customizable_localization/` — `dynamic_names_core.txt` (generated names),
  `dyn_country_name_construction.txt`, `dyn_country_flavor.txt`,
  `dynamic_flags_eu5.txt` (generated flag entries).
- `common/scripted_triggers/dti_triggers.txt` — conditions shared by those
  entries (generated).
- `localisation/` — `dynamic_names_core_l_english.yml` (`WLS_welsh` keys) and
  `zz_eu5_base_names_l_english.yml` (EU5 base-name overrides).
- `gfx/flags/` — pre-rendered flag TGAs (generated at build time by
  `tools/build_flag_tgas.py`; the only flag assets the game loads).
- `gfx/interface/` — wide masked-flag/shield sprites (see `tools/wide_masks.py`
  and `tools/apply_flag_frame.py`), plus `gfx/fonts/Mapfont.{dds,fnt}` (a
  copy used by `MapFit` for map-label measurement).
- `interface/` — 39 `.gui` overrides (country select, diplomacy header, rival
  list, main menu, etc.).
- `tests/` — Python simulator/regression suite; `shim/tests/test_main.cpp` —
  native unit tests (`shim/test.sh`, 53 pass).

Logs go to stderr and `~/dynname_core.log` (hook installs, name/flag changes).
Useful debug env vars: `DYN_VERIFY_ALL=1` (sweep all tags),
`DYN_DEBUG_MAP=1`, `DYN_DEBUG_RANK=1`, `DYN_RANK_DUMP=1`,
`DYN_MAP_UPPER=1` (keep vanilla map uppercase), `DYNFLAGS_WIDE=0` (vanilla
square flag cells).

## Tooling overview

- Porters: `port_eu5_flags.py`, `port_eu5_names.py` (write generated data
  from EU5 + EU5-1444), `make_eu5_base_names.py`, `make_setup_ranks.py`,
  `make_eu4_ranks.py` (from `DYN_RANK_DUMP` log), `make_eu4ctx_list.py`,
  `build_tag_index.py`.
- Renderers: `build_flag_tgas.py` + `coa_compose.py` (flags),
  `build_mapfont.py`, `wide_masks.py`, `apply_flag_frame.py`,
  `gen_vic18_table.py` (header font widths).
- Audits/verifiers: `audit_all_tags.py`, `audit_strings.py`,
  `audit_dynasties.py`, `audit_atlas.py`, `verify_all_tags.py`,
  `verify_dynamic.py`, `verify_mappings.py`, `verify_names.py`.
- Golden/report generators: `gen_bookmark_picks.py`, `gen_test_report.py`.

Paths for EU5 / EU5-1444 / EU4 / lexicography map live in `paths.ini`
(env vars override, see `tools/modpaths.py`). The mod directory in this
workspace is a symlink to `~/.local/share/Paradox Interactive/Europa
Universalis IV/mod`; git root is that mod directory.

## Current state and open issues (2026-12-18)

- Python suite: `python3 -m unittest discover -s tests -q` runs 1110 tests.
  Current result: 42 failures, all caused by uncommitted golden/test edits
  that expect `HAI_wittelsbach`, `HOL_wittelsbach`, and `PAL_wittelsbach`
  flags for HAI/HOL/PAL (1444 and bookmark golden picks). The EU5-1444 flag
  definitions for these now exist (edited 23:21) and `coa_compose.py` loads
  their defs, but generated `dynamic_flags_eu5.txt`, `flag_keys.txt`, and
  `flag_manifest.txt` still contain only `HAI`/`HOL`/`PAL` (no Wittelsbach
  texts). Re-run `port_eu5_flags.py` then `build_flag_tgas.py` for these
  stems (and regenerate the goldens/report only after review).
- `gfx/flags/` has 1809 TGAs while `tools/flag_manifest.txt` has 1806 stems.
  Extras: `HAI_wittelsbach.tga`, `HOL_wittelsbach.tga` (untracked),
  `PAL_wittelsbach.tga` (tracked, added with `BRA_wittelsbach` in commit
  `e64d1914f`).
- An interrupted `build_flag_tgas.py --force` rewrote about 1254 TGAs and left
  `gfx/flags/EFR_monarchy.tga` modified against HEAD; `.flag_cache.json` was
  not updated (the tool writes it only at the end). Re-run the build before
  committing flag output.
- The cache key hashes def bodies, transitive sub-defs, template lists and the
  composer/tool sources, but not CoA block texture files or EU5 def file
  mtimes; clear `.flag_cache.json` or use `--force` after asset changes.
- `EU5-1444` is at `/home/rick/Paradox/EU5-1444-Start-Date`; EU5 at
  `/mnt/data/SteamLibrary/steamapps/common/Europa Universalis V/game`; EU4 at
  `/mnt/data/SteamLibrary/steamapps/common/Europa Universalis IV`.
