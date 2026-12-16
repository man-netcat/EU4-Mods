#!/usr/bin/env python3
"""Generate wide (3:2) masked-shield sprite assets for Dynamic Names and Flags.

EU4 masked sprite layout (CMaskedSpriteType::InitForDevice): the GUI
footprint size is the overlay texture (textureFile1); the flag quad is
mask-sized (textureFile2) and centered inside that footprint
(offset = (overlay-mask)/2). Vanilla/Iconic-Banners assets are square,
so flags render in square quads no matter what the atlas cell aspect is.

This tool rewrites Iconic Banners assets (falling back to vanilla) into
<mod>/gfx/interface/ at EU5 3:2 aspect, center-preserving:
- mask canvas becomes (maskW x maskW/1.5): the flag quad is a wide band;
- overlay canvas keeps its ORIGINAL dimensions (footprint unchanged, so
  every GUI position still centers exactly where it did), with the
  artwork resized to the band and pasted centered on transparency.
The engine then centers the whole flag band in the original footprint.

Run from the mod root:  python3 tools/wide_masks.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image
import modpaths

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VANILLA = os.path.join(modpaths.eu4_game(), "gfx/interface")
ICONIC = modpaths.require("iconic_dir")
OUT = os.path.join(HERE, "gfx", "interface")

# name in gfx/interface (as referenced by interface/*.gfx) -> preferred source name
FILES = [
    "flag_small_mask.tga", "flag_small_overlay.dds",
    "flag_smallest_mask.tga", "flag_smallest_overlay.dds",
    "small_shield_mask.tga", "small_shield_overlay.dds",
    "small_shield_overlay_claim.dds", "small_shield_overlay_permanent_claim.dds",
    "small_shield_overlay_territorial_cores.dds",
    "small_shield_overlay_great_power.dds",
    "small_shield_overlay_great_power_transparent.dds",
    "shield_fancy_mask.tga", "shield_fancy_overlay.dds",
    "shield_big_empty.dds", "shield_fancy_great_power_overlay.dds",
    "shield_medium_mask.tga", "shield_medium_overlay.dds",
    "shield_mask.tga", "shield_frame.dds",
    "small_navy_flag_mask.tga", "small_navy_flag_mask_flip.tga",
    "small_navy_flag_overlay.dds", "small_navy_flag_overlay_flip.tga",
    "small_trade_flags.dds", "small_trade_flags_mask.dds",
    # plain frame/glow sprites drawn over masked shields in GUI:
    "shield_thin_glow.dds", "shield_great_power_frame.dds", "shield_frame_plus.dds",
    "shield_frame.dds",
]
# .gfx references .tga but vanilla ships .dds for these two masks:
ALT_SOURCE = {
    "mega_flag_mask.tga": "mega_flag_mask.dds",
    "mega_flag_overlay.dds": "mega_flag_overlay.dds",
    "rev_target_mask.tga": "rev_target_mask.dds",
    "rev_target_overlay.dds": "rev_target_overlay.dds",
}
FILES += list(ALT_SOURCE)

def find(name):
    for base in (ICONIC, VANILLA):
        p = os.path.join(base, name)
        if os.path.exists(p):
            return p
    return None

# overlay/plain file -> mask file whose canvas it must fit
PAIR_MASK = {
    "flag_small_overlay.dds": "flag_small_mask.tga",
    "flag_smallest_overlay.dds": "flag_smallest_mask.tga",
    "small_shield_overlay.dds": "small_shield_mask.tga",
    "small_shield_overlay_claim.dds": "small_shield_mask.tga",
    "small_shield_overlay_permanent_claim.dds": "small_shield_mask.tga",
    "small_shield_overlay_territorial_cores.dds": "small_shield_mask.tga",
    "small_shield_overlay_great_power.dds": "small_shield_mask.tga",
    "small_shield_overlay_great_power_transparent.dds": "small_shield_mask.tga",
    "shield_fancy_overlay.dds": "shield_fancy_mask.tga",
    "shield_big_empty.dds": "shield_fancy_mask.tga",
    "shield_fancy_great_power_overlay.dds": "shield_fancy_mask.tga",
    "shield_medium_overlay.dds": "shield_medium_mask.tga",
    "shield_frame.dds": "shield_mask.tga",
    "small_navy_flag_overlay.dds": "small_navy_flag_mask.tga",
    "small_navy_flag_overlay_flip.tga": "small_navy_flag_mask_flip.tga",
    "small_trade_flags.dds": "small_trade_flags_mask.dds",
    "mega_flag_overlay.dds": "mega_flag_mask.tga",
    "rev_target_overlay.dds": "rev_target_mask.tga",
}

MASKS = set(PAIR_MASK.values())

def band_size(w):
    return (w, int(round(w / 1.5)))

def mask_band(mask_name):
    src = find(ALT_SOURCE.get(mask_name, mask_name))
    if not src:
        return None
    w, _h = Image.open(src).size
    return band_size(w)

def main():
    os.makedirs(OUT, exist_ok=True)
    done = skipped = 0
    for name in FILES:
        src_name = ALT_SOURCE.get(name, name)
        src = find(src_name)
        if not src:
            print(f"SKIP {name}: no source ({src_name})")
            skipped += 1
            continue
        im = Image.open(src).convert("RGBA")
        w, h = im.size
        if name in PAIR_MASK:
            # overlay: original canvas preserved (footprint/center unchanged),
            # artwork scaled by its OWN width to 3:2 height, centered on
            # transparency. (Squeezing it into the mask rect instead would
            # shrink the frame artwork relative to the flag band.)
            bw, bh = band_size(w)
            art = im.resize((bw, bh), Image.LANCZOS)
            out = Image.new("RGBA", (w, h))
            out.alpha_composite(art, (0, round((h - bh) / 2)))
            desc = f"{w}x{h} canvas (art {bw}x{bh} centered)"
        elif name in MASKS:
            # mask: canvas becomes the wide band itself
            bw, bh = band_size(w)
            out = im.resize((bw, bh), Image.LANCZOS)
            desc = f"{w}x{h} -> {bw}x{bh}"
        else:
            # plain glow/frame sprite: canvas preserved, band centered
            bw, bh = band_size(w)
            art = im.resize((bw, bh), Image.LANCZOS)
            out = Image.new("RGBA", (w, h))
            out.alpha_composite(art, (0, round((h - bh) / 2)))
            desc = f"{w}x{h} canvas (band {bw}x{bh} centered)"
        dst = os.path.join(OUT, name)
        out.save(dst)
        print(f"{name}: {src.split('/')[-2]} {desc}")
        done += 1
    print(f"wide masks: {done} written, {skipped} skipped")

if __name__ == "__main__":
    main()
