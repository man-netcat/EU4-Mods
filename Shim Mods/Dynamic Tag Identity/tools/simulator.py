"""Names and flags of a country, computed as the shim does in the game.

name_of() and flag_of() mirror shim/names.cpp, construction.cpp and flags.cpp;
the conditions are evaluated by trigger_eval.py on a country from eu4_state.py.
"""
import colorsys, functools, glob, os, re
from typing import NamedTuple

import colonial_flags
import localisation as L
import name_blocks
from eu4_data import HERE, HET_DIR, country_color
from eu4_state import (CULTURE_GROUP, EU4_RANKS, RANK_FLOORS, REVOLUTIONARY_REFORMS, SETUP_RANKS, SUBJECT_OF,  # noqa: F401
                       game_files, history_ctx, history_ctx_at, scalar, text_value)
from parse_eu5 import parse_file
from trigger_eval import UNKNOWN, eval_trigger, overlord_of  # noqa: F401

NAME_FILES = ("dynamic_names_core.txt", "dyn_country_name_construction.txt", "dyn_country_flavor.txt")
BLOCKS = {"NAME", "ADJ", "RANK", "PREFIX", "ARTICLE"}  # variables of a construction
FLAG_FILE, REVOLUTION_FILE = "dynamic_flags_eu5.txt", "dynamic_flags_revolutionary.txt"
COLONY_FILE = "dynamic_flags_colonial.txt"


def _config():
    with open(os.path.join(HERE, "tools", "shim_config.txt")) as f:
        pairs = [line.split("#")[0].partition("=") for line in f]
    return {k.strip(): v.strip() for k, eq, v in pairs if eq}

SHIM_CFG = _config()

# ---------------- entries ----------------
def load_entries(*files):
    """entry name -> defined_text block."""
    out = {}
    for name in files:
        path = os.path.join(HERE, "customizable_localization", name)
        for block in parse_file(path).get("defined_text", []):
            out[text_value(block["name"])] = block
    return out

def entry_key(entry, tag, ctx):
    """The key of the first text whose trigger holds; "" when none does."""
    for text in entry.get("text", []) if entry else ():
        if "trigger" not in text or eval_trigger(scalar(text["trigger"]), tag, ctx):
            return text_value(text["localisation_key"])
    return ""

class Texts:
    """The localisation the game ends up with: later files win."""
    def __init__(self):
        path = f"{HERE}/localisation/dynamic_names_core_l_english.yml"
        companion = L.load_loc(sorted(glob.glob(f"{HET_DIR}/localisation/**/*.yml", recursive=True)))
        self.all = {**L.eu4_loc(), **companion, **L.load_loc([path]), **L.base_names()}

    def __call__(self, key):
        """The text of a key; the key itself when it has none (as the engine)."""
        return self.all.get(key, key)

    def resolved(self, text):
        """With `$other_key$` replaced, but not the construction's variables."""
        for _ in range(5):
            new = re.sub(r"\$(\w+)\$", lambda m: m[0] if m[1] in BLOCKS else self.all.get(m[1], m[0]), text)
            if new == text:
                break
            text = new
        return text

    def or_empty(self, key):
        return self.resolved(self.all.get(key, ""))

@functools.cache
def names():
    """(entries, texts) of the generated names."""
    return load_entries(*NAME_FILES), Texts()

# ---------------- EU4's own titles ----------------
GOVNAME_DEFS = [block for _, path in sorted(game_files("common/government_names").items())
                for blocks in parse_file(path).values() for block in blocks
                if isinstance(block, dict) and isinstance(scalar(block.get("rank")), dict)]

def with_basic_reforms(tag, ctx):
    """The country with the hidden reforms that EU4 gives by government."""
    basic = {"monarchy": {"monarchy_mechanic"}, "tribal": {"tribe_mechanic"}}.get(ctx["gov"], set())
    if tag == "JAP":  # its starting reform, which the history file leaves out
        basic = basic | {"shogunate"}
    return {**ctx, "reforms": set(ctx["reforms"]) | basic}

def eu4_govname_key(tag, ctx):
    """EU4's title for the country: the first definition that has its rank and
    whose trigger holds."""
    ctx = with_basic_reforms(tag, ctx)
    for ladder in GOVNAME_DEFS:
        key = text_value(ladder["rank"][0].get(str(ctx["rank"])))
        reform = text_value(ladder.get("government_reform"))
        if key and (not reform or reform in ctx["reforms"]) and \
                eval_trigger(scalar(ladder.get("trigger")), tag, ctx):
            return key
    return ""

@functools.cache
def _native_titles():
    with open(os.path.join(HERE, "tools", "exotic_govnames.txt")) as f:
        return set(f.read().split())

# ---------------- ranks ----------------
def virtual_name_rank(tag, eu4_rank, govname):
    """The EU5 rank for name entries: a duchy that EU4 calls County is an EU5
    county; rank_floors.txt raises some tags."""
    if eu4_rank == 1 and govname == "COUNTY":
        eu4_rank = 0
    return max(eu4_rank, RANK_FLOORS.get(tag, 0))

def virtual_flag_rank(tag, eu4_rank, development=0):
    """The EU5 rank for flag entries: the EU5 starting rank, moved as far as
    the country has moved from its EU4 starting rank. Where the two differ, a
    large development gives one more, for the step that EU4 does not have."""
    if tag not in SETUP_RANKS or tag not in EU4_RANKS:
        return eu4_rank
    shift = SETUP_RANKS[tag] - EU4_RANKS[tag]
    grown = shift != 0 and development > int(SHIM_CFG["dev_tier_step"])
    return max(0, min(3, eu4_rank + shift + grown))

