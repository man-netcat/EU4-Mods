"""EU5's coats of arms (EU5-1444 wins): definitions, variables and colours."""
import ast, colorsys, functools, glob, operator, os, re

import numpy as np

import colonial_flags
import anjou
import greece
import modpaths
import ruler_shields
from parse_eu5 import Parser, blocks, read, tokenize

VANILLA, MOD = modpaths.eu5_main_menu(), modpaths.eu5_1444_main_menu()
LAYERS = ("colored_emblem", "textured_emblem", "sub")
SLOTS = 9  # color1 .. color9
CANVAS = {"coa_width": 768.0, "coa_height": 512.0}  # known to every expression


def scalar(v):
    return v[0] if isinstance(v, list) and v else v

def word(v):
    return str(scalar(v)).strip('"')

def numbers(v):
    """The numbers of { 0.5 0.5 } (parsed as keys) or of a single value."""
    v = scalar(v)
    if isinstance(v, dict):
        return [float(k) for k, values in v.items() for _ in values]
    return [float(v)]

# ---------------- reading ----------------
def files(folder):
    """The scripts of a folder below main_menu/common, EU5-1444 last."""
    return [path for root in (VANILLA, MOD) for path in sorted(glob.glob(f"{root}/common/{folder}/*.txt"))]

# ---------------- variables ----------------
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}

def _evaluate(expression, variables):
    def value(node):
        if isinstance(node, ast.Constant):
            return float(node.value)
        if isinstance(node, ast.BinOp):
            return OPERATORS[type(node.op)](value(node.left), value(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -value(node.operand)
        if isinstance(node, ast.Name):
            return float(variables[node.id]) if node.id in variables else CANVAS[node.id]
        raise ValueError(f"{type(node).__name__} in {expression}")
    return value(ast.parse(expression.strip(), mode="eval").body)

def variables_of(text, known=()):
    """The @name = value lines, in order: a number, @[expression] or @other."""
    out = dict(known)
    for name, raw in re.findall(r"(?m)^\s*@(\w+)\s*=\s*(.+?)\s*$", text):
        out[name] = repr(_evaluate(raw[2:].rstrip("]"), out)) if raw.startswith("@[") else out.get(raw.lstrip("@"), raw)
    return out

def parse_body(body, variables):
    """The parsed block, with "layers": its emblems and sub-flags in the order
    of the file, which is the order EU5 paints them in."""
    body = re.sub(r"(?m)^\s*@\w+\s*=.*$", "", body)
    body = re.sub(r"@\[([^\]]*)\]", lambda m: repr(_evaluate(m[1], variables)), body)
    body = re.sub(r"@(\w+)", lambda m: variables.get(m[1], m[0]), body)
    body = fold_colors(body)
    parsed = Parser(tokenize(body)).parse_block()
    rest = {kind: iter(parsed.pop(kind, ())) for kind in LAYERS}
    parsed["layers"] = [(kind, next(rest[kind])) for kind in re.findall(rf"\b({'|'.join(LAYERS)})\s*=\s*\{{", body)]
    return parsed

# ---------------- definitions ----------------
@functools.cache
def load_defs():
    """coa -> (body, variables of its file, "vanilla", "1444" or "own")"""
    out = {}
    for path in files("coat_of_arms/coat_of_arms"):
        text = read(path)
        variables = variables_of(text)
        origin = "1444" if path.startswith(MOD) else "vanilla"
        out.update((name, (body, variables, origin)) for name, body in blocks(text))
    out.update((name, (body, {}, "own")) for name, body in blocks(ruler_shields.scripts()[ruler_shields.COATS]))
    out.update((name, (body, {}, "own")) for name, body in blocks("\n".join((colonial_flags.arms(), greece.arms(), anjou.arms()))))
    # Flag lists sometimes spell a coa with other capitals. Exact matches win,
    # and an ambiguous spelling stays unknown.
    folded = {}
    for name in out:
        folded.setdefault(name.casefold(), []).append(name)
    for path in files("flag_definitions"):
        for name in re.findall(r'(?m)^\s*coa\s*=\s*"?(\w+)', read(path)):
            same = folded.get(name.casefold(), ())
            if name not in out and len(same) == 1:
                out[name] = out[same[0]]
    return out

def def_origin(name):
    return load_defs()[name][2] if name in load_defs() else None

def parse_def(name):
    body, variables, _ = load_defs()[name]
    return parse_body(body, variables_of(body, variables))

# ---------------- colours ----------------
COLOR = r"\b(hsv360|hsv|rgb)\s*\{\s*([0-9.\s-]+)\}"

def fold_colors(text):
    """rgb { 1 2 3 } and a bare { 1 2 3 } -> the single word rgb_1_2_3."""
    text = re.sub(COLOR, lambda m: "_".join([m[1], *m[2].split()]), text)
    return re.sub(r"=\s*\{\s*(\d+)\s+(\d+)\s+(\d+)\s*\}", r"= rgb_\1_\2_\3", text)

def _color(kind, values):
    """RGB from 0 to 1. hsv counts from 0 to 1, hsv360 in degrees and percent."""
    a, b, c = (float(x) for x in values[:3])
    if kind == "hsv360":
        return np.array(colorsys.hsv_to_rgb((a % 360) / 360.0, min(b, 100) / 100.0, min(c, 100) / 100.0))
    if kind == "hsv":
        return np.array(colorsys.hsv_to_rgb(a, b, c))
    return np.array([a, b, c]) / (255.0 if max(a, b, c) > 1.0 else 1.0)

@functools.cache
def palette():
    """Named colours. The ones for arms win over those of the map."""
    common = f"{VANILLA}/common/named_colors"
    paths = [f"{common}/02_map.txt", f"{common}/01_coa.txt", *sorted(glob.glob(f"{MOD}/common/named_colors/*.txt"))]
    out = {}
    for path in paths:
        own = {}
        for name, kind, values in re.findall(rf"(?m)^\s*(\w+)\s*=\s*{COLOR}", read(path)):
            own.setdefault(name, _color(kind, values.split()))
        out.update(own)
    return out

def resolve_color(raw, slots):
    """A colour word: one of the slots (color2), rgb_1_2_3 or a named colour."""
    name = word(raw)
    if m := re.fullmatch(r"color([1-9])", name):
        return slots[int(m[1]) - 1]
    if m := re.fullmatch(r"(hsv360|hsv|rgb)_(.+)", name):
        return _color(m[1], m[2].split("_"))
    return palette().get(name)

def color_slots(coa):
    """color1 .. color9; each may refer to the ones before it."""
    slots = [None] * SLOTS
    for i in range(SLOTS):
        if f"color{i + 1}" in coa:
            slots[i] = resolve_color(coa[f"color{i + 1}"], slots)
    return slots

# ---------------- textures ----------------
def gfx_roots():
    dlc = sorted(glob.glob(f"{modpaths.eu5_game()}/dlc/*/main_menu"))
    return [os.path.join(root, "gfx/coat_of_arms") for root in (VANILLA, MOD, *dlc)] + \
        [os.path.dirname(colonial_flags.ARMS), os.path.dirname(greece.ARMS)]

@functools.cache
def _texture_names():
    return {os.path.basename(path) for root in gfx_roots() for path in glob.glob(f"{root}/*/*")}

def missing_textures(coa):
    """The images of a scripted flag that neither EU5 nor EU5-1444 has."""
    body = load_defs()[coa][0] if coa in load_defs() else ""
    return sorted(set(re.findall(r'\btexture\s*=\s*"([^"]+)"', body)) - _texture_names())
