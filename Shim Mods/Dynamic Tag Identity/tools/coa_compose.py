"""Paint EU5's coats of arms: patterns, emblems and sub-flags.

A texture marks its colour slots with fixed colours. Slots of a pattern are
red, yellow and white; those of a coloured emblem differ in red and green while
blue is the shading. A layer may be masked to one slot of the pattern.

Usage: python3 tools/coa_compose.py NAME...  (writes comp_<NAME>.png to the temp folder)
"""
import functools, math, os, sys, tempfile

import numpy as np
from PIL import Image

import coa_templates
from coa_defs import color_slots, gfx_roots, load_defs, numbers, parse_def, resolve_color, word

PATTERN_SLOTS = np.array([[1, 0, 0], [1, 1, 0], [1, 1, 1]], dtype=np.float64)
EMBLEM_SLOTS = np.array([[0, 0], [0, 1], [1, 0]], dtype=np.float64)  # red and green only
TOLERANCE = 0.8       # how far from a slot's marker its colour still reaches
NEUTRAL = 128 / 255   # blue that leaves the emblem's colour as it is
WHOLE = ((0.5, 0.5), (1.0, 1.0), 0.0)  # position, scale, rotation
MAX_DEPTH = 8         # sub-flags in sub-flags
RENDER, SHIPPED = (384, 256), (192, 128)


def arms(name):
    """The parsed coat of arms: scripted, or made from EU5's templates."""
    return parse_def(name) if name in load_defs() else coa_templates.generate(name)

# ---------------- images: float arrays, RGBA from 0 to 1 ----------------
@functools.cache
def texture(folder, name):
    for root in gfx_roots():
        path = os.path.join(root, folder, name)
        if os.path.exists(path):
            return np.asarray(Image.open(path).convert("RGBA")).astype(np.float64) / 255.0
    return None

def to_bytes(image):
    return np.clip(image * 255 + 0.5, 0, 255).astype(np.uint8)

def over(below, above):
    alpha = above[..., 3:4]
    return np.concatenate([above[..., :3] * alpha + below[..., :3] * (1 - alpha),
                           alpha + below[..., 3:4] * (1 - alpha)], axis=2)

def distances(channels, markers):
    return np.stack([np.linalg.norm(channels - m, axis=2) for m in markers], axis=2)

def recolor(image, dist, colors, shaded):
    """Paint every pixel in the colour of the nearest slot that has one."""
    given = [i for i, color in enumerate(colors) if color is not None]
    if not given:
        return image
    near = dist[..., given]
    paint = np.array([colors[i] for i in given])[np.argmin(near, axis=2)]
    if shaded:
        blue = image[..., 2:3]
        paint = np.where(blue < NEUTRAL, paint * (blue / NEUTRAL),
                         paint + (1.0 - paint) * ((blue - NEUTRAL) / (1.0 - NEUTRAL)))
    t = np.clip((np.min(near, axis=2) - TOLERANCE * 0.75) / (TOLERANCE * 0.25), 0.0, 1.0)
    amount = (1.0 - t * t * (3 - 2 * t))[..., None]
    return np.dstack([image[..., :3] * (1 - amount) + paint * amount, image[..., 3]])

def warp(image, size, position, scale, rotation):
    """The texture on a canvas. Position and scale are shares of the canvas,
    rotation is in degrees clockwise."""
    (w, h), (th, tw) = size, image.shape[:2]
    cx, cy = position[0] * w, position[1] * h
    half_w, half_h = w * scale[0] / 2, h * scale[1] / 2
    if not half_w or not half_h:
        return np.zeros((h, w, 4))
    cos, sin = math.cos(math.radians(rotation)), math.sin(math.radians(rotation))
    ax, ay = half_w * cos, half_h * sin   # half of the texture's width on the canvas
    bx, by = -half_w * sin, half_h * cos  # half of its height
    across, down = 2 * (ax * ax + ay * ay), 2 * (bx * bx + by * by)
    matrix = (tw * ax / across, tw * ay / across, tw * (0.5 - (cx * ax + cy * ay) / across),
              th * bx / down, th * by / down, th * (0.5 - (cx * bx + cy * by) / down))
    out = Image.fromarray(to_bytes(image), "RGBA").transform(size, Image.AFFINE, matrix, resample=Image.BILINEAR)
    return np.asarray(out).astype(np.float64) / 255.0

