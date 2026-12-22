# AGENTS.md — EU4 engine-shim development and Dynamic Tag Identity

## Scope and priority

This repository is **man-netcat/EU4-Mods**, a collection of Europa Universalis IV mods. Primary work concerns `Shim Mods/Dynamic Tag Identity`: Linux-native `LD_PRELOAD` engine hooks that provide EU5/EU5-1444-derived dynamic country names, adjectives, constructed titles and flags in EU4. Other native shims coexist. This is NOT limited to vanilla EU4's scripting capabilities.

Repository baseline: **EU4 Linux v1.37.5.0, non-PIE executable**. Addresses, object layouts, call sites, machine-code signatures, and native patches are version-locked. Do not silently generalize to other binaries, platforms, or patch versions. Source of truth: the actual checked-out code; repository documentation may lag. Never treat a successful compilation or passing simulator test as proof of safe in-game hooks.

Read the root `CLAUDE.md` for whole-repository constraints and `Charlemagne's Legacy/AGENTS.md` before working in that separate project. Preserve those specialized instructions. For this project, read `Shim Mods/Dynamic Tag Identity/README.md` and `shim/ARCHITECTURE.md` first; consult only the relevant files thereafter. The root instructions are designed for Codex and should complement, not overwrite, project-specific policy.

## Repository and shim map

- `Shim Mods/Dynamic Tag Identity/`: `libdynname_core.so`, live country-name/adjective resolution, flag variant lookup, title construction, map-label fitting and mixed-case labels; generated EU5/EU5-1444 identity datasets; pre-rendered wide flag TGAs. Main priority.
- `Shim Mods/Console-Commands/`: `libconsole_commands.so`, runtime console commands (culture, technologies, government, independence, imperial status, ranks, area/region ownership). Different engine hook mechanism: overwrite validated static console-table entries.
- `Shim Mods/Annexation Distance/`: `libannexdistance.so`, hooks monthly annexation progress, scales delta with province-graph hops, leaves vanilla behavior on missing prerequisites.
- `Shim Mods/Support Independence Fix/`: `libsuppindfix.so`, lifecycle-tracked guard against a known support-independence relationship teardown crash.
- `Shim Mods/EU5 Map Font/`: font assets and `libeu5_mapfont.so`; IMPORTANT: its uppercase NOP patch duplicates the patch already in Dynamic Tag Identity, and it ships different `Mapfont` bytes. Avoid unnecessary double-preloading or conflicting GUI/font assets; investigate effective mod/file precedence.
- `Shim Mods/shim_common/`: logging, `CString` and country-DB traversal code compiled into relevant `.so` files separately, NOT a dynamically linked shared runtime library.
- `1337 Start Date/` and `Charlemagne's Legacy/` are separate data-generation projects; do not modify their generated content directly. Follow their own plans/instructions and build/validation workflows.

## NON-NEGOTIABLE implementation rules

1. **Prove capabilities from the actual shims.** A vanilla EU4 limitation is not necessarily a shim limitation; an EU5 feature is not automatically supported. Show the existing hook, API, facade or test before relying on it.
2. **No magic offsets in logic files.** For Dynamic Tag Identity, all engine addresses and layout offsets belong in `shim/engine_api.h`; module logic uses named constants and injected domain facades. The Console-Commands shim follows the same rule for its own `engine_api.h`. Verify expected bytes via `nm -C`, `objdump`, disassembly and/or the exact binary before any new patch.
3. **Do not casually broaden a patch.** Check target symbol, calling convention, register preservation, stolen-instruction boundaries, trampoline range, struct layout, memory ownership, initialization readiness, and interactions with other hooks. Inspect asm `stubs.S` together with `flags.h` when changing `DynRuntime::stub` layout or fixed offsets.
4. **Protect engine-facing boundaries.** Preserve exception firewalls on entry points, reentrancy guards (`HookGuard`), pointer/object plausibility checks, original-function fallback and expected-prologue checks. Failed verification should log and fail safe. Do not let C++ exceptions unwind into engine frames.
5. **Preserve API separation and locking.** Dynamic Tag Identity uses `EngineApi` domain facades (`CountryApi`, `LocApi`, `ScopeApi`, `VfsApi`, `TextureApi`, `RankApi`), module-owned caches/mutexes and dependency-direction boundaries described by its architecture. Respect resolver → RankData/LocDb/MapFit nested lock ordering. Avoid unverified VFS access at preload construction time. Console Commands intentionally executes on the command thread without locks; its config is lazy-loaded on first execution, not in early init.
6. **Prefer data over tag-specific C++ conditions.** A new identity variant should almost always be emitted through existing EU5 porters and `defined_text` data, not a hardcoded branch in the shim. Add new generic runtime machinery only for a proven gap.
7. **Never touch unrelated generated files or hand-created assets.** Review `git status` first and preserve user changes. No blanket reset/clean; do not remove or overwrite custom/untracked `gfx/flags/*.tga` or user-generated graphics. Do not introduce hardcoded machine-local absolute paths.
8. **Never claim runtime verification without a real EU4 session.** Local/cloud tests can confirm parser, renderer, regression and build behavior; actual hook installation, visual behavior, crash resilience and persistence require owner-operated in-game testing and logs.

