"""Flags with the arms of the ruler's house on a shield in the middle. Only EU4 has them.

Poland and Poland-Lithuania show their elected kings, Great Britain the houses
of Nassau (William III) and Hanover.

The land decides the quarters, the king's house the shield in the middle. Every
house in HOUSES gets a flag for Poland and one for each land flag of the
Commonwealth. Those come from the list in EU5-1444, so a new one there gets its
kings by itself, and new land arms are painted below the shield. The arms are
those of the house in EU5 (or OWN_ARMS), scaled into the shield. Jagiellon and
Piast are not in the list: under them the usual flag stays. So does the one of
an absolute monarchy. Great Britain gets one for each house in BRITISH_HOUSES
and each version of its royal arms in EU5, also after 1600, when the usual flag
is the Union Jack.

scripts() gives the three scripts that EU5 would need for this, as text. The
readers of EU5's files (coa_defs.py, eu5_data.py, port_eu5_flags.py) take them
after the real ones. Nothing is written to disk or to EU5-1444.
"""
import functools, glob, os, re

import modpaths
from parse_eu5 import block_at, blocks, read

GAME = os.path.join(modpaths.eu5_main_menu(), "common")
MOD = os.path.join(modpaths.eu5_1444_main_menu(), "common")
COATS, TRIGGERS, FLAGS = "coat_of_arms/coat_of_arms", "scripted_triggers", "flag_definitions"

# The shield is slot 2 of the pattern and its edge slot 3. HEIGHT is the size of
# the arms in it as a share of the flag. EU5 draws arms on a 3:2 canvas like the
# flag's, so the same factor on both axes keeps them in shape.
PATTERN = "pattern_special_eagle_escutcheon_heart_40.dds"
CENTER, HEIGHT = (0.5, 0.5117), 0.381

# ---------------- the houses ----------------
# name -> (EU5's arms, EU5 dynasties; "" is <name>_dynasty)
HOUSES = {
    # kings of history
    "valois": ("valois_dynasty", "valois valois_anjou valois_orleans valois_alencon"),
    "bathory": ("Bathory", ""), "vasa": ("Vasa", ""), "wisniowiecki": ("Wisniowiecki", ""),
    "sobieski": ("sobieski_dynasty", ""), "wettin": ("wettin_dynasty", ""),
    "leszczynski": ("Leszczynski", ""), "poniatowski": ("Poniatowski", ""),
    # families that the Sejm can raise from the Polish nobility
    "zamoyski": ("zamoyski_dynasty", ""), "radziwill": ("radziwill_dynasty", ""), "potocki": ("Potocki", ""),
    "lubomirski": ("Lubomirski", ""), "czartoryski": ("Czartoryski", ""), "sapieha": ("Sapieha", ""),
    "tarnowski": ("Tarnowski", ""), "teczynski": ("Teczynski", ""), "lanckoronski": ("Lanckoronski", ""),
    "mielzynski": ("Mielzynski", ""), "chodkiewicz": ("Chodkiewicz", ""), "opalinski": ("Opalinski", ""),
    "taczanowski": ("Taczanowski", ""), "pac": ("Pac", ""), "sanguszko": ("Sanguszko", ""),
    "tyszkiewicz": ("Tyszkiewicz", ""), "kurnatowski": ("Kurnatowski", ""),
    "podebrad": ("podebrad_dynasty", ""), "premyslid": ("premyslid_dynasty", ""), "gryf": ("gryf_dynasty", ""),
    # foreign houses with a throne of their own
    "habsburg": ("habsburg_dynasty", ""),
    "hohenzollern": ("hohenzollern_dynasty", "hohenzollern hohenzollern_nurnberg hohenzollern_brandenburg"),
    "wittelsbach": ("wittelsbach_dynasty", "wittelsbach wittelsbach_palatinate"),
    "bourbon": ("bourbon_dynasty", ""), "hunyadi": ("hunyadi_dynasty", ""), "rurikovich": ("rurikovich_dynasty", ""),
    "oldenburg": ("oldenburg_dynasty", ""), "savoy": ("savoy_dynasty", ""), "gonzaga": ("gonzaga_dynasty", ""),
    "trastamara": ("trastamara_dynasty", ""), "avis": ("avis_dynasty", ""), "lancaster": ("lancaster_dynasty", ""),
    "stewart": ("stewart_dynasty", ""), "burgundy": ("burgundy_dynasty", "burgundy valois_burgundy"),
    "dreux": ("dreux_dynasty", ""), "mecklenburg": ("mecklenburg_dynasty", ""), "askanier": ("askanier_dynasty", ""),
    "hessen": ("hessen_dynasty", ""), "wurttemberg": ("wurttemberg_dynasty", ""), "nassau": ("nassau_dynasty", "nassau orange"),
    "schauenburg": ("schauenburg_dynasty", ""), "egmond": ("egmond_dynasty", ""), "foix": ("foix_dynasty", ""),
    "deste": ("deste_dynasty", ""), "visconti": ("visconti_dynasty", ""), "sforza": ("sforza_dynasty", ""),
    "palaiologos": ("palaiologos_dynasty", ""), "brankovic": ("brankovic_dynasty", ""),
    "kotromanic": ("kotromanic_dynasty", ""), "draculesti": ("draculesti_dynasty", ""), "bonde": ("Bonde", ""),
    "romanov": ("romanov_dynasty", ""), "tudor": ("tudor_dynasty", ""),
}
BRITISH_HOUSES = {"nassau": HOUSES["nassau"], "hanover": ("HAN", "")}

