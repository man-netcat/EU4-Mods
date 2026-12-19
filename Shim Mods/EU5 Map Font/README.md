# EU5 Map Font

EU5-style map names for EU4 v1.37.5.0 (Linux): Cormorant Garamond SemiBold
glyphs in `gfx/fonts/Mapfont.dds` and `Mapfont.fnt`, plus a small shim that
keeps map names in mixed case.

## Why the shim

EU4 uppercases map names in `CGenerateNamesWork::AddNameArea` with a
`CString::ToUpper` call at `0x1b5dcd4`. The shim replaces that call with NOPs
so the map text keeps its mixed-case name. The font alone cannot change case.

## Build and load

```sh
cd shim && ./build.sh
LD_PRELOAD="$HOME/libeu5_mapfont.so" ./eu4
```

The `.so` must live at a path without spaces. Set `EU5_MAPFONT_UPPER=1` to
keep vanilla uppercase map names. Logs go to stderr and `~/eu5_mapfont.log`.

## Rebuild the font

```sh
cd gfx/fonts
EU4_GAME=/path/to/eu4 EU5_GAME=/path/to/eu5 python3 build_eu5_mapfont.py
```

The builder needs `pillow`, `numpy`, and optionally `fonttools`. It reads the
vanilla `Mapfont.fnt` character set and the EU5 `MapNamesFonts` TTFs.

## Research findings (2026-12-18)

- This mod ships `gfx/fonts/Mapfont.{dds,fnt}` (mod data) and a separate
  `shim/libeu5_mapfont.so` that NOPs the same `CString::ToUpper` call at
  `0x1b5dcd4` as Dynamic Tag Identity's `patches.cpp`.
- Dynamic Tag Identity also ships its own copy of `gfx/fonts/Mapfont.{dds,fnt}`
  with different bytes (it is used by `MapFit` for label measurement, and its
  copy is what ships in that mod). Running both shims is redundant for the
  uppercase patch: the second sees NOP bytes and logs a mismatch, harmless.
- Descriptor layout is inconsistent: active root `.mod` is
  `~/.local/share/Paradox Interactive/Europa Universalis IV/mod/EU5 Map Font.mod`
  with `path="mod/Shim Mods/EU5 Map Font"`; this folder also contains
  `descriptor.mod`. A stale duplicate `Shim Mods/EU5 Map Font.mod` points to
  `.../mod/EU5 Map Font` (that directory does not exist).
- `Shim Mods.mod` at the mod root points `path` at the whole `Shim Mods/`
  directory and has `name="EU5 Map Font"`; it is a legacy/confusing descriptor.
- In this workspace the mod directory is reachable through
  `~/Paradox/Documents/Europa Universalis IV` (symlink to
  `~/.local/share/Paradox Interactive/Europa Universalis IV`), and the
  `anvil-linux` launcher (`~/Paradox/tools/anvil-linux/tools/run-eu4.sh`)
  preloads `libdynname_core.so` and `libconsole_commands.so` but not
  `libeu5_mapfont.so`.