## Dynamic identity semantics — current implementation

- Name rules live under `Shim Mods/Dynamic Tag Identity/customizable_localization/*.txt` as `defined_text` entries keyed by `<TAG>` or `DynName_<TAG>`; flags use `flag_<TAG>` entries. Ordinary EU4 *country-scope* triggers are evaluated live by the engine via the shim. **First matching `text` wins**; a final triggerless entry is the fallback.
- A selected localisation key's adjective is `<KEY>_ADJ`. Preserve source key identity and priority ordering.
- Name precedence documented by the project: scripted `override_country_name` > dynamic entries > custom-nation names > revolutionary names > vanilla tag name. Names are presentation-only and cached in memory (currently 200 ms by default); they do not rename country IDs or persist game-state changes. Avoid adding per-tick event polling.
- Name surfaces have distinct behavior: `CCountryTag::GetName/GetAdjective`, map names, constructed titles, diplomacy headers, rival list, tooltip `GetDisplayedNameAndRank`. Check context-sensitive short/wrapped/map resolution before changing naming behavior. Some direct localisation substitutions such as `[WLS]` bypass these hooks; do not promise global replacement.
- Dynamic flags use `flag_<TAG>` definitions and pre-rendered `gfx/flags/<stem>.tga` assets (currently **192x128, 24-bit**) produced *offline*. **There is no runtime CoA composition**. Variants are registered and served by engine texture handlers / flag texturemap hooks, and missing textures fall back to atlas cells. Revolutionary flags retain vanilla behavior. Preserve `DYNFLAGS_WIDE=0` opt-out and the related atlas packing fix.
- `MapFit` fits displayed names against live province blobs using province geometry and `Mapfont` metrics. Retain contextual name-fitting behavior; `DYN_MAP_UPPER=1` retains vanilla uppercase map labels. Dynamic Tag Identity itself patches the uppercase call, so EU5 Map Font's competing patch should not be assumed additive.
- Rank logic (`RankData::virtualFlagRank`) reconciles EU4 rank with EU5 flag tiers using setup rank + live change and development thresholds; tags without rank mapping pass through. Preserve rank semantics and pin relevant native tests.
- Configurable parameters belong in `tools/shim_config.txt` and the typed/defaulted `ShimConfig` layer, not scattered as constants.

## EU5 / EU5-1444 porting: existing pipelines, not a proposed rewrite

Source of truth is the *existing* scripts:

