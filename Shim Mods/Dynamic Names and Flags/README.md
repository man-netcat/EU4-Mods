# Dynamic Names and Flags (EU4 binary shim)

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
   cp shim/libdynamic_names_flags.so ~/libdynamic_names_flags.so
   ```

3. Steam launch options for EU4:

   ```
   LD_PRELOAD=$HOME/libdynamic_names_flags.so %command%
   ```

   (or just run `./run.sh` from the mod root, which builds, copies and
   launches with your enabled mod set.)

4. Enable mod **Dynamic Names and Flags** in the launcher playset (needed for the
   data files: `customizable_localization/`, `localisation/`, `gfx/flags/`).

The shim only activates when preloaded into the `eu4` binary itself and checks
function prologue bytes before hooking, so a game update fails safe (no hooks)
instead of crashing. If that happens, re-derive the addresses in
`shim/dynamic_names_flags.cpp` with `nm -C --defined-only eu4` / `objdump`.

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

Precedence (highest first): script `override_country_name` > dynamic entry >
custom nation name > revolutionary name > vanilla tag name. Results are cached
per tag for 200 ms in shim memory only; game state is never written, so the
shim is presentation-only (multiplayer-safe).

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
  itself. Revolutionary countries keep vanilla flags.
- Tags in `tools/eu4ctx_stems.txt` have no EU5 def: their shipped file
  is the vanilla EU4 art converted to 192x128, packed by the wide disc
  atlas (`DYNFLAGS_WIDE=0` restores vanilla square cells).
- Machine paths (EU5 / EU5-1444 / EU4 installs) live in `paths.ini` at the
  mod root — tools read it via `tools/modpaths.py` (env vars override).
  Nothing machine-specific is hardcoded in tool code.

How it works under the hood: pre-rendered files are present on disc at
launch, so the engine packs them into the wide flag atlas itself. At
render time asm stubs on `CFlagTexturemap::GetFlag/GetTexture/...`
return the wanted pre-rendered file loaded through the engine texture
handler (`AddTexture` + `GetTexture`); failures fall back to the disc
atlas cell. Regenerate flags after CoA/porter changes:
`python3 tools/port_eu5_flags.py && python3 tools/build_flag_tgas.py`.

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

- `shim/dynamic_names_flags.cpp` — hooks, resolvers, variant registration.
- `shim/stubs.S` — register-preserving asm stubs for flag remapping.
- `shim/build.sh` — build (`g++ -shared`).
- `customizable_localization/dynamic_names_flags.txt` — name + flag entries.
- `localisation/dynamic_names_flags_l_english.yml` — `WLS_welsh` keys.
- `gfx/flags/` — pre-rendered flag TGAs (generated at build time by
  `tools/build_flag_tgas.py`; the only flag assets the game loads).

Logs go to stderr and `~/dynamic_names_flags.log` (hook installs, name/flag changes).
