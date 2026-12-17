#!/usr/bin/env python3
"""Generate interface/frontend.gui for the Country Select UI mod.

Copies vanilla EU4 frontend.gui and makes one minimal change: the
selected-nation name boxes (singleplayer + no-player panes) wrap
onto up to three lines instead of clipping long dynamic names:
position x=5, maxWidth 160 -> 190, maxHeight 24 -> 66, and
fixedsize removed (no-player pane). Nothing else changes.
Idempotent: always transforms the pristine game file.
"""
import os, re

GAME = "/home/rick/Paradox/Games/Europa Universalis IV"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

src = open(os.path.join(GAME, "interface", "frontend.gui"), encoding="latin-1").read()

def find_block(text, name):
    m = re.search(rf'name\s*=\s*"?{re.escape(name)}"?', text)
    if not m: raise SystemExit(f"window {name} not found")
    start = text.rfind("windowType", 0, m.start())
    i = text.find("{", start)
    depth = 0; j = i
    while j < len(text):
        if text[j] == "{": depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0: return start, j + 1
        j += 1
    raise SystemExit(f"unterminated block {name}")

def fix_name_box(block):
    # locate the selected_nation_label element block
    m = re.search(r'name\s*=\s*"?selected_nation_label"?', block)
    if not m: raise SystemExit("selected_nation_label not found")
    estart = block.rfind("instantTextBoxType", 0, m.start())
    i = block.find("{", estart)
    depth = 0; j = i
    while j < len(block):
        if block[j] == "{": depth += 1
        elif block[j] == "}":
            depth -= 1
            if depth == 0: break
        j += 1
    chunk = block[estart:j+1]
    chunk = re.sub(r"position\s*=\s*\{\s*x\s*=\s*-?\d+\s*y\s*=\s*-?\d+\s*\}",
                   "position = { x = 5 y = 130 }", chunk, count=1)
    chunk = re.sub(r"maxWidth\s*=\s*\d+", "maxWidth = 190", chunk, count=1)
    chunk = re.sub(r"maxHeight\s*=\s*\d+", "maxHeight = 66", chunk, count=1)
    chunk = re.sub(r"\n[^\n]*fixedsize\s*=\s*yes[^\n]*(?=\n)", "", chunk, count=1)
    return block[:estart] + chunk + block[j+1:]

for wname in ("no_player", "singleplayer"):
    s, e = find_block(src, wname)
    src = src[:s] + fix_name_box(src[s:e]) + src[e:]
    print(wname, "name box updated")

outdir = os.path.join(HERE, "interface")
os.makedirs(outdir, exist_ok=True)
open(os.path.join(outdir, "frontend.gui"), "w", encoding="latin-1").write(src)
print("wrote", os.path.join(outdir, "frontend.gui"))
