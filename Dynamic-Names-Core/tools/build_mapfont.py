#!/usr/bin/env python3
"""Build a replacement EU4 map font (gfx/fonts/Mapfont.{dds,fnt}) using
EU5's actual map-names typeface (Cormorant Garamond SemiBold, EU5
loading_screen/fonts/MapNamesFonts, EU5 "MapFontStandard") with true
lowercase glyphs instead of EU4 Trajan small caps. Renders the
map-relevant char set (every character used by shipped country names
plus EU4 country/region/area/province loc values; see map_char_ids),
sized to vanilla cap height (shrinking until the 1024x1024 atlas fits;
a 2048 atlas renders as white squares in-engine, so 1024 it is).
Glyph style follows EU5 map text:
black core at vanilla alpha (~191), a clear white outline ring, then
a black gradient shadow fading outward. BMFont .fnt with vanilla line
metrics (lineHeight=100, base=78, NO "chars count=" line - EU4 parser
expects char lines right after common), kerning from the TTF GPOS kern
feature (like EU5's shaping; byte-range pairs only, matching the
engine's unsigned-char kerning table), and a DDS with the vanilla
header (flags 0xa1007, caps, full mip chain). Glyphs missing from
Cormorant fall back to NotoSerifDisplay-SemiBold (EU5's own fallback
for MapFontStandard Latin).
"""
import os, struct, sys
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modpaths
EU4 = modpaths.eu4_game()
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TTF = os.path.join(modpaths.eu5_game(), "loading_screen/fonts/MapNamesFonts/CormorantGaramond-SemiBold.ttf")
TTF_FALLBACK = os.path.join(modpaths.eu5_game(), "loading_screen/fonts/MapNamesFonts/NotoSerifDisplay-SemiBold.ttf")
PAD = 5
RPAD = 24  # render-canvas padding: shadow blur must never reach the edge
ATLAS = 1024

def parse_fnt(path):
    chars, kern = {}, []
    for line in open(path, errors="ignore"):
        line = line.strip()
        if line.startswith("char "):
            d = dict(kv.split("=") for kv in line[5:].split() if "=" in kv)
            chars[int(d["id"])] = {k: int(v) for k, v in d.items() if k != "id"}
        elif line.startswith("kerning "):
            kern.append(line)
    return chars, kern