def is_colony_tag(tag):
    """C00, C01, ...: a colonial nation, also after it broke away."""
    return bool(re.fullmatch(r"C\d\d", tag))

# ---------------- names ----------------
class Name(NamedTuple):
    full: str
    base: str
    adjective: str
    rank_key: str
    title: str
    construction: str
    map: str
    flavour_key: str
    prefix_key: str
    short: str = ""

def name_of(tag, ctx):
    entries, texts = names()
    ctx = with_basic_reforms(tag, ctx)
    govname = eu4_govname_key(tag, ctx)
    ctx["rank"] = virtual_name_rank(tag, ctx["rank"], govname)
    pick = lambda entry: entry_key(entries.get(entry), tag, ctx)

    base_key = pick("former_colony" if is_colony_tag(tag) else tag) or tag
    base, adjective = (texts.resolved(texts(k)) for k in (base_key, base_key + "_ADJ"))
    made_up = not texts.or_empty(base_key)
    if made_up:  # a colony: only the game's name table has its name
        base, adjective = ctx.get("table_name", ("", ""))
    # <base>_SHORT overrides the short form only; constructions keep the base.
    short = texts.or_empty(base_key + "_SHORT") or base
    construction = pick(SHIM_CFG["constr_entry"])
    rank_key, flavour_key, prefix_key = (pick(SHIM_CFG[k]) for k in (
        "rank_entry", "flavour_entry", "prefix_entry"))

    own_title = govname if govname not in _native_titles() | {"", "nogovernmentname"} else ""
    title = texts.or_empty(flavour_key or own_title or rank_key)
    prefix, noun = name_blocks.compose_title(
        texts.or_empty(prefix_key), prefix_key.endswith("_grade"), title)
    article = next(filter(None, (texts.or_empty(k + "_THE") for k in (base_key, tag))), "")
    repeated = made_up and name_blocks.repeats_title(base, noun)

    def filled(template):
        the = not article and base.startswith("The ") and "$ARTICLE$" in template
        text = name_blocks.fill_template(template, {
            "NAME": base[4:] if the else base, "ADJ": adjective, "RANK": noun, "PREFIX": prefix,
            "ARTICLE": "the" if the else article})
        return text if text and "$" not in text and not repeated else base

    return Name(filled(texts.or_empty(construction)), base, adjective, rank_key, title, construction,
                filled(texts.or_empty(construction + "_map")), flavour_key, prefix_key, short)

# ---------------- flags ----------------
@functools.cache
def flag_entries():
    return load_entries(FLAG_FILE, REVOLUTION_FILE, COLONY_FILE)

@functools.cache
def flag_manifest():
    """flag file -> the EU5 arms drawn on it."""
    with open(os.path.join(HERE, "tools", "flag_manifest.txt")) as f:
        return dict(line.split() for line in f if len(line.split()) == 2)

def known_arms():
    """Every name that flag_of() may give."""
    import coa_defs  # needs numpy
    scripted = set(coa_defs.load_defs())
    shipped = flag_manifest()
    return (scripted | {stem for stem, arms in shipped.items() if arms in scripted}
            | set(shipped.values()))

def field_for_color(red, green, blue):
    """fieldForColor in shim/colony_flags.cpp"""
    high, low = max(red, green, blue), min(red, green, blue)
    if high - low < .05 * 255:
        return "blue"
    hue = colorsys.rgb_to_hsv(red, green, blue)[0] * 360
    return "red" if hue < 25 or hue >= 320 else "yellow" if hue < 70 else "green" if hue < 165 else "blue"

def colony_flag_file(tag, ctx):
    """FlagResolver::genericColonyKey. EU4 gives a colony a shade of its overlord's
    colour; ctx["map_color"] (0-255) is for one without an overlord."""
    key = entry_key(flag_entries().get("flag_colonial"), tag, ctx) or tag
    if not key.startswith((colonial_flags.REGION, colonial_flags.FREE)):
        return key
    color = ctx.get("map_color") or country_color(ctx.get("subject_of")) or (0, 0, 255)
    key += "_" + field_for_color(*color)
    if key.startswith(colonial_flags.FREE):
        return key
    return f"{key}__{flag_file(*overlord_of(tag, ctx))}" if ctx.get("subject_of") else tag

def flag_file(tag, ctx):
    """The file in gfx/flags that the shim draws in the interface, as it logs
    it. A revolution has rules of its own (FlagResolver::revolutionaryKeyLocked),
    and all colonial nations share one entry (colonialKeyLocked)."""
    if ctx.get("is_colonial_nation") or is_colony_tag(tag):
        return colony_flag_file(tag, ctx)
    ctx = {**ctx, "rank": virtual_flag_rank(tag, ctx["rank"], ctx.get("dev", 0))}
    if not REVOLUTIONARY_REFORMS.isdisjoint(ctx.get("reforms", ())):
        key = entry_key(flag_entries().get("flag_revolutionary_" + tag), tag, ctx)
        return key if key in flag_manifest() else tag
    key = entry_key(flag_entries().get("flag_" + tag), tag, ctx) or tag
    # <TAG>.tga holds the base arms, so those arms by their own name are that file.
    return tag if key == flag_manifest().get(tag) else key

def flag_of(tag, ctx):
    """The EU5 arms the country shows."""
    key, shipped = flag_file(tag, ctx), flag_manifest()
    if key == tag or key.startswith(colonial_flags.REGION):  # the latter is made in the game
        return shipped.get(tag, key)
    # Arms named like another tag are in a longer file (flag_rules.file_name).
    return shipped[key] if key == f"{tag}_{shipped.get(key)}" else key

def picks(tag, ctx):
    """(flag, full name)"""
    return flag_of(tag, ctx), name_of(tag, ctx).full
