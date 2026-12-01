#!/usr/bin/env python3
"""build_ovs_flag.py - OVS (Oversticht) plain-field flag.

Source: https://wappenwiki.org/images/2/2e/Overijssel.svg (kept locally as
svg-sources/OVS_Overijssel_wappenwiki.svg). Blazon: or, a lion rampant
gules, armed and langued azure, over a fesse wavy azure. The arms of modern
Overijssel are the historic Oversticht arms: the Utrecht lion crossed by the
blue wavy IJssel.

The mod style is plain field + charge: no shield shape. This SVG separates
the pieces cleanly:

  root[0] = Or field polygon + Azure fesse wavy path (both with strokes)
  root[1] = the lion: 148 paths/groups, red and azure, black outlines kept
  root[2] = the shield border polygon (dropped)

The builder renders only the fesse path and the lion group, so every black
outline on the charges survives. The Or field and the shield border do not.
The fesse is stretched to the full 256 px width so the waves run off both
edges of the square; the lion is scaled within 236x230 px and stays centred,
sitting on top of the fesse as in the source painting order.

Output: byte-exact EU4 TGA v2 flag (256x256, type 2, 24-bit, 196652 bytes,
TRUEVISION footer identical to the existing mod flags). Installs as
gfx/flags/OVS.tga.

Usage:
  python3 tools/flags-research/build_ovs_flag.py
"""

import argparse
import io
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

VENV = os.path.expanduser("~/.local/share/svg2flag/venv")

MOD_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SOURCE = os.path.join(MOD_ROOT, "tools", "flags-research", "svg-sources",
                      "OVS_Overijssel_wappenwiki.svg")
DEFAULT_OUT = os.path.join(MOD_ROOT, "gfx", "flags", "OVS.tga")

OR = (242, 188, 81)       # mod palette = Or (field)
GULES = (188, 46, 46)
AZURE = (13, 103, 147)
SS = 6                    # supersample: 1536 px render for a 256 px flag
CHARGE_W = 236            # horizontal cap for the lion
CHARGE_H = 230            # mod-standard vertical cap (0.9 of the canvas)
Y_BIAS = 8                # mod position: 8 px below geometric centre


def ensure_deps():
    try:
        import cairosvg  # noqa: F401
        import PIL  # noqa: F401
        return
    except ImportError:
        pass
    if not os.path.exists(os.path.join(VENV, "bin", "python")):
        print("bootstrapping venv at", VENV, file=sys.stderr)
        subprocess.run([sys.executable, "-m", "venv", VENV], check=True)
        subprocess.run(
            [os.path.join(VENV, "bin", "pip"), "install", "-q", "cairosvg", "pillow"],
            check=True,
        )
    os.execv(os.path.join(VENV, "bin", "python"), [VENV + "/bin/python", __file__] + sys.argv[1:])


ensure_deps()

import cairosvg  # noqa: E402
from PIL import Image  # noqa: E402


def local(tag):
    return tag.split("}")[-1]


def tga_check(path):
    data = open(path, "rb").read()
    ref = open(os.path.join(MOD_ROOT, "gfx", "flags", "LGN.tga"), "rb").read()
    size = len(data)
    img_type = data[2]
    depth = data[16]
    footer_ok = size == 196652 and img_type == 2 and depth == 24 and data[-26:] == ref[-26:]
    return size, img_type, depth, footer_ok


