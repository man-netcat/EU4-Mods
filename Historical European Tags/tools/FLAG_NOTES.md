# Flag conventions for WappenWiki shields

This file records the flag layout we standardised on. Reuse it for every new
WappenWiki flag in this mod.

## Canvas and shield position

- Flag canvas: 256x256 TGA.
- Shield assembly height: 230 px. This is 0.9 of the canvas. Two smaller
  versions tested too small in game: 208 px (0.812), then 218 px (0.852),
  then 223 px (0.872).
- Horizontal: centre the shield. x offset = (256 - width) // 2.
- Vertical: paste 8 px below geometric centre. For a 256 canvas with a
  230 px shield: y = 21. Top gap 21, bottom gap 5.
- This downward bias is tuned in game and approved on 2026-08-21. Use it as
  the default for new flags.
- Stock WappenWiki flags use geometric centre (top gap equals bottom gap).
  Our flags sit slightly lower on purpose.

## Standard palette

| Colour | RGB |
|---|---|
| Or (gold) | 242,188,81 |
| Azure (blue) | 13,103,147 |
| Argent (white) | 246,246,246 |
| Sable (black) | 51,51,51 |
| Gules (red) | 188,46,46 |

Canton overlays must use these exact values. The BAV.tga blue and white equal
the SVG values, so overlays blend with painted quarters without seams.

## Assembly recipe (LGN, STR, GOR, JMT)

1. Render the SVG at output_width=1640 with cairosvg and unsafe=True.
2. Crop to the alpha bounding box (alpha > 60).
3. Scale to 230 px height. Keep the aspect ratio.
4. Paste at x = (256 - w) // 2, y = 21.
5. Fill the background with the field colour. Auto-detect it as the most
   common opaque colour of the render, or set it by hand.

`svg2flag.py --assembly` runs this recipe. `--y-offset` overrides the
vertical position when a flag needs a different placement.

The script is the generic WappenWiki-to-EU4 converter. It downloads a SVG
by URL or reads a local file, strips the Adobe entity block, detects the
field colour, and writes the TGA. Modes: default charge fitting,
--assembly for full shields, --full-bleed for edge-to-edge designs.

## Remove a black outline layer

Some SVGs draw the outline as a separate pure-black layer. Example:
str.svg carries it in Layer_2.

1. Strip the Adobe DOCTYPE block. Substitute the ns_* entities with their
   values.
2. List the direct g elements under the switch element.
3. Render each layer alone. A layer that contains only (0,0,0) pixels is the
   outline. Drop it.
4. Rebuild the flag from the remaining layers.

Do not erode the alpha mask to remove an outline. Erosion also cuts real
content off the coat.

## Canton overlay for quarterly banners

Example: STR (Bavaria-Straubing) with Bavarian cantons.

1. Build the base flag with the assembly recipe.
2. Pick the reference flag TGA for the canton arms (example: BAV.tga).
3. Resize it to half the canvas: 128x128.
4. Paste at (0,0) and (128,128). Exact quadrant grid keeps the design
   aligned and centred.

## TPL (Tripoli) — gold cross on gules

- Source: wappenwiki-finellach `Tripoli.svg` (the cross layer, `--charge-id g5`).
- Blazon: gules, a cross or.
- Built with charge_flag.py: field `188,46,46`, charge auto-cropped to its
  alpha bbox, height 230 px, pasted at y=21.

## ATN (Antioch) — quarterly gules and France ancient

- Blazon: quarterly, 1st gules, 2nd and 3rd France ancient, 4th gules.
- UL quadrant: solid gules (188,46,46). UR: FRA.tga resized to 128x128.
  BL: FRA.tga resized to 128x128. BR: solid gules.
- FRA.tga source: "WappenWiki Flags for EUIV - Custom" mod gfx/flags/FRA.tga
  (the semy of fleurs-de-lis on azure).

## OVS (Oversticht) — lion and wavy IJssel on Or

- Blazon: or, a lion rampant gules, armed and langued azure, over a fesse
  wavy azure. The arms of modern Overijssel are the historic Oversticht
  arms: the Utrecht lion crossed by the blue wavy IJssel.
- Source: WappenWiki `https://wappenwiki.org/images/2/2e/Overijssel.svg`,
  kept in `tools/flags-research/svg-sources/OVS_Overijssel_wappenwiki.svg`.
  The live URL is behind Cloudflare; the local copy came from Wayback
  snapshot `20251228063735`.
- The SVG is layered: `root[0]` holds the Or field and the Azure fesse path,
  `root[1]` holds the 148-element lion, and `root[2]` is the shield-border
  polygon. Render only the fesse and the lion group at 1536 px. Their black
  outlines are kept; only the Or field and the shield border are dropped.
- The fesse is cropped in x to its Azure fill so blue, not the old shield
  edge stroke, lands on the canvas edges. It is then stretched to the full
  256 px width while its wavy top and bottom strokes stay intact. The lion
  is fitted within 236x230 px, centred 8 px below the middle, and painted
  over the fesse (the source painting order).
- Final flag: ~72% Or, 16% Gules, 13% Azure, plus ~850 black outline pixels.
- Builder: `tools/flags-research/build_ovs_flag.py`.
