#!/usr/bin/env python3
"""CPU composer for EU5 coats of arms (pattern + emblem building blocks).

Replicates the EU5/painter composition math (marker-colour recolouring,
blue-channel shading for coloured emblems, instance quads with rotation,
pattern masks, sub-flag layers) so flags can be rendered directly from EU5
definitions + block textures instead of relying on pre-rendered PNGs.

Usage as library: compose(name, w=384, h=256) -> PIL RGB image.
CLI: python3 coa_compose.py NAME...  (writes comp_<NAME>.png, reports MAD
against exporter renders in paths.ini eu5flags_dir when present)
"""
import os, re, sys, colorsys, glob, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse_eu5 import Parser, tokenize, parse_file
from PIL import Image
import numpy as np

import modpaths
EU5 = modpaths.eu5_main_menu()
EU5MOD = modpaths.eu5_1444_main_menu()
EU5ROOT = modpaths.eu5_game()
COA_FILES = (sorted(glob.glob(f"{EU5}/common/coat_of_arms/coat_of_arms/*.txt")) +
             sorted(glob.glob(f"{EU5MOD}/common/coat_of_arms/coat_of_arms/*.txt")))
GFX = f"{EU5}/gfx/coat_of_arms"
_TL_DIR = f"{EU5}/common/coat_of_arms/template_lists"
GFX_ROOTS = [GFX,
             f"{EU5MOD}/gfx/coat_of_arms"] + \
            sorted(glob.glob(f"{EU5ROOT}/dlc/*/main_menu/gfx/coat_of_arms"))
PATTERN_MARKERS = np.array([[1, 0, 0], [1, 1, 0], [1, 1, 1]], dtype=np.float64)  # slots 1..3
EMBLEM_MARKERS_RG = np.array([[0, 0], [0, 1], [1, 0]], dtype=np.float64)          # slots 1..3 (RG only)
TOL = 0.8
NEUTRAL = 128 / 255.0

def _brace_extract(s, start_brace):
    d = 0; k = start_brace; in_str = False
    while k < len(s):
        c = s[k]
        if c == '"' and s[k-1] != "\\": in_str = not in_str
        elif not in_str:
            if c == "{": d += 1
            elif c == "}":
                d -= 1
                if d == 0: break
        k += 1
    return s[start_brace+1:k]

_defs = None
_file_vars = {}
def load_defs():
    global _defs, _file_vars
    if _defs is not None: return _defs
    _defs = {}
    for path in COA_FILES:
        try: s = open(path, encoding="utf-8-sig").read()
        except FileNotFoundError: continue
        fvars = _parse_vars(s)
        _file_vars[path] = fvars
        origin = "1444" if path.startswith(EU5MOD) else "vanilla"
        for m in re.finditer(r"(?m)^(?:REPLACE:)?([A-Za-z0-9_]+)\s*=\s*\{", s):
            body = _brace_extract(s, s.find("{", m.start()))
            _defs[m.group(1)] = (body, fvars, origin)
    # EU5 flag lists sometimes differ in case from their scripted arms.
    # Respect exact matches and never guess between ambiguous spellings.
    folded = {}
    for key in _defs:
        folded.setdefault(key.casefold(), []).append(key)
    for root in (EU5, EU5MOD):
        for path in glob.glob(f"{root}/common/flag_definitions/*.txt"):
            with open(path, encoding="utf-8-sig") as f:
                refs = re.findall(r'(?m)^\s*coa\s*=\s*"?([A-Za-z0-9_]+)', f.read())
            for ref in refs:
                matches = folded.get(ref.casefold(), [])
                if ref not in _defs and len(matches) == 1:
                    _defs[ref] = _defs[matches[0]]
    return _defs

def def_origin(name):
    d = load_defs().get(name)
    return d[2] if d and len(d) > 2 else None

def _eval_expr(expr, fvars):
    import ast
    def ev(node):
        if isinstance(node, ast.Expression): return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)): return float(node.value)
        if isinstance(node, ast.BinOp):
            a, b = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Add): return a + b
            if isinstance(node.op, ast.Sub): return a - b
            if isinstance(node.op, ast.Mult): return a * b
            if isinstance(node.op, ast.Div): return a / b
            raise ValueError("op")
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub): return -ev(node.operand)
        if isinstance(node, ast.Name):
            if node.id in fvars: return float(fvars[node.id])
            defaults = {"coa_width": 768.0, "coa_height": 512.0}
            if node.id in defaults: return defaults[node.id]
            raise ValueError(node.id)
        raise ValueError(type(node).__name__)
    return ev(ast.parse(expr.strip(), mode="eval"))

