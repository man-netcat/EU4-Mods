#!/usr/bin/env python3
"""WYSIWYG layout editor for EU4 .gui files.

Loads a .gui file, renders the selected top-level window with real
sprites (frame cropping, alpha masks, masked-flag compositing) and
real bitmap-font text (.fnt glyph atlases), so the canvas matches
the in-game look closely. Drag to move, drag the bottom-right handle
to resize, arrow keys nudge (Shift = 10px), properties panel edits
position/size/maxWidth/font/text. Overlaps outlined in red.
Save patches only edited value spans back into the original text
(.bak written first); everything else stays byte-identical.

Run: python3 tools/gui_editor.py [file.gui]
Default file: mod interface/countrydiplomacyview.gui.
Flag sprites use the country tag in the header field (default HAB).
"""
import os, re, sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modpaths

GAME = modpaths.eu4_game()
DEFAULT_FILE = os.path.join(HERE, "interface", "countrydiplomacyview.gui")

WIDGET_TYPES = ("instantTextBoxType", "guiButtonType", "iconType", "shieldtype", "checkboxType")
WINDOW_TYPES = ("windowType", "eu3dialogtype")
MUTEX_NAMES = {"leader", "no_peace", "no_demand", "no_full_ally",
               "can_unlock", "cannot_unlock", "icon", "can_unlock_icon"}
BG_RE = re.compile(r"background|banner|_bg|shieldtype|topgold|domesticpanel", re.I)

# ---------------- parser (span-preserving) ----------------

class Tok:
    __slots__ = ("text", "start", "end", "kind")
    def __init__(self, text, start, end, kind):
        self.text, self.start, self.end, self.kind = text, start, end, kind

def tokenize(text):
    out = []
    for m in re.finditer(r'"(?:[^"\\]|\\.)*"|[{}=]|[^\s{}"=]+', text):
        t = m.group(0)
        out.append(Tok(t, m.start(), m.end(), "str" if t.startswith('"') else "sym" if t in "{}=" else "word"))
    return out

class Node:
    __slots__ = ("type", "props", "children")
    def __init__(self, type_):
        self.type = type_
        self.props = {}
        self.children = []
    def get(self, key, default=None):
        v = self.props.get(key)
        return v[0] if v else default
    def get_node(self, key):
        v = self.props.get(key)
        return v[0] if v and isinstance(v[0], Node) else None

def parse_gui(text):
    toks = tokenize(text)
    pos = [0]
    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None
    def parse_items(node):
        while pos[0] < len(toks):
            t = toks[pos[0]]
            if t.text == "}":
                pos[0] += 1
                return
            key_tok = t
            pos[0] += 1
            nxt = peek()
            if nxt and nxt.text == "=":
                pos[0] += 1
                v = peek()
                if v and v.text == "{":
                    pos[0] += 1
                    child = Node(key_tok.text.strip('"'))
                    parse_items(child)
                    node.props[key_tok.text.strip('"')] = (child, None)
                    node.children.append(child)
                elif v:
                    node.props[key_tok.text.strip('"')] = (v.text.strip('"'), v)
                    pos[0] += 1
            elif nxt and nxt.text == "{":
                pos[0] += 1
                child = Node(key_tok.text.strip('"'))
                parse_items(child)
                node.props[key_tok.text.strip('"')] = (child, None)
                node.children.append(child)
    root = Node("root")
    parse_items(root)
    return root

def num_prop(node, key):
    try:
        return int(node.get(key))
    except Exception:
        return 0

def _variant_prop(node, key):
    p = node.get_node(key)
    if p is not None:
        return p
    for c in node.children:
        if c.type == "if_resolution":
            q = c.get_node(key)
            if q is not None:
                return q
    return None

def _variant_node(node, key, variant=None):
    """Property sub-node for a key honouring if_resolution variants.

    variant None: base property, else first variant defining it.
    variant >=0: the n-th if_resolution child defining the key,
    falling back to base/first when absent.
    """
    base = node.get_node(key)
    vars_ = [c.get_node(key) for c in node.children
             if c.type == "if_resolution" and c.get_node(key) is not None]
    if variant is not None and 0 <= variant < len(vars_):
        return vars_[variant]
    if base is not None:
        return base
    return vars_[0] if vars_ else None

def pos_of(node, variant=None):
    p = _variant_node(node, "position", variant)
    return (num_prop(p, "x"), num_prop(p, "y")) if p else (0, 0)

def size_of(node, variant=None):
    p = _variant_node(node, "size", variant)
    return (num_prop(p, "x"), num_prop(p, "y")) if p else (0, 0)

def pos_tok(node, axis, variant=None):
    p = _variant_node(node, "position", variant)
    if p is None:
        return None
    v = p.props.get(axis)
    return v[1] if v else None

def size_tok(node, axis, variant=None):
    p = _variant_node(node, "size", variant)
    if p is None:
        return None
    v = p.props.get(axis)
    return v[1] if v else None