- `tools/port_eu5_names.py`: ports EU5 + EU5-1444 country names, conditionals, construction and adjectives; outputs `customizable_localization/dynamic_names_core.txt`, `localisation/dynamic_names_core_l_english.yml` and `tools/port_names_report.txt`.
- Regenerate names with `tools/make_eu5_base_names.py`, then `tools/port_eu5_names.py`. The result depends on the inputs only, so commit the raw output. `tools/check_generated.py` fails if the committed files differ.
- `tools/port_eu5_flags.py`: translates priority-ordered EU5 `flag_definitions` and CoA conditions to EU4 `flag_<TAG>` defined text; writes `customizable_localization/dynamic_flags_eu5.txt`, `tools/flag_keys.txt`, `tools/force_template.txt`, `tools/tag_sources.txt`, `tools/port_report.txt` and related assets/indexes as implemented. Preserve priority and fallback. **Do not follow obsolete exporter/runtime-composition comments**: the actual renderer is `build_flag_tgas.py` + `coa_compose.py`.
- `tools/shared_triggers.py`: run last by both porters; moves repeated conditions into `common/scripted_triggers/dti_triggers.txt` (generated, `dti_*_trigger`). Port plain conditions and let it share them; name new repeats in its `NAMED`/`COMBINED` tables.
- `tools/build_flag_tgas.py`: generates wide, pre-rendered TGA files from source definitions (and needed texture assets) and `tools/flag_manifest.txt`. Can rebuild selected stems; prefer targeted builds; `--force` bypasses cache and can be slow.
- `tools/parse_eu5.py`, `tools/modpaths.py`: source parsing and install-path resolution. `paths.ini` + environment overrides (`EU5_GAME`, `EU5_1444_MOD`, `EU4_GAME`, `EU5FLAGS_DIR`, `LOC2PROV`, `ICONIC_DIR`) are for **offline tools**, not runtime shim configuration.
- Mapping and audit artifacts include `tools/tag_index.tsv` (authoritative `bound` column where present), `tools/historical_bound_tags.txt`, `tools/tag_sources.txt`, reports, mappings, simulation outputs and bookmark goldens. Never equate same three-letter tag codes across games without checking identity. Explicitly adjudicated blank bindings must remain unbound. A country bound to the same polity uses its EU5 name; if that name is wrong, fix the binding instead of adding an exception.

Port semantic **meaning**, not EU5 syntax. Translate EU5-only conditions (government tiers, court language, CoA contexts, account/identity bindings, culture/religion conditions, scope assumptions) to *verified* EU4 country-scope triggers. If a condition cannot be translated faithfully, report it as unsupported, approximate only with explicit justification, and record the gap for review. Never silently broaden conditions or assign an EU5 entity to the wrong EU4 country. EU5-1444 definitions override corresponding vanilla EU5 sources where the existing pipeline specifies; do not invent a universal file precedence rule.

When changing a generator: update the source script/input, rerun only affected generators, check manifest and rule/key coverage, review reports, run verifiers, then inspect the resulting diff. Do not hand-edit generated `dynamic_flags_eu5.txt`, `dynamic_names_core.txt`, generated localisations, tag indexes, manifests, or goldens to conceal a failure. Verify that every chosen flag key resolves to an existing/valid TGA or has the intended fallback.

## Pre-existing regressions and asset safety

The Dynamic Tag Identity README (dated **2026-12-18**) reports 1110 Python tests with **42 failures** tied to uncommitted expected `HAI_wittelsbach`, `HOL_wittelsbach`, `PAL_wittelsbach` results; their source definitions existed, but ported definitions, manifest and assets were not reconciled. This is a **historical snapshot**, not an assertion of the current worktree state. Check tests and `git status` afresh. If still present, fix source → porter → targeted rendering → manifest → validated golden expectations; **never** make tests green by weakening assertions or fabricating expected outputs.

The same snapshot reports flag manifest/file-count drift and an interrupted `--force` build; check `.flag_cache.json`, `tools/flag_manifest.txt`, available TGAs, and the current worktree before a mass rebuild. Cache invalidation does **not** cover all external CoA block texture changes: use cache clearing or selective `--force` after external asset updates. Preserve user-owned flag art and avoid full rebuilds without clear necessity.

## Multi-shim coexistence, launch and diagnostics