def tune_size(target_cap):
    size = 100
    for _ in range(40):
        font = ImageFont.truetype(TTF, size)
        bb = font.getmask("H").getbbox()
        h = bb[3] - bb[1] if bb else 0
        if h == target_cap: break
        size += max(1, (target_cap - h) // 2) if h < target_cap else -max(1, (h - target_cap) // 2)
    return size

def extract_kerning(size, valid_ids):
    """GPOS kern-feature PairPos -> BMFont kerning lines (amounts in px).

    Only lookups referenced by the 'kern' feature apply, mirroring
    HarfBuzz shaping: within one lookup the first matching subtable
    wins; adjustments accumulate across lookups. Class-based (Format 2)
    second-glyph classes include the default class 0 (every cmap glyph
    not explicitly classified). Pairs touching codepoints > 255 are
    dropped: the engine kerning table is keyed by unsigned char.
    """
    try:
        from fontTools.ttLib import TTFont
    except Exception:
        return []
    tt = TTFont(TTF)
    cmap = tt.getBestCmap()
    rev = {}
    for cp, gn in cmap.items():
        rev.setdefault(gn, cp)
    upm = tt["head"].unitsPerEm
    gpos = tt["GPOS"].table
    kern_lookups = []
    if gpos.FeatureList:
        for rec in gpos.FeatureList.FeatureRecord:
            if rec.FeatureTag == "kern":
                kern_lookups.extend(rec.Feature.LookupListIndex)
    # Feature records repeat lookup indices per script/language; each
    # lookup must apply once (HarfBuzz semantics), not once per record.
    kern_lookups = list(dict.fromkeys(kern_lookups))
    pairs = {}
    for li in kern_lookups:
        lookup = gpos.LookupList.Lookup[li]
        if lookup.LookupType != 2:
            continue
        seen_in_lookup = set()
        for sub in lookup.SubTable:
            if sub.Format == 1:
                for gi, glyph in enumerate(sub.Coverage.glyphs):
                    i1 = rev.get(glyph)
                    if i1 not in valid_ids or i1 > 255: continue
                    for pvr in sub.PairSet[gi].PairValueRecord:
                        a = pvr.Value1.XAdvance or 0
                        if not a: continue
                        i2 = rev.get(pvr.SecondGlyph)
                        if i2 not in valid_ids or i2 > 255: continue
                        if (i1, i2) in seen_in_lookup: continue
                        seen_in_lookup.add((i1, i2))
                        amt = round(a * size / upm)
                        if amt: pairs[(i1, i2)] = pairs.get((i1, i2), 0) + amt
            elif sub.Format == 2:
                class2_glyphs = {}
                for gn in cmap.values():
                    c2 = sub.ClassDef2.classDefs.get(gn, 0)
                    class2_glyphs.setdefault(c2, []).append(gn)
                for glyph in sub.Coverage.glyphs:
                    i1 = rev.get(glyph)
                    if i1 not in valid_ids or i1 > 255: continue
                    c1 = sub.ClassDef1.classDefs.get(glyph, 0)
                    for c2, grec in enumerate(sub.Class1Record[c1].Class2Record):
                        v1 = grec.Value1
                        a = v1.XAdvance if v1 else 0
                        if not a: continue
                        amt = round(a * size / upm)
                        if not amt: continue
                        for g2 in class2_glyphs.get(c2, []):
                            i2 = rev.get(g2)
                            if i2 not in valid_ids or i2 > 255: continue
                            if (i1, i2) in seen_in_lookup: continue
                            seen_in_lookup.add((i1, i2))
                            pairs[(i1, i2)] = pairs.get((i1, i2), 0) + amt
    return [f"kerning first={a} second={b} amount={v}" for (a, b), v in sorted(pairs.items()) if v]

def required_char_ids():
    """Codepoints used by shipped country names: golden final names,
    zz/dyn loc values, and EU4 tag names from tag_index."""
    import csv as _csv
    req = set()
    for name in ("tools/expected_picks.tsv",):
        p = os.path.join(HERE, name)
        if os.path.exists(p):
            for r in _csv.DictReader(open(p, encoding="utf-8-sig"), delimiter="\t"):
                req.update(r.get("final_name") or "")
    p = os.path.join(HERE, "tools", "tag_index.tsv")
    if os.path.exists(p):
        for r in _csv.DictReader(open(p, encoding="utf-8-sig"), delimiter="\t"):
            req.update(r.get("eu4_name") or "")
    for name in ("zz_eu5_base_names_l_english.yml", "dynamic_names_core_l_english.yml"):
        p = os.path.join(HERE, "localisation", name)
        if os.path.exists(p):
            for line in open(p, encoding="utf-8-sig", errors="ignore"):
                q1 = line.rfind('"')
                q0 = line.find('"')
                if q0 >= 0 and q1 > q0:
                    req.update(line[q0+1:q1])
    return {ord(c) for c in req if ord(c) >= 32}

def render_glyphs(font, fallback_font, char_ids, vanilla_chars, vanilla_tex):
    """cid -> (bitmap RGBA cropped, xoffset, yoffset, xadvance) or None for space.

    EU5 map-text look: black core (vanilla alpha 191), a clear white
    outline ring (~2px, near-opaque), then a black gradient shadow
    (wide dilation + gaussian blur, fading outward). Glyphs missing
    from the primary font render from the fallback font at same size.
    """
    from PIL import ImageFilter
    from fontTools.ttLib import TTFont as _TTFont
    _cmap = _TTFont(TTF).getBestCmap()
    try:
        _cmap_fb = _TTFont(TTF_FALLBACK).getBestCmap()
    except Exception:
        _cmap_fb = {}
    ascent, descent = font.getmetrics()
    out = {}
    missing = []
    represented = {"primary": 0, "fallback": 0, "vanilla": 0, "notdef": 0}
    for cid in sorted(char_ids):
        vc = vanilla_chars.get(cid)
        ch = chr(cid)
        if cid == 32:
            out[cid] = (None, 0, 0, int(round(font.getlength(" "))))
            continue
        # Representation chain: primary font -> fallback font ->
        # vanilla glyph crop -> fallback .notdef render. Every char id
        # ends up represented one way or another.
        if ord(ch) in _cmap:
            use_font = font
            represented["primary"] += 1
        elif fallback_font is not None and ord(ch) in _cmap_fb:
            use_font = fallback_font
            represented["fallback"] += 1
        elif vc is not None:
            crop = vanilla_tex.crop((vc["x"], vc["y"], vc["x"] + vc["width"], vc["y"] + vc["height"]))
            out[cid] = (crop, vc["xoffset"], vc["yoffset"], vc["xadvance"])
            represented["vanilla"] += 1
            continue
        else:
            use_font = fallback_font if fallback_font is not None else font
            represented["notdef"] += 1
            missing.append(cid)
        cw = int(use_font.getlength(ch)) + 2 * RPAD + 4
        chh = ascent + descent + 2 * RPAD
        core = Image.new("L", (max(cw, 1), max(chh, 1)), 0)
        ImageDraw.Draw(core).text((RPAD, RPAD + ascent), ch, font=use_font, fill=255, anchor="ls")
        if core.getbbox() is None:
            missing.append(cid)
            if vc is not None:
                crop = vanilla_tex.crop((vc["x"], vc["y"], vc["x"] + vc["width"], vc["y"] + vc["height"]))
                out[cid] = (crop, vc["xoffset"], vc["yoffset"], vc["xadvance"])
            else:
                out[cid] = (Image.new("RGBA", (1, 1), (0, 0, 0, 0)), 0, 0,
                            int(round(use_font.getlength(ch))))
            continue
        # black gradient shadow: wide dilation, blurred, fading out
        grad = core.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(2))
        grad_layer = Image.new("RGBA", core.size, (0, 0, 0, 0))
        grad_layer.putalpha(grad.point(lambda a: a * 150 // 255))
        # white outline ring: ~2px dilation MINUS core (true ring band,
        # so the semi-transparent black core does not wash out grey
        # over white), alpha toned down from the first version's 238
        # (that read as a bold halo at fitted sizes)
        from PIL import ImageChops
        ring = ImageChops.subtract(core.filter(ImageFilter.MaxFilter(5)), core)
        white_mask = ring.filter(ImageFilter.GaussianBlur(0.7))
        white_layer = Image.new("RGBA", core.size, (255, 255, 255, 0))
        white_layer.putalpha(white_mask.point(lambda a: a * 150 // 255))
        # black core at vanilla alpha
        core_layer = Image.new("RGBA", core.size, (0, 0, 0, 0))
        core_layer.putalpha(core.point(lambda a: a * 191 // 255))
        tmp = Image.alpha_composite(Image.alpha_composite(grad_layer, white_layer), core_layer)
        bb2 = tmp.getchannel("A").getbbox()
        if not bb2 or bb2[2] - bb2[0] == 0 or bb2[3] - bb2[1] == 0:
            missing.append(cid)
            if vc is not None:
                crop = vanilla_tex.crop((vc["x"], vc["y"], vc["x"] + vc["width"], vc["y"] + vc["height"]))
                out[cid] = (crop, vc["xoffset"], vc["yoffset"], vc["xadvance"])
            else:
                out[cid] = (Image.new("RGBA", (1, 1), (0, 0, 0, 0)), 0, 0,
                            int(round(use_font.getlength(ch))))
            continue
        glyph = tmp.crop(bb2)
        bb = (bb2[0] - RPAD, bb2[1] - RPAD, bb2[2] - RPAD, bb2[3] - RPAD)
        out[cid] = (glyph, bb[0], bb[1] + 78 - ascent, int(round(use_font.getlength(ch))))
    print(f"glyph representation: primary={represented['primary']} "
          f"fallback-font={represented['fallback']} vanilla-crop={represented['vanilla']} "
          f"notdef={represented['notdef']} space+empty-included, "
          f"unrepresented={len(char_ids) - len(out)}")
    if missing:
        print(f"NOTE: {len(missing)} char ids needed vanilla/notdef fallback: {missing}")
    return out

def try_pack(glyphs):
    # Baked uniform-height cells: ink positioned inside the cell at its
    # true bearing/baseline offset; .fnt xoffset/yoffset = 0. Correct
    # under both offset-based and centering glyph placement (EU4's map
    # work pipeline centers glyphs in the line box, ignoring yoffset,
    # which floats true lowercase unless the baseline is baked in).
    # Uniform left/top cell padding so ink with negative bearing
    # offsets (shadow bleed, glyphs taller than the declared base)
    # never draws outside its cell into a neighbouring glyph.
    left_pad = -min([0] + [xoff for glyph, xoff, yoff, xadv in glyphs.values() if glyph is not None])
    top_pad = -min([0] + [yoff for glyph, xoff, yoff, xadv in glyphs.values() if glyph is not None])
    cell_h = 1
    for glyph, xoff, yoff, xadv in glyphs.values():
        if glyph is not None:
            cell_h = max(cell_h, yoff + top_pad + glyph.size[1])
    atlas = Image.new("RGBA", (ATLAS, ATLAS), (0, 0, 0, 0))
    entries = {}
    # shelf-pack by descending cell width (uniform height rows)
    def cell_w_of(item):
        glyph, xoff, yoff, xadv = item[1]
        if glyph is None: return 0
        return max(xadv, xoff + left_pad + glyph.size[0])
    order = sorted(glyphs.items(), key=lambda kv: -cell_w_of(kv))
    x = PAD; y = PAD
    for cid, (glyph, xoff, yoff, xadv) in order:
        if glyph is None:
            entries[cid] = dict(x=0, y=0, width=0, height=0, xoffset=0, yoffset=0, xadvance=xadv)
            continue
        cw = max(xadv, xoff + left_pad + glyph.size[0])
        if x + cw + PAD > ATLAS: x = PAD; y += cell_h + PAD
        if y + cell_h + PAD > ATLAS: return None
        atlas.alpha_composite(glyph, (x + left_pad + xoff, y + top_pad + yoff))
        entries[cid] = dict(x=x, y=y, width=cw, height=cell_h, xoffset=0, yoffset=0, xadvance=xadv)
        x += cw + PAD
    return atlas, entries

def map_char_ids():
    """Glyph set for the atlas: characters actually used by map labels
    (required names + EU4 country/region/area loc values + PROV*
    province-name values), NOT the full vanilla 218-glyph set. The
    full set forced the tuner down to ~half vanilla size to fit the
    1024 atlas, so the engine letter-spaced names far beyond the
    font's own kerning (e.g. Aragon). This trim lets cap height 72
    (size 113) fit, near vanilla's 76."""
    import glob as _glob
    import re as _re
    chars = set()

    def _add_values(paths, prov_only=False):
        for p in paths:
            for line in open(p, encoding="utf-8-sig", errors="ignore"):
                if prov_only and not _re.match(r"\s*PROV\d+:\d*\s", line):
                    continue
                q1 = line.rfind('"'); q0 = line.find('"')
                if q0 >= 0 and q1 > q0:
                    chars.update(ord(c) for c in line[q0 + 1:q1])

    for pat in ("*countr*_l_english.yml", "*province*_l_english.yml",
                "*region*_l_english.yml", "*area*_l_english.yml",
                "*state*_l_english.yml"):
        _add_values(_glob.glob(f"{EU4}/localisation/{pat}"))
    _add_values(_glob.glob(f"{EU4}/localisation/*_l_english.yml"), prov_only=True)
    return {c for c in chars if 32 <= c <= 255} | {c for c in required_char_ids() if c <= 255}

def main():
    vanilla_chars, _vkern = parse_fnt(f"{EU4}/gfx/fonts/Mapfont.fnt")
    _loaded = Image.open(f"{EU4}/gfx/fonts/Mapfont.dds")
    _loaded.seek(0)
    vanilla_tex = _loaded.convert("RGBA")
    # EU4's font parser rejects char ids > 255 and the glyph table is
    # a fixed [256] array, so codepoints above 255 cannot be glyphs.
    # The dynname shim transliterates those to base letters in the
    # names it returns (map + UI), which are all in this byte set.
    char_ids = map_char_ids()
    _wide = sorted(c for c in required_char_ids() if c > 255)
    print(f"wide codepoints transliterated by shim (not glyphs): {[hex(c) for c in _wide]}")
    print(f"char ids: map-relevant set (required + EU4 map loc + PROV values) = {len(char_ids)}")
    result = None
    for target_cap in (76, 72, 68, 64, 60, 56, 52, 48, 44, 40, 36, 32, 28, 24):
        size = tune_size(target_cap)
        font = ImageFont.truetype(TTF, size)
        try:
            fallback_font = ImageFont.truetype(TTF_FALLBACK, size)
        except Exception:
            fallback_font = None
        glyphs = render_glyphs(font, fallback_font, char_ids, vanilla_chars, vanilla_tex)
        result = try_pack(glyphs)
        print(f"cap={target_cap} size={size} fits={result is not None}")
        if result: break
    if not result:
        print("ERROR: glyphs do not fit even at smallest size")
        sys.exit(1)
    atlas, entries = result
    _absent = char_ids - set(entries.keys())
    assert not _absent, f"char ids missing from font: {sorted(_absent)}"
    kern = extract_kerning(size, char_ids)
    print(f"kerning pairs: {len(kern)}")
    outdir = os.path.join(HERE, "gfx", "fonts")
    os.makedirs(outdir, exist_ok=True)
    hdr = bytearray(open(f"{EU4}/gfx/fonts/Mapfont.dds", "rb").read(128))
    levels = [atlas]
    while levels[-1].size[0] > 1:
        w, h = levels[-1].size
        levels.append(levels[-1].resize((max(1, w // 2), max(1, h // 2)), Image.BOX))
    # Pdx DDS layout is magic-shifted standard DDS_HEADER:
    # dwSize@4, dwFlags@8, dwHeight@12, dwWidth@16,
    # dwPitchOrLinearSize@20, dwDepth@24, dwMipMapCount@28.
    struct.pack_into("<I", hdr, 12, ATLAS)
    struct.pack_into("<I", hdr, 16, ATLAS)
    struct.pack_into("<I", hdr, 20, ATLAS * ATLAS * 4)
    struct.pack_into("<I", hdr, 28, len(levels))
    with open(os.path.join(outdir, "Mapfont.dds"), "wb") as f:
        f.write(bytes(hdr))
        for lv in levels:
            r, g, b, a = lv.convert("RGBA").split()
            f.write(Image.merge("RGBA", (b, g, r, a)).tobytes())
    lines = [
        'info face="Trajan Pro" size=100 bold=1 italic=0 charset="ANSI" stretchH=100 smooth=1 aa=1 padding=8,8,8,8 spacing=1,1',
        f"common lineHeight=100 base=78 scaleW={ATLAS} scaleH={ATLAS} pages=1",
    ]
    for cid in sorted(entries):
        e = entries[cid]
        lines.append(f"char id={cid} x={e['x']} y={e['y']} width={e['width']} height={e['height']} "
                     f"xoffset={e['xoffset']} yoffset={e['yoffset']} xadvance={e['xadvance']} page=0")
    lines.extend(kern)
    open(os.path.join(outdir, "Mapfont.fnt"), "w").write("\n".join(lines) + "\n")
    print(f"wrote {outdir}/Mapfont.{{dds,fnt}}: {len(entries)} chars, {len(levels)} mips")
    prev = Image.new("RGBA", (640, 160), (40, 40, 40, 255))
    px = 0
    for cid in (65, 97, 103, 109, 121):
        e = entries[cid]
        crop = atlas.crop((e["x"], e["y"], e["x"] + e["width"], e["y"] + e["height"]))
        prev.alpha_composite(crop, (px, 20)); px += e["width"] + 12
    import tempfile
    prev.convert("RGB").save(os.path.join(tempfile.gettempdir(), "mapfont_preview.png"))
    print("preview saved")

if __name__ == "__main__":
    main()
