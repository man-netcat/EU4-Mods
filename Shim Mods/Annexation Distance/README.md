# Annexation Distance (EU4 shim mod)

Makes subject annexation take longer the farther the subject's capital is
from the overlord's capital. EU4's annexation progress (`CAnnexRelation`)
is engine-internal with no script hooks for duration, so this is an
LD_PRELOAD shim (like Dynamic Tag Identity / Console Commands), not a
pure data mod. The `.mod` descriptor only registers it in launchers;
the code loads via `LD_PRELOAD`.

## How it works

- Hooks `CAnnexRelation::ProgressOneStep` (monthly annexation tick).
- After the original step runs, the progress delta it applied is scaled
  by `1 / (1 + hops / ANNEX_DIST_HOPS)`.
- Hops = BFS distance between the two capitals over the province
  adjacency graph (land neighbours from `provinces.bmp` pixel adjacency
  — sea provinces are tiles too — plus straits from
  `map/adjacencies.csv`). The graph is built lazily on the first annex
  tick, mirroring Dynamic Tag Identity's proven map parsing
  (`shim/geometry.cpp`). If map files are missing, annexation stays
  vanilla.
- Default `ANNEX_DIST_HOPS=20`: neighbouring capitals ≈ vanilla speed,
  ~20 hops away = half speed (2× time), cross-map ≈ 6× time.
  Override with the `ANNEX_DIST_HOPS` environment variable.
- Diplo-power cost per month is *not* scaled (engine spends it inside
  the original step), so distant annexations also cost more overall.
  The UI's estimated completion date (description string) is not
  rescaled in v1 — actual completion follows the scaled progress.
- The completing step is not scaled: the engine adds whole dip points and
  clamps the overshoot to the required total, so a sub-point monthly delta
  is always that final clamp. Scaling it would stall progress just below
  the requirement forever (the classic 99.9% annexation).

If the map files or the hook can't be set up, the shim logs and leaves
annexation vanilla.

## Install

1. `cd shim && ./build.sh && cp libannexdistance.so ~/`
2. Preload it alongside the other collection shims:
   - `run-eu4.sh` already appends `$HOME/libannexdistance.so` when present.
   - For Irony launches, start Irony from an environment that includes
     `LD_PRELOAD=$HOME/libannexdistance.so` (in addition to the existing
     dynname/console preloads), then launch as usual.
3. Enable "Annexation Distance" in your EU4 playset (any order relative
   to other mods; it only touches annexation progress).

Log: `~/annex_distance.log` (hook install + first scaled steps).

## Build

`shim/build.sh` — same pattern as Console Commands (compiles
`shim_common` in). EU4 v1.37.5.0 Linux, non-PIE; addresses in
`shim/engine_api.h` are version-locked to that build.
