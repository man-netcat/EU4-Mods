#!/usr/bin/env python3
"""Enlarge the flag FRAME (display sprite size), not the flag artwork.

EU4 flag/shield sprites (GFX_flag_small/smallest/trade/mega_flag and
GFX_shield_thin/small/medium/fancy) take their display size from the
mask texture dimensions (CMaskedSpriteType::GetTextureSize returns the
textureFile2 size), and GUI elements anchor by top-left position.
This tool:
  1. scales overlay+mask (+glow) textures by FRAME_SCALE into
     gfx/interface/ (same filenames; vanilla sources for flag sprites,
     git-HEAD mod sources for the custom wide shield textures), and
  2. copies affected interface/*.gui files into interface/ with each
     flag/shield element's position shifted by -(delta/2) so the frame
     stays centered exactly where it was.
Flag artwork itself is untouched (no zoom/crop). Regenerates from
vanilla game files + git HEAD shield textures (idempotent guards by
expected original/scaled sizes).

Run from mod root: python3 tools/apply_flag_frame.py
"""
import glob, io, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eu4_data import EU4_GAME
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EU4 = EU4_GAME
FRAME_SCALE = 1.25

# flag sprites: sprite -> (overlay, mask) in vanilla gfx/interface
SPRITES = {
    "GFX_flag_small": ("flag_small_overlay.dds", "flag_small_mask.tga"),
    "GFX_flag_smallest": ("flag_smallest_overlay.dds", "flag_smallest_mask.tga"),
    "GFX_flag_trade": ("small_trade_flags.dds", "small_trade_flags_mask.dds"),
    "GFX_mega_flag": ("mega_flag_overlay.dds", "mega_flag_mask.tga"),
}
# shield textures shipped custom in this mod (wide masks, 27dab23):
# filename -> original (pre-scale) size at git HEAD when first scaled.
HEAD_TEXTURES = {
    "mega_flag_mask.tga": (128, 85),
    "shield_frame.dds": (92, 92),
    "shield_mask.tga": (66, 44),
    "shield_great_power_frame.dds": (92, 92),
    "shield_thin_glow.dds": (78, 104),
    "small_shield_overlay.dds": (36, 36),
    "small_shield_overlay_claim.dds": (36, 36),
    "small_shield_overlay_great_power.dds": (36, 36),
    "small_shield_overlay_great_power_transparent.dds": (36, 36),
    "small_shield_overlay_permanent_claim.dds": (36, 36),
    "small_shield_overlay_territorial_cores.dds": (36, 36),
    "small_shield_mask.tga": (30, 20),
    "shield_medium_overlay.dds": (64, 64),
    "shield_medium_mask.tga": (48, 32),
    "shield_fancy_overlay.dds": (152, 152),
    "shield_fancy_mask.tga": (96, 64),
    "shield_fancy_great_power_overlay.dds": (152, 152),
}
# GFX_shield_fancy (topbar player flag): scaled like the other shields,
# but positioned by MASK-center math plus a center lift: the frame is
# bigger, its mask center stays at the vanilla center x and sits
# FANCY_CENTER_LIFT_Y px above the vanilla center y.
FANCY_CENTER_LIFT = (0, -12)
# shield sprite -> OVERLAY original size. GUI button rects follow the
# overlay (frame) size, so position shifts must use the overlay delta
# (mask-based shifts leave the enlarged frame down-right of its old
# center, visible e.g. on the topbar player shield).
SHIELD_OVERLAYS = {
    "GFX_shield_thin": (92, 92),
    "GFX_shield_small": (36, 36),
    "GFX_shield_medium": (64, 64),
    # GFX_shield_fancy handled separately below (mask-center + lift).
}
# glow sprites: (frame sprite shift base, glow texture original size)
GLOWS = {
    "GFX_shield_thin_glow": ("GFX_shield_thin", (78, 104)),
    "GFX_shield_thin_great_power_glow": ("GFX_shield_thin", (92, 92)),
    "GFX_shield_fancy_great_power_glow": ("GFX_shield_fancy", (152, 152)),
}

