# Dynamic Tag Identity shim — architecture

LD_PRELOAD shim (`libdynname_core.so`) for EU4 v1.37.5.0 (Linux, non-PIE).
It replaces country names/adjectives and flag textures at runtime with
EU5/EU5-1444-derived, data-driven picks. All behaviour comes from shipped
data (generated customizable_localisation entries + loc/manifest files);
the C++ is a generic evaluator over that data.

## Module map (dependency direction: down only)

```
dynname_core.cpp   composition root: Services wiring + preload init
  hooks.cpp        hook wrappers (GetName/GetAdjective/NeedsUpdate) + installAll orchestration
  trampoline.cpp   HookInstaller::installHook / allocLowPage / rel32Fits
  patches.cpp      HookInstaller::applyBytePatches (ToUpper NOP, wide flag atlas)
  names.cpp        NameResolver::resolve/resolveShortName/resolveWrappedName (slot cache, throttle; UI/map/rival/header-wrapped contexts)
  blocks.cpp       names as building blocks: one grade, every identity, no word twice
  construction.cpp NameResolver::applyConstruction (generic $NAME$/$ADJ$/$RANK$/$PREFIX$/$ARTICLE$)
  flags.cpp        FlagResolver resolution (pick, cache, sweep) + extern "C" stub helpers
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

For revolutionary interface flags, `ShouldRenderCustomFlag` delegates to
the atlas/standalone path when an explicit `flag_revolutionary_<TAG>` entry
matches a shipped banner. Verified caller addresses limit the change to
country shields and inline flags. The map binds its flag atlas separately.

## State, locking, loading

- Each module owns its caches and its `std::mutex`; no shared lock object
  is passed around. Lock order (only nesting that occurs):
  resolver → RankData/LocDb/MapFit internals. Loaders are thread-safe via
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

## Extending

- **New name/flag rule**: it's data, not code — add triggers/texts to the
  generated entries via the porter (`tools/port_eu5_names.py`), never a
  per-country branch in the shim. Construction substitution is generic.
- **New tunable**: add a key to `tools/shim_config.txt` + an accessor on
  `ShimConfig` (config object owns parsing/validation-by-default).
- **New engine function**: add the address constant + typedef + facade
  member to `engine_api.h` (and `shim_common` if both shims need it);
  inject the facade into the consuming module's constructor.
- **New hook**: wrapper in `hooks.cpp` (with the exception firewall),
  registration in `HookInstaller::installAll` via `installHook` with a
  trampoline page from `allocLowPage`.

## Tests

- `shim/test.sh` — native unit tests for pure logic (config parsing,
  transliteration, rank translation incl. the Q14 pin, texmap guards,
  country walk) with fake facades. Zero dependencies.
- Python suite in `../tests/` (1110 tests at 2026-12-18: 24 bookmark, 75
  simulator, 1011 tag-verification) mirrors resolution over the same
  generated data files; golden picks must not drift under refactors.
  Current uncommitted HAI/HOL/PAL Wittelsbach expectations fail until the
  flag porter and golden files are reconciled.
- Live verification is by launch-log inspection (never screenshots);
  the user operates the game manually.
