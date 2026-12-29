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

Names that a script (`override_country_name`) or the player set take
precedence, for every country. A revolutionary country has a constructed title. Names are put together from blocks (`shim/blocks.cpp`, mirrored by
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
- Texts are priority-ordered (first match wins); the last one always holds.
  `<TAG>.tga` always holds the country's base arms (`defkey` in
  `tag_index.tsv`), because the 3D flags on the map show nothing else. Arms
  that EU5 names like a tag but that are not its base have a longer file name
  (`ENG_ENG.tga` is St George's cross).
- The country interface and inline flags use a revolutionary banner when its
  entry in `dynamic_flags_revolutionary.txt` matches and its asset
  exists. EU4 supplies the other revolutionary flags, including 3D map flags.
- Colonial nations (`C00`, `C01`, ...) share the entry `flag_colonial` in
  `dynamic_flags_colonial.txt`: overlord, colonial region and date decide. Those
  without a historical flag get the badge of their region on a field nearest to
  their map colour (blue, red, green or yellow), with the flag that the overlord
  shows now in the corner. After independence the corner goes and the badge grows.
- A former colony that took the name of a country (see below) has its flag too:
  the Stars and Stripes, Mexico's eagle. Some depend on the government: a kingdom
  or a theocracy in America, an empire or a republic in Brazil. The countries that
  colonies can form have the same flags, and no longer EU4's square ones.
- The corner is put in while the game runs: the shim writes those flags to
  `gfx/colony_flags/` in the user folder, anew in every session.
- EU4's own flag, the overlord's with one half painted, stays when the overlord's
  is one that EU4 paints (a custom nation, most revolutions), and on all 3D flags
  of colonies on the map: they come from the atlas, where colonies have no cell.
- Tags in `tools/eu4ctx_stems.txt` have no EU5 arms: their shipped file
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

Regenerate after a change to a tool, the index or EU5-1444:

```sh
python3 tools/make_setup_ranks.py && python3 tools/make_eu4_ranks.py
python3 tools/port_eu5_flags.py && python3 tools/build_flag_tgas.py
python3 tools/make_eu5_base_names.py && python3 tools/port_eu5_names.py
python3 tools/check_generated.py && python3 tools/golden.py
```

- `tools/tag_index.tsv` is reviewed by hand and is the only place that says
  which EU5 country an EU4 tag is. Names, flags and ranks all read it.
- `port_eu5_flags.py` gives a tag the flag list of its EU5 country, with the
  priorities and conditions of EU5. The few exceptions are in
  `flag_exceptions.tsv`, each with its reason. A name or flag for which EU4 has
  a country of its own (Bharat, Eranshahr) is left to that country. The porter stops when two countries need the same file.
- Poland and the Commonwealth show the arms of an elected king on a shield in
  the middle (`PLC_bohemia_king_vasa`): the land decides the quarters, the
  dynasty the shield. Only this mod has these flags. `polish_kings.py` makes
  them up from the Commonwealth's list in EU5-1444, so a new land flag there
  gets its kings by itself. A new house needs a row there and its EU4 spelling
  in `EU4_DYNASTIES` (`eu5_vocabulary.py`). Families without arms in EU5,
  Jagiellon and Piast keep the usual flag, and so does an absolute monarchy.
  Great Britain works the same way under Nassau and Hanover (`british_kings.py`),
  on each version of its royal arms, also after 1600 instead of the Union Jack.
- A flag whose image is missing in EU5 and EU5-1444 is left out until it is
  there; `port_report.txt` names the image.
- A country without scripted arms gets the kind of flag that EU5's template
  lists choose for its culture, religion and government. The exact charge is
  random in EU5 and fixed by the tag here.
- The flags of colonies are only in this mod: `colonial_flags.py` has the rules
  and the badges of the regions, `colonial_arms/colonial_arms.txt` the arms (in EU5's script, with a note on what
  is historical and what is adapted) and `colonial_arms/colored_emblems/` the
  emblems that EU5 lacks. `colonial_arms/formable_arms.txt` has the countries that
  colonies become, with painted emblems from `paint_emblems.py`. `port_eu5_flags.py` writes the entry.
- Athens, Epirus and Naxos have more flags in this mod than in EU5 (a Greek, a republican or an
  Orthodox Athens, both as subjects): `greece/` has the conditions and the name of
  Mount Athos, `greece/arms.txt` the arms and what of them is historical.
- Anjou and Provence have more flags in this mod than in EU5 (King René's, one with Naples,
  English ones): `anjou/` has the conditions and the arms. Both show René's from the start.
- What EU5 draws at runtime from templates (colonial ensigns, pirates) has no
  file and is not ported. `tools/port_report.txt` lists other arms and
  conditions that EU4 cannot express.
- `port_eu5_names.py` writes the names; `name_rules.py` holds the rules EU5
  does not have.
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
  in `eu5_vocabulary.py` to change them. A Christian Italian country
  is Ghibelline through ties to the emperor (subject, ally, 150 opinion, or
  reined in by war before the Shadow Kingdom) and otherwise Guelph through
  ties to the Papal State (subject, ally, 150 opinion, papal controller).
- `build_flag_tgas.py` renders every stem in `tools/flag_keys.txt` to
  `gfx/flags/<stem>.tga` (192x128, 24-bit) and writes `tools/flag_manifest.txt`.
  Pass stems to rebuild only those files, or `--force` to ignore the cache.
  A full rebuild takes about a minute on four cores.

The tooltip on aggressive expansion lists one country per line, by its short name.

## Known limits

- Localisation strings that insert a tag key directly (`[WLS]` in event
  text, etc.) bypass the name hook; only `CCountryTag::GetName/GetAdjective`
  paths (map names, GUI, diplomacy, ledger) are dynamic. `GetDisplayedNameAndRank`
  goes through `GetName`, so rank wrappers still apply.
- With **Dynamic Names Redux** also enabled, its script `override_country_name`
  wins over dynamic entries by design (vanilla precedence). Disable Redux, or
  move its rules into `defined_text` entries here.
- A colony that breaks away loses the title "Colony" at once and takes the name
  that its place had in history: Mexico, Cuba, Peru, the United States. Names that
  the colonists made up (Colombia, Louisiana) need their culture. The rules are in
  `tools/colony_names.py` (entry `former_colony`). Without one, or while the real
  country exists, the old name stays ("Republic of New Netherland"). A name that
  you typed yourself always stays.
- Colonial `scripted_country_names` (EU5) is not ported as a separate system;
  equivalent results are expressible with `capital_scope` / `overlord` triggers
  inside a `defined_text` entry.
- Countries made up while playing (colonies, client states, trade cities) and
  custom nations have no localisation; their name comes from the game's own name
  table ("Colony of New Spain"). A new colony is named after its overlord's
  short name. The game stores only the short name, also when you type a title
  or load an older save: "Duchy of Warsaw" is stored as "Warsaw" and gets its
  title when it is shown. A title behind the name ("Batavian Republic") stays,
  because the short name cannot be told from it.
- Linux + EU4 v1.37.5.0 only. Addresses are hardcoded for that build.

## Files

- `shim/dynname_core.cpp` — hooks, resolvers, variant registration.
- `shim/stubs.S` — register-preserving asm stubs for flag remapping.
- `shim/build.sh` — build (`g++ -shared`).
- `customizable_localization/` — `dynamic_names_core.txt` (generated names),
  `dyn_country_name_construction.txt`, `dyn_country_flavor.txt`,
  `dynamic_flags_eu5.txt`, `dynamic_flags_revolutionary.txt`,
  `dynamic_flags_colonial.txt` (generated flag entries).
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
  native unit tests (`shim/test.sh`).

Logs go to stderr and `~/dynname_core.log` (hook installs, name/flag changes).
Useful debug env vars: `DYN_VERIFY_ALL=1` (sweep all tags),
`DYN_DEBUG_MAP=1`, `DYN_DEBUG_RANK=1`, `DYN_RANK_DUMP=1`,
`DYN_MAP_UPPER=1` (keep vanilla map uppercase), `DYNFLAGS_WIDE=0` (vanilla
square flag cells).

## Tooling overview

| Part | Files in `tools/` |
| --- | --- |
| Which country is which | `tag_index.tsv`, read by `tag_bindings.py` |
| Game data | `eu4_data.py`, `eu5_data.py`, `localisation.py`, `places.py`, `parse_eu5.py`, `modpaths.py` |
| EU5 conditions to EU4 | `trigger_translator.py`, `eu5_vocabulary.py`, `shared_triggers.py` |
| Names | `port_eu5_names.py`, `name_sources.py`, `name_entries.py`, `name_rules.py`, `conditional_names.py`, `name_loc.py`, `name_blocks.py`, `make_eu5_base_names.py` |
| Flags | `polish_kings.py`, `british_kings.py` (which houses and lands), `ruler_shields.py` (their shields), `colonial_flags.py` (colonies), `greece/`, `anjou/`, `port_eu5_flags.py`, `flag_rules.py`, `flag_exceptions.tsv`, `build_flag_tgas.py`, `coa_defs.py` (definitions), `coa_templates.py` (arms that EU5 makes up), `eu5_countries.py` (EU5's triggers for them), `coa_compose.py` (painting) |
| Ranks, read by the shim | `make_setup_ranks.py`, `make_eu4_ranks.py` (from a `DYN_RANK_DUMP` log) |
| Simulator | `eu4_state.py` (history files), `trigger_eval.py` (conditions), `simulator.py` (the shim's steps) |
| Checks | `check_generated.py`, `golden.py`, `verify_names.py`, `audit_all_tags.py`, `audit_dynasties.py`, `capture_engine_log.sh`, `verify_all_tags.py` (against the game), `uncertain_picks.py` |
| Reports | `audit_strings.py`, `gen_test_report.py` |
| Interface assets | `build_mapfont.py`, `wide_masks.py`, `apply_flag_frame.py`, `gen_vic18_table.py` |

`golden.py` compares the flag and name of every country at the start and at
every bookmark with the reviewed ones. `golden.py --write` records the
picks again.

The simulator follows the engine: conditions as `C...Trigger::Evaluate` in the
binary does them, countries as the history files leave them at the date.

The game itself is the judge. `tools/capture_engine_log.sh` starts EU4 at each
bookmark (hidden, sandboxed, without a click) and records the flag and name of
every living country on the first day in `tests/engine_picks/`.
`tests/test_engine_picks.py` wants the simulator to give the same, except for
the rows of `tools/engine_waivers.tsv`, each with its cause. Capture again
after a change to the shim, the generated rules, Historical European Tags or
EU4; a change to the simulator only needs the test.

Not modelled: anything after the first day, choices the AI makes in start-up
events, rulers that the game makes up, and the income by which it moves a lost
capital. `tools/uncertain_picks.py` lists the picks that rest on an assumption
(no opinions, nobody controls the curia, one state for each area). Countries
that do not exist at a date are not checked: the game has only a stale title
for them.

Paths for EU5 / EU5-1444 / EU4 / lexicography map live in `paths.ini`
(env vars override, see `tools/modpaths.py`). The mod directory in this
workspace is a symlink to `~/.local/share/Paradox Interactive/Europa
Universalis IV/mod`; git root is that mod directory.

## Flag cache

`build_flag_tgas.py` renders a file again when its definition, the template
lists or the renderer changed. It does not notice changed CoA textures: use
`--force`, or name the files.