def _parse_vars(s, base=None):
    """Capture @var definitions in order (file-top or def-local): plain
    numbers, @[arith] expressions (may reference earlier vars), and
    @other references. Values stored as repr(float) strings."""
    out = dict(base or {})
    for m in re.finditer(r"(?m)^\s*@([A-Za-z0-9_]+)\s*=\s*(.+?)\s*(?:#.*)?$", s):
        name, raw = m.group(1), m.group(2).strip()
        try:
            if raw.startswith("@["):
                out[name] = repr(_eval_expr(raw[2:].rstrip("]"), out))
            elif raw.startswith("@"):
                ref = raw[1:]
                if ref in out: out[name] = out[ref]
            else:
                out[name] = repr(float(raw))
        except Exception:
            pass
    return out

def _sub_vars(body, fvars):
    # evaluate @[ arithmetic ] first (may reference @vars), then bare @vars
    def rep_expr(m):
        try: return repr(_eval_expr(m.group(1), fvars))
        except Exception: return "0"
    body = re.sub(r"@\[([^\]]*)\]", rep_expr, body)
    def rep(m):
        return fvars.get(m.group(1), m.group(0))
    return re.sub(r"@([A-Za-z0-9_]+)", rep, body)

_force_tags = None
def _force_template_tags():
    global _force_tags
    if _force_tags is not None: return _force_tags
    _force_tags = set()
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "force_template.txt")
    try: _force_tags = set(open(p).read().split())
    except FileNotFoundError: pass
    return _force_tags

def parse_def(name, force_real=False):
    defs = load_defs()
    if not force_real and name in _force_template_tags():
        gen = generate_template_def(name, force_eu4=True)
        if gen is not None: return gen
    if name not in defs:
        gen = generate_template_def(name)
        if gen is not None: return gen
        raise KeyError(f"no CoA def {name}")
    body, fvars = defs[name][:2]
    # def-local @vars (e.g. @wls_lion_rampant_scale inside the def) merge
    # over file vars before substitution.
    fvars = _parse_vars(body, fvars)
    body = _sub_vars(body, fvars)
    # hsv360 { h s v } / rgb { r g b } values: fold to single tokens
    body = re.sub(r"\b(hsv360|rgb|hsv)\s*\{\s*([0-9.\s-]+)\}",
                  lambda m: m.group(1) + "_" + "_".join(m.group(2).split()), body)
    # bare { r g b } colour blocks (1444 mod style)
    body = re.sub(r"=\s*\{\s*([0-9]+)\s+([0-9]+)\s+([0-9]+)\s*\}",
                  r"= rgb_\1_\2_\3", body)
    parsed = Parser(tokenize(body)).parse_block()
    # Document order of layer blocks (EU5 paints in file order; grouped
    # kind order would bury emblems written after subs, e.g. KUL horns).
    parsed["__order__"] = re.findall(r"\b(colored_emblem|textured_emblem|sub)\s*=\s*\{", body)
    return parsed

def scalar(v):
    return v[0] if isinstance(v, list) and v else v

_palette = None
def palette():
    global _palette
    if _palette is not None: return _palette
    _palette = {}
    files = [(f"{EU5}/common/named_colors/01_coa.txt", False),
             (f"{EU5}/common/named_colors/02_map.txt", False)] + \
            [(p, True) for p in sorted(glob.glob(f"{EU5MOD}/common/named_colors/*.txt"))]
    for path, overwrite in files:
        try: s = open(path, encoding="utf-8-sig").read()
        except FileNotFoundError: continue
        for m in re.finditer(r"(?m)^\s*([A-Za-z0-9_]+)\s*=\s*(hsv360|rgb|hsv)\s*\{\s*([0-9.\s-]+)\}", s):
            name, kind, nums = m.group(1), m.group(2), [float(x) for x in m.group(3).split() if x not in ("-", "")]
            if len(nums) < 3 or (name in _palette and not overwrite): continue
            a, b, c = nums[:3]
            if kind.startswith("hsv"):
                r, g, bl = colorsys.hsv_to_rgb((a % 360) / 360.0, b / 100.0, c / 100.0)
                _palette[name] = np.array([r, g, bl])
            else:
                vals = nums[:3]
                if max(vals) <= 1.0: vals = [v for v in vals]
                else: vals = [v / 255.0 for v in vals]
                _palette[name] = np.array(vals, dtype=np.float64)
    return _palette

def _num_list(v):
    v = scalar(v)
    if isinstance(v, dict):
        nums = []
        for k, vals in v.items():
            try: nums += [float(k)] * len(vals)
            except ValueError: pass
        return nums
    if isinstance(v, (list, tuple)):
        return [float(x) for x in v]
    return [float(v)]