# ---------------- painting ----------------
def pair(block, key, default):
    values = numbers(block[key]) if key in block else default
    return tuple(values[:2]) if len(values) > 1 else (values[0], values[0])

def instances(block):
    return [(pair(i, "position", WHOLE[0]), pair(i, "scale", WHOLE[1]), numbers(i.get("rotation", [0]))[0])
            for i in block.get("instance", ()) if isinstance(i, dict)] or [WHOLE]

def paint_pattern(coa, slots, size):
    """(canvas, distance of every pixel to the pattern's slots)"""
    image = texture("patterns", word(coa["pattern"])) if "pattern" in coa else None
    if image is None:
        return np.zeros((size[1], size[0], 4)), None
    dist = distances(image[..., :3], PATTERN_SLOTS)
    canvas = recolor(image, dist, slots[:3], shaded=False)
    if image.shape[:2] != (size[1], size[0]):
        canvas = warp(canvas, size, *WHOLE)
        small = Image.fromarray(np.clip(dist * 255, 0, 255).astype(np.uint8)).resize(size, Image.NEAREST)
        dist = np.asarray(small).astype(np.float64) / 255.0
    return canvas, dist

def paint_emblem(canvas, kind, block, slots, dist):
    image = texture(kind + "s", word(block["texture"]))
    if image is None:
        return canvas
    if kind == "colored_emblem":
        colors = [resolve_color(block[f"color{i}"], slots) if f"color{i}" in block else None for i in (1, 2, 3)]
        image = recolor(image, distances(image[..., :2], EMBLEM_SLOTS), colors, shaded=True)
    masks = [int(m) - 1 for m in numbers(block["mask"]) if 1 <= m <= 3] if "mask" in block and dist is not None else []
    for instance in instances(block):
        layer = warp(image, canvas.shape[1::-1], *instance)
        if masks:
            layer[..., 3] *= (dist[..., masks] <= TOLERANCE).any(axis=2)
        canvas = over(canvas, layer)
    return canvas

def paint_sub(canvas, block, slots, depth):
    """Another coat of arms, with this one's colours where the block says so."""
    h, w = canvas.shape[:2]
    handed = {i: resolve_color(block[f"color{i + 1}"], slots) for i in range(len(slots)) if f"color{i + 1}" in block}
    for instance in block.get("instance", [{}]):
        x, y = pair(instance, "offset", (0.0, 0.0))
        scale = pair(instance, "scale", (1.0, 1.0))
        left, top = round(x * w), round(y * h)
        size = max(1, round(w * scale[0])), max(1, round(h * scale[1]))
        below = canvas[top:top + size[1], left:left + size[0]]
        if below.size:
            sub = compose(word(block["parent"]), size, handed, depth + 1)
            canvas[top:top + size[1], left:left + size[0]] = over(below, sub[:below.shape[0], :below.shape[1]])
    return canvas

def compose(name, size=RENDER, handed=None, depth=0):
    if depth > MAX_DEPTH:
        raise ValueError(f"{name}: sub-flags nest too deep")
    coa = arms(name)
    slots = color_slots(coa)
    for i, color in (handed or {}).items():
        slots[i] = color if color is not None else slots[i]
    canvas, dist = paint_pattern(coa, slots, size)
    for kind, block in coa["layers"]:
        canvas = paint_sub(canvas, block, slots, depth) if kind == "sub" else \
            paint_emblem(canvas, kind, block, slots, dist)
    return canvas

def flag(name):
    """The picture that ships."""
    image = Image.fromarray(to_bytes(compose(name)[..., :3]), "RGB")
    return image.resize(SHIPPED, Image.BOX)

if __name__ == "__main__":
    for arg in sys.argv[1:]:
        flag(arg).save(os.path.join(tempfile.gettempdir(), f"comp_{arg}.png"))