- Build independently with each `Shim Mods/<name>/shim/build.sh`. In Dynamic Tag Identity: `cd 'Shim Mods/Dynamic Tag Identity/shim' && ./build.sh` creates `libdynname_core.so`. Copy .so to a **space-free path** before `LD_PRELOAD`; paths with spaces are split by the loader. Ensure any added preload is actually inherited by the EU4 binary (Steam/Irony/launcher environment), not just the launcher process.
- Launch data also requires enabling the appropriate EU4 `.mod` files; preloading the library alone does not provide `customizable_localization/`, localisations or flags.
- Other known libraries: `libconsole_commands.so`, `libannexdistance.so`, `libsuppindfix.so`, optional/redundant `libeu5_mapfont.so`. Consult each README before combining. Watch for shared patch sites, preload order, duplicated symbol hooks, VFS precedence and assets. Don't infer that mod load order controls binary hooking order.
- Dynamic Tag Identity logs to `~/dynname_core.log`, Console Commands has its own log, annexation to `~/annex_distance.log`, support fix to `~/suppind_fix.log`, EU5 font to `~/eu5_mapfont.log`. Ask owner for relevant launch/crash/error logs when cloud/local game execution is unavailable.
- Useful Dynamic Tag Identity debug variables: `DYN_VERIFY_ALL=1`, `DYN_DEBUG_MAP=1`, `DYN_DEBUG_RANK=1`, `DYN_RANK_DUMP=1`, `DYN_MAP_UPPER=1`, `DYNFLAGS_WIDE=0`. Use only as scoped diagnostics; don't make debug modes permanent in production by accident.
- On a game update, the correct response is revalidation of the **exact executable** and address signatures, not disabling prologue checks or guessing a new offset. Verify any tested binary version separately for every shim.

## Validation commands and acceptance criteria

From `Shim Mods/Dynamic Tag Identity/`:

```bash
./shim/test.sh
python3 -m unittest discover -s tests -q
python3 tools/verify_dynamic.py
python3 tools/verify_mappings.py
python3 tools/verify_names.py
```

The Python suite and verifier scripts may require local EU4/EU5/EU5-1444 game data or custom environment paths; inspect script `--help`/source first. For a targeted flag change, prefer regenerating the affected stems rather than a full forced TGA build, e.g. inspect the CLI then execute `python3 tools/port_eu5_flags.py` and `python3 tools/build_flag_tgas.py <stems>` as appropriate. For native changes, also run `./shim/build.sh` and inspect warnings/symbols; run relevant other shims' `shim/test.sh` if shared code changed. Do not assert tests are green without executing them; report exact passing/failing counts and any game-data prerequisites.

Acceptance for a dynamic-identity change:
1. Correct EU5 and EU5-1444 source selection with traceable provenance.
2. Correct EU4 tag binding and country-scope trigger translation, including negative/edge conditions.
3. Deterministic, priority-correct name/adjective/flag fallback behavior; no unrelated tag regressions.
4. Generated assets, keys and manifests reconcile; no unrequested overwrite of custom art.
5. Native tests and relevant Python tests/verifiers run (or clearly marked not runnable).
6. If engine behavior changes, owner verifies launch logs and in-game cases; never report runtime success solely from simulator tests.

## Efficient Codex operating procedure

1. At task start: `git status --short`; read this file, root `CLAUDE.md`, and relevant shim README/architecture. State files to touch and the small expected blast radius.
2. Search narrowly (`rg` within relevant shim/tool/subtree; filenames first). Avoid dumping 23k+ repository paths, enormous tag/test reports, game installs, entire generated localisations, or thousands of TGA listings into context. Read representative patterns and exact matched lines only.
3. Write a brief change plan for multi-file engine changes. Implement the minimum viable focused change. Keep source-defined names, mappings, priorities and fallback semantics explicit.
4. Use deterministic Python scripts for bulk operations and semantic checks; don't manually author or review thousands of near-identical generated records in model context.
5. Run targeted tests early, then full suites only when needed. Investigate baseline failures before attributing them to your patch. Avoid rerunning expensive forced renderers if unchanged.
6. Summarize: exact files changed, why, tests actually run and results, caveats and required manual in-game checks. Do not claim completion for unverified runtime changes.
7. Do not create PRs, push or overwrite unrelated changes unless the user explicitly requests it. Preserve the active branch and commit relevant regenerated outputs together with their source/tool edits when instructed to commit.

## Source references

Read the pinned repository files in the working copy, not just this memo:
- `CLAUDE.md`
- `Shim Mods/Dynamic Tag Identity/README.md`
- `Shim Mods/Dynamic Tag Identity/shim/ARCHITECTURE.md`
- `Shim Mods/Dynamic Tag Identity/shim/engine_api.h`
- `Shim Mods/Console-Commands/shim/ARCHITECTURE.md`
- `Shim Mods/Annexation Distance/README.md`
- `Shim Mods/Support Independence Fix/README.md`
- `Shim Mods/EU5 Map Font/README.md`
- `Charlemagne's Legacy/AGENTS.md` (only when working in that project)