def resolve_color(raw, slots):
    """raw: parsed value; slots: list of resolved RGB (0-indexed) or None.
    Returns RGB float array 0..1 or None."""
    v = scalar(raw)
    pal = palette()
    if isinstance(v, dict):
        # hsv360 { h s v } / rgb { r g b } as bare block: keys are numbers
        nums = _num_list(v)
        if len(nums) >= 3:
            # ambiguous; EU5 inline colours in CoA defs are hsv360 mostly.
            # Heuristic: first value > 100 or values look like hsv triples
            # is unreliable; CoA defs use hsv360 blocks when written inline.
            a, b, c = nums[:3]
            r, g, bl = colorsys.hsv_to_rgb((a % 360) / 360.0, min(b, 100) / 100.0, min(c, 100) / 100.0)
            return np.array([r, g, bl])
        return None
    s = str(v).strip('"')
    m = re.fullmatch(r"(hsv360|rgb|hsv)_([0-9.]+)_([0-9.]+)_([0-9.]+)", s)
    if m:
        kind, a, b, c = m.group(1), float(m.group(2)), float(m.group(3)), float(m.group(4))
        if kind.startswith("hsv"):
            r, g, bl = colorsys.hsv_to_rgb((a % 360) / 360.0, min(b, 100) / 100.0, min(c, 100) / 100.0)
            return np.array([r, g, bl])
        vals = [a, b, c]
        if max(vals) > 1.0: vals = [x / 255.0 for x in vals]
        return np.array(vals)
    m = re.fullmatch(r"color([1-9])", s)
    if m:
        i = int(m.group(1)) - 1
        return slots[i] if 0 <= i < len(slots) else None
    if s in pal: return pal[s]
    return None

def flag_slots(d, parent_slots=None):
    """Resolve def color1..9 slots (against palette + own earlier slots + parent)."""
    slots = list(parent_slots) if parent_slots else [None] * 9
    if len(slots) < 9: slots += [None] * (9 - len(slots))
    own = [None] * 9
    for i in range(9):
        k = f"color{i+1}"
        if k in d and d[k]:
            ref = list(slots)
            for j in range(4):
                if own[j] is not None: ref[j] = own[j]
            own[i] = resolve_color(d[k][0], ref)
    for i in range(9):
        if own[i] is not None: slots[i] = own[i]
    return slots

_texcache = {}
def load_tex(sub, name):
    key = (sub, name)
    if key not in _texcache:
        last_err = None
        for root in GFX_ROOTS:
            p = os.path.join(root, sub, name)
            if os.path.exists(p):
                _texcache[key] = Image.open(p).convert("RGBA")
                break
        else:
            raise FileNotFoundError(f"{sub}/{name} not in any gfx root")
    return _texcache[key]

def _smooth(amount_dist):
    t = np.clip((amount_dist - TOL * 0.75) / (TOL * 0.25), 0.0, 1.0)
    return 1.0 - t * t * (3 - 2 * t)

def recolor_pattern(tex_rgba, slots):
    """slots: list of RGB arrays (len>=1). Returns RGBA float canvas (H,W,4) 0..1
    and marker-index canvas (closest of all 3 pattern markers)."""
    arr = np.asarray(tex_rgba).astype(np.float64) / 255.0
    rgb = arr[..., :3]
    # distances to all pattern markers
    d = np.stack([np.linalg.norm(rgb - m, axis=2) for m in PATTERN_MARKERS], axis=2)
    marker_idx = np.argmin(d, axis=2)
    out = rgb.copy()
    given = [(i, c) for i, c in enumerate(slots[:3]) if c is not None]
    if given:
        dg = np.stack([d[..., i] for i, _ in given], axis=2)
        ci = np.argmin(dg, axis=2)
        dist = np.min(dg, axis=2)
        amt = _smooth(dist)
        repl = np.zeros_like(rgb)
        for gi, (slot_i, col) in enumerate(given):
            sel = ci == gi
            repl[sel] = col
        out = out * (1 - amt[..., None]) + repl * amt[..., None]
    rgba = np.dstack([out, arr[..., 3]])
    return rgba, marker_idx, d

