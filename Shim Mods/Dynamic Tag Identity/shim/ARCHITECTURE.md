# Dynamic Tag Identity shim — architecture

LD_PRELOAD shim (`libdynname_core.so`) for EU4 v1.37.5.0 (Linux, non-PIE).
It replaces country names/adjectives and flag textures at runtime with
EU5/EU5-1444-derived, data-driven picks. All behaviour comes from shipped
data (generated customizable_localisation entries + loc/manifest files);
the C++ is a generic evaluator over that data.

## Module map (dependency direction: down only)

```
dynname_core.cpp   composition root: Services wiring + preload init
  hooks.cpp        hook wrappers, the table of hooks (nameHooks/flagHooks/interfaceFlagHook/colonialFlagHook), installAll
  trampoline.cpp   CodeWriter: writes hooks and byte patches, each completely or not at all
  patches.cpp      tables of byte patches (map-name case, wide flag atlas, colony flags in texts)
  names.cpp        NameResolver::resolve(tag, NameForm): full, adjective, map, short and header forms (slot cache, throttle)
  blocks.cpp       names as building blocks: one grade, every identity, no word twice
  construction.cpp NameResolver::construct: the title and its map label, both from EU5 templates ($NAME$/$ADJ$/$RANK$/$PREFIX$/$ARTICLE$)
  flags.cpp        FlagResolver resolution (pick, cache, sweep) + extern "C" stub helpers
  colony_flags.cpp fieldForColor, composeColonyFlag (the overlord's flag in a colony's corner)
  texture_loader.cpp FlagResolver::getOrCreateCustomTexture (pre-rendered TGA via engine handler)
  texmap_guard.cpp dynflag_arr30Ok/arr0Ok/tagIndexGuard (mincore probes for stub tail-jumps)
  stubs.S          asm stubs for CFlagTexturemap methods -> DynRuntime (see below)
  mapfit.cpp       MapFit::fitScale + blobStatForTag (live province blob)
  geometry.cpp     MapFit::ensureGeometryLoaded (provinces.bmp + definition.csv parsing)
  glyph.cpp        MapFit::ensureFontLoaded + textWidthNative (Mapfont.fnt parsing)
  rankdata.cpp     virtual rank translation, govname cache, exotic-govname detection
  entries.cpp      IEntryEvaluator: finds + evaluates defined-text entries in country scope
  locdb.cpp        ILocDb: raw loc files + engine localisation fallback, $key$ nesting
  config.cpp       ShimConfig (tools/shim_config.txt) + RankFloors (tools/rank_floors.txt)
  transliterate.cpp Transliterate (wide codepoints -> latin-1/table)
  modroot.h        ModRootProvider: lazy VFS mod-root discovery (header-only)
  engine_api.h     ALL engine addresses/offsets + domain facades (see below)
  live_rank.h      LiveRank: the rank field while conditions are evaluated at an EU5 tier
  guard.h          HookGuard thread_local reentrancy flags + RAII Scope (save/restore)
  types.h          TagObj/tagWord + shared CString alias (shim_common)
```

Shared with the Console-Commands shim (`Shim Mods/shim_common/`, compiled
into each .so separately — no shared-library dependency): `shim_log`
(logline/nowMs), `shim_types` (CString), `shim_country` (country-DB walk).

## Engine facades

`EngineApi` is an aggregate of domain facades; modules depend only on the
one they need, and function-pointer members are replaceable (unit tests
substitute fakes):

- `CountryApi` — countryByIndex, countryDevelopment, shouldUseCustom, isRevolutionary
- `LocApi` — pdxLocalize
- `ScopeApi` — CEventScope ctor/dtor/setTag + GetLocalisationKey
- `VfsApi` — VFSGetFileLocation2 (mod-root discovery)
- `TextureApi` — AddTexture / GetTextureByIndex
- `RankApi` — GetGovernmentName
- `RulerApi` — the dynasty of the ruler, or of the heir under a regent

Hard rule: every engine address/offset literal lives in `engine_api.h`.
Logic files use named constants only.

## Runtime object & stubs

`DynRuntime` (owned by `Services`, set-once `dynflag_runtimePtr` assigned
at preload init) carries `flags` (the FlagResolver*) and `stub`
(`FlagStubState`: tex/fake/packed results + original-function pointers).
`stubs.S` dereferences the runtime pointer and fixed offsets into `stub`
(tex@+8, fake@+16, packed@+24, orig* at +32..+64) — layout documented in
`flags.h`; keep the two in sync. All guarding logic (null/mincore probes
in `texmap_guard.cpp`) runs in C++ before any stub tail-jumps into an
engine original.

EU4 builds the country and rebel atlas during startup. The resolver reads
flag metadata lazily, leaves base selections in the wide atlas, and caches
standalone variants by file key after their first render lookup. `HasFlag`
uses the native atlas presence check first. A tag without an atlas cell
can still resolve a standalone texture.

