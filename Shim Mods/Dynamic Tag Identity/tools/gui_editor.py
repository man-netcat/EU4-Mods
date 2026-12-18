#!/usr/bin/env python3
"""Simple WYSIWYG layout editor for EU4 .gui files.

Loads a .gui file, renders the selected top-level window's widget tree
on a canvas (sprites via PIL where available), lets you drag widgets,
nudge with arrow keys, and edit position/size/maxWidth/font/text in a
properties panel. Save patches only the edited value spans back into
the original text (everything else byte-identical, .bak written first).

Run: python3 tools/gui_editor.py [file.gui]
Default file: mod interface/countrydiplomacyview.gui.
Sibling overlaps are outlined in red (Background/banner/shield and
mutually-exclusive indicator pairs excluded, mirroring the overlap
checker whitelist).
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
    __slots__ = ("type", "props", "children", "type_tok")
    def __init__(self, type_, type_tok=None):
        self.type = type_
        self.props = {}      # key -> (value_str, tok_or_None) ; block values -> Node
        self.children = []   # child Nodes (widgets/windows)
        self.type_tok = type_tok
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
                    child = Node(key_tok.text.strip('"'), key_tok)
                    parse_items(child)
                    node.props[key_tok.text.strip('"')] = (child, None)
                    node.children.append(child)
                elif v:
                    node.props[key_tok.text.strip('"')] = (v.text.strip('"'), v)
                    pos[0] += 1
            elif nxt and nxt.text == "{":
                pos[0] += 1
                child = Node(key_tok.text.strip('"'), key_tok)
                parse_items(child)
                node.props[key_tok.text.strip('"')] = (child, None)
                node.children.append(child)
            # bare words ignored
    root = Node("root")
    parse_items(root)
    return root

def num_prop(node, key):
    v = node.get(key)
    try:
        return int(v)
    except Exception:
        return 0

def pos_of(node):
    p = node.get_node("position")
    if p is None:
        # fall back to first if_resolution variant position
        for c in node.children:
            if c.type == "if_resolution":
                q = c.get_node("position")
                if q is not None:
                    return (num_prop(q, "x"), num_prop(q, "y"))
        return (0, 0)
    return (num_prop(p, "x"), num_prop(p, "y"))

def size_of(node):
    p = node.get_node("size")
    if p is None:
        for c in node.children:
            if c.type == "if_resolution":
                q = c.get_node("size")
                if q is not None:
                    return (num_prop(q, "x"), num_prop(q, "y"))
        return (0, 0)
    return (num_prop(p, "x"), num_prop(p, "y"))

def pos_tok(node, axis):
    """Token holding the x/y number of node.position (or first variant)."""
    p = node.get_node("position")
    if p is None:
        for c in node.children:
            if c.type == "if_resolution":
                q = c.get_node("position")
                if q is not None:
                    p = q
                    break
    if p is None:
        return None
    v = p.props.get(axis)
    return v[1] if v else None

def size_tok(node, axis):
    p = node.get_node("size")
    if p is None:
        for c in node.children:
            if c.type == "if_resolution":
                q = c.get_node("size")
                if q is not None:
                    p = q
                    break
    if p is None:
        return None
    v = p.props.get(axis)
    return v[1] if v else None

def prop_tok(node, key):
    v = node.props.get(key)
    return v[1] if v else None

# ---------------- sprite images ----------------
from PIL import Image, ImageTk

_sprite_cache = {}

def sprite_image(sprite_name, w, h):
    key = (sprite_name, w, h)
    if key in _sprite_cache:
        return _sprite_cache[key]
    img = None
    # find texturefile via game gfx defs (cached scan)
    tex = SPRITE_DEFS.get(sprite_name)
    if tex:
        for base in (GAME, HERE):
            p = os.path.join(base, tex.replace("\\", "/").lstrip("/"))
            if os.path.exists(p):
                try:
                    im = Image.open(p).convert("RGBA")
                    if im.size != (max(w, 1), max(h, 1)):
                        im = im.resize((max(w, 1), max(h, 1)))
                    img = ImageTk.PhotoImage(im)
                except Exception:
                    img = None
                break
    _sprite_cache[key] = img
    return img

def load_sprite_defs():
    defs = {}
    for gpath in [os.path.join(GAME, "interface", f) for f in os.listdir(os.path.join(GAME, "interface")) if f.endswith(".gfx")] + \
                 [os.path.join(HERE, "interface", f) for f in os.listdir(os.path.join(HERE, "interface")) if f.endswith(".gfx")]:
        try:
            txt = open(gpath, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        for m in re.finditer(r'spriteType\s*=\s*\{([^}]*)\}', txt, re.S):
            body = m.group(1)
            nm = re.search(r'name\s*=\s*"([^"]+)"', body)
            tf = re.search(r'texturefile1?\s*=\s*"([^"]+)"', body, re.I)
            if nm and tf:
                defs[nm.group(1)] = tf.group(1)
    return defs

SPRITE_DEFS = {}

# ---------------- editor app ----------------

class Editor:
    def __init__(self, root, path):
        self.root = root
        self.path = path
        self.text = open(path, encoding="utf-8", errors="ignore").read()
        self.tree = parse_gui(self.text)
        self.edits = {}   # id(tok) -> (tok, new_text)
        self.windows = []
        self.collect_windows(self.tree)
        self.sel_window = None
        self.sel_node = None
        self.node_abs = {}   # id(node) -> (ax, ay, w, h)
        self.node_parent = {}
        self.zoom = 1.0
        self.img_refs = []

        top = tk.Frame(root)
        top.pack(fill="x")
        tk.Button(top, text="Open...", command=self.open_file).pack(side="left")
        tk.Button(top, text="Save", command=self.save).pack(side="left")
        tk.Label(top, text="Window:").pack(side="left")
        self.win_var = tk.StringVar()
        self.win_combo = ttk.Combobox(top, textvariable=self.win_var, state="readonly", width=38)
        self.win_combo.pack(side="left")
        self.win_combo.bind("<<ComboboxSelected>>", lambda e: self.render())
        tk.Label(top, text="Zoom:").pack(side="left")
        self.zoom_var = tk.DoubleVar(value=1.0)
        tk.Scale(top, from_=0.3, to=2.0, resolution=0.1, variable=self.zoom_var, orient="horizontal",
                 command=lambda v: self.render()).pack(side="left")
        self.file_label = tk.Label(top, text=path)
        self.file_label.pack(side="left", padx=6)

        body = tk.Frame(root)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, bg="#181c24", width=980, height=620)
        self.canvas.pack(side="left", fill="both", expand=True)
        panel = tk.Frame(body, width=260)
        panel.pack(side="right", fill="y")
        self.info = tk.Label(panel, justify="left", wraplength=250, text="Click a widget.\nDrag to move.\nArrows nudge (Shift=10px).")
        self.info.pack(anchor="nw", padx=6, pady=4)
        self.fields = {}
        for label in ("name", "type", "x", "y", "size_x", "size_y", "maxWidth", "maxHeight", "font", "text"):
            row = tk.Frame(panel)
            row.pack(fill="x", padx=6, pady=1)
            tk.Label(row, text=label, width=10, anchor="w").pack(side="left")
            e = tk.Entry(row, width=22)
            e.pack(side="left", fill="x", expand=True)
            self.fields[label] = e
        tk.Button(panel, text="Apply fields", command=self.apply_fields).pack(pady=6)
        self.status = tk.Label(root, anchor="w", text="")
        self.status.pack(fill="x")
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        root.bind("<KeyPress-Arrows>", self.on_nudge) if False else None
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

    def collect_windows(self, node):
        for c in node.children:
            if c.type in WINDOW_TYPES:
                self.windows.append(c)
            self.collect_windows(c)

    def refresh_window_list(self):
        names = [f"{w.type}:{w.get('name', '?')}" for w in self.windows]
        self.win_combo["values"] = names
        if names:
            self.win_var.set(names[0])
            self.sel_window = self.windows[0]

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
        self.file_label.config(text=p)
        self.refresh_window_list()
        self.render()

    # ---------- geometry ----------
    def layout(self, win):
        """node id -> abs rect (x,y,w,h) in window coords."""
        self.node_abs = {}
        self.node_parent = {}
        def rec(node, ox, oy):
            x, y = pos_of(node)
            ax, ay = ox + x, oy + y
            w, h = self.widget_dims(node)
            self.node_abs[id(node)] = (ax, ay, w, h)
            for c in node.children:
                self.node_parent[id(c)] = node
                rec(c, ax, ay)
        for c in win.children:
            self.node_parent[id(c)] = win
            rec(c, 0, 0)

    def widget_dims(self, node):
        sx, sy = size_of(node)
        if node.type == "instantTextBoxType":
            mw = node.get("maxWidth")
            mh = node.get("maxHeight")
            w = int(mw) if mw and str(mw).isdigit() else max(sx, 60)
            h = int(mh) if mh and str(mh).isdigit() else max(sy, 18)
            return (w, h)
        if sx or sy:
            return (max(sx, 8), max(sy, 8))
        return (24, 24)

    def overlaps(self, win):
        bad = set()
        groups = {}
        for c in win.children:
            p = self.node_parent.get(id(c), win)
            groups.setdefault(id(p), []).append(c)
        def walk(node):
            kids = [c for c in node.children if id(c) in self.node_abs]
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

    # ---------- rendering ----------
    def render(self, keep_sel=True):
        idx = self.win_combo.current()
        if 0 <= idx < len(self.windows):
            self.sel_window = self.windows[idx]
        win = self.sel_window
        if win is None:
            return
        self.canvas.delete("all")
        self.img_refs = []
        self.zoom = float(self.zoom_var.get())
        self.layout(win)
        bad = self.overlaps(win)
        zw = size_of(win)
        W = max(zw[0], 300); H = max(zw[1], 200)
        self.canvas.config(scrollregion=(0, 0, W * self.zoom + 40, H * self.zoom + 40))
        def draw(node, depth=0):
            ax, ay, w, h = self.node_abs[id(node)]
            x0, y0, x1, y1 = ax * self.zoom, ay * self.zoom, (ax + w) * self.zoom, (ay + h) * self.zoom
            nm = node.get("name") or node.type
            outline = "red" if id(node) in bad else ("#8fd0ff" if node is self.sel_node else "#5a6a86")
            width = 2 if node is self.sel_node or id(node) in bad else 1
            sprite = node.get("quadTextureSprite") or node.get("spriteType")
            img = None
            if sprite and node.type in ("iconType", "guiButtonType", "shieldtype"):
                img = sprite_image(sprite, max(int(w * self.zoom), 1), max(int(h * self.zoom), 1))
            if img is not None:
                self.canvas.create_image(x0, y0, anchor="nw", image=img, tags=f"w{id(node)}")
                self.img_refs.append(img)
            else:
                fill = "#2a3242" if node.type == "instantTextBoxType" else "#232936"
                self.canvas.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline, width=width, tags=f"w{id(node)}")
            if img is None:
                self.canvas.create_rectangle(x0, y0, x1, y1, fill="", outline=outline, width=width, tags=f"w{id(node)}")
            label = nm
            if node.type == "instantTextBoxType":
                label = (node.get("text") or "") or nm
            if w * self.zoom > 46 and h * self.zoom > 14:
                self.canvas.create_text(x0 + 3, y0 + 2, anchor="nw", fill="#dfe8ff", font=("DejaVu Sans", 8),
                                        text=label[:44], tags=f"w{id(node)}")
            for c in node.children:
                if c.type in WIDGET_TYPES or c.type in WINDOW_TYPES:
                    draw(c, depth + 1)
        for c in win.children:
            if c.type in WIDGET_TYPES or c.type in WINDOW_TYPES:
                draw(c)
        self.canvas.create_text(8, 8, anchor="nw", fill="#9fb4d8", font=("DejaVu Sans", 10),
                                text=f"{win.get('name','?')}  {zw[0]}x{zw[1]}  (red = overlap)")
        if keep_sel and self.sel_node is not None:
            self.show_fields(self.sel_node)

    # ---------- interaction ----------
    def node_at(self, cx, cy):
        best = None
        for nid, (ax, ay, w, h) in self.node_abs.items():
            if ax * self.zoom <= cx <= (ax + w) * self.zoom and ay * self.zoom <= cy <= (ay + h) * self.zoom:
                best = nid
        if best is None:
            return None
        # find node object
        stack = [self.sel_window]
        while stack:
            n = stack.pop()
            if id(n) == best:
                return n
            stack.extend(n.children)
        return None

    def on_press(self, e):
        n = self.node_at(e.x + (self.canvas.canvasx(e.x) - e.x), e.y + (self.canvas.canvasy(e.y) - e.y))
        # canvasx/canvasy account for scroll; node_at expects widget coords
        n = self.node_at(self.canvas.canvasx(e.x), self.canvas.canvasy(e.y))
        if n is not None:
            self.sel_node = n
            ax, ay, w, h = self.node_abs[id(n)]
            self._drag = (n, self.canvas.canvasx(e.x) - ax * self.zoom, self.canvas.canvasy(e.y) - ay * self.zoom,
                          pos_of(n))
            self.show_fields(n)
            self.render()

    def on_drag(self, e):
        if not getattr(self, "_drag", None):
            return
        n, dx, dy, (px0, py0) = self._drag
        cx, cy = self.canvas.canvasx(e.x), self.canvas.canvasy(e.y)
        ax, ay, w, h = self.node_abs[id(n)]
        parent = self.node_parent.get(id(n), self.sel_window)
        pax, pay = (0, 0) if parent is self.sel_window else self.node_abs[id(parent)][:2]
        nx = round((cx - dx) / self.zoom) - pax
        ny = round((cy - dy) / self.zoom) - pay
        self.set_pos(n, nx, ny)
        self.layout(self.sel_window)
        self.render()

    def on_release(self, e):
        self._drag = None

    def set_pos(self, node, x, y):
        tx, ty = pos_tok(node, "x"), pos_tok(node, "y")
        if tx: self.edits[id(tx)] = (tx, str(int(x)))
        if ty: self.edits[id(ty)] = (ty, str(int(y)))
        p = node.get_node("position")
        if p is None:
            for c in node.children:
                if c.type == "if_resolution":
                    p = c.get_node("position")
                    if p is not None:
                        break
        if p is not None:
            if "x" in p.props: p.props["x"] = (str(int(x)), p.props["x"][1])
            if "y" in p.props: p.props["y"] = (str(int(y)), p.props["y"][1])

    def nudge(self, dx, dy, e):
        if self.sel_node is None:
            return
        x, y = pos_of(self.sel_node)
        self.set_pos(self.sel_node, x + dx, y + dy)
        self.layout(self.sel_window)
        self.render()

    def show_fields(self, node):
        def setf(k, v):
            self.fields[k].delete(0, "end")
            self.fields[k].insert(0, "" if v is None else str(v))
        x, y = pos_of(node)
        sx, sy = size_of(node)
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
        for key, tokfn in (("size_x", lambda nd: size_tok(nd, "x")), ("size_y", lambda nd: size_tok(nd, "y")),
                           ("maxWidth", lambda nd: prop_tok(nd, "maxWidth")),
                           ("maxHeight", lambda nd: prop_tok(nd, "maxHeight")),
                           ("font", lambda nd: prop_tok(nd, "font")),
                           ("text", lambda nd: prop_tok(nd, "text"))):
            v = self.fields[key].get().strip()
            tok = tokfn(n)
            if tok is not None and v:
                if key in ("font", "text"):
                    new = f'"{v}"'
                else:
                    new = v
                self.edits[id(tok)] = (tok, new)
        self.layout(self.sel_window)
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
    global SPRITE_DEFS
    SPRITE_DEFS = load_sprite_defs()
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_FILE
    root = tk.Tk()
    root.title("EU4 GUI Layout Editor")
    root.geometry("1320x720")
    Editor(root, path)
    root.mainloop()

if __name__ == "__main__":
    main()