def recolor_colored(tex_rgba, slot_colors):
    """slot_colors: list len<=3 of RGB or None (emblem slots present only)."""
    arr = np.asarray(tex_rgba).astype(np.float64) / 255.0
    rgb = arr[..., :3]
    given = [(i, c) for i, c in enumerate(slot_colors) if c is not None]
    out = rgb.copy()
    if given:
        rg = rgb[..., :2]
        dg = np.stack([np.linalg.norm(rg - EMBLEM_MARKERS_RG[i], axis=2) for i, _ in given], axis=2)
        ci = np.argmin(dg, axis=2)
        dist = np.min(dg, axis=2)
        amt = _smooth(dist)
        shade = rgb[..., 2]
        repl = np.zeros_like(rgb)
        for gi, (slot_i, col) in enumerate(given):
            sel = ci == gi
            if not sel.any(): continue
            s = shade[sel]
            shaded = np.where(
                (s < NEUTRAL)[..., None],
                col[None, :] * (s / NEUTRAL)[..., None],
                col[None, :] + (1.0 - col[None, :]) * ((s - NEUTRAL) / (1.0 - NEUTRAL))[..., None],
            )
            repl[sel] = shaded
        out = out * (1 - amt[..., None]) + repl * amt[..., None]
    return np.dstack([out, arr[..., 3]])

def warp_rgba(img_rgba_float, tex_size, W, H, pos, scl, rot_deg):
    """Warp texture (float RGBA numpy) into canvas-size RGBA float via affine.
    pos/scl in flag fractions, rot degrees clockwise (texture turned first)."""
    import math
    tex = Image.fromarray(np.clip(img_rgba_float * 255 + 0.5, 0, 255).astype(np.uint8), "RGBA")
    tw, th = tex_size
    cx, cy = pos[0] * W, pos[1] * H
    halfW = W * scl[0] / 2.0
    halfH = H * scl[1] / 2.0
    if halfW == 0 or halfH == 0: return np.zeros((H, W, 4))
    th_rad = math.radians(rot_deg)
    cosr, sinr = math.cos(th_rad), math.sin(th_rad)
    ax, ay = halfW * cosr, halfH * sinr          # alongX (texture +u)
    bx, by = -halfW * sinr, halfH * cosr         # alongY (texture +v)
    denom_x = 2 * (ax * ax + ay * ay)
    denom_y = 2 * (bx * bx + by * by)
    # u = .5 + ((x-cx)*ax + (y-cy)*ay)/denom_x ; input_px = u*tw
    a = tw * ax / denom_x; b = tw * ay / denom_x
    c_ = tw * (0.5 - (cx * ax + cy * ay) / denom_x)
    d_ = th * bx / denom_y; e = th * by / denom_y
    f_ = th * (0.5 - (cx * bx + cy * by) / denom_y)
    warped = tex.transform((W, H), Image.AFFINE, (a, b, c_, d_, e, f_), resample=Image.BILINEAR, fillcolor=(0, 0, 0, 0))
    return np.asarray(warped).astype(np.float64) / 255.0

def over(dst, src):
    sa = src[..., 3:4]
    return src * sa + dst * (1 - sa) + np.dstack([np.zeros(dst.shape[:2]), np.zeros(dst.shape[:2]), np.zeros(dst.shape[:2]), sa[..., 0] * 0])[:, :, :0] if False else np.concatenate([
        src[..., :3] * sa + dst[..., :3] * (1 - sa),
        (sa + dst[..., 3:4] * (1 - sa)),
    ], axis=2)

def instances_of(block):
    insts = block.get("instance")
    if not insts: return [((0.5, 0.5), (1.0, 1.0), 0.0)]
    out = []
    for ib_raw in insts:
        ib = scalar(ib_raw)
        pos = (0.5, 0.5); scl = (1.0, 1.0); rot = 0.0
        if isinstance(ib, dict):
            if "position" in ib:
                n = _num_list(ib["position"])
                if len(n) >= 2: pos = (n[0], n[1])
                elif len(n) == 1: pos = (n[0], n[0])
            if "scale" in ib:
                n = _num_list(ib["scale"])
                if len(n) >= 2: scl = (n[0], n[1])
                elif len(n) == 1: scl = (n[0], n[0])
            if "rotation" in ib:
                rot = float(scalar(ib["rotation"]))
        out.append((pos, scl, rot))
    return out

def mask_of(block):
    if "mask" in block:
        try: return int(_num_list(block["mask"])[0])
        except Exception: return 0
    return 0

