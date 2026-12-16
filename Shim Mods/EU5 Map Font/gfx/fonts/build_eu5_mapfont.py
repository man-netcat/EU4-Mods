#!/usr/bin/env python3
"""Build an EU4 Mapfont.fnt + Mapfont.dds that matches EU5's map names.

EU5 draws map names with Cormorant Garamond SemiBold (with
NotoSerifDisplay-SemiBold as the fallback face) in dark, slightly
translucent text: no white outline and no drop shadow.  This script bakes
that look into EU4's 1024x1024 bitmap atlas:

  - Cormorant Garamond SemiBold from EU5's MapNamesFonts folder, with
    NotoSerifDisplay-SemiBold for glyphs missing from Cormorant.
  - Pure black glyphs, alpha = coverage * 0.85 (EU5 MAX_OPACITY = 0.85).
  - 3x supersampled FreeType rendering, downsampled for smooth edges.
  - Uniform-height cells with the baseline baked in (EU4's map renderer
    centres cells in the line box and ignores yoffset).
  - Largest glyph size that fits the 1024x1024 atlas; vanilla line
    metrics (lineHeight=100, base=78) and DDS header/mip layout.
  - GPOS 'kern' feature pairs from the TTF, limited to byte ids.

Paths come from EU4_GAME / EU5_GAME, or from the reference clone next to
this repo.  Output defaults to this folder; pass --out DIR to write
somewhere else.
"""
import math
import os
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
ATLAS = 1024
PAD = 2          # transparent border inside each glyph cell
GAP = 1          # gap between cells in the atlas
SS = 3           # supersampling factor
OPACITY = 0.85   # EU5 NMapName MAX_OPACITY
LINE_HEIGHT = 100
BASE = 78


def _find_game(env_name, subdir):
    val = os.environ.get(env_name)
    if val and os.path.isdir(val):
        return val
    for base in (REPO.parent / "eu4-ck3-reference", REPO / ".." / "eu4-ck3-reference"):
        cand = (base / subdir).resolve()
        if cand.is_dir():
            return str(cand)
    raise SystemExit(f"set {env_name} to the game folder")


EU4 = _find_game("EU4_GAME", "eu4")
EU5 = _find_game("EU5_GAME", "eu5")
TTF = os.path.join(EU5, "loading_screen/fonts/MapNamesFonts/CormorantGaramond-SemiBold.ttf")
TTF_FALLBACK = os.path.join(EU5, "loading_screen/fonts/MapNamesFonts/NotoSerifDisplay-SemiBold.ttf")
VANILLA_FNT = os.path.join(EU4, "gfx/fonts/Mapfont.fnt")
VANILLA_DDS = os.path.join(EU4, "gfx/fonts/Mapfont.dds")

try:
    from fontTools.ttLib import TTFont
except Exception:  # pragma: no cover - optional dependency
    TTFont = None


def parse_fnt_chars(path):
    ids = []
    for line in open(path, errors="ignore"):
        if line.startswith("char "):
            d = dict(kv.split("=", 1) for kv in line.strip()[5:].split() if "=" in kv)
            ids.append(int(d["id"]))
    return ids


def load_cmap(path):
    if TTFont is not None:
        return TTFont(path).getBestCmap()
    # Fallback: compare each glyph mask with .notdef.
    probe = ImageFont.truetype(path, 40)
    notdef = probe.getmask("\uffff")
    nd = (notdef.size, bytes(notdef))

    class MaskCmap:
        def __contains__(self, cp):
            m = probe.getmask(chr(cp))
            return (m.size, bytes(m)) != nd

    return MaskCmap()


