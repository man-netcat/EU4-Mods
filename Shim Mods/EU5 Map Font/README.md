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
