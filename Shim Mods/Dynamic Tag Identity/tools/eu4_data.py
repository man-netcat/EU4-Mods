"""What exists in EU4: tags, cultures, religions, reforms and the map.

Everything is read from the game files (paths: modpaths.py), so a name that is
not in these tables does not exist in EU4.
"""
import functools, glob, json, os, re

import modpaths

EU4_GAME = modpaths.eu4_game()
LOC2PROV = modpaths.require("loc2prov")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Companion mod in the same repository.
HET_DIR = os.path.normpath(os.path.join(HERE, "..", "..", "Historical European Tags"))


def _read(path):
    with open(path, encoding="utf-8-sig", errors="ignore") as f:
        return re.sub(r"#[^\n]*", "", f.read())

def _tree(text):
    """(depth, name, parent name) of every `name = {` block."""
    path = []
    for m in re.finditer(r"([A-Za-z0-9_:.]+)\s*=\s*\{|\{|\}", text):
        if m[0] == "}":
            if path:
                path.pop()
            continue
        if m[1]:
            yield len(path), m[1], path[-1] if path else None
        path.append(m[1])

def _blocks(folder, depth):
    """name -> parent of the blocks at one depth in the files of a folder."""
    out = {}
    for p in sorted(glob.glob(f"{EU4_GAME}/common/{folder}/*.txt")):
        for d, name, parent in _tree(_read(p)):
            if d == depth:
                out[name] = parent
    return out

def _country_tags(path):
    return set(re.findall(r"(?m)^\s*([A-Z]{3,})\s*=", _read(path)))


# ---------------- countries ----------------
def _historical_bound():
    """Tags of the Historical European Tags mod that this mod covers."""
    path = os.path.join(HERE, "tools", "historical_bound_tags.txt")
    tags = os.path.join(HET_DIR, "common/country_tags/zzz_historical_european_tags.txt")
    if not os.path.exists(path) or not os.path.exists(tags):
        return []
    return _read(path).split()

EU4_TAGS = set().union(*map(_country_tags, glob.glob(f"{EU4_GAME}/common/country_tags/*.txt")))
HISTORICAL_BOUND = _historical_bound()
EU4_TAGS |= set(HISTORICAL_BOUND)

@functools.cache
def country_color(tag):
    """The country's colour on the map (red, green, blue: 0-255), or None."""
    for root in (HET_DIR, EU4_GAME):
        for path in glob.glob(f"{root}/common/country_tags/*.txt"):
            listed = re.search(rf'(?m)^\s*{tag}\s*=\s*"([^"]+)"', _read(path))
            file = listed and os.path.join(root, "common", listed[1])
            if file and os.path.exists(file):
                color = re.search(r"(?m)^\s*color\s*=\s*\{\s*(\d+)\s+(\d+)\s+(\d+)", _read(file))
                return color and tuple(map(int, color.groups()))
    return None

# ---------------- cultures, religions, governments ----------------
_NOT_CULTURES = {"male_names", "female_names", "dynasty_names", "country", "province"}
_CULTURES = {c: g for c, g in _blocks("cultures", 1).items() if c not in _NOT_CULTURES}
EU4_CULTURES = set(_CULTURES)
EU4_GROUPS = set(_CULTURES.values())
def cultures_of(group):
    return {culture for culture, g in _CULTURES.items() if g == group}
EU4_RELIGIONS = {r for r in _blocks("religions", 1) if r != "religious_schools"}
EU4_RELIGION_GROUPS = set(_blocks("religions", 0))
EU4_REFORMS = set(_blocks("government_reforms", 0))

# ---------------- map ----------------
def culture_dynasties():
    """The dynasties that EU4 gives to new rulers, quoted in the files or not."""
    text = re.sub(r"#[^\n]*", "", _read(f"{EU4_GAME}/common/cultures/00_cultures.txt"))
    return {quoted or bare for names in re.findall(r"dynasty_names\s*=\s*\{([^}]*)\}", text)
            for quoted, bare in re.findall(r'"([^"]+)"|([^\s"]+)', names)}

def _province_lists(fname):
    text = _read(os.path.join(EU4_GAME, "map", fname))
    return {m[1]: {int(x) for x in re.findall(r"\b\d+\b", re.sub(r"color\s*=\s*\{[^}]*\}", "", m[2]))}
            for m in re.finditer(r"(?m)^\s*(\w+)\s*=\s*\{((?:[^{}]|\{[^{}]*\})*)\}", text)}

def _members(fname, suffix):
    text = _read(os.path.join(EU4_GAME, "map", fname))
    return {m[1]: set(re.findall(rf"\w+{suffix}\b", m[2]))
            for m in re.finditer(r"(?m)^(\w+)\s*=\s*\{((?:[^{}]|\{[^{}]*\})*)\}", text)}

EU4_AREAS = _province_lists("area.txt")            # area -> provinces
EU4_REGIONS = _members("region.txt", "_area")      # region -> areas
EU4_CONTINENTS = _province_lists("continent.txt")

# Hand-mapped EU5 location -> EU4 province. They win over the fuzzy loc2prov
# mapping for places it gets wrong. Each was placed by locating the real town
# on EU4's provinces.bmp and checked against the EU5 province:
#  - katzenelnbogen -> Koblenz 1760: Lower County of Katzenelnbogen
#    (St Goar / St Goarshausen); also HET KZN's core province.
#    darmstadt -> Pfalz 78: Upper County (Darmstadt, Russelsheim).
#    loc2prov put katzenelnbogen in Nassau 83 and left darmstadt unmapped.
#  - The duchy of Schleswig (EU5 slesvig_province plus Haderslev, Aabenraa,
#    Tonder) is EU4 Slesvig 13. loc2prov's `area-node` fallback sent these
#    to 1981 (Bornholm).
LOC_OVERRIDES = {"katzenelnbogen": 1760, "darmstadt": 78,
                 "flensburg": 13, "husum": 13, "eckernforde": 13,
                 "tonder": 13, "haderslev": 13, "aabenraa": 13}
# Locations loc2prov does not have. Historical European Tags uses Loon (2974)
# as the capital and core of LIM.
LOC_ALIASES = {"duren": 4768, "dusseldorf": 84, "limbourg": 2974, "schwerin": 46, "sis": 327, "sitges": 213,
               "evreux": 167}

def _locations():
    """EU5 location -> EU4 province. The province named after a location wins
    over one that merely contains it."""
    with open(LOC2PROV) as f:
        entries = [(int(pid), e) for pid, e in json.load(f).items() if isinstance(e, dict)]
    out = {}
    for named in (True, False):
        for pid, e in entries:
            if not named or e.get("tier") == "key/display":
                for loc in e.get("locations", []):
                    out.setdefault(loc, pid)
    return {**LOC_ALIASES, **out, **LOC_OVERRIDES}

LOCATION_PROVINCE = _locations()
