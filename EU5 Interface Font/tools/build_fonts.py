#!/usr/bin/env python3
"""Draw EU4's interface fonts in Noto Serif, the font of EU5's interface.

Every font keeps EU4's characters, line height, baseline, colour and shadow. Its
size is the largest one whose text is at most 4% wider than EU4's, measured on the
game's English text, because EU4's text boxes have a fixed size.

Needs pillow with raqm, and numpy. EU4_GAME and EU5_GAME name the game folders.
"""
import os
import re
import struct
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageFont

EU4 = Path(os.environ["EU4_GAME"])
NOTO = Path(os.environ["EU5_GAME"]) / "loading_screen/fonts/NotoSerif"
OUT = Path(__file__).resolve().parents[1] / "gfx/fonts"
MEDIUM, SEMIBOLD = "NotoSerif_SemiCondensed-Medium.ttf", "NotoSerif_SemiCondensed-SemiBold.ttf"
WHITE, GREY, BLACK = 255, 173, 0
# EU4's font: weight, colour, shadow
FONTS = {
    "vic_18": (MEDIUM, WHITE, False), "vic_18_grey": (MEDIUM, GREY, False), "vic_18s": (MEDIUM, WHITE, True),
    "vic_22": (MEDIUM, WHITE, False), "vic_22_bl": (MEDIUM, BLACK, False), "vic_22s": (MEDIUM, WHITE, True),
    "vic_29": (MEDIUM, WHITE, False), "vic_29s": (MEDIUM, WHITE, True),
    "vic_36": (MEDIUM, WHITE, False), "vic_36s": (MEDIUM, WHITE, True),
    "standard": (MEDIUM, WHITE, False), "standard_18": (MEDIUM, WHITE, False), "standard_22": (MEDIUM, WHITE, False),
    "garamond_14": (MEDIUM, WHITE, False), "garamond_14_bold": (MEDIUM, WHITE, False),
    "garamond_16": (MEDIUM, WHITE, False), "garamond_16_bold": (SEMIBOLD, WHITE, False),
    "garamond_24": (SEMIBOLD, WHITE, False),
}
SHADOW_PAD = 3
WIDEST = 1.04


def read_fnt(path):
    chars, kerning, common = {}, {}, {}
    for line in open(path, errors="ignore"):
        d = {k: int(v) for k, v in re.findall(r"(\w+)=(-?\d+)\b", line)}
        if line.startswith("char "):
            chars[d["id"]] = d
        elif line.startswith("kerning "):
            kerning[d["first"], d["second"]] = d["amount"]
        elif line.startswith("common "):
            common = d
    return common, chars, kerning


def game_text():
    """How often each character and each pair of characters occurs, by EU4's one-byte ids."""
    single, pairs = Counter(), Counter()
    for name in ("text", "eu4", "tooltips", "diplomacy"):
        for path in sorted((EU4 / "localisation").glob(f"{name}*_l_english.yml")):
            for text in re.findall(r'"(.*)"', path.read_text("utf-8-sig", errors="ignore")):
                text = re.sub(r"§.|£\w+£?|\$\w+\$|\[.*?\]|\\n", "", text).encode("cp1252", "ignore")
                single.update(text)
                pairs.update(zip(text, text[1:]))
    return single, pairs


def text_width(advances, kerning, text):
    single, pairs = text
    return (sum(n * advances[c] for c, n in single.items() if c in advances)
            + sum(n * kerning.get(p, 0) for p, n in pairs.items()))


class Face:
    def __init__(self, file, size, ids, space):
        self.font = ImageFont.truetype(str(NOTO / file), size, layout_engine=ImageFont.Layout.BASIC)
        self.char = {i: bytes([i]).decode("cp1252") for i in ids}
        self.advances = {i: round(self.font.getlength(c)) for i, c in self.char.items()}
        self.advances[32] = max(self.advances[32], space)
        self.kerning = {p: round(k * size) for p, k in kerning_pairs(file, tuple(sorted(ids))).items() if round(k * size)}

    def glyph(self, i):
        """The letter's coverage, and where it sits against the pen and the baseline."""
        x0, y0, x1, y1 = self.font.getbbox(self.char[i], anchor="ls")
        if x1 <= x0 or y1 <= y0 or i in (32, 160):
            return None
        mask, (dx, dy) = self.font.getmask2(self.char[i], "L", anchor="ls")
        if 0 in mask.size:
            return None
        return np.array(mask, dtype=np.uint8).reshape(mask.size[1], mask.size[0]), dx, dy


_kerning = {}


def kerning_pairs(file, ids):
    """Noto Serif's own kerning, as a part of the font size."""
    if (file, ids) not in _kerning:
        font = ImageFont.truetype(str(NOTO / file), 1000, layout_engine=ImageFont.Layout.RAQM)
        letters = {i: bytes([i]).decode("cp1252") for i in ids if chr(i).isalnum() or i in b" .,:;'\"-()" or i in (145, 146, 147, 148)}
        off = ["-liga", "-clig"]
        alone = {i: font.getlength(c, features=off) for i, c in letters.items()}
        _kerning[file, ids] = {(a, b): (font.getlength(ca + cb, features=off) - alone[a] - alone[b]) / 1000
                               for a, ca in letters.items() for b, cb in letters.items()}
    return _kerning[file, ids]


