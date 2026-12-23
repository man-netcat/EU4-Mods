"""Flags with the arms of the ruler's house on a shield in the middle. Only EU4 has them.

Each module in COUNTRIES says which houses and lands its country has. This one
paints the shield: the arms of the house in EU5 (or the module's own), scaled,
on top of the land's arms, so that new land arms are painted below it.

scripts() gives the three scripts that EU5 would need for this, as text. The
readers of EU5's files (coa_defs.py, eu5_data.py, port_eu5_flags.py) take them
after the real ones. Nothing is written to disk or to EU5-1444.
"""
import functools, glob, os, re

import british_kings, modpaths, polish_kings
from parse_eu5 import block_at, blocks, read

GAME = os.path.join(modpaths.eu5_main_menu(), "common")
MOD = os.path.join(modpaths.eu5_1444_main_menu(), "common")
COUNTRIES = (polish_kings, british_kings)
COATS, TRIGGERS, FLAGS = "coat_of_arms/coat_of_arms", "scripted_triggers", "flag_definitions"

# The shield is slot 2 of the pattern and its edge slot 3. HEIGHT is the size of
# the arms in it as a share of the flag. EU5 draws arms on a 3:2 canvas like the
# flag's, so the same factor on both axes keeps them in shape.
PATTERN = "pattern_special_eagle_escutcheon_heart_40.dds"
CENTER, HEIGHT = (0.5, 0.5117), 0.381

# Above all flags of the land and those of later ages, below those of a
# republic: it has no king, but EU4 knows its ruler's dynasty.
FIRST_PRIORITY, LAST_PRIORITY = 100, 149


# ---------------- reading ----------------
TOKEN = re.compile(r'"[^"\n]*"|[{}]|=|[^\s{}="]+')

def sources(folder):
    """Every script of a folder, EU5's own first."""
    return [path for root in (GAME, MOD) for path in sorted(glob.glob(f"{root}/{folder}/*.txt"))]

def definitions(folder):
    """name -> body; a later file wins."""
    return {name: body for path in sources(folder) for name, body in blocks(read(path))}

def entries(country):
    """(priority, flag, trigger as text) for each flag in the country's EU5 list."""
    text = definitions(FLAGS)[country]
    for m in re.finditer(r"\bflag_definition\s*=\s*\{", text):
        entry = block_at(text, m.end() - 1)
        trigger = re.search(r"\btrigger\s*=\s*\{", entry)
        coa, priority = (re.search(rf"\b{key}\s*=\s*(\w+)", entry)[1] for key in ("coa", "priority"))
        yield int(priority), coa, " ".join(re.sub(r"#.*", "", block_at(entry, trigger.end() - 1)).split()) if trigger else ""

def parse(text):
    """[(key, value)]; a value is a word or such a list. Bare words get None."""
    tokens, i = TOKEN.findall(text), 0
    def block():
        nonlocal i
        out = []
        while i < len(tokens):
            token = tokens[i]; i += 1
            if token == "}":
                return out
            if token == "{":  # hsv360 { 1 2 3 }, or a colour without a kind
                out.append(("", block()))
            elif i < len(tokens) and tokens[i] == "=":
                i += 1
                if tokens[i] == "{":
                    i += 1
                    out.append((token, block()))
                else:
                    value = tokens[i]; i += 1
                    if value in ("hsv360", "hsv", "rgb") and i < len(tokens) and tokens[i] == "{":
                        i += 1
                        value += " { " + " ".join(k for k, _ in block()) + " }"
                    out.append((token, value))
            else:
                out.append((token, None))
        return out
    return block()


# ---------------- the arms in the shield ----------------
def pair(instance, key, default):
    value = dict(instance).get(key)
    if value is None:
        return default
    numbers = [float(k) for k, _ in value]
    return numbers[0], numbers[-1]

def paint(kind, texture, colors, instances, mask):
    """One layer. instances are (position, scale, rotation) on the whole flag."""
    lines = [f"\t{kind} = {{", f'\t\ttexture = "{texture}"']
    lines += [f"\t\t{key} = {color}" for key, color in colors]
    for (x, y), (w, h), rotation in instances:
        turned = f" rotation = {rotation:g}" if rotation else ""
        lines.append(f"\t\tinstance = {{ position = {{ {x:.4f} {y:.4f} }} scale = {{ {w:.4f} {h:.4f} }}{turned} }}")
    return lines + [f"\t\tmask = {{ {mask} }}", "\t}"]