def extract_kerning(size, valid_ids):
    """GPOS kern-feature PairPos -> BMFont kerning lines (amounts in px)."""
    if TTFont is None:
        return []
    tt = TTFont(TTF)
    cmap = tt.getBestCmap()
    rev = {}
    for cp, gn in cmap.items():
        if cp <= 255 and cp in valid_ids:
            rev.setdefault(gn, cp)
    upm = tt["head"].unitsPerEm
    gpos = tt["GPOS"].table
    kern_lookups = []
    if gpos.FeatureList:
        for rec in gpos.FeatureList.FeatureRecord:
            if rec.FeatureTag == "kern":
                kern_lookups.extend(rec.Feature.LookupListIndex)
    kern_lookups = list(dict.fromkeys(kern_lookups))
    pairs = {}
    for li in kern_lookups:
        lookup = gpos.LookupList.Lookup[li]
        if lookup.LookupType == 9:
            subs = [st.ExtSubTable for st in lookup.SubTable
                    if getattr(st, "ExtensionLookupType", 0) == 2]
        elif lookup.LookupType == 2:
            subs = list(lookup.SubTable)
        else:
            continue
        seen = set()
        for sub in subs:
            if sub.Format == 1:
                for gi, glyph in enumerate(sub.Coverage.glyphs):
                    i1 = rev.get(glyph)
                    if i1 is None:
                        continue
                    for pvr in sub.PairSet[gi].PairValueRecord:
                        v1 = pvr.Value1
                        a = (v1.XAdvance or 0) if v1 else 0
                        if not a:
                            continue
                        i2 = rev.get(pvr.SecondGlyph)
                        if i2 is None or (i1, i2) in seen:
                            continue
                        seen.add((i1, i2))
                        amt = round(a * size / upm)
                        if amt:
                            pairs[(i1, i2)] = pairs.get((i1, i2), 0) + amt
            elif sub.Format == 2:
                c2_ids = {}
                for gn, cid in rev.items():
                    c2 = sub.ClassDef2.classDefs.get(gn, 0)
                    c2_ids.setdefault(c2, []).append(cid)
                for glyph in sub.Coverage.glyphs:
                    i1 = rev.get(glyph)
                    if i1 is None:
                        continue
                    c1 = sub.ClassDef1.classDefs.get(glyph, 0)
                    if c1 >= len(sub.Class1Record):
                        continue
                    for c2, grec in enumerate(sub.Class1Record[c1].Class2Record):
                        v1 = grec.Value1
                        a = (v1.XAdvance or 0) if v1 else 0
                        if not a:
                            continue
                        amt = round(a * size / upm)
                        if not amt:
                            continue
                        for i2 in c2_ids.get(c2, ()):
                            if (i1, i2) in seen:
                                continue
                            seen.add((i1, i2))
                            pairs[(i1, i2)] = pairs.get((i1, i2), 0) + amt
    return [f"kerning first={a} second={b} amount={v}"
            for (a, b), v in sorted(pairs.items()) if v]


def measure(size, char_ids, cmap_p, cmap_f):
    """Target-size metrics for every glyph id."""
    fp = ImageFont.truetype(TTF, size)
    ff = ImageFont.truetype(TTF_FALLBACK, size)
    glyphs = {}
    for cid in char_ids:
        ch = chr(cid)
        if cid == 32:
            glyphs[cid] = {"blank": True, "adv": int(round(fp.getlength(" ")))}
            continue
        if cid in cmap_p:
            font, path = fp, TTF
        elif cid in cmap_f:
            font, path = ff, TTF_FALLBACK
        else:
            glyphs[cid] = {"blank": True, "adv": int(round(fp.getlength(ch)))}
            continue
        bbox = font.getbbox(ch, anchor="ls")
        adv = int(round(font.getlength(ch)))
        if not bbox or bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
            glyphs[cid] = {"blank": True, "adv": adv}
            continue
        glyphs[cid] = {"blank": False, "adv": adv, "bbox": bbox, "path": path}
    tops = [-g["bbox"][1] for g in glyphs.values() if not g["blank"]]
    bots = [g["bbox"][3] for g in glyphs.values() if not g["blank"]]
    max_top = max(tops) if tops else 0
    max_bot = max(bots) if bots else 0
    baseline = PAD + int(math.ceil(max_top))
    cell_h = baseline + int(math.ceil(max_bot)) + PAD
    for g in glyphs.values():
        if g["blank"]:
            continue
        x0, y0, x1, y1 = g["bbox"]
        left = min(0, int(math.floor(x0)))
        right = max(g["adv"], int(math.ceil(x1)))
        g["left"] = left
        g["cw"] = right - left + 2 * PAD
        g["xoffset"] = left - PAD
    return {"size": size, "glyphs": glyphs, "cell_h": cell_h,
            "baseline": baseline}


def pack_plan(plan):
    """Shelf-pack cells; return placements or None if they do not fit."""
    cell_h = plan["cell_h"]
    items = [(cid, g["cw"]) for cid, g in plan["glyphs"].items()
             if not g["blank"]]
    items.sort(key=lambda t: (-t[1], t[0]))
    x = y = 0
    placed = {}
    for cid, cw in items:
        if x + cw > ATLAS:
            x = 0
            y += cell_h + GAP
        if y + cell_h > ATLAS:
            return None
        placed[cid] = (x, y)
        x += cw + GAP
    return placed


def choose_size(char_ids, cmap_p, cmap_f):
    lo, hi = 24, 140
    best = None
    while lo <= hi:
        mid = (lo + hi) // 2
        plan = measure(mid, char_ids, cmap_p, cmap_f)
        if pack_plan(plan) is not None:
            best = plan
            lo = mid + 1
        else:
            hi = mid - 1
    if best is None:
        raise SystemExit("font does not fit the 1024x1024 atlas")
    return best