A colonial nation shows its overlord's flag, half painted, wherever
`ShouldRenderNonCustomizedColonialNationFlag` says so. The hook on it answers
"no" when `flag_colonial` gives a flag of ours, except to the 3D map flags, which
only read the atlas (`atlasOnly` in flags.cpp). `colonialTextFlagPatch` belongs
to it: without that patch such a flag would be painted over in texts.

A text may name a region's flag without its field (`colony_region_canada`).
`genericColonyKey` adds the field from the colony's map colour and has
`colony_flags.cpp` put the overlord's current flag in the corner. The result goes
to the user folder, because the texture handler only reads files that the game's
file system knows. An overlord's new flag gives a new key, and so a new file.

For revolutionary interface flags, `ShouldRenderCustomFlag` delegates to
the atlas/standalone path when an explicit `flag_revolutionary_<TAG>` entry
matches a shipped banner. Verified caller addresses limit the change to
country shields and inline flags. The map binds its flag atlas separately.

EU4's `dynasty` condition is never true in a republic, but its ruler has a
dynasty and EU5 looks at that. `hook_GetRulingDynasty` gives it to our own
entries (`HookGuard::inHook`); the rest of the game gets EU4's answer.

Colonies and other countries made up while playing have no localisation text.
`NameResolver` then reads `CountryApi::tableName` / `tableAdjective` (the game's
name table) and never shows the bare tag. `hook_GetColonialNationName` makes
`GetName` answer with the short form while the game names a new colony, so that
"New [Root.GetName]" does not store "New Kingdom of England". Code that edits,
stores or compares names (`NAME_STORING_CODE`: the customise-subject window, the
nation designer, ...) gets the game's own text for the same reason.
`hook_SetCountryName`, where the game stores all these names, takes a title out
(`withoutTitle`, words from the generated `tools/title_words.txt`).

## State, locking, loading

- Each module owns its caches and its `std::mutex`. Lock order (only nesting
  that occurs): resolver → `LiveRank` → RankData/LocDb/MapFit internals.
- `LiveRank` holds the one lock around the country's rank field. EU5
  conditions are read at a virtual rank, names and flags on different
  threads; without a common lock one would save and restore the other's
  virtual rank. Never touch `OFF_COUNTRY_RANK` anywhere else.
- `GetName` returns a reference that the engine keeps, so every shown name is
  interned: a returned string is never changed or freed.
- Loaders are thread-safe via
  their own mutex + uniform load-once-when-ready semantics: attempt load,
  stay unloaded (built-in defaults) while the mod root/files aren't
  ready, retry on next use, log once per dataset when it lands.
- Hook reentrancy: `HookGuard` thread_local flags; `Scope` save/restores.
- Exceptions: enabled in the build, but a catch-all firewall wraps every
  engine-facing entry point (hook wrappers, extern "C" helpers/guards,
  preload init). Internal code uses nullptr/return-code style.
- `RankData::virtualFlagRank` maps EU4 rank to the EU5 tier a flag text
  was authored for (setup rank + live delta, dev step via CountryApi);
  tags absent from setup_ranks.txt/eu4_ranks.txt pass through. Pinned
  by native tests.

## Names on the map

EU5 has two texts per construction: `country_name_construction` picks the
title and `<key>_map` labels the map ("$NAME$", "$PREFIX$ $RANK$" for Great
Britain, "Great $NAME$" for Perm). The shim shows the full title where the
country is large enough to read it (`map_min_scale`) and EU5's label
elsewhere. A very high `map_min_scale` gives EU5's behaviour everywhere.

## Extending

- **New name/flag rule**: it's data, not code — add triggers/texts to the
  generated entries via the porter (`tools/port_eu5_names.py`), never a
  per-country branch in the shim. Construction substitution is generic.
- **New tunable**: add a key to `tools/shim_config.txt` + an accessor on
  `ShimConfig` (config object owns parsing/validation-by-default).
- **New engine function**: add the address constant + typedef + facade
  member to `engine_api.h` (and `shim_common` if both shims need it);
  inject the facade into the consuming module's constructor.
- **New hook**: wrapper in `hooks.cpp` (with the exception firewall) and a
  `HookSpec` in its table; **new patch**: a `BytePatch` in `patches.cpp`.
  The tests check both tables against the game binary.

## Tests

- `shim/test.sh` — native tests with fake facades: config, transliteration,
  virtual ranks, name forms and map labels, flag textures, `LiveRank` under
  two threads, the code writer on a function of its own. With `EU4_GAME` set
  they also check every hook, patch, function address and return address
  against the real `eu4` binary and its symbol table.
- Python suite in `../tests/` mirrors resolution over the same generated data
  files; golden picks must not drift under refactors.
- Live verification is by launch-log inspection (never screenshots);
  the user operates the game manually.