def prop_tok(node, key):
    v = node.props.get(key)
    return v[1] if v else None

def node_close_pos(node, text):
    """Byte offset just before the closing brace of a block whose type
    token span we know is unavailable; fall back: append at end of the
    last property token + 1. Used only for size insertion."""
    return None

# ---------------- textures / sprites ----------------
from PIL import Image, ImageDraw, ImageTk

_tex_cache = {}

def load_tex(relpath):
    if not relpath:
        return None
    relpath = relpath.replace("\\", "/").lstrip("/")
    if relpath in _tex_cache:
        return _tex_cache[relpath]
    im = None
    for base in (GAME, HERE):
        p = os.path.join(base, relpath)
        cands = [p]
        root, ext = os.path.splitext(p)
        for alt in (".dds", ".tga"):
            if ext.lower() != alt:
                cands.append(root + alt)
        for cand in cands:
            if os.path.exists(cand):
                try:
                    im = Image.open(cand).convert("RGBA")
                except Exception:
                    im = None
                break
        if im is not None:
            break
    _tex_cache[relpath] = im
    return im

class SpriteDef:
    __slots__ = ("tex1", "tex2", "tex3", "alpha", "noframes", "frames_per_row", "effect", "size")
    def __init__(self, node):
        def g(key):
            v = node.get(key)
            return v if isinstance(v, str) else None
        self.tex1 = g("texturefile1") or g("texturefile") or g("textureFile1") or g("textureFile")
        self.tex2 = g("texturefile2") or g("textureFile2")
        self.tex3 = g("texturefile3") or g("textureFile3")
        self.alpha = g("alphamaskfile") or g("alphaMaskFile")
        try:
            self.noframes = int(node.get("noOfFrames") or 1)
        except Exception:
            self.noframes = 1
        try:
            self.frames_per_row = int(node.get("framesPerRow")) if node.get("framesPerRow") else None
        except Exception:
            self.frames_per_row = None
        self.effect = g("effectfile") or g("effectFile") or ""
        sz = node.get_node("size")
        self.size = (num_prop(sz, "x"), num_prop(sz, "y")) if sz is not None else None

def load_sprite_defs():
    defs = {}
    blocktypes = ("spriteType", "maskedShieldType", "textSpriteType",
                  "progressbartype", "corneredTileSpriteType")
    paths = [os.path.join(GAME, "interface", f) for f in os.listdir(os.path.join(GAME, "interface")) if f.endswith(".gfx")] + \
            [os.path.join(HERE, "interface", f) for f in os.listdir(os.path.join(HERE, "interface")) if f.endswith(".gfx")]
    for gpath in paths:
        try:
            tree = parse_gui(open(gpath, encoding="utf-8", errors="ignore").read())
        except Exception:
            continue
        stack = [tree]
        while stack:
            n = stack.pop()
            if n.type in blocktypes:
                nm = n.get("name")
                if nm:
                    defs[nm] = SpriteDef(n)
            stack.extend(n.children)
    return defs

SPRITES = {}