def render_cells(plan):
    """Render each glyph cell at target size with supersampling."""
    size = plan["size"]
    cell_h = plan["cell_h"]
    baseline = plan["baseline"]
    fp_hi = ImageFont.truetype(TTF, size * SS)
    ff_hi = ImageFont.truetype(TTF_FALLBACK, size * SS)
    cells = {}
    for cid, g in plan["glyphs"].items():
        if g["blank"]:
            cells[cid] = None
            continue
        cw = g["cw"]
        hi = Image.new("L", (cw * SS, cell_h * SS), 0)
        font = fp_hi if g["path"] == TTF else ff_hi
        pen_x = (PAD - g["left"]) * SS
        ImageDraw.Draw(hi).text((pen_x, baseline * SS), chr(cid),
                                font=font, fill=255, anchor="ls")
        cell = hi.resize((cw, cell_h), Image.Resampling.LANCZOS)
        cells[cid] = cell
    return cells


def main():
    outdir = HERE
    if "--out" in sys.argv:
        outdir = Path(sys.argv[sys.argv.index("--out") + 1]).resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    vanilla_ids = parse_fnt_chars(VANILLA_FNT)
    char_ids = sorted({c for c in vanilla_ids if c <= 255})
    print(f"char ids: {len(char_ids)} (vanilla {len(vanilla_ids)})")

    cmap_p = load_cmap(TTF)
    cmap_f = load_cmap(TTF_FALLBACK)
    plan = choose_size(char_ids, cmap_p, cmap_f)
    size = plan["size"]
    cell_h = plan["cell_h"]
    placements = pack_plan(plan)
    cells = render_cells(plan)
    print(f"size={size} cell_h={cell_h} baseline={plan['baseline']} "
          f"glyphs={len(char_ids)}")

    atlas = np.zeros((ATLAS, ATLAS, 4), dtype=np.uint8)
    entries = {}
    for cid in char_ids:
        g = plan["glyphs"][cid]
        if g["blank"]:
            entries[cid] = dict(x=0, y=0, width=0, height=0,
                                xoffset=0, yoffset=0, xadvance=g["adv"])
            continue
        x, y = placements[cid]
        cell = cells[cid]
        arr = np.asarray(cell, dtype=np.float32) * OPACITY
        alpha = np.clip(np.rint(arr), 0, 255).astype(np.uint8)
        atlas[y:y + cell_h, x:x + g["cw"], 3] = alpha
        entries[cid] = dict(x=x, y=y, width=g["cw"], height=cell_h,
                            xoffset=g["xoffset"], yoffset=0,
                            xadvance=g["adv"])

    kern = extract_kerning(size, set(char_ids))
    print(f"kerning pairs: {len(kern)}")

    lines = [
        f'info face="Cormorant Garamond SemiBold" size={size} bold=1 italic=0 '
        f'charset="ANSI" stretchH=100 smooth=1 aa=1 padding={PAD},{PAD},{PAD},{PAD} spacing=1,1',
        f"common lineHeight={LINE_HEIGHT} base={BASE} scaleW={ATLAS} scaleH={ATLAS} pages=1",
    ]
    for cid in sorted(entries):
        e = entries[cid]
        lines.append(
            f"char id={cid} x={e['x']} y={e['y']} width={e['width']} "
            f"height={e['height']} xoffset={e['xoffset']} yoffset={e['yoffset']} "
            f"xadvance={e['xadvance']} page=0"
        )
    lines.append(f"kernings count={len(kern)}")
    lines.extend(kern)
    (outdir / "Mapfont.fnt").write_text("\n".join(lines) + "\n", encoding="ascii")

    hdr = bytearray(open(VANILLA_DDS, "rb").read(128))
    levels = [Image.fromarray(atlas, "RGBA")]
    while levels[-1].size[0] > 1:
        w, h = levels[-1].size
        levels.append(levels[-1].resize((max(1, w // 2), max(1, h // 2)), Image.BOX))
    struct.pack_into("<I", hdr, 12, ATLAS)
    struct.pack_into("<I", hdr, 16, ATLAS)
    struct.pack_into("<I", hdr, 20, ATLAS * ATLAS * 4)
    struct.pack_into("<I", hdr, 28, len(levels))
    with open(outdir / "Mapfont.dds", "wb") as f:
        f.write(bytes(hdr))
        for lv in levels:
            r, g, b, a = lv.convert("RGBA").split()
            f.write(Image.merge("RGBA", (b, g, r, a)).tobytes())
    print(f"wrote {outdir}/Mapfont.{{dds,fnt}}: {len(entries)} chars, "
          f"{len(levels)} mips, {len(kern)} kern pairs")


if __name__ == "__main__":
    main()