def paint(coverage, colour, shadow):
    """Coverage -> RGBA. The shadow is soft, black, and one pixel to the lower right."""
    if not shadow:
        return np.dstack([np.full(coverage.shape + (3,), colour, np.uint8), coverage])
    a = np.pad(coverage, SHADOW_PAD).astype(float) / 255
    blurred = Image.fromarray((np.roll(a, (1, 1), (0, 1)) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.9))
    s = np.clip(np.array(blurred) / 255 * 1.3, 0, 0.85)
    alpha = a + s * (1 - a)
    grey = np.where(alpha > 0, colour * a / np.maximum(alpha, 1e-6), 0)
    return np.dstack([grey, grey, grey, alpha * 255]).round().astype(np.uint8)


def pack(cells, width, height):
    """Rows of letters, tallest first; None if they don't fit."""
    x = y = row = 1
    spots = {}
    for i, cell in sorted(cells.items(), key=lambda kv: (-kv[1].shape[0], kv[0])):
        h, w = cell.shape[:2]
        if x + w + 1 > width:
            x, y, row = 1, y + row + 1, 0
        row = max(row, h)
        if y + h + 1 > height:
            return None
        spots[i] = (x, y)
        x += w + 1
    return spots


def save_dds(image, path):
    w, h = image.size
    header = struct.pack("<4s7I44x", b"DDS ", 124, 0x1007, h, w, w * 4, 0, 0)
    header += struct.pack("<8I", 32, 0x41, 0, 32, 0xFF0000, 0xFF00, 0xFF, 0xFF000000) + struct.pack("<5I", 0x1000, 0, 0, 0, 0)
    path.write_bytes(header + np.array(image)[..., [2, 1, 0, 3]].tobytes())


def build(name, text):
    file, colour, shadow = FONTS[name]
    common, old, old_kerning = read_fnt(EU4 / f"gfx/fonts/{name}.fnt")
    old_width = text_width({i: c["xadvance"] for i, c in old.items()}, old_kerning, text)
    size = next(s for s in range(common["lineHeight"], 6, -1)
                if text_width((f := Face(file, s, old, old[32]["xadvance"])).advances, f.kerning, text) <= WIDEST * old_width)
    face = Face(file, size, old, old[32]["xadvance"])
    base, pad = common["base"], SHADOW_PAD if shadow else 0
    cells, place = {}, {}
    for i in old:
        if glyph := face.glyph(i):
            coverage, dx, dy = glyph
            cells[i], place[i] = paint(coverage, colour, shadow), (dx - pad, base + dy - pad)
    for width, height in ((256, 256), (512, 256), (512, 512)):
        if spots := pack(cells, width, height):
            break
    atlas = np.zeros((height, width, 4), np.uint8)
    atlas[..., :3] = 0 if shadow else colour
    lines = [f'info face="Noto Serif SemiCondensed" size={common["lineHeight"]} bold={int(file == SEMIBOLD)} italic=0 '
             'charset="ANSI" stretchH=100 smooth=1 aa=4 padding=0,0,0,0 spacing=1,1',
             f'common lineHeight={common["lineHeight"]} base={base} scaleW={width} scaleH={height} pages=1']
    for i in sorted(old):
        x = y = w = h = xo = 0
        yo = common["lineHeight"]
        if i in cells:
            (x, y), (h, w), (xo, yo) = spots[i], cells[i].shape[:2], place[i]
            atlas[y:y + h, x:x + w] = cells[i]
        lines.append(f"char id={i:<4} x={x:<5} y={y:<5} width={w or 1:<5} height={h:<5} xoffset={xo:<5} "
                     f"yoffset={yo:<5} xadvance={face.advances[i]:<5} page=0  ")
    lines.append(f"kernings count={len(face.kerning)}")
    lines += [f"kerning first={a} second={b} amount={k}  " for (a, b), k in sorted(face.kerning.items())]
    (OUT / f"{name}.fnt").write_bytes(("\n".join(lines) + "\n").encode("ascii"))
    image = Image.fromarray(atlas, "RGBA")
    if (EU4 / f"gfx/fonts/{name}.tga").exists():
        image.save(OUT / f"{name}.tga")
    if (EU4 / f"gfx/fonts/{name}.dds").exists():
        save_dds(image, OUT / f"{name}.dds")
    ratio = text_width(face.advances, face.kerning, text) / old_width
    return f"{name:17} {file[24:-4]:8} {size:2} px, {ratio:4.0%} of EU4's width, {width}x{height}, {len(face.kerning)} kerning pairs"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    text = game_text()
    print(f"{sum(text[0].values()):,} characters of game text")
    for name in FONTS:
        print(build(name, text))