def frame_dims(sd):
    if getattr(sd, "size", None):
        return (sd.size[0], sd.size[1], 1)
    im = load_tex(sd.tex1) if sd.tex1 else None
    if im is None:
        return None
    w, h = im.size
    if "maskedflag" in (sd.effect or ""):
        return (w, h, 1)
    if sd.noframes > 1:
        if sd.frames_per_row:
            cols = sd.frames_per_row
            rows = (sd.noframes + cols - 1) // cols
            return (w // cols, h // rows, cols)
        return (w // sd.noframes, h, sd.noframes)
    return (w, h, 1)

def crop_frame(im, sd, frame):
    fd = frame_dims(sd)
    if fd is None:
        return im
    fw, fh, cols = fd
    fx = (frame % cols) * fw
    fy = (frame // cols) * fh
    return im.crop((fx, fy, fx + fw, fy + fh))

def render_sprite(name, req_w, req_h, frame=0, country_tag="HAB"):
    sd = SPRITES.get(name)
    if sd is None:
        return None
    try:
        if sd.effect and "maskedflag" in sd.effect and sd.tex1 and sd.tex2:
            # maskedflag.shader: flag sampled into the mask bbox region,
            # alpha = mask alpha, frame texture composited over. Point
            # filtering in-engine -> NEAREST resampling here. (Symbol
            # overlay layer omitted: frame index is country-state
            # dependent in-engine; blank for plain countries.)
            flag = load_tex(f"gfx/flags/{country_tag}.tga") or load_tex(f"gfx/flags/{country_tag}.dds")
            frame_im = load_tex(sd.tex1)
            mask = load_tex(sd.tex2)
            if flag is None or frame_im is None:
                return None
            fw, fh = frame_im.size
            out = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
            if mask is not None:
                ma = mask.split()[-1]
                bbox = ma.getbbox()
            else:
                bbox = (0, 0, fw, fh)
            if bbox:
                mx0, my0, mx1, my1 = bbox
                # mask texture is drawn over the full frame in-engine;
                # its bbox maps proportionally into frame space
                fx0 = mx0 * fw // mask.size[0] if mask else 0
                fy0 = my0 * fh // mask.size[1] if mask else 0
                fx1 = max(mx1 * fw // mask.size[0] if mask else fw, fx0 + 1)
                fy1 = max(my1 * fh // mask.size[1] if mask else fh, fy0 + 1)
                f = flag.resize((fx1 - fx0, fy1 - fy0), Image.NEAREST).convert("RGBA")
                mroi = ma.crop((mx0, my0, mx1, my1)).resize((fx1 - fx0, fy1 - fy0), Image.NEAREST)
                f.putalpha(mroi)
                out.alpha_composite(f, (fx0, fy0))
            out.alpha_composite(frame_im.convert("RGBA"))
            im = out
        elif sd.tex1:
            im = load_tex(sd.tex1)
            if im is None:
                return None
            im = crop_frame(im.copy(), sd, frame)
            if sd.tex2 and "progress" in (sd.effect or ""):
                fill = load_tex(sd.tex2)
                if fill is not None:
                    fill = fill.resize(im.size, Image.NEAREST).convert("RGBA")
                    out = im.convert("RGBA").copy()
                    out.alpha_composite(fill)
                    im = out
        else:
            return None
        if sd.alpha:
            am = load_tex(sd.alpha)
            if am is not None:
                am = am.resize(im.size, Image.NEAREST).split()[-1]
                a = im.split()[-1]
                im.putalpha(Image.composite(a, a, am))
        if (req_w, req_h) != im.size:
            im = im.resize((max(req_w, 1), max(req_h, 1)), Image.NEAREST)
        return ImageTk.PhotoImage(im)
    except Exception:
        return None

# ---------------- bitmap fonts ----------------
_font_cache = {}

def load_font(font):
    if font in _font_cache:
        return _font_cache[font]
    glyphs, kern, lh = {}, {}, 18
    base = os.path.join(GAME, "gfx/fonts")
    atlas = None
    fnt = os.path.join(base, font + ".fnt")
    try:
        for ln in open(fnt, encoding="utf-8", errors="ignore"):
            if ln.startswith("char "):
                m = dict(re.findall(r"(\w+)=(-?\d+)", ln))
                if "id" in m:
                    glyphs[int(m["id"])] = {k: int(v) for k, v in m.items()}
            elif ln.startswith("kerning "):
                m = dict(re.findall(r"(\w+)=(-?\d+)", ln))
                if "first" in m and "second" in m:
                    kern[(int(m["first"]), int(m["second"]))] = int(m.get("amount", 0))
            elif ln.startswith("common "):
                m = dict(re.findall(r"(\w+)=(-?\d+)", ln))
                if "lineHeight" in m:
                    lh = int(m["lineHeight"])
        for ext in (".tga", ".dds"):
            p = os.path.join(base, font + ext)
            if os.path.exists(p):
                atlas = Image.open(p).convert("RGBA")
                break
    except Exception:
        atlas = None
    _font_cache[font] = (glyphs, kern, lh, atlas)
    return _font_cache[font]

def draw_text(draw_img, font, text, x0, y0, max_w, max_h, fixed=True, align="left", scrollable=False, trunc=False):
    glyphs, kern, lh, atlas = load_font(font)
    if atlas is None:
        return
    lines = text.split("\n")
    out_lines = []
    for raw in lines:
        if scrollable:
            # scrollable boxes (Description etc.) word-wrap at maxWidth
            cur = ""
            for wd in raw.split(" "):
                t = (cur + " " + wd).strip()
                if cur and text_adv(font, t) > max_w:
                    out_lines.append(cur)
                    cur = wd
                else:
                    cur = t
            out_lines.append(cur)
        elif fixed:
            if trunc and max_w and text_adv(font, raw) > max_w:
                # clip + ellipsis: longest prefix fitting max_w - "..." width
                ell = text_adv(font, "...")
                cut = ""
                for ch in raw:
                    if text_adv(font, cut + ch) + ell > max_w:
                        break
                    cut += ch
                out_lines.append(cut.rstrip() + "...")
            else:
                out_lines.append(raw)
        else:
            # unfixed single-line: glyphs overflow the box (engine behaviour)
            out_lines.append(raw)
    y = y0
    for line in out_lines:
        if max_h and y + lh > y0 + max_h:
            break
        lw = text_adv(font, line)
        lx = x0
        if align == "center" and max_w:
            lx = x0 + max(0, (max_w - lw) // 2)
        elif align == "right" and max_w:
            lx = x0 + max(0, max_w - lw)
        cy = lx
        prev = None
        for ch in line:
            g = glyphs.get(ord(ch))
            if g is None:
                continue
            if prev is not None:
                cy += kern.get((prev, ord(ch)), 0)
            if fixed and max_w and cy > x0 + max_w:
                break
            gx = cy + g.get("xoffset", 0)
            gy = y + g.get("yoffset", 0)
            if g.get("width", 0) > 0 and g.get("height", 0) > 0:
                crop = atlas.crop((g["x"], g["y"], g["x"] + g["width"], g["y"] + g["height"]))
                draw_img.paste(crop, (int(gx), int(gy)), crop)
            cy += g.get("xadvance", 0)
            prev = ord(ch)
        y += lh

def text_adv(font, s):
    glyphs, kern, _lh, _a = load_font(font)
    w = 0
    prev = None
    for ch in s:
        g = glyphs.get(ord(ch))
        if prev is not None:
            w += kern.get((prev, ord(ch)), 0)
        w += g.get("xadvance", 4) if g else 4
        prev = ord(ch)
    return w

_loc_cache = None

def localize(text):
    """Resolve a loc key to English text if present (placeholder keys)."""
    global _loc_cache
    if _loc_cache is None:
        _loc_cache = {}
        for p in glob.glob(f"{GAME}/localisation/*_l_english.yml") + glob.glob(f"{HERE}/localisation/*_l_english.yml"):
            try:
                for ln in open(p, encoding="utf-8", errors="ignore"):
                    m = re.match(r'\s*([A-Za-z0-9_]+):\d*\s+"((?:[^"\\]|\\.)*)"', ln)
                    if m:
                        _loc_cache.setdefault(m.group(1), m.group(2))
            except Exception:
                continue
    return _loc_cache.get(text, text)

import glob as _glob
glob = _glob

# ---------------- editor app ----------------

class Editor:
    def __init__(self, root, path):
        self.root = root
        self.path = path
        self.text = open(path, encoding="utf-8", errors="ignore").read()
        self.tree = parse_gui(self.text)
        self.edits = {}
        self.windows = []
        self.collect_windows(self.tree)
        self.sel_window = None
        self.sel_node = None
        self.node_abs = {}
        self.node_parent = {}
        self.zoom = 1.0
        self.country = "HAB"
        self.sample_text = ""
        self._img_cache = {}

        top = tk.Frame(root)
        top.pack(fill="x")
        tk.Button(top, text="Open...", command=self.open_file).pack(side="left")
        tk.Button(top, text="Save", command=self.save).pack(side="left")
        tk.Label(top, text="Window:").pack(side="left")
        self.win_var = tk.StringVar()
        self.win_combo = ttk.Combobox(top, textvariable=self.win_var, state="readonly", width=34)
        self.win_combo.pack(side="left")
        self.win_combo.bind("<<ComboboxSelected>>", lambda e: self.render())
        tk.Label(top, text="Zoom:").pack(side="left")
        self.zoom_var = tk.DoubleVar(value=1.0)
        tk.Scale(top, from_=0.3, to=2.0, resolution=0.1, variable=self.zoom_var, orient="horizontal",
                 command=lambda v: self.render()).pack(side="left")
        tk.Label(top, text="Flag tag:").pack(side="left")
        self.tag_var = tk.StringVar(value="HAB")
        tk.Entry(top, textvariable=self.tag_var, width=6).pack(side="left")
        tk.Button(top, text="Apply tag", command=lambda: self.render()).pack(side="left")
        tk.Label(top, text="Variant:").pack(side="left")
        self.variant_var = tk.StringVar(value="auto")
        vcombo = ttk.Combobox(top, textvariable=self.variant_var, state="readonly", width=9,
                              values=["auto", "band 0", "band 1", "band 2"])
        vcombo.pack(side="left")
        vcombo.bind("<<ComboboxSelected>>", lambda e: self.apply_variant())
        self.variant = None
        self.file_label = tk.Label(top, text=os.path.basename(path))
        self.file_label.pack(side="left", padx=6)

        body = tk.Frame(root)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, bg="#181c24", width=980, height=620)
        sx = tk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        sy = tk.Scrollbar(body, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=sx.set, xscrollcommand=sy.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        sx.grid(row=0, column=1, sticky="ns")
        sy.grid(row=1, column=0, sticky="ew")
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        panel = tk.Frame(body, width=270)
        panel.grid(row=0, column=2, sticky="ns")
        self.info = tk.Label(panel, justify="left", wraplength=260, text="Click a widget.\nDrag to move.\nDrag corner square to resize.\nArrows nudge (Shift=10px).")
        self.info.pack(anchor="nw", padx=6, pady=4)
        self.fields = {}
        for label in ("name", "type", "x", "y", "size_x", "size_y", "maxWidth", "maxHeight", "font", "text"):
            row = tk.Frame(panel)
            row.pack(fill="x", padx=6, pady=1)
            tk.Label(row, text=label, width=10, anchor="w").pack(side="left")
            e = tk.Entry(row, width=22)
            e.pack(side="left", fill="x", expand=True)
            self.fields[label] = e
        srow = tk.Frame(panel)
        srow.pack(fill="x", padx=6, pady=1)
        tk.Label(srow, text="sample", width=10, anchor="w").pack(side="left")
        self.sample_entry = tk.Entry(srow, width=22)
        self.sample_entry.pack(side="left", fill="x", expand=True)
        tk.Button(panel, text="Preview sample", command=self.apply_sample).pack(pady=2)
        tk.Button(panel, text="Apply fields", command=self.apply_fields).pack(pady=6)
        self.status = tk.Label(root, anchor="w", text="")
        self.status.pack(fill="x")
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        root.bind("<Up>", lambda e: self.nudge(0, -1, e))
        root.bind("<Down>", lambda e: self.nudge(0, 1, e))
        root.bind("<Left>", lambda e: self.nudge(-1, 0, e))
        root.bind("<Right>", lambda e: self.nudge(1, 0, e))
        root.bind("<Shift-Up>", lambda e: self.nudge(0, -10, e))
        root.bind("<Shift-Down>", lambda e: self.nudge(0, 10, e))
        root.bind("<Shift-Left>", lambda e: self.nudge(-10, 0, e))
        root.bind("<Shift-Right>", lambda e: self.nudge(10, 0, e))
        self.refresh_window_list()
        self.render()

    def apply_variant(self):
        v = self.variant_var.get()
        self.variant = None if v == "auto" else int(v.split()[1])
        self._img_cache.clear()
        self.render()

    def collect_windows(self, node, depth=0):
        for c in node.children:
            if c.type in WINDOW_TYPES and depth <= 1:
                self.windows.append(c)
            self.collect_windows(c, depth + 1)

    def refresh_window_list(self):
        names = ["ALL (screen)"] + [f"{w.type}:{w.get('name', '?')}" for w in self.windows]
        self.win_combo["values"] = names
        if names:
            self.win_var.set(names[0])
            self.sel_window = None

    def open_file(self):
        p = filedialog.askopenfilename(initialdir=os.path.dirname(self.path),
                                       filetypes=[("EU4 gui", "*.gui")])
        if not p:
            return
        self.path = p
        self.text = open(p, encoding="utf-8", errors="ignore").read()
        self.tree = parse_gui(self.text)
        self.edits.clear()
        self.windows = []
        self.collect_windows(self.tree)
        self._img_cache.clear()
        self.file_label.config(text=os.path.basename(p))
        self.refresh_window_list()
        self.render()

    def widget_dims(self, node):
        sx, sy = size_of(node, self.variant)
        if node.type == "instantTextBoxType":
            mw = node.get("maxWidth")
            mh = node.get("maxHeight")
            w = int(mw) if mw and str(mw).isdigit() else max(sx, 60)
            h = int(mh) if mh and str(mh).isdigit() else max(sy, 18)
            return (w, h)
        if sx or sy:
            return (max(sx, 8), max(sy, 8))
        sprite = node.get("quadTextureSprite") or node.get("spriteType")
        sd = SPRITES.get(sprite or "")
        if sd:
            fd = frame_dims(sd)
            if fd:
                sc = 1.0
                try:
                    sc = float(node.get("scale") or 1.0)
                except Exception:
                    pass
                return (max(int(fd[0] * sc), 8), max(int(fd[1] * sc), 8))
        return (24, 24)

    def layout(self, win, ox=0, oy=0, merge=False):
        if not merge:
            self.node_abs = {}
            self.node_parent = {}
            self.win_origin = {}
        self.win_origin[id(win)] = (ox, oy)
        def rec(node, px, py):
            x, y = pos_of(node, self.variant)
            ax, ay = px + x, py + y
            w, h = self.widget_dims(node)
            self.node_abs[id(node)] = (ax, ay, w, h)
            for c in node.children:
                self.node_parent[id(c)] = node
                rec(c, ax, ay)
        for c in win.children:
            self.node_parent[id(c)] = win
            rec(c, ox, oy)

    def window_origin(self, win):
        sp = win.get_node("show_position") or win.get_node("position")
        x = num_prop(sp, "x") if sp else 0
        y = num_prop(sp, "y") if sp else 0
        if (win.get("Orientation") or "") == "CENTER":
            w, h = size_of(win, self.variant)
            x -= w // 2
            y -= h // 2
        return (x, y)

    def layout_all(self):
        self.node_abs = {}
        self.node_parent = {}
        self.win_origin = {}
        for win in self.windows:
            ox, oy = self.window_origin(win)
            self.layout(win, ox, oy, merge=True)

    def overlaps(self, win):
        if win is None:
            win = self.tree
        bad = set()
        def walk(node):
            kids = [c for c in node.children if c.type in WIDGET_TYPES and id(c) in self.node_abs]
            rects = [(c, self.node_abs[id(c)]) for c in kids]
            for i in range(len(rects)):
                for j in range(i + 1, len(rects)):
                    (na, ra), (nb, rb) = rects[i], rects[j]
                    an, bn = na.get("name") or "", nb.get("name") or ""
                    if BG_RE.search(an) or BG_RE.search(bn):
                        continue
                    if an in MUTEX_NAMES and bn in MUTEX_NAMES:
                        continue
                    if "overlay" in an or "overlay" in bn:
                        continue
                    if ra[0] < rb[2] and rb[0] < ra[2] and ra[1] < rb[3] and rb[1] < ra[3]:
                        bad.add(id(na)); bad.add(id(nb))
            for c in node.children:
                walk(c)
        walk(win)
        return bad

    def render(self, keep_sel=True):
        cur = self.win_var.get()
        self.screen_mode = (cur == "ALL (screen)")
        if not self.screen_mode:
            for w in self.windows:
                if f"{w.type}:{w.get('name', '?')}" == cur:
                    self.sel_window = w
                    break
        win = self.sel_window
        if not self.screen_mode and win is None:
            return
        self.canvas.delete("all")
        self.zoom = float(self.zoom_var.get())
        self.country = (self.tag_var.get().strip().upper() or "HAB")
        if self.screen_mode:
            self.layout_all()
        else:
            self.layout(win)
        bad = self.overlaps(win)
        W = H = 0
        x0 = y0 = 0
        if self.node_abs:
            W = max(r[2] for r in self.node_abs.values())
            H = max(r[3] for r in self.node_abs.values())
            x0 = min(r[0] for r in self.node_abs.values())
            y0 = min(r[1] for r in self.node_abs.values())
        if not self.screen_mode and win is not None:
            zw = self.widget_dims(win) if win.type in WIDGET_TYPES else size_of(win, self.variant)
            W = max(W, zw[0]); H = max(H, zw[1])
        W = max(W, 300); H = max(H, 200)
        self.canvas.config(scrollregion=(x0 * self.zoom - 40, y0 * self.zoom - 40, W * self.zoom + 40, H * self.zoom + 40))
        def draw(node):
            ax, ay, w, h = self.node_abs[id(node)]
            x0, y0, x1, y1 = ax * self.zoom, ay * self.zoom, (ax + w) * self.zoom, (ay + h) * self.zoom
            nm = node.get("name") or node.type
            outline = "red" if id(node) in bad else ("#8fd0ff" if node is self.sel_node else "#5a6a86")
            width = 2 if node is self.sel_node or id(node) in bad else 1
            # background rect (fallback when no sprite)
            self.canvas.create_rectangle(x0, y0, x1, y1, fill="#202634", outline=outline, width=width, tags=f"w{id(node)}")
            sprite = node.get("quadTextureSprite") or node.get("spriteType")
            sprite_ok = False
            if sprite and node.type in ("iconType", "guiButtonType", "shieldtype"):
                frame = 0
                try:
                    frame = int(node.get("frame") or 0)
                except Exception:
                    pass
                key = (sprite, int(w * self.zoom), int(h * self.zoom), frame, self.country)
                img = self._img_cache.get(key)
                if img is None:
                    img = render_sprite(sprite, max(int(w * self.zoom), 1), max(int(h * self.zoom), 1), frame, self.country)
                    self._img_cache[key] = img
                if img is not None:
                    sprite_ok = True
                    self.canvas.create_image(x0, y0, anchor="nw", image=img, tags=f"w{id(node)}")
                    self._keep(img)
            if node.type == "instantTextBoxType":
                self.draw_textbox(node, ax, ay, w, h)
            if node.type == "guiButtonType" and node.get("buttonText") and w * self.zoom > 30 and h * self.zoom > 12:
                bfont = node.get("buttonFont") or "vic_18"
                btmp = Image.new("RGBA", (max(int(w * self.zoom), 1), max(int(h * self.zoom), 1)), (0, 0, 0, 0))
                draw_text(btmp, bfont, localize(node.get("buttonText")), 0, 0, int(w * self.zoom), int(h * self.zoom),
                          fixed=True, align="center")
                bphoto = ImageTk.PhotoImage(btmp)
                self._keep(bphoto)
                self.canvas.create_image(x0, y0, anchor="nw", image=bphoto, tags=f"w{id(node)}")
            elif not sprite_ok and w * self.zoom > 46 and h * self.zoom > 14 and node.type != "instantTextBoxType":
                self.canvas.create_text(x0 + 3, y0 + 2, anchor="nw", fill="#dfe8ff", font=("DejaVu Sans", 8),
                                        text=nm[:44], tags=f"w{id(node)}")
            if node is self.sel_node:
                hs = 9
                self.canvas.create_rectangle(x1 - hs, y1 - hs, x1, y1, fill="#8fd0ff", outline="#8fd0ff", tags="resize_handle")
            for c in node.children:
                if c.type in WIDGET_TYPES or c.type in WINDOW_TYPES:
                    draw(c)
        bgname = win.get("backGround") if win is not None else None
        if bgname:
            for cand in (bgname, "GFX_" + bgname):
                img = render_sprite(cand, max(int(W * self.zoom), 1), max(int(H * self.zoom), 1), 0, self.country)
                if img is not None:
                    self.canvas.create_image(0, 0, anchor="nw", image=img)
                    self._keep(img)
                    break
        if self.screen_mode:
            for top in self.windows:
                for c in top.children:
                    if c.type in WIDGET_TYPES or c.type in WINDOW_TYPES:
                        draw(c)
            title = "ALL WINDOWS (screen composite)"
        else:
            for c in win.children:
                if c.type in WIDGET_TYPES or c.type in WINDOW_TYPES:
                    draw(c)
            title = f"{win.get('name','?')}  {zw[0]}x{zw[1]}"
        self.canvas.create_text(8, 8, anchor="nw", fill="#9fb4d8", font=("DejaVu Sans", 10),
                                text=f"{title}  (red = overlap)")
        if keep_sel and self.sel_node is not None:
            self.show_fields(self.sel_node)

    def _keep(self, img):
        if not hasattr(self, "_refs"):
            self._refs = []
        self._refs.append(img)

    def apply_sample(self):
        self.sample_text = self.sample_entry.get()
        self._img_cache.clear()
        self.render()

    def draw_textbox(self, node, ax, ay, w, h):
        font = node.get("font") or "vic_18"
        text = self.sample_text or (node.get("text") or "")
        if text and not self.sample_text:
            text = localize(text)
        if not text:
            nm = node.get("name") or ""
            text = nm
        fmt = node.get("format") or "left"
        fixed = node.get("fixedsize") == "yes"
        img = Image.new("RGBA", (max(int(w * self.zoom), 1), max(int(h * self.zoom), 1)), (0, 0, 0, 0))
        _scrollable = node.get("scrollbartype") is not None
        _trunc = node.get("truncate") == "yes"
        # render at 1x then scale via canvas coords: draw in widget pixel space scaled by zoom
        scale = self.zoom
        glyphs, kern, lh, atlas = load_font(font)
        if atlas is not None:
            # draw at native resolution into temp image sized to box, then resize
            tw = w
            if not fixed and not _scrollable:
                tw = max(w, text_adv(font, text))
            tmp = Image.new("RGBA", (max(int(tw), 1), max(int(h), 1)), (0, 0, 0, 0))
            draw_text(tmp, font, text, 0, 0, w, h, fixed=fixed, align=fmt,
                      scrollable=_scrollable, trunc=_trunc)
            if scale != 1.0:
                tmp = tmp.resize((max(int(tw * scale), 1), max(int(h * scale), 1)), Image.NEAREST)
            photo = ImageTk.PhotoImage(tmp)
            self._keep(photo)
            self.canvas.create_image(ax * scale, ay * scale, anchor="nw", image=photo, tags=f"w{id(node)}")
        else:
            self.canvas.create_text(ax * scale + 3, ay * scale + 2, anchor="nw", fill="#dfe8ff",
                                    font=("DejaVu Sans", 9), text=text[:44], tags=f"w{id(node)}")

    def node_at(self, cx, cy):
        best = None
        for nid, (ax, ay, w, h) in self.node_abs.items():
            if ax * self.zoom <= cx <= (ax + w) * self.zoom and ay * self.zoom <= cy <= (ay + h) * self.zoom:
                best = nid
        if best is None:
            return None
        stack = [self.tree]
        while stack:
            n = stack.pop()
            if id(n) == best:
                return n
            stack.extend(n.children)
        return None

    def on_press(self, e):
        cx, cy = self.canvas.canvasx(e.x), self.canvas.canvasy(e.y)
        # resize handle hit?
        if self.sel_node is not None and id(self.sel_node) in self.node_abs:
            ax, ay, w, h = self.node_abs[id(self.sel_node)]
            hx, hy = (ax + w) * self.zoom, (ay + h) * self.zoom
            if hx - 12 <= cx <= hx + 4 and hy - 12 <= cy <= hy + 4:
                self._drag = ("resize", self.sel_node, cx, cy, (w, h))
                return
        n = self.node_at(cx, cy)
        if n is not None:
            self.sel_node = n
            ax, ay, w, h = self.node_abs[id(n)]
            self._drag = ("move", n, cx - ax * self.zoom, cy - ay * self.zoom, pos_of(n, self.variant))
            self.show_fields(n)
            self.render()

    def on_drag(self, e):
        if not getattr(self, "_drag", None):
            return
        kind = self._drag[0]
        cx, cy = self.canvas.canvasx(e.x), self.canvas.canvasy(e.y)
        if kind == "move":
            _, n, dx, dy, (px0, py0) = self._drag
            parent = self.node_parent.get(id(n), self.sel_window)
            if id(parent) in getattr(self, "win_origin", {}):
                pax, pay = self.win_origin[id(parent)]
            elif id(parent) in self.node_abs:
                pax, pay = self.node_abs[id(parent)][:2]
            else:
                pax, pay = (0, 0)
            ax, ay, w, h = self.node_abs[id(n)]
            nx = round((cx - dx) / self.zoom) - pax
            ny = round((cy - dy) / self.zoom) - pay
            self.set_pos(n, nx, ny)
        else:
            n = self._drag[1]
            w0, h0 = self._drag[4]
            ax, ay, w, h = self.node_abs[id(n)]
            nw = max(8, round((cx) / self.zoom) - ax)
            nh = max(8, round((cy) / self.zoom) - ay)
            self.set_size(n, nw, nh)
        (self.layout_all() if self.screen_mode else self.layout(self.sel_window))
        self.render()

    def on_release(self, e):
        self._drag = None

    def set_pos(self, node, x, y):
        tx, ty = pos_tok(node, "x", self.variant), pos_tok(node, "y", self.variant)
        if tx: self.edits[id(tx)] = (tx, str(int(x)))
        if ty: self.edits[id(ty)] = (ty, str(int(y)))
        p = _variant_node(node, "position", self.variant)
        if p is not None:
            if "x" in p.props: p.props["x"] = (str(int(x)), p.props["x"][1])
            if "y" in p.props: p.props["y"] = (str(int(y)), p.props["y"][1])

    def set_size(self, node, w, h):
        if node.type == "instantTextBoxType":
            for key, val in (("maxWidth", w), ("maxHeight", h)):
                tok = prop_tok(node, key)
                if tok is not None:
                    self.edits[id(tok)] = (tok, str(int(val)))
                    node.props[key] = (str(int(val)), tok)
            return
        tx, ty = size_tok(node, "x", self.variant), size_tok(node, "y", self.variant)
        if tx: self.edits[id(tx)] = (tx, str(int(w)))
        if ty: self.edits[id(ty)] = (ty, str(int(h)))
        p = _variant_node(node, "size", self.variant)
        if p is not None:
            if "x" in p.props: p.props["x"] = (str(int(w)), p.props["x"][1])
            if "y" in p.props: p.props["y"] = (str(int(h)), p.props["y"][1])

    def nudge(self, dx, dy, e):
        if self.sel_node is None:
            return
        x, y = pos_of(self.sel_node, self.variant)
        self.set_pos(self.sel_node, x + dx, y + dy)
        (self.layout_all() if self.screen_mode else self.layout(self.sel_window))
        self.render()

    def show_fields(self, node):
        def setf(k, v):
            self.fields[k].delete(0, "end")
            self.fields[k].insert(0, "" if v is None else str(v))
        x, y = pos_of(node, self.variant)
        sx, sy = size_of(node, self.variant)
        setf("name", node.get("name"))
        setf("type", node.type)
        setf("x", x); setf("y", y)
        setf("size_x", sx or ""); setf("size_y", sy or "")
        setf("maxWidth", node.get("maxWidth")); setf("maxHeight", node.get("maxHeight"))
        setf("font", node.get("font")); setf("text", node.get("text"))
        nm = node.get("name") or node.type
        self.info.config(text=f"{node.type}\n{nm}\nabs={self.node_abs.get(id(node), '')}")

    def apply_fields(self):
        n = self.sel_node
        if n is None:
            return
        def iv(k):
            v = self.fields[k].get().strip()
            try:
                return int(float(v)) if v else None
            except ValueError:
                return None
        x, y = iv("x"), iv("y")
        if x is not None and y is not None:
            self.set_pos(n, x, y)
        sx, sy = iv("size_x"), iv("size_y")
        if sx is not None and sy is not None:
            self.set_size(n, sx, sy)
        for key in ("maxWidth", "maxHeight"):
            v = self.fields[key].get().strip()
            tok = prop_tok(n, key)
            if tok is not None and v:
                self.edits[id(tok)] = (tok, v)
                n.props[key] = (v, tok)
        for key in ("font", "text"):
            v = self.fields[key].get().strip()
            tok = prop_tok(n, key)
            if tok is not None and v:
                self.edits[id(tok)] = (tok, f'"{v}"')
                n.props[key] = (v, tok)
        (self.layout_all() if self.screen_mode else self.layout(self.sel_window))
        self.render()

    def save(self):
        if not self.edits:
            self.status.config(text="No edits to save.")
            return
        try:
            import shutil
            shutil.copy2(self.path, self.path + ".bak")
            text = self.text
            for tok, new in sorted(self.edits.values(), key=lambda t: -t[0].start):
                text = text[:tok.start] + new + text[tok.end:]
            open(self.path, "w").write(text)
            self.text = text
            self.tree = parse_gui(text)
            self.windows = []
            self.collect_windows(self.tree)
            self.edits.clear()
            self.sel_node = None
            self.refresh_window_list()
            self.render()
            self.status.config(text=f"Saved {self.path} (backup .bak)")
        except Exception as ex:
            messagebox.showerror("Save failed", str(ex))

def main():
    global SPRITES
    SPRITES = load_sprite_defs()
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_FILE
    root = tk.Tk()
    root.title("EU4 GUI Layout Editor (WYSIWYG)")
    root.geometry("1380x760")
    Editor(root, path)
    root.mainloop()

if __name__ == "__main__":
    main()
