"""What exists in EU4: tags, cultures, religions, reforms, map areas.

Everything is read from the game files (paths: modpaths.py).
"""
import glob, json, os, re

import modpaths

EU4_GAME = modpaths.eu4_game()
LOC2PROV = modpaths.require("loc2prov")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def eu4_names(path_glob, key_re=r"(?m)^\s*([a-z][a-z0-9_]*)"):
    out = set()
    for p in glob.glob(path_glob):
        for m in re.finditer(key_re, open(p, encoding="utf-8-sig", errors="ignore").read()):
            out.add(m.group(1))
    return out

EU4_TAGS = set()
for f in glob.glob(f"{EU4_GAME}/common/country_tags/*.txt"):
    for line in open(f, errors="ignore"):
        m = re.match(r"^\s*([A-Z]{3,})\s*=", line)
        if m: EU4_TAGS.add(m.group(1))
# Historical European Tags companion mod (separate mod in repo root): bound
# same-entity tags join the tag universe (tools/historical_bound_tags.txt).
HET_DIR = os.path.normpath(os.path.join(HERE, "..", "..", "Historical European Tags"))
try:
    HISTORICAL_BOUND = [ln.strip() for ln in
                        open(os.path.join(HERE, "tools", "historical_bound_tags.txt"))
                        if ln.strip() and not ln.startswith("#")]
except OSError:
    HISTORICAL_BOUND = []
if HISTORICAL_BOUND:
    _het_tags = set()
    _het_tf = os.path.join(HET_DIR, "common/country_tags/zzz_historical_european_tags.txt")
    if os.path.exists(_het_tf):
        for line in open(_het_tf, errors="ignore"):
            _m = re.match(r"^\s*([A-Z]{3,})\s*=", line)
            if _m: _het_tags.add(_m.group(1))
    EU4_TAGS |= {t for t in HISTORICAL_BOUND if t in _het_tags}

EU4_CULTURES = eu4_names(f"{EU4_GAME}/common/cultures/*.txt") | eu4_names(f"{EU4_GAME}/common/cultures/**/*.txt")
EU4_RELIGIONS = eu4_names(f"{EU4_GAME}/common/religions/*.txt")
EU4_REFORMS = set()
for p in glob.glob(f"{EU4_GAME}/common/government_reforms/*.txt"):
    for m in re.finditer(r"(?m)^\s*([a-z][a-z0-9_]*)\s*=\s*\{", open(p, encoding="utf-8-sig", errors="ignore").read()):
        EU4_REFORMS.add(m.group(1))
EU4_GROUPS = set()

def eu4_culture_groups():
    groups = set()
    for f in glob.glob(f"{EU4_GAME}/common/cultures/*.txt"):
        s = open(f, encoding="utf-8-sig", errors="ignore").read()
        s = re.sub(r"#[^\n]*", "", s)
        depth = 0
        for m in re.finditer(r"([A-Za-z0-9_:.]+)\s*=\s*\{|\{|\}", s):
            tok = m.group(0)
            if tok == "{":
                depth += 1
            elif tok == "}":
                depth -= 1
            else:
                name = tok.split("=")[0].strip()
                if depth == 1 and re.match(r"^[a-z][a-z0-9_]*$", name):
                    groups.add(name)
                depth += 1
    return groups
EU4_GROUPS = eu4_culture_groups()

LOC2PROV_DATA = {}
LOC2PROV_REV = {}
if os.path.exists(LOC2PROV):
    try:
        LOC2PROV_DATA = json.load(open(LOC2PROV))
    except Exception:
        LOC2PROV_DATA = {}
    # Reverse map EU5 location -> EU4 province, preferring the province
    # where the location is the key/display location (exact city match)
    # over area-fallback listings that merely contain the location.
    for _tierpass in (True, False):
        for pid, entry in LOC2PROV_DATA.items():
            if not isinstance(entry, dict):
                continue
            if _tierpass and entry.get("tier") != "key/display":
                continue
            for loc in entry.get("locations", []):
                LOC2PROV_REV.setdefault(loc, int(pid))

# Hand-mapped EU5 location -> EU4 province overrides. They win over the
# fuzzy loc2prov mapping (LOC2PROV_REV) for places it gets wrong. Each was
# placed by locating the real town on EU4's provinces.bmp (map calibrated
# against known province capitals) and checked against the EU5 province:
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
LOC2PROV_REV.update(LOC_OVERRIDES)

# Historical European Tags uses Loon (2974) as the capital and core of LIM.
LOC_ALIASES = {"duren": 4768, "limbourg": 2974, "schwerin": 46, "sis": 327, "sitges": 213}

_AREA_PROVS_CACHE = None
def area_provinces():
    """EU4 area name -> province id set, parsed from map/area.txt."""
    global _AREA_PROVS_CACHE
    if _AREA_PROVS_CACHE is not None: return _AREA_PROVS_CACHE
    out = {}
    try: _s = open(os.path.join(EU4_GAME, "map", "area.txt"), encoding="utf-8-sig", errors="ignore").read()
    except OSError:
        _AREA_PROVS_CACHE = out; return out
    _s = re.sub(r"(?m)#.*$", "", _s)
    for _m in re.finditer(r"(?m)^([a-z0-9_]+)\s*=\s*\{", _s):
        _d = 0; _i = _s.find("{", _m.start()); _j = _i
        while _j < len(_s):
            if _s[_j] == "{": _d += 1
            elif _s[_j] == "}":
                _d -= 1
                if _d == 0: break
            _j += 1
        out[_m.group(1)] = {int(x) for x in re.findall(r"\d+", _s[_i+1:_j])}
    _AREA_PROVS_CACHE = out
    return out

_EU4_MAP_NAMES = None
def eu4_map_names():
    """(areas, regions, superregions) name sets from EU4 map/*.txt."""
    global _EU4_MAP_NAMES
    if _EU4_MAP_NAMES is not None:
        return _EU4_MAP_NAMES
    def keys_of(fname):
        try: s = open(os.path.join(EU4_GAME, "map", fname), encoding="utf-8-sig", errors="ignore").read()
        except OSError: return set()
        return set(re.findall(r"(?m)^([a-z0-9_]+)\s*=\s*\{", s))
    _EU4_MAP_NAMES = (keys_of("area.txt"), keys_of("region.txt"), keys_of("superregion.txt"))
    return _EU4_MAP_NAMES