LILIES = """colored_emblem = { texture = "ce_fleur_de_lis.dds" color1 = "yellow" color2 = "yellow"
    instance = { position = { 0.38 0.31 } scale = { 0.42 0.42 } }
    instance = { position = { 0.62 0.31 } scale = { 0.42 0.42 } }
    instance = { position = { 0.5 0.66 } scale = { 0.42 0.42 } } }"""
# Arms that differ from EU5's: the ones that this king bore in Poland, or ones
# that can still be read (or drawn at all) at the size of the shield.
OWN_ARMS = {
    # The white horse alone: the full arms can't be read at this size.
    "hanover": 'color1 = "red" colored_emblem = { texture = "ce_horse_salient_shield.dds" color1 = "white" color2 = "white" }',
    "valois": 'color1 = "blue"' + LILIES,
    "bourbon": 'color1 = "blue"' + LILIES + ' colored_emblem = { texture = "ce_bend_thin_shield.dds" color1 = "red" color2 = "red" }',
    # a gold sheaf on a bend of blue, white and red
    "vasa": """color1 = "blue"
        colored_emblem = { texture = "ce_per_bend_shield.dds" color1 = "red" color2 = "blue" }
        colored_emblem = { texture = "ce_bend_shield.dds" color1 = "white" color2 = "white" }
        colored_emblem = { texture = "ce_wheat_garb_vasa_shield.dds" color1 = "yellow" color2 = "yellow"
            instance = { position = { 0.5 0.475 } scale = { 0.9 0.9 } } }""",
    # Saxony
    "wettin": """color1 = "black"
        colored_emblem = { texture = "ce_barry_10_shield.dds" color1 = "black" color2 = "yellow" }
        colored_emblem = { texture = "ce_bend_crancelin_saxony.dds" color1 = "green" color2 = "green"
            instance = { position = { 0.5 0.5 } scale = { 0.62 1.0 } } }""",
    "leszczynski": """color1 = "yellow"
        colored_emblem = { texture = "ce_bull_head_ringed.dds" color1 = "black" color2 = "yellow_pale" color3 = "white_secondary"
            instance = { position = { 0.5 0.475 } scale = { 0.9 0.9 } } }""",
    # Austria
    "habsburg": """color1 = "red"
        colored_emblem = { texture = "ce_solid.dds" color1 = "white" instance = { position = { 0.5 0.5 } scale = { 1.0 0.33 } } }""",
    # Bavaria
    "wittelsbach": 'color1 = "white" colored_emblem = { texture = "ce_lozengy_bend_shield.dds" color1 = "blue" color2 = "white" }',
    # The bars of EU5's version are masked to a half of the arms' own pattern.
    "draculesti": """color1 = "blue"
        colored_emblem = { texture = "ce_barry_08.dds" color1 = "yellow" color2 = "green"
            instance = { position = { 0.75 0.5 } scale = { 0.5 1.0 } } }
        colored_emblem = { texture = "ce_crescent_increscent_shield_charge.dds" color1 = "white" color2 = "white"
            instance = { position = { 0.355 0.265 } scale = { 0.425 0.425 } } }
        colored_emblem = { texture = "ce_star_06.dds" color1 = "yellow" color2 = "yellow"
            instance = { position = { 0.38 0.61 } scale = { 0.375 0.375 } } }""",
}

# ---------------- the lands ----------------
# EU5's Ruthenian flags have an arch with no room for a shield: there the
# archangel takes a quarter.
QUARTERED = {"PLC_ruthenia": ("POL", "LIT", "KIE", "POL"),
             "PLC_lithuania_ruthenia": ("LIT", "POL", "KIE", "LIT")}