def compose(name, W=384, H=256, handed=None, depth=0, force_real=False):
    if depth > 8: return np.zeros((H, W, 4))
    d = parse_def(name, force_real=force_real)
    slots = flag_slots(d)
    if handed:
        # sub-flag handOver: handed colours replace this def's own per slot
        for i, col in handed.items():
            if col is not None: slots[i] = col
    canvas = np.zeros((H, W, 4))
    pattern_marker_dist = None
    if "pattern" in d and d["pattern"]:
        pname = str(scalar(d["pattern"][0])).strip('"')
        ptex = load_tex("patterns", pname)
        prgba, marker_idx, pdist = recolor_pattern(ptex, slots[:3])
        # warp pattern to full canvas (pattern quad = whole flag; texture is
        # 384x256 native, canvas usually same aspect -> simple resize path
        # via warp with pos .5,.5 scale1 rot0 from texture dims)
        canvas = warp_rgba(prgba, ptex.size, W, H, (0.5, 0.5), (1.0, 1.0), 0.0) if ptex.size != (W, H) else prgba
        if canvas.shape[:2] != (H, W):
            canvas = np.asarray(Image.fromarray(np.clip(canvas * 255 + 0.5, 0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)).astype(np.float64) / 255.0
        pattern_marker_dist = pdist
        if pattern_marker_dist.shape[:2] != (H, W):
            pattern_marker_dist = np.asarray(Image.fromarray(np.clip(pattern_marker_dist * 255, 0, 255).astype(np.uint8)).resize((W, H), Image.NEAREST)).astype(np.float64) / 255.0
    _order = d.get("__order__") or ["colored_emblem", "textured_emblem", "sub"]
    _counters = {}
    _flat = []
    for _k in _order:
        _i = _counters.get(_k, 0); _counters[_k] = _i + 1
        _bl = d.get(_k, [])
        if _i < len(_bl): _flat.append((_k, _bl[_i]))
    for _k in ("colored_emblem", "textured_emblem", "sub"):
        if _k not in _order:
            for _b in d.get(_k, []): _flat.append((_k, _b))
    for kind, block in _flat:
        if True:
            pass  # (loop body below, kept flat for readability)
            if not isinstance(block, dict): continue
            mk = mask_of(block)
            if kind == "sub":
                parent_name = str(scalar(block["parent"][0])).strip('"') if "parent" in block else None
                if not parent_name: continue
                handed = {i - 1: resolve_color(block[f"color{i}"][0], slots)
                          for i in range(1, 10) if f"color{i}" in block}
                # sub placements: offset/scale
                subs = block.get("instance") or [None]
                for sb in subs:
                    off = (0.0, 0.0); scl = (1.0, 1.0)
                    if isinstance(sb, dict):
                        if "offset" in sb:
                            n = _num_list(sb["offset"]); off = (n[0], n[1])
                        if "scale" in sb:
                            n = _num_list(sb["scale"]); scl = (n[0], n[1])
                    sw, sh = max(1, int(round(W * scl[0]))), max(1, int(round(H * scl[1])))
                    sub_img = compose(parent_name, sw, sh, handed=handed, depth=depth+1, force_real=force_real)
                    ox, oy = int(round(off[0] * W)), int(round(off[1] * H))
                    region = canvas[oy:oy+sh, ox:ox+sw]
                    if region.size == 0: continue
                    sub_img = sub_img[:region.shape[0], :region.shape[1]]
                    canvas[oy:oy+region.shape[0], ox:ox+region.shape[1]] = over(region, sub_img)
                continue
            texname = str(scalar(block["texture"][0])).strip('"')
            subdir = "colored_emblems" if kind == "colored_emblem" else "textured_emblems"
            try: tex = load_tex(subdir, texname)
            except FileNotFoundError: continue
            if kind == "colored_emblem":
                ecols = []
                for i in (1, 2, 3):
                    k = f"color{i}"
                    ecols.append(resolve_color(block[k][0], slots) if k in block else None)
                img = recolor_colored(tex, ecols)
            else:
                img = np.asarray(tex).astype(np.float64) / 255.0
            for pos, scl, rot in instances_of(block):
                warped = warp_rgba(img, tex.size, W, H, pos, scl, rot)
                if mk and pattern_marker_dist is not None and mk <= 3:
                    keep = pattern_marker_dist[..., mk - 1] <= TOL
                    warped[..., 3] = warped[..., 3] * keep
                canvas = over(canvas, warped)
    return canvas

def render(name, W=384, H=256, force_real=False):
    arr = compose(name, W, H, force_real=force_real)
    return Image.fromarray(np.clip(arr[..., :3] * 255 + 0.5, 0, 255).astype(np.uint8), "RGB")

# Shipped-flag framing: no content zoom (FLAG_ZOOM=1.0 keeps the full
# EU5 banner). Bigger flags are achieved by enlarging the display frame
# (GUI flag elements), not by cropping/zooming the artwork.
FLAG_ZOOM = 1.0

def flag_final(img384):
    """384x256 composer render -> shipped 192x128 (center zoom + BOX)."""
    w, h = img384.size
    cw, ch = int(round(w / FLAG_ZOOM)), int(round(h / FLAG_ZOOM))
    left, top = (w - cw) // 2, (h - ch) // 2
    return img384.crop((left, top, left + cw, top + ch)).resize((192, 128), Image.BOX)

# ---- EU5 template generation (tags with no scripted CoA def) ----
# EU5 generates CoAs for such countries from template lists at runtime.
# We replicate the structure (weighted lists + special_selections evaluated
# against the 1444 setup context) with a deterministic seeded RNG
# (FNV-1a of the tag). Exact EU5 engine picks may differ.

def _fnv1a(s):
    h = 2166136261
    for b in s.encode():
        h ^= b
        h = (h * 16777619) & 0xFFFFFFFF
    return h

def _extract_block(s, start_brace):
    d = 0; k = start_brace; in_str = False
    while k < len(s):
        c = s[k]
        if c == '"' and s[k-1] != "\\": in_str = not in_str
        elif not in_str:
            if c == "{": d += 1
            elif c == "}":
                d -= 1
                if d == 0: break
        k += 1
    return s[start_brace+1:k]

_tl_lists = None
def _fold_color_blocks(s):
    s = re.sub(r"\b(hsv360|rgb|hsv)\s*\{\s*([0-9.\s-]+)\}",
               lambda m: m.group(1) + "_" + "_".join(m.group(2).split()), s)
    s = re.sub(r"=\s*\{\s*([0-9]+)\s+([0-9]+)\s+([0-9]+)\s*\}", r"= rgb_\1_\2_\3", s)
    return s

def _parse_text(s):
    s = re.sub(r"(?m)^@.*$", "", s)
    return Parser(tokenize(_fold_color_blocks(s))).parse_block()

def _load_template_lists():
    global _tl_lists
    if _tl_lists is not None: return _tl_lists
    _tl_lists = {}
    files = sorted(glob.glob(f"{_TL_DIR}/*.txt")) + sorted(glob.glob(f"{EU5MOD}/common/coat_of_arms/template_lists/*.txt"))
    for path in files:
        try: data = _parse_text(open(path, encoding="utf-8-sig").read())
        except Exception: continue
        def reg(node):
            if isinstance(node, dict):
                for k, vals in node.items():
                    if k == "special_selection":
                        for v in vals: reg(v)
                        continue
                    for v in vals:
                        if isinstance(v, dict):
                            _tl_lists.setdefault(k, v)
                            reg(v)
            elif isinstance(node, list):
                for x in node: reg(x)
        reg(data)
    try:
        ct = _parse_text(open(f"{_TL_DIR}/coa_templates.txt", encoding="utf-8-sig").read())
        root = scalar(ct.get("coat_of_arms_template_lists", [{}])[0])
        if isinstance(root, dict) and "country" in root:
            _tl_lists["__country__"] = scalar(root["country"][0])
    except Exception:
        pass
    return _tl_lists

_tmpl_defs = None
def _load_template_defs():
    global _tmpl_defs
    if _tmpl_defs is not None: return _tmpl_defs
    _tmpl_defs = {}
    paths = [f"{EU5}/common/coat_of_arms/coat_of_arms/00_random_countries.txt"] + \
            sorted(glob.glob(f"{EU5MOD}/common/coat_of_arms/coat_of_arms/*.txt"))
    for path in paths:
        try: s = open(path, encoding="utf-8-sig").read()
        except FileNotFoundError: continue
        fvars = _parse_vars(s)
        # strip comments (outside strings) so brace matching is reliable
        clean_lines = []
        for ln in s.splitlines():
            out = []; in_str = False
            for i, c in enumerate(ln):
                if c == '"' and (i == 0 or ln[i-1] != "\\"): in_str = not in_str
                if c == "#" and not in_str: break
                out.append(c)
            clean_lines.append("".join(out))
        s2 = "\n".join(clean_lines)
        for m in re.finditer(r"(?m)^\s*(template_[a-z0-9_]+)\s*=\s*\{", s2):
            body = _extract_block(s2, s2.find("{", m.start()))
            try: blk = Parser(tokenize(_sub_vars(body, fvars))).parse_block()
            except Exception: continue
            _tmpl_defs[m.group(1)] = blk
    return _tmpl_defs

_setup_ctx = None
def _setup_contexts():
    global _setup_ctx
    if _setup_ctx is not None: return _setup_ctx
    _setup_ctx = {}
    modroot = os.path.dirname(EU5MOD)
    roots = [f"{EU5ROOT}/in_game/setup/countries", f"{modroot}/in_game/setup/countries"]
    for root in roots:
        for path in sorted(glob.glob(f"{root}/*.txt")):
            try: s = open(path, encoding="utf-8-sig").read()
            except FileNotFoundError: continue
            for m in re.finditer(r"(?m)^(?:REPLACE:)?([A-Z]{3})\s*=\s*\{", s):
                body = _extract_block(s, s.find("{", m.start()))
                try: blk = Parser(tokenize(_fold_color_blocks(body))).parse_block()
                except Exception: continue
                def sc(key):
                    return str(scalar(blk[key][0])).strip('"') if key in blk and blk[key] else None
                _setup_ctx[m.group(1)] = {
                    "culture": sc("culture_definition"),
                    "religion": sc("religion_definition"),
                    "gov": sc("government_type") or "monarchy",
                }
    return _setup_ctx

_grp_cache = {}
def _group_of(kind, name):
    if not name: return None
    key = (kind, name)
    if key in _grp_cache: return _grp_cache[key]
    modroot = os.path.dirname(EU5MOD)
    roots = [f"{EU5ROOT}/in_game/common/{kind}", f"{modroot}/in_game/common/{kind}"]
    pat = re.compile(r"(?m)^\s*" + re.escape(name) + r"\s*=\s*\{")
    result = None
    for root in roots:
        for path in sorted(glob.glob(f"{root}/*.txt")):
            try: s = open(path, encoding="utf-8-sig").read()
            except FileNotFoundError: continue
            if pat.search(s):
                result = os.path.basename(path)[:-4]
                break
        if result: break
    _grp_cache[key] = result
    return result

def _eval_trigger(block, ctx):
    """Evaluate a template special_selection trigger block against ctx."""
    if not isinstance(block, dict): return False
    def leaf(name, val):
        n = name.replace("coa_def_", "").replace("coa_", "")
        if n.endswith("_trigger"): n = n[:-8]
        truthy = not (isinstance(val, str) and val == "no")
        cg = ctx.get("culture_group"); rg = ctx.get("religion_group"); gov = ctx.get("gov")
        table = {
            "christian": rg == "christian",
            "muslim": rg == "muslim",
            "monarchy": gov == "monarchy",
            "theocracy": gov == "theocracy",
            "republic": gov == "republic",
            "iberian": cg == "iberian",
            "italian": cg == "italian",
            "french": cg == "french",
            "german": cg == "german",
            "hungarian": cg in ("hungarian", "carpathian"),
            "carpathian": cg == "carpathian",
            "japanese": cg in ("japanese", "east_asia"),
            "aboriginal": cg == "australian" or rg == "aboriginal",
            "north_american_natives": cg in ("central_north_american", "plains_algonquian", "eastern_algonquian", "iroquoian", "siouan", "caddoan", "muskogean", "sonoran", "apachean", "na_dene", "penutian", "alaska", "eskaleut", "aridoamerican", "great_bassin"),
            "south_american": cg in ("andean_group", "araucanian", "carribean", "chibchan", "je_tupi", "je", "maranon", "mataco"),
            "maya": cg == "maya",
        }
        if n in table: return table[n] if truthy else not table[n]
        return False
    def ev(node, mode="AND"):
        if not isinstance(node, dict): return False
        results = []
        for k, vals in node.items():
            kk = k.split("@OP@")[0]
            for v in vals:
                if kk == "OR" and isinstance(v, dict): results.append(ev(v, "OR"))
                elif kk == "AND" and isinstance(v, dict): results.append(ev(v, "AND"))
                elif kk == "NOT" and isinstance(v, dict): results.append(not ev(v, "AND"))
                elif kk in ("or", "OR"): results.append(ev(v, "OR") if isinstance(v, dict) else leaf(kk, v))
                elif kk.startswith("scope:"):
                    if isinstance(v, dict): results.append(ev(v, "AND"))
                    else: results.append(False)
                elif isinstance(v, dict): results.append(ev(v, "AND"))
                else: results.append(leaf(kk, v))
        if mode == "OR": return any(results) if results else False
        return all(results) if results else False
    return ev(block, "AND")

def _flatten_list(block, ctx, lists, depth=0):
    if depth > 6 or not isinstance(block, dict): return []
    items = []
    for k, vals in block.items():
        if k == "special_selection":
            for sb in vals:
                if isinstance(sb, dict) and _eval_trigger(sb.get("trigger", [{}])[0] if sb.get("trigger") else {}, ctx):
                    items += _flatten_list(sb, ctx, lists, depth + 1)
            continue
        try: w = float(k)
        except Exception: continue
        for v in vals:
            items.append((w, v))
    out = []
    for w, v in items:
        if isinstance(v, tuple) and v and v[0] == "list":
            sub = _flatten_list(lists.get(str(v[1]).strip('"'), {}), ctx, lists, depth + 1)
            tot = sum(x[0] for x in sub)
            if tot > 0:
                out += [(w * sw / tot, sv) for sw, sv in sub]
        else:
            out.append((w, v))
    return out

def _pick(entries, rng):
    if not entries: return None
    total = sum(w for w, _ in entries)
    if total <= 0: return entries[0][1]
    r = rng.random() * total
    acc = 0.0
    for w, v in entries:
        acc += w
        if r <= acc: return v
    return entries[-1][1]

def _pick_from(block, ctx, lists, rng):
    return _pick(_flatten_list(block, ctx, lists), rng)

_eu4_ctx_cache = {}
def _eu4_context(tag):
    """Context from EU4 history (culture/religion/government) for tags with
    no EU5 setup entry at all. Groups mapped by def-name search in EU5
    culture/religion files, falling back to name heuristics."""
    if tag in _eu4_ctx_cache: return _eu4_ctx_cache[tag]
    EU4 = modpaths.eu4_game()
    out = {"culture": None, "religion": None, "gov": "monarchy"}
    try:
        cands = sorted(glob.glob(f"{EU4}/history/countries/{tag} - *.txt"))
        if cands:
            s = open(cands[0], encoding="utf-8-sig", errors="ignore").read()
            head = re.split(r"(?m)^\d{3,4}\.\d+\.\d+\s*=", s)[0]
            for key, field in (("primary_culture", "culture"), ("religion", "religion"), ("government", "gov")):
                m = re.search(r"(?m)^\s*" + key + r"\s*=\s*([a-z_]+)", head)
                if m: out[field] = m.group(1)
    except Exception:
        pass
    _eu4_ctx_cache[tag] = out
    return out

def _map_group(kind, name):
    g = _group_of(kind, name)
    if g: return g
    if not name: return None
    # heuristic: group file stem contained in culture name or vice versa
    roots = [f"{EU5ROOT}/in_game/common/{kind}",
             f"{os.path.dirname(EU5MOD)}/in_game/common/{kind}"]
    stems = set()
    for root in roots:
        for p in glob.glob(f"{root}/*.txt"):
            stems.add(os.path.basename(p)[:-4])
    low = name.lower()
    for st in sorted(stems):
        if st in low or low in st: return st
    return None

def generate_template_def(tag, force_eu4=False):
    """Generate a concrete CoA def for a tag with no scripted def, following
    EU5's template system. Returns parsed-def-shaped dict or None.
    force_eu4: use EU4 context even if an EU5 setup entry exists for the
    code (same-code different-country cases)."""
    ctxs = _setup_contexts()
    base = None if force_eu4 else ctxs.get(tag)
    if base is None:
        base = _eu4_context(tag)
        ctx = dict(base)
        ctx["culture_group"] = _map_group("cultures", base.get("culture"))
        ctx["religion_group"] = _map_group("religions", base.get("religion"))
    else:
        ctx = dict(base)
        ctx["culture_group"] = _group_of("cultures", base.get("culture"))
        ctx["religion_group"] = _group_of("religions", base.get("religion"))
    lists = _load_template_lists()
    tdefs = _load_template_defs()
    country_block = lists.get("__country__")
    if not country_block: return None
    rng = random.Random(_fnv1a(tag))
    tname = _pick_from(country_block, ctx, lists, rng)
    if not isinstance(tname, str): return None
    tdef = tdefs.get(tname)
    if not isinstance(tdef, dict): return None
    from collections import OrderedDict as OD
    out = OD()
    def pick_value(v):
        if isinstance(v, tuple) and v and v[0] == "list":
            blk = lists.get(str(v[1]).strip('"'))
            return _pick_from(blk, ctx, lists, rng) if blk else None
        return v
    for key, vals in tdef.items():
        new_vals = []
        for v in vals:
            if key == "pattern" or re.fullmatch(r"color[0-9]+", key) or key == "texture":
                pv = pick_value(v)
                if pv is None: continue
                new_vals.append([pv] if not isinstance(pv, list) else pv)
            elif isinstance(v, dict) and key in ("colored_emblem", "textured_emblem", "sub"):
                nb = OD()
                for kk, vv in v.items():
                    if kk == "texture" or kk == "parent":
                        pv = pick_value(vv[0])
                        nb[kk] = [str(pv)] if pv is not None else vv
                    else:
                        nb[kk] = vv
                new_vals.append(nb)
            else:
                new_vals.append(v)
        if new_vals: out[key] = new_vals
    return out if out else None

if __name__ == "__main__":
    import tempfile
    from PIL import ImageChops, ImageStat
    _gt_dir = modpaths.optional("eu5flags_dir")
    for name in sys.argv[1:]:
        got = render(name)
        got.save(os.path.join(tempfile.gettempdir(), f"comp_{name}.png"))
        try:
            exp = Image.open(os.path.join(_gt_dir, f"{name}.png")).convert("RGB").resize(got.size, Image.LANCZOS)
            mad = sum(ImageStat.Stat(ImageChops.difference(got, exp)).mean) / 3
            print(name, "MAD", round(mad, 2))
        except FileNotFoundError:
            print(name, "no ground truth")
