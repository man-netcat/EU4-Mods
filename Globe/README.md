# Globe

Zoom out far enough and the EU4 map folds into a planet in space: terrain, water, borders, rivers, map names, trade
routes, buildings, ships, trees and particles all bend onto the sphere. Zoom back in and it is the normal flat map.

Inspired by the HOI4 "Globe Mod"; nothing is copied from it. The maths is written for EU4's map, and every shader is
the stock file plus a few added lines (see below).

## What you get

| Camera height | |
|---|---|
| below 450 | vanilla |
| 450 - 650 | water turns into the globe ocean (deep blue, lit, sun glint) |
| 650 - 1800 | the map bends; latitudes become real from about 1200 |
| above 1800 | a complete sphere in space: stars, haze, lit limb, Arctic and Antarctic ice |

Light follows the camera (bright in the middle of the disc, darker towards the limb), and there is no night.

## The stock map is not one projection

Checking ~70 cities against their real positions: longitude is exactly `x / 5632 * 360` (Greenwich at x = 2805) and
latitude is a Miller projection with radius `5632 / 2pi`, but the Old World is drawn with its equator at row 659 and the
Americas with theirs at row 869, joined in the Atlantic (and across the dateline). The mod warps along that seam, so
Africa and South America sit where they belong on the sphere instead of being 12 degrees apart. See `globe.fxh`
(`GLOBE_EQUATOR_*`, `GLOBE_ATLANTIC_*`, `GLOBE_PACIFIC_*`). Parts of the planet the map does not cover (the polar caps,
the Southern Ocean, everything above the top edge) are painted by the sky shader.

## Install

Enable "Globe" in the launcher. It overrides shaders only, so it is safe in any save and with any content mod, but it
conflicts with any other mod that replaces `gfx/FX/pdx*.shader` (including the older "Globe Mod EU4" folder: use one).

## Tuning

All constants are at the top of `tools/globe_lib.txt`: the three zoom thresholds, the light direction, the atmosphere
colour, the equator rows. After changing anything:

```bash
python3 tools/build.py            # regenerates gfx/FX from the installed game's own shaders
python3 tools/build.py --check    # exit 1 if gfx/FX is stale
```

`EU4_GAME` selects another install. After a game patch just rebuild. In game, `reloadfx all` reloads shaders without
restarting; shader compile errors land in `logs/error.log`.

Preview without the game (software OpenGL through Mesa, needs numpy and Pillow) - compiles the library with a real GLSL
compiler and renders land and sea on the sphere:

```bash
python3 tools/preview/render.py 3150 1250 2500 68 europe.png    # focus x, focus z, camera height, pitch
```

## Known limits

- **Clicking while bent.** The game picks provinces by projecting the mouse onto the flat map, so above ~650 a click
  lands off from what you see (it is a cosmetic view; zoom in to play).
- The camera still stops at the map's left and right edge, so you cannot spin all the way round.
- Province colours of the map modes are drawn flat; the ocean look replaces water colours when zoomed out.
- `sky.shader` in vanilla writes only the red channel; the mod writes all four. If the stars never appear, the sky layer
  may be switched off (`sky` in the console toggles it).
- Not play-tested by its author in the game itself: only the shader library has been compiled and rendered (see above).

## Files

- `gfx/FX/globe.fxh`, `globe_sky.fxh`: the library (generated from `tools/*.txt`)
- `gfx/FX/*.shader`, `standardfuncsgfx.fxh`: stock files with the globe lines added (`tools/build.py` lists each edit)