def shield(house, source, arms):
    """The layers of the shield with the arms of the house."""
    arms = parse(arms)
    if "@" in repr(arms):
        raise SystemExit(f"{house}: {source} uses variables")
    slots = {}
    for key, value in arms:
        if re.fullmatch(r"color\d", key):
            slots[key] = slots.get(value, value)
    field = slots["color1"]
    whole = [((0.5, 0.5), (1.0, 1.0), 0)]
    # A yellow edge gets lost on a yellow field, on Saxony's bars and between a
    # white field and the white eagle.
    edge = '"black_secondary"' if re.search("yellow|white", field) or house == "wettin" else '"yellow"'
    lines = paint("colored_emblem", "ce_solid.dds", [("color1", edge)], whole, 3)
    lines += paint("colored_emblem", "ce_solid.dds", [("color1", field)], whole, 2)
    layers = []
    pattern = dict(arms).get("pattern", '"pattern_solid.dds"').strip('"')
    if pattern == "pattern_quarterly_shield.dds":
        layers.append(("colored_emblem", "ce_quarterly_shield.dds",
                       [("color1", slots["color1"]), ("color2", slots["color2"])], whole))
    elif pattern != "pattern_solid.dds":
        raise SystemExit(f"{house}: {source} has {pattern}; give it a row in OWN_ARMS")
    for kind, layer in arms:
        if kind not in ("colored_emblem", "textured_emblem"):
            if kind == "sub":
                raise SystemExit(f"{house}: {source} has a sub; give it a row in OWN_ARMS")
            continue
        entry = dict(layer)
        if "mask" in entry:
            raise SystemExit(f"{house}: {source} is masked; give it a row in OWN_ARMS")
        colors = [(k, slots.get(v, v)) for k, v in layer if re.fullmatch(r"color\d", k)]
        places = [(pair(v, "position", (0.5, 0.5)), pair(v, "scale", (1.0, 1.0)), float(dict(v).get("rotation") or 0))
                  for k, v in layer if k == "instance"] or whole
        layers.append((kind, entry["texture"].strip('"'), colors, places))
    for kind, texture, colors, places in layers:
        inside = [((CENTER[0] + (x - 0.5) * HEIGHT, CENTER[1] + (y - 0.5) * HEIGHT), (w * HEIGHT, h * HEIGHT), turned)
                  for (x, y), (w, h), turned in places]
        lines += paint(kind, texture, colors, inside, 2)
    return lines

def coat(name, parent, layers):
    return "\n".join([f"{name} = {{", f'\tpattern = "{PATTERN}"', '\tcolor1 = "red"', '\tcolor2 = "white"',
                      '\tcolor3 = "yellow"', f'\tsub = {{ parent = "{parent}" }}', *layers, "}", ""])


# ---------------- conditions and flags ----------------
class Script:
    """What the countries add to EU5's scripts."""
    def __init__(self):
        self.coats, self.triggers, self.flags = [], {}, {}
        self.eu5_coats, self.eu5_triggers = definitions(COATS), definitions(TRIGGERS)

    def ranked(self, country, wanted):
        """[(flag, trigger)] of the country's EU5 flags whose trigger is wanted, least important first."""
        found = sorted(entry for entry in entries(country) if wanted(entry[2]))
        if FIRST_PRIORITY + len(found) > LAST_PRIORITY:
            raise SystemExit(f"{country}: too many land flags for the priorities left to the rulers")
        return [(coa, trigger) for _, coa, trigger in found]

    def ruled_by(self, house, dynasties):
        """The trigger for the ruler's house: EU5's where it has one."""
        houses = [f"{name}_dynasty" for name in (dynasties or house).split()]
        name = f"coa_def_{house}_{'dynasty' if len(houses) == 1 else 'houses'}_trigger"
        if name not in self.eu5_triggers:
            test = " ".join(f"dynasty:{key} ?= this" for key in houses)
            text = f"{name} = {{\n\tscope:actor.ruler.dynasty ?= {{ {test if len(houses) == 1 else f'OR = {{ {test} }}'} }}\n}}\n"
            if self.triggers.setdefault(name, text) != text:
                raise SystemExit(f"{house}: two countries give it different dynasties")
        return name

    def flag(self, country, coa, priority, triggers=()):
        lines = ["\tflag_definition = {", f"\t\tcoa = {coa}", f"\t\tpriority = {priority}"]
        if triggers:
            lines += ["\t\ttrigger = {", *(f"\t\t\t{name}" for name in triggers), "\t\t}"]
        self.flags.setdefault(country, []).append("\n".join([*lines, "\t}"]))

    def crown(self, country, house, source, dynasties, lands, arms=None, also="", bases={}):
        """The country's flags under this house, one for each (land flag, trigger).
        arms replace EU5's source, bases the land's arms below the shield."""
        layers, ruled = shield(house, source, arms or self.eu5_coats[source]), self.ruled_by(house, dynasties)
        for rank, (land, trigger) in enumerate(lands):
            name = f"{land}_king_{house}"
            self.coats.append(coat(name, bases.get(land, land), layers))
            # The house comes first: it rules out nearly every entry.
            self.flag(country, name, FIRST_PRIORITY + rank, (f"{ruled} = yes", *filter(None, (trigger, also))))

@functools.cache
def scripts():
    """folder below main_menu/common -> text"""
    script = Script()
    for module in COUNTRIES:
        module.add(script)
    return {COATS: "\n".join(script.coats), TRIGGERS: "\n".join(script.triggers.values()),
            FLAGS: "\n".join("\n".join([f"{country} = {{", *flags, "}", ""]) for country, flags in script.flags.items())}