def main():
    p = argparse.ArgumentParser(description="OVS (Oversticht) plain-field flag")
    p.add_argument("-o", "--out", default=DEFAULT_OUT, help="output TGA path")
    p.add_argument("--source", default=SOURCE, help="source SVG path")
    args = p.parse_args()

    svg = open(args.source, "rb").read().decode("utf-8", errors="replace")
    root = ET.fromstring(svg)
    vx, vy, vw, vh = [float(x) for x in root.attrib["viewBox"].split()]

    children = list(root)
    groups = [c for c in children if local(c.tag) == "g"]
    assert len(groups) == 2, f"expected 2 top-level groups, found {len(groups)}"
    field_parts = list(groups[0])
    assert len(field_parts) == 2, "first group must hold the Or field and the fesse"
    field, fesse = field_parts
    assert "f2bc51" in field.attrib.get("style", ""), "field polygon must be Or"
    assert "0d6793" in fesse.attrib.get("style", ""), "fesse path must be Azure"
    assert "stroke" in fesse.attrib.get("style", ""), "fesse must keep its black outline"

    lion = ET.Element("g")
    for part in groups[1]:
        lion.append(part)
    assert len(list(lion)) > 100, "lion group looks incomplete"
    border = [c for c in children if local(c.tag) == "polygon"]
    assert len(border) == 1 and "stroke" in border[0].attrib.get("style", ""), \
        "expected the separate shield-border polygon"

    ET.register_namespace("", "http://www.w3.org/2000/svg")

    def render(el):
        w = round(vw * SS)
        h = round(vh * SS)
        inner = ET.tostring(el, encoding="unicode")
        doc = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="%s %s %s %s" '
               'width="%d" height="%d">%s</svg>') % (vx, vy, vw, vh, w, h, inner)
        png = cairosvg.svg2png(bytestring=doc.encode(), output_width=w, output_height=h)
        return Image.open(io.BytesIO(png)).convert("RGBA")

    wave = render(fesse)
    cat = render(lion)
    wave_bb = wave.getchannel("A").getbbox()
    lion_bb = cat.getchannel("A").getbbox()
    if wave_bb is None or lion_bb is None:
        sys.exit("charge render is empty - check the SVG structure")

    # The fesse's own left and right black strokes are part of the shield edge
    # in the source. Crop to the Azure fill so blue, not an outline, lands on
    # the canvas edges; the top and bottom wavy strokes are kept.
    wp = wave.load()
    xmin = xmax = None
    for yy in range(wave_bb[1], wave_bb[3]):
        row_min = row_max = None
        for xx in range(wave_bb[0], wave_bb[2]):
            r, g, b, a = wp[xx, yy]
            if (a > 100 and abs(r - AZURE[0]) < 40
                    and abs(g - AZURE[1]) < 40 and abs(b - AZURE[2]) < 40):
                if row_min is None:
                    row_min = xx
                row_max = xx
        if row_min is not None:
            xmin = row_min if xmin is None else min(xmin, row_min)
            xmax = row_max if xmax is None else max(xmax, row_max)
    if xmin is None:
        sys.exit("no Azure fill found in the fesse")
    wave_bb = (xmin, wave_bb[1], xmax + 1, wave_bb[3])
    print(f"fesse bbox: {wave_bb}")
    print(f"lion bbox:  {lion_bb}")

    C = 256 * SS
    scale = min(CHARGE_W * SS / (lion_bb[2] - lion_bb[0]),
                CHARGE_H * SS / (lion_bb[3] - lion_bb[1]))
    lw = round((lion_bb[2] - lion_bb[0]) * scale)
    lh = round((lion_bb[3] - lion_bb[1]) * scale)
    lion_c = cat.crop(lion_bb).resize((lw, lh), Image.LANCZOS)
    lx = (C - lw) // 2
    ly = (C - lh) // 2 + Y_BIAS * SS

    # The fesse keeps the lion's vertical scale (so the two stay aligned) but
    # is stretched across the whole canvas to reach both edges.
    wh = round((wave_bb[3] - wave_bb[1]) * scale)
    wy = round(ly + (wave_bb[1] - lion_bb[1]) * scale)
    wave_c = wave.crop(wave_bb).resize((C, wh), Image.LANCZOS)

    comp = Image.new("RGB", (C, C), OR)
    comp.paste(wave_c.convert("RGB"), (0, wy), wave_c.getchannel("A"))
    comp.paste(lion_c.convert("RGB"), (lx, ly), lion_c.getchannel("A"))
    flag = comp.resize((256, 256), Image.LANCZOS)
    flag.save(args.out)

    size, img_type, depth, ok = tga_check(args.out)
    print(f"saved {args.out}")
    print(f"  {size} bytes, type {img_type}, {depth}-bit, footer matches LGN: {ok}")
    if not ok:
        sys.exit("TGA header check FAILED - expected 196652 bytes, type 2, 24-bit, LGN footer")

    fp = flag.load()
    gules = sum(1 for yy in range(256) for xx in range(256)
                if abs(fp[xx, yy][0] - GULES[0]) < 8
                and abs(fp[xx, yy][1] - GULES[1]) < 8
                and abs(fp[xx, yy][2] - GULES[2]) < 8)
    azure = sum(1 for yy in range(256) for xx in range(256)
                if abs(fp[xx, yy][0] - AZURE[0]) < 8
                and abs(fp[xx, yy][1] - AZURE[1]) < 8
                and abs(fp[xx, yy][2] - AZURE[2]) < 8)
    print(f"  palette: gules {gules}px, azure {azure}px, or {65536 - gules - azure}px")


if __name__ == "__main__":
    main()