def edited(path, generated):
    """Whether someone changed more than positions in an interface file. Such
    a file is never replaced (countrydiplomacyview.gui has its own layout)."""
    def layout(text):
        return re.sub(r"\s+", " ", re.sub(r"position\s*=\s*\{[^}]*\}", "position", text))
    if not os.path.exists(path):
        return False
    with open(path, encoding="latin-1") as f:
        return layout(f.read()) != layout(generated)

def scaled_size(w, h):
    return (int(w * FRAME_SCALE + 0.5), int(h * FRAME_SCALE + 0.5))

def shift_for(old_size):
    nw, nh = scaled_size(*old_size)
    return ((old_size[0] - nw) // 2, (old_size[1] - nh) // 2)

def load_head_image(fn):
    raw = subprocess.run(["git", "-C", HERE, "show", f"HEAD:gfx/interface/{fn}"],
                         capture_output=True).stdout
    if raw:
        return Image.open(io.BytesIO(raw)).convert("RGBA")
    return None

def main():
    shifts = {}
    # 1a. flag textures from vanilla (mega mask tga from git HEAD, guarded)
    for sprite, (ov, mk) in SPRITES.items():
        for fn in (ov, mk):
            out = os.path.join(HERE, "gfx/interface", fn)
            if fn == "mega_flag_mask.tga":
                im = load_head_image(fn)
                if im is None:
                    im = Image.open(os.path.join(EU4, "gfx/interface", fn)).convert("RGBA")
                orig = HEAD_TEXTURES[fn]
                if im.size == scaled_size(*orig):
                    im.save(out); print(f"{fn}: already scaled {im.size}"); continue
                if im.size != orig:
                    print(f"{fn}: SKIP unexpected size {im.size} (expected {orig})"); continue
            else:
                im = Image.open(os.path.join(EU4, "gfx/interface", fn)).convert("RGBA")
            nw, nh = scaled_size(*im.size)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            im.resize((nw, nh), Image.NEAREST).save(out)
            print(f"{fn}: {im.size} -> {(nw, nh)}")
            if fn == ov:
                # GUI rect follows overlay (frame) size: center-preserving
                # shift uses the OVERLAY delta (see SHIELD_OVERLAYS note).
                shifts[sprite] = shift_for(im.size)
    # 1b. shield textures from mod git HEAD (guarded by expected sizes)
    for fn, orig in HEAD_TEXTURES.items():
        if fn == "mega_flag_mask.tga":
            continue  # handled above
        out = os.path.join(HERE, "gfx/interface", fn)
        im = load_head_image(fn)
        if im is None:
            print(f"{fn}: SKIP not in git HEAD"); continue
        exp_scaled = scaled_size(*orig)
        if im.size == exp_scaled:
            im.save(out); print(f"{fn}: already scaled {im.size}"); continue
        if im.size != orig:
            print(f"{fn}: SKIP unexpected size {im.size} (expected {orig} or {exp_scaled})"); continue
        im.resize(exp_scaled, Image.NEAREST).save(out)
        print(f"{fn}: {im.size} -> {exp_scaled}")
    for sprite, o_orig in SHIELD_OVERLAYS.items():
        shifts[sprite] = shift_for(o_orig)
    # fancy: mask-center-preserving shift + center lift (see note above)
    _fm = shift_for((96, 64))
    shifts["GFX_shield_fancy"] = (_fm[0] + FANCY_CENTER_LIFT[0], _fm[1] + FANCY_CENTER_LIFT[1])
    # small-shield claim/great-power variants share the same overlay
    shifts["GFX_shield_small_claim"] = shifts["GFX_shield_small"]
    shifts["GFX_shield_small_permanent_claim"] = shifts["GFX_shield_small"]
    shifts["GFX_shield_small_territorial_core"] = shifts["GFX_shield_small"]
    for glow, (frame_sprite, glow_orig) in GLOWS.items():
        fs = shifts[frame_sprite]
        gs = shift_for(glow_orig)
        shifts[glow] = (fs[0] + gs[0], fs[1] + gs[1])
    print("position shifts:", shifts)

    # 2. gui copies (all vanilla interface/*.gui) with recentered elements
    os.makedirs(os.path.join(HERE, "interface"), exist_ok=True)
    pos_re = re.compile(r"position\s*=\s*\{\s*x\s*=\s*(-?\d+)\s*y\s*=\s*(-?\d+)\s*\}")
    sprite_re = re.compile(
        r"GFX_flag_smallest|GFX_flag_small|GFX_flag_trade|GFX_mega_flag"
        r"|GFX_shield_thin_great_power_glow|GFX_shield_thin_glow|GFX_shield_thin"
        r"|GFX_shield_fancy_great_power_glow|GFX_shield_fancy|GFX_shield_medium"
        r"|GFX_shield_small\w*")
    for src in sorted(glob.glob(os.path.join(EU4, "interface", "*.gui"))):
        fn = os.path.basename(src)
        txt = open(src, encoding="latin-1").read()
        out_txt = txt
        delta_off = 0
        patched = 0
        for m in sprite_re.finditer(txt):
            sprite = m.group(0)
            # normalize small-shield variants to the base shift
            key = sprite if sprite in shifts else (
                "GFX_shield_small" if sprite.startswith("GFX_shield_small") else None)
            if key is None or key not in shifts:
                continue
            seg_start = max(txt.rfind("guiButtonType", 0, m.start()),
                            txt.rfind("iconType", 0, m.start()))
            if seg_start < 0:
                continue
            seg = txt[seg_start:m.end() + 50]
            pm = pos_re.search(seg)
            if not pm:
                continue
            abs_start = seg_start + pm.start() + delta_off
            abs_end = seg_start + pm.end() + delta_off
            dx, dy = shifts[key]
            nx, ny = int(pm.group(1)) + dx, int(pm.group(2)) + dy
            old = out_txt[abs_start:abs_end]
            new = pos_re.sub(lambda _: f"position = {{ x= {nx} y = {ny} }}", old, count=1)
            out_txt = out_txt[:abs_start] + new + out_txt[abs_end:]
            delta_off += len(new) - len(old)
            patched += 1
        if fn == "topbar.gui" and patched:
            # Top-left corner anchor (absolute, not shift-based): place the
            # scaled fancy overlay ART bbox flush at the screen corner.
            # Scaled overlay art bbox min is (24,39); topbar window sits at
            # (0,-1), so shield elem (-24,-38) puts art TL at screen (0,0).
            # Glow keeps the vanilla art-TL delta (-9,-5) vs the shield art:
            # glow art bbox min (12,32) -> glow elem (-21,-36).
            for nm, nx, ny in (("player_shield_glow", -21, -36), ("player_shield", -24, -38)):
                pat = re.compile(r'(name\s*=\s*"' + nm + r'"(?:(?!guiButtonType|iconType).){0,400}?position\s*=\s*)\{[^}]*(\})', re.S)
                out_txt, nsub = pat.subn(lambda m: m.group(1) + f"{{ x= {nx} y = {ny} }}", out_txt, count=1)
                print(f"interface/{fn}: anchored {nm} -> ({nx},{ny}) sub={nsub}")
        out = os.path.join(HERE, "interface", fn)
        if edited(out, out_txt):
            print(f"interface/{fn}: SKIP, edited by hand")
        elif patched:
            open(out, "w", encoding="latin-1").write(out_txt)
            print(f"interface/{fn}: {patched} elements recentered")
        elif os.path.exists(out):
            # No scaled sprites left in this file (e.g. fancy-only topbar):
            # drop the stale override so vanilla positioning applies.
            os.remove(out)
            print(f"interface/{fn}: override removed (vanilla positioning)")

if __name__ == "__main__":
    main()