# A flag of the land alone asks for nothing else.
LAND_CHECK = r"coa_def_(lithuanian|\w+_ownership)_trigger"
# Great Britain's flags that are not its royal arms.
NOT_ROYAL = r"\bcoa_def_(date_after_1600|(revolutionary_)?republic_trigger)\b"
# Above all flags of the land and those of later ages, below those of a
# republic: it has no king, but EU4 knows its ruler's dynasty.
FIRST_PRIORITY, LAST_PRIORITY = 100, 149
NOT_ABSOLUTE = "NOT = { AND = { coa_def_absolutism_age_5_trigger = yes coa_def_absolute_monarchy_trigger = yes } }"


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

def ranked(country, found):
    """[(flag, trigger)], least important first."""
    if FIRST_PRIORITY + len(found) > LAST_PRIORITY:
        raise SystemExit(f"{country}: too many land flags for the priorities left to the rulers")
    return [(coa, trigger) for _, coa, trigger in sorted(found)]

def commonwealth_lands():
    return ranked("PLC", [e for e in entries("PLC")
                          if all(re.fullmatch(LAND_CHECK, check) for check in re.findall(r"(\w+)\s*=\s*yes", e[2]))])

def british_royal_arms():
    return ranked("GBR", [e for e in entries("GBR") if not re.search(NOT_ROYAL, e[2])])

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

def shield(house, coats):
    """The layers of the shield with the arms of the house."""
    source, _ = (HOUSES | BRITISH_HOUSES)[house]
    arms = parse(OWN_ARMS.get(house) or coats[source])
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

def quartered(name, quarters):
    places = (("0.0", "0.0"), ("0.5", "0.0"), ("0.0", "0.5"), ("0.5", "0.5"))
    lines = [f"{name} = {{ # room for a shield in the middle", '\tpattern = "pattern_quarterly_flag.dds"',
             '\tcolor1 = "red"', '\tcolor2 = "white"']
    lines += [f'\tsub = {{ parent = "sub_{arms}" instance = {{ scale = {{ 0.5 0.5 }} offset = {{ {x} {y} }} }} }}'
              for arms, (x, y) in zip(quarters, places)]
    return "\n".join([*lines, '\tsub = { parent = "sub_quartered_plc" color1 = "yellow" color2 = "yellow" }', "}", ""])


# ---------------- conditions and flags ----------------
def dynasties(house):
    return [f"{name}_dynasty" for name in ((HOUSES | BRITISH_HOUSES)[house][1] or house).split()]

def condition(house, known, new):
    """The trigger for the ruler's house: EU5's where it has one."""
    houses = dynasties(house)
    name = f"coa_def_{house}_{'dynasty' if len(houses) == 1 else 'houses'}_trigger"
    if name not in known:
        test = " ".join(f"dynasty:{key} ?= this" for key in houses)
        new[name] = f"{name} = {{\n\tscope:actor.ruler.dynasty ?= {{ {test if len(houses) == 1 else f'OR = {{ {test} }}'} }}\n}}\n"
    return name

def flag(coa, priority, triggers=()):
    lines = ["\tflag_definition = {", f"\t\tcoa = {coa}", f"\t\tpriority = {priority}"]
    if triggers:
        lines += ["\t\ttrigger = {", *(f"\t\t\t{name}" for name in triggers), "\t\t}"]
    return "\n".join([*lines, "\t}"])

@functools.cache
def scripts():
    """folder below main_menu/common -> text"""
    coats, known, new = definitions(COATS), definitions(TRIGGERS), {}
    coat_texts = [quartered(f"{name}_quartered", quarters) for name, quarters in QUARTERED.items()]
    # EU5 has no list for Poland; to the other two this adds.
    poland, commonwealth, britain = ["POL = {", flag("POL", 1)], ["PLC = {"], ["GBR = {"]
    def crown(country, house, lands, *others):
        """The country's flags under this house, one for each land flag."""
        layers = shield(house, coats)
        for rank, (land, trigger) in enumerate(lands):
            name = f"{land}_king_{house}"
            coat_texts.append(coat(name, f"{land}_quartered" if land in QUARTERED else land, layers))
            # The house comes first: it rules out nearly every entry.
            country.append(flag(name, FIRST_PRIORITY + rank, (f"{ruled[house]} = yes", *filter(None, (trigger, *others)))))
    ruled = {house: condition(house, known, new) for house in HOUSES | BRITISH_HOUSES}
    for house in HOUSES:
        crown(poland, house, [("POL", "")])
        crown(commonwealth, house, commonwealth_lands(), NOT_ABSOLUTE)
    for house in BRITISH_HOUSES:
        crown(britain, house, british_royal_arms())
    return {COATS: "\n".join(coat_texts), TRIGGERS: "\n".join(new.values()),
            FLAGS: "\n".join([*poland, "}", "", *commonwealth, "}", "", *britain, "}"])}
