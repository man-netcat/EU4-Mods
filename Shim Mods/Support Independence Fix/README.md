# Support Independence Fix (EU4 shim mod)

Guards the vanilla EU4 1.37.5 crash in `CSupportIndependence::OnDisable`
during peace-treaty annexation.

## The bug

When a country involved in an active support-independence relation is
fully annexed by peace deal (canonical case: Athens, an Ottoman vassal
with independence supported, annexed by the Ottomans), losing its last
province triggers `ClearRelations -> CDependency::Transfer ->
CSupportIndependence::OnDisable`. The relation was already removed
(error log: `!pRelation CDiplomacy::RemActive`), and `OnDisable` then
dereferences the freed object at `this+0x10` — SIGSEGV.

## The fix

This LD_PRELOAD shim tracks live `CSupportIndependence` objects:

- `Link()` / `OnEnable()` hooks register the object.
- Deleting-destructor (`D0`) hook unregisters it.
- `OnDisable` hook: registered objects run the original code untouched;
  unregistered (already torn down) objects are skipped — the relation
  is already gone, so teardown is complete. Unregistered but plausible
  objects (created via paths bypassing Link/OnEnable, e.g. save load)
  fall back to a country-index plausibility check before calling orig.

All four hooks share one trampoline page (256-byte stride per hook).

## Install

1. `cd shim && ./build.sh && cp libsuppindfix.so ~/`
2. Preload alongside the other collection shims:
   - `run-eu4.sh` already appends `$HOME/libsuppindfix.so` when present.
   - For Irony launches, start Irony from an environment that includes
     `LD_PRELOAD=$HOME/libsuppindfix.so` (in addition to the existing
     dynname/console/annex preloads), then launch as usual.
3. Enable "Support Independence Fix" in your EU4 playset (any order).

Log: `~/suppind_fix.log` (hook installs + skipped dead disables).

Addresses in `shim/engine_api.h` are version-locked to EU4 v1.37.5.0
Linux (non-PIE), verified via nm/objdump.
