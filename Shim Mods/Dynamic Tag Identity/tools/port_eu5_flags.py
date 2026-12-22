#!/usr/bin/env python3
"""Port EU5 dynamic flags to EU4 Dynamic Names Core data.

Inputs (EU5 install + the EU5-1444 mod),
outputs (in this mod):
  customizable_localization/dynamic_flags_eu5.txt  (flag_<TAG> defined_text entries)
  gfx/flags/<coa_key>.tga                           (192x128 wide, converted from EU5 renders)
  tools/port_report.txt                             (unmapped triggers/definitions)

EU5 flag_definitions are priority-ordered with scripted `coa_def_*` triggers.
We expand scripted triggers, translate EU5 trigger syntax to EU4, sort by
priority descending (first match wins in EU4 defined_text, last = fallback).

Render PNGs are expected in EU5FLAGS_DIR (paths.ini eu5flags_dir, produced
by the Go exporter built from kaiser-chris/pdx-flag-builder). All machine
paths come from paths.ini / env vars via tools/modpaths.py.

Run from the mod root:  python3 tools/port_eu5_flags.py [--dry-run]
"""
import csv, re, sys, os, glob, json, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
from parse_eu5 import parse_file, flag_defs_from

import modpaths
EU5_GAME = modpaths.eu5_game()
EU5_MOD = modpaths.eu5_1444_mod()
EU4_GAME = modpaths.eu4_game()
EU5FLAGS_DIR = modpaths.optional("eu5flags_dir")
LOC2PROV = modpaths.require("loc2prov")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

UNMAPPED = object()
APPROXIMATIONS = []
SAVED_SCOPES = {}
CURRENT_CTAG = [None]

# ---------------- EU4 vocabularies ----------------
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
for f in glob.glob(f"{EU4_GAME}/common/cultures/*.txt"):
    s = open(f, encoding="utf-8-sig", errors="ignore").read()
    # top-level groups are indented one level under a group definition: heuristic - names before first culture defs are hard; use known file parse below
# culture groups: nested one level (group = { culture = {} ... }) - collect via brace depth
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
def _area_provinces():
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

_setup_info_cache = None
def setup_country_info():
    """EU5 setup per-code rank tier + include templates, from
    main_menu/setup/1337/10_countries.txt (EU5-1444 first, then vanilla).
    Returns {code: {"rank": 0-3, "includes": [...]}}."""
    global _setup_info_cache
    if _setup_info_cache is not None:
        return _setup_info_cache
    info = {}
    for path in (f"{EU5_MOD}/main_menu/setup/1337/10_countries.txt",
                 f"{EU5_GAME}/main_menu/setup/1337/10_countries.txt"):
        try:
            lines = open(path, errors="ignore").read().splitlines()
        except OSError:
            continue
        cur = None
        cur_indent = None
        for line in lines:
            m = re.match(r"^(\s*)([A-Z][A-Z0-9_]{1,}) = \{", line)
            if m:
                ind = len(m.group(1).expandtabs(4))
                if cur is None or ind <= cur_indent:
                    cur = m.group(2); cur_indent = ind
                    info.setdefault(cur, {}).setdefault("includes", [])
                    continue
            if cur is None:
                continue
            rm = re.search(r"\bcountry_rank = rank_(county|duchy|kingdom|empire)\b", line) or \
                 re.search(r"(?<![A-Za-z_])rank = rank_(county|duchy|kingdom|empire)\b", line)
            if rm and "rank" not in info[cur]:
                info[cur]["rank"] = {"county": 0, "duchy": 1, "kingdom": 2, "empire": 3}[rm.group(1)]
            im = re.search(r'include = "([^"]+)"', line)
            if im:
                info[cur]["includes"].append(im.group(1))
    _setup_info_cache = info
    return info

def eu5_gov_class(includes):
    """EU5 setup include templates -> EU4 government class (coarse)."""
    j = " ".join(includes).lower()
    if "bishopric" in j:
        return "theocracy"
    if "republic" in j:
        return "republic"
    if "tribe" in j and "monarchy" not in j and "principality" not in j:
        return "tribal"
    if any(k in j for k in ("monarchy", "principality", "clan", "horde", "sultanate", "kingdom", "empire")):
        return "monarchy"
    return None

REFORM_APPROX = {
    "pirate_brethren_reform": "OR = { has_reform = pirate_republic_reform has_reform = pirate_king_reform }",
    "french_centralized_monarchy": "has_reform = absolutist_france_reform",
    "centralization_of_power_act": "has_reform = absolutist_france_reform",
    # EU5 military_order_reform == EU4 monastic_order_reform (TEU/LIV/KNI
    # carry it in EU4 history). Exact mapping preserves EU5 exclusivity
    # (order rank texts before bishopric texts in country_ranks).
    "military_order_reform": "has_reform = monastic_order_reform",
    "nutsaldom": "government = tribal",
    "ambrosian_republic_reform": "has_reform = ambrosian_republic",
}

# ---------------- translation tables ----------------
# EU5 age -> EU4 ages meaning "this age or later" (EU4 ages start at discovery)
AGE_MAP = {
    "age_1_traditions": ["age_of_discovery", "age_of_reformation", "age_of_absolutism", "age_of_revolutions"],
    "age_2_renaissance": ["age_of_discovery", "age_of_reformation", "age_of_absolutism", "age_of_revolutions"],
    "age_3_discovery": ["age_of_discovery", "age_of_reformation", "age_of_absolutism", "age_of_revolutions"],
    "age_4_reformation": ["age_of_reformation", "age_of_absolutism", "age_of_revolutions"],
    "age_5_absolutism": ["age_of_absolutism", "age_of_revolutions"],
    "age_6_revolutions": ["age_of_revolutions"],
}
AGE_EXACT = {
    "age_1_traditions": None,
    "age_2_renaissance": None,
    "age_3_discovery": "age_of_discovery",
    "age_4_reformation": "age_of_reformation",
    "age_5_absolutism": "age_of_absolutism",
    "age_6_revolutions": "age_of_revolutions",
}
RELIGION_GROUP_MAP = {
    "buddhist": "eastern", "dharmic": "eastern", "christian": "christian",
    "muslim": "muslim", "pagan": "pagan", "eastern": "eastern", "jewish": "pagan",
    "zoroastrian_group": "zoroastrian_group",
}
GOV_TYPE_MAP = {
    "monarchy": ("government", "monarchy"),
    "republic": ("government", "republic"),
    "theocracy": ("government", "theocracy"),
    "steppe_horde": ("has_reform", "steppe_horde"),
    "tribal": ("government", "tribal"),
    "native": ("government", "native"),
}
# EU5 ranks are one higher than EU4's (EU5 county=1 ~ EU4 local=0).
RANK_MAP = {"rank_empire": 3, "rank_kingdom": 2, "rank_duchy": 1, "rank_county": 0, "rank_principality": 0}
# Same code, different country in EU4 vs EU5 (verified by name/setup checks).
SKIP_TAGS = {"ACH", "ARB", "BIJ", "BRR", "CEP", "CHE", "CHI", "CHL", "CNN", "COB", "FLO", "FRM",
             "GAZ", "HDA", "JAI", "LUB", "MGE", "MIS", "NSS", "PAD", "SAL", "SHO", "SLO", "SOM", "TRS", "VER", "YUA"}
# EU5 flag-list name -> EU4 tag (verified identities).
# PAD is Padua in EU5 and Paderborn in EU4.
# FLO is Florida and VER is Verden in EU4.
TAG_REMAP = {"CHI_Ming": "MNG", "JOE": "KOR", "MLL": "MJO", "PAD": "PDV",
             "FLO": "LAN", "VER": "VRN",
             "SFC": "ALS",  # Strasbourg; Alsace (ELS) has its own arms.
             # EU5 Kulmbach is the Hohenzollern margraviate = HET Bayreuth (BYT)
             "KUL": "BYT",
             # EU5-1444 formables added for EU4 Japanese tags with no EU5 equivalent
             "GHJ": "HJO", "KGM": "MAE"}
# EU5 coa key -> stem, per EU4 tag. Use the EU4 country stems for remapped
# tags. A coa named like its tag needs its own stem when it is not the tag's
# base flag, or <TAG>.tga (the base) would be drawn in its place.
FLAG_STEMS = {"ALS": {"SFC": "ALS", "SFC_bishopric": "ALS_bishopric"},
              "BEL": {"BEL_brabant": "BEL", "BEL": "BEL_tricolor"},
              "BYT": {"KUL": "BYT", "KUL_brandenburg": "BYT_brandenburg"},
              "ITA": {"ITA": "ITA_ghibelline"},
              "LAN": {"FLO": "LAN"},
              "PDV": {"PAD": "PDV"},
              "VEN": {"VEN": "VEN_war"},
              "VRN": {"VER": "VRN"}}

# EU5's Guelph and Ghibelline parties, read from vanilla EU4 diplomacy.
# These are the only definitions; every party flag expands one of them.
# The Ghibelline ties are those of vanilla's will_leave_for_shadow_kingdom_
# trigger; reined_in_for_shadow_kingdom is set when the emperor beats an
# Italian prince in war. As in EU5 the parties are Christian and Italian,
# exclude each other, and also admit the emperor as a Ghibelline.
GHIBELLINE_TRIGGER = (
    "AND = { religion_group = christian hre_size = 1 OR = { is_emperor = yes "
    "AND = { capital_scope = { region = italy_region } OR = { "
    "is_subject_of = emperor alliance_with = emperor "
    "has_opinion = { who = emperor value = 150 } "
    "AND = { is_part_of_hre = yes has_country_flag = reined_in_for_shadow_kingdom } "
    "} } } }")
GUELPH_TRIGGER = (
    "AND = { religion_group = christian exists = PAP "
    "capital_scope = { region = italy_region } OR = { "
    "is_subject_of = PAP alliance_with = PAP is_papal_controller = yes "
    "has_opinion = { who = PAP value = 150 } } "
    "NOT = { " + GHIBELLINE_TRIGGER + " } }")
INTERNATIONAL_ORGANIZATIONS = {
    "hre": "is_part_of_hre = yes",
    "ghibellines_io": GHIBELLINE_TRIGGER,
    "guelphs_io": GUELPH_TRIGGER,
}
# EU4 tag -> EU5 def key for base flags (verified identities).
ACCOUNT_REMAP = {"GLG": "GLO", "TRS": "TIS", "SHY": "UZB", "GOL": "GTH", "MYR": "YER",
                 "ALT": "YMS", "CAB": "KGN", "CHE": "GDW",
                 "ATW": "TIO", "MAH": "MCN", "NTZ": "NCZ", "PEQ": "PQT", "POW": "TSN",
                 "OSA": "WZZ", "HNI": "CAD", "MCA": "ZIP", "ZUL": "NGU",
                 "KIK": "LBA", "KLD": "LBA", "KZB": "LBA", "TOT": "TOT", "HDA": "XDA",
                 "CCM": "IZT", "LAC": "LAC", "NAH": "DNE",
                 "MOH": "KKA", "ONE": "ONY", "SEN": "ONN", "CAY": "GYO", "AGG": "ATG",
                 "CAQ": "CSQ", "COF": "CFQ", "EJZ": "HUR", "HWK": "HAT", "KRC": "SNC",
                 "LAK": "LKT", "NAK": "NKW", "NJR": "YAM", "OSH": "OSG", "QUI": "QUZ",
                 "TLA": "YPZ", "ZIM": "MUP",
                 "BEU": "TDG", "CEY": "KTE", "AVI": "VNS", "AMA": "AMO", "BPI": "BIP",
                 "KAF": "GAZ", "KNO": "KOO", "MAT": "MLN", "MSY": "MSS", "SIS": "MIH",
                 "TAU": "TNG", "HED": "MEC", "ALH": "JRW", "JAN": "SHR", "KRK": "SMV",
                 "GOC": "RCH", "CGS": "ZHU",
                 "ADE": "RAS", "ANN": "DAI", "TOK": "DAI", "GZI": "ZMW", "MON": "ZTA", "YOR": "RDY",
                 "PGS": "PGS", "SLO": "SLO",
                 "ABI": "MCG", "ATA": "MCG", "AGQ": "WSK", "CAO": "CHK", "CCA": "TSO",
                 "CHV": "CKC", "CIA": "OTL", "GUA": "NDV", "HST": "TZH", "ICH": "OCT",
                 "KMC": "ITM", "KSI": "TUC", "KSK": "KKH", "LRI": "LCK", "MMI": "AKG",
                 "RTT": "RTP", "SAL": "LHT", "SDY": "CUT", "SUS": "AKY", "ABE": "SOK",
                 "TSC": "SKR", "OTT": "ODW", "WEN": "WRO", "TTT": "PUH", "TNK": "RUA",
                 "VNL": "TOV", "CRE": "MCG", "CHY": "TTS",
                 "ASU": "ATS", "KOR": "JOE", "BYT": "KUL", "LUB": "LBA",
                 # 2026-12-15 rebinds of formerly nobound tags (tag_index
                 # bound/defkey/verdict evidence): endonym same-code
                 # identities + different-code countries/pops.
                 "KAS": "YKD", "KER": "KER", "CSU": "CSU", "CTM": "CTM",
                 "CYA": "CYA", "MBL": "BHP", "BSH": "BKA", "KLK": "KHL",
                 "TON": "TPN", "OTO": "XIL", "MAD": "MAB", "HDR": "KTH",
                 "SIB": "SBR", "ATT": "AGW", "KSP": "KPK", "STA": "STD",
                 "TAK": "NKH", "PTG": "POT", "CAD": "KDW", "PEO": "PEO",
                 "MIK": "MIK", "CHO": "CHC", "MLS": "MLS", "NTC": "NST",
                 "TAH": "TRT", "MSC": "XUM", "BHU": "LMN",
                 # TEU: stem holds plain TEU starting arms (BUR pattern);
                 # TEU_simple becomes a variant file.
                 "TEU": "TEU",
                 # LVA: stem holds plain LVA Livonia arms (TEU pattern).
                 "LVA": "LVA",
                 # LIV: stem holds plain LIV theocracy arms (starting
                 # pick for EU4 Livonian Order); LVA def is fallback.
                 "LIV": "LIV",
                 # ADU: stem holds plain ADU Al-Andalus arms (monarchy
                 # pick); ADU_ancient is fallback variant.
                 "ADU": "ADU",
                 # ROM: plain ROM def is the Roman Empire arms (EU5
                 # ROM formable restore); stem holds it.
                 "ROM": "ROM",
                 # NOV: stem holds plain NOV republic arms (starting
                 # pick); NOV_panther is fallback variant.
                 "NOV": "NOV",
                 # Stem-art audit 2026-12-16: plain def is the 1444
                 # starting pick (simulator dyn == tag) but stem file
                 # held the lowest-priority fallback variant instead.
                 "ALE": "ALE", "BOU": "BOU", "BYZ": "BYZ", "CRI": "CRI",
                 "ICE": "ICE", "KOL": "KOL", "MUN": "MUN", "SIC": "SIC",
                 "TRI": "TRI"}
# Flag-only ties (NOT name binds: port_eu5_names.bind must not pick these
# EU5 entries; tag_index bound still drives names/zz bases):
#  KHA Mongolia -> EU5-1444 IMP (Imperial Yuan at Karakorum, Taisun Khan)
#    instead of the EU5-vanilla MGE bendy banner. Name bound stays MGE.
#  KHO Khorasan -> EU5-1444 TIG (Khurasan Timurids, Nishapur, Shah Rukh)
#    instead of the EU5 KHO Khoshut def. Name bound follows (see index).
#  LDK Ladakh -> EU5 MAR (Maryul/Ladakh; EU5-1444 Ladakh country, Leh/Shey)
#    instead of the EU5-vanilla LDK code (no scripted def). Name stays LDK.
#  QOM Ajam -> EU5-1444 TII (Iraq-i Ajam, Qom). FRS Fars -> EU5-1444 TIF
#    (Fars Timurids, Shiraz). AFG Afghanistan -> EU5-1444 TIK (Kabul
#    Timurids, Kabul). Name bounds follow in tag_index.
FLAG_TIE = {"KHA": "IMP", "KHO": "TIG", "LDK": "MAR",
            "QOM": "TII", "FRS": "TIF", "AFG": "TIK", "MLK": "KCN", "HRZ": "HUM",
            "HSC": "MOY",
            # NHX Orochoni -> EU5 ORC Oroch (lower-Amur Oroch people;
            # EU5 vanilla scripted def, unbound by any EU4 tag, absent
            # in EU5-1444 so vanilla fallback. NHX provinces (Iman,
            # Ulch, Wolanhe) match ORC pop territory; ORQ Oroqen sits
            # on the upper Amur/Zeya instead.)
            # Flag-only tie; name bound NHX in index.
            "NHX": "ORC",
            # SPI Sardinia-Piedmont -> EU5 SAR_piedmont formable def
            # (scripted Piedmont-Sardinia 18th c.); PIE was wrong entity.
            "SPI": "SAR_piedmont",
            # QNG Qing -> EU5 CHI def ("China - Qing" scripted dragon);
            # QNG itself has no EU5 def (template art was invented).
            "QNG": "CHI",
            # LAE (EU4 Latin Empire) -> EU5 LAT scripted cross def;
            # EU5 has no LAE code (LAT is the formable Latin Empire).
            # Flag-only tie; name bound LAE in index.
            "LAE": "LAT",
            # AVE shares England's default artwork, never its dynamic list.
            "AVE": "ENG_quarterly_france_ancient"}

def verify_tie_uniqueness():
    """Fail generation if a FLAG_TIE target EU5 code is already bound to a
    different EU4 tag in tools/tag_index.tsv (bound column).

    A manual flag tie must not steal another tag's EU5 entity (e.g. tying
    NHX to HXI, which is bound by MHX). Allowed claimants of the target
    code: the source tag itself, the EU4 namesake tag (tag == target
    code), and tags tied/remapped to the same target. ACCOUNT_REMAP is
    not checked: remap groups share targets by design."""
    bound_by_code = {}
    with open(os.path.join(HERE, "tools", "tag_index.tsv")) as _f:
        _hdr = _f.readline().rstrip("\n").split("\t")
        _ti, _bi = _hdr.index("tag"), _hdr.index("bound")
        for _ln in _f:
            _p = _ln.rstrip("\n").split("\t")
            if len(_p) == len(_hdr) and _p[_bi]:
                bound_by_code.setdefault(_p[_bi], []).append(_p[_ti])
    _ties = dict(ACCOUNT_REMAP)
    _ties.update(FLAG_TIE)
    _problems = []
    for _src, _dst in FLAG_TIE.items():
        for _other in bound_by_code.get(_dst, []):
            if _other != _src and _other != _dst and _ties.get(_other) != _dst:
                _problems.append(
                    f"FLAG_TIE {_src}->{_dst}: {_dst} already bound to {_other}")
    if _problems:
        raise SystemExit("tag connection uniqueness violations:\n" +
                         "\n".join(sorted(_problems)))
    print(f"tie uniqueness: OK ({len(FLAG_TIE)} FLAG_TIEs checked)")

# EU5 culture -> EU4 culture renames (EU4 spellings differ).
CULTURE_ALIASES = {"portuguese": "portugese", "castilian": "castillian",
                   "kyrgyz": "kirgiz"}
# EU5 gfx_culture_applicable values that live on RELIGION entries (EU5
# religions carry *_gfx tags): translate to EU4 religion conditions.
GFX_RELIGION_MAP = {
    "christian_gfx": "religion_group = christian",
    "western_christian_gfx": "religion_group = christian",
    "eastern_christian_gfx": "religion_group = christian",
    "catholic_gfx": "religion = catholic",
    "protestant_gfx": "OR = { religion = protestant religion = reformed religion = anglican }",
    "orthodox_gfx": "religion = orthodox",
    "muslim_gfx": "religion_group = muslim",
    "abrahamic_gfx": "OR = { religion_group = christian religion_group = muslim religion = jewish }",
    "dharmic_gfx": "religion_group = dharmic",
    "buddhist_gfx": "religion = buddhist",
    "judaism_gfx": "religion = jewish",
    "shinto_gfx": "religion = shinto",
    "sikhism_gfx": "religion = sikh",
    "folk_european_coa_gfx": "religion_group = pagan",
    "folk_african_gfx": "religion_group = pagan",
}
# Obscure religion-gfx tags (andean/argentinian/... coa families): EU4
# culture approximations (filtered to real EU4 cultures at use).
GFX_FALLBACK_CULTURES = {
    "andean_coa_gfx": ["aimara", "quechua", "inca", "chimu", "chachapoya", "huanca", "chanchan"],
    "argentinian_coa_gfx": ["mapuche", "tehuelche", "guarani"],
    "colombian_coa_gfx": ["muisca", "chibcha", "panama", "zenu"],
    "ecuadorian_coa_gfx": ["cara", "quitu", "canari"],
}
_gfx_culture_map_cache = None
def gfx_culture_map():
    """EU5 gfx tag -> sorted EU4 culture list, from EU5 culture-entry
    `tags = { ..._gfx }` lists mapped culture-by-culture to EU4 cultures
    (strip _culture suffix, CULTURE_ALIASES, membership in EU4_CULTURES).
    Returns {} entries for tags with no EU4-mappable culture."""
    global _gfx_culture_map_cache
    if _gfx_culture_map_cache is not None:
        return _gfx_culture_map_cache
    def brace_body(s, start):
        d = 0; in_str = False
        for k in range(start, len(s)):
            c = s[k]
            if c == '"': in_str = not in_str
            elif not in_str:
                if c == "{": d += 1
                elif c == "}":
                    d -= 1
                    if d == 0: return s[start+1:k]
        return ""
    raw = {}
    for root in (f"{EU5_GAME}/in_game/common/cultures", f"{EU5_MOD}/in_game/common/cultures"):
        for p in sorted(glob.glob(root + "/*.txt")):
            try: s = open(p, encoding="utf-8-sig", errors="ignore").read()
            except OSError: continue
            s = re.sub(r"(?m)#.*$", "", s)
            for m in re.finditer(r"(?m)^\s*(?:REPLACE:)?([a-z0-9_]+)\s*=\s*\{", s):
                body = brace_body(s, s.find("{", m.start()))
                tm = re.search(r"tags\s*=\s*\{([^}]*)\}", body)
                if not tm: continue
                for t in tm.group(1).split():
                    if t.endswith("_gfx"):
                        raw.setdefault(t, set()).add(m.group(1))
    out = {}
    for tag, cultures in raw.items():
        mapped = set()
        for c in cultures:
            base = c[:-8] if c.endswith("_culture") else c
            base = CULTURE_ALIASES.get(base, base)
            if base in EU4_CULTURES: mapped.add(base)
            elif c in EU4_CULTURES: mapped.add(c)
        out[tag] = sorted(mapped)
    _gfx_culture_map_cache = out
    return out
# Same-code identities verified via setup culture/religion/colour despite
# name differences (used by flags accounting and the name porter).
IDENTITY_OK = {"GEL", "CRT", "KRY", "ACH", "AUG", "HSN", "MAM",
               "AYD", "ERE", "FRI", "ORM", "PCJ", "PEG", "ARK", "AFA", "CHR",
               "GUR", "KNI", "MGE", "MLB", "SUL", "MGD", "COI", "MIX", "ZAP",
               "ACO", "PIM"}
# EU5 language -> EU4 OR of primary_culture
LANGUAGE_CULTURES = {
    "brythonic_language": ["welsh", "cornish", "breton"],
    "hibernian_language": ["irish", "highland_scottish"],
    "gaelic_language": ["irish", "highland_scottish"],
    "latin_language": ["__GROUP__:latin"],
    "greek_language": ["greek"],
    "arabic_language": ["__GROUP__:arabic"],
    "spanish_language": ["castilian", "catalan", "galician", "asturian"],
    "french_language": ["cosmopolitan_french", "normand", "wallonian", "burgundian"],
    "occitan_language": ["occitan", "gascon", "provencal"],
    "german_language": ["__GROUP__:germanic"],
    "dutch_language": ["dutch", "flemish", "frisian", "gelrian", "hollander", "brabander"],
    "flemish_language": ["flemish", "dutch"],
    "english_language": ["english", "anglois", "northumbrian"],
    "scottish_language": ["highland_scottish", "lowlander"],
    "danish_language": ["danish"],
    "scandinavian_language": ["__GROUP__:scandinavian"],
    "swedish_language": ["swedish"],
    "norwegian_language": ["norwegian"],
    "finnish_language": ["finnish"],
    "portuguese_language": ["portugeuse", "galician"],
    "italian_language": ["__GROUP__:latin"],
    "castilian_language": ["castilian"],
    "chinese_language": ["__GROUP__:east_asian"],
    "kipchak_language": ["kirgiz", "crimean"],
    "japanese_language": ["japanese"],
    # EU5 turkish_language dialects: turkish_dialect (turkish_culture ->
    # EU4 turkish) + turkmen_dialect (turkmen/turkoman/qashqai cultures
    # -> EU4 turkmeni). Azeri is a separate EU5 language, excluded.
    # Missing here previously made rank_duchy_turkish untranslatable, so
    # it fell to the is_year=9999 sentinel and Anatolian Beyliks showed
    # as Emirate (CND/KAR/...).
    "turkish_language": ["turkish", "turkmeni"],
    "persian_language": ["persian"],
}
# EU5 culture group name -> EU4 expression (list of trigger texts, OR-ed by caller if needed)
GROUP_MAP = {
    "british_group": "british", "netherlandish_group": "__OR_PRIMARY__:dutch,flemish,frisian",
    "celtic_group": "__OR_PRIMARY__:welsh,cornish,breton,irish,highland_scottish",
    "hibernian_group": "__OR_PRIMARY__:irish,highland_scottish",
    "scottish_group": "__OR_PRIMARY__:highland_scottish,lowlander",
    "spanish_group": "iberian", "germanic_group": "germanic",
    "german_group": "germanic",
    "japanese_group": "__OR_PRIMARY__:japanese,togoku,kyushuan",
    "slavic_group": "slavic", "east_slavic_group": "east_slavic", "west_slavic_group": "west_slavic",
    "south_slavic_group": "south_slavic", "byzantine_group": "byzantine",
    "greek_group": "byzantine", "arabic_group": "__GROUP__:arabic",
    "iberian_group": "__OR_PRIMARY__:castillian,catalan,galician,andalucian,portugese",
    "french_group": "__OR_PRIMARY__:french",
    "hungarian_group": "__OR_PRIMARY__:hungarian",
    "mongolian_group": "__OR_PRIMARY__:mongol,khalkha",
    "italian_group": "__OR_PRIMARY__:tuscan,venetian,neapolitan,sicilian,lombard,ligurian,piedmontese,sardinian",
    "latin_group": "latin",
    "lithuanian_group": "__OR_PRIMARY__:lithuanian,latgalian,prussian",
}
# EU5 dynasty key -> EU4 dynasty display name (checked against EU4 usage)
DYNASTY_MAP = {
    "anjou_dynasty": "d'Anjou", "valois_anjou_dynasty": "de Valois", "valois_dynasty": "de Valois",
    "valois_burgundy_dynasty": "de Bourgogne", "burgundy_dynasty": "de Bourgogne",
    "dampierre_dynasty": "Dampierre", "capet_dynasty": "Capetian", "capetian_dynasty": "Capetian",
    "barcelona_dynasty": "d'Aragó", "fadrique_dynasty": "Fadrique", "urgell_dynasty": "Urgell",
    "aragon_dynasty": "Barcelona", "castile_dynasty": "de Trastámara", "transtamara_dynasty": "de Trastámara",
    "avis_dynasty": "de Avis", "bourgogne_dynasty": "de Bourgogne", "habsburg_dynasty": "von Habsburg",
    "medici_dynasty": "de' Medici", "scala_dynasty": "della Scala", "pepoli_dynasty": "Pepoli",
    "basarab_dynasty": "Basarab", "bjalbo_dynasty": "Bjälbo", "askanier_dynasty": "Askanier",
    "ascania_dynasty": "Askanier", "wittelsbach_dynasty": "von Wittelsbach", "wettin_dynasty": "von Wettin",
    "balliol_dynasty": "Balliol", "o_conchobair_dynasty": "O'Conor", "hetumids_dynasty": "Het'umids",
    "schauenburg_dynasty": "von Schauenburg", "mecklenburg_dynasty": "von Mecklenburg",
    "megas_komnenos_dynasty": "Komnenos", "marinid_dynasty": "Marinid",
    "palaeologos_dynasty": "Palaiologos", "palaiologos_monferrato_dynasty": "Palaiologos",
    "ottoman_dynasty": "Osmanoglu", "tudor_dynasty": "Tudor",
    "plantagenet_dynasty": "Plantagenet", "york_dynasty": "York", "lancaster_dynasty": "Lancaster",
    "stewart_dynasty": "Stuart", "bruce_dynasty": "Bruce", "oldenburg_dynasty": "von Oldenburg",
    "vasa_dynasty": "Vasa", "jagiellon_dynasty": "Jagiellon", "luxembourg_dynasty": "von Luxemburg",
    "nassau_dynasty": "von Nassau",
    "egmond_dynasty": "van Egmond", "julich_dynasty": "van Jülich-Hengebach",
    "piast_dynasty": "Piast", "premyslid_dynasty": "Premyslid", "aragonese_dynasty": "Barcelona",
    "navarre_dynasty": "Jimenez", "jimenez_dynasty": "Jimenez", "trgstamara_dynasty": "de Trastámara",
    "savoy_dynasty": "di Savoia", "dreux_dynasty": "de Dreux", "artois_dynasty": "Artois",
    "savoie_carignan_dynasty": "Savoy-Carignan", "visconti_dynasty": "Visconti",
    "savoie_vaud_dynasty": "Savoy", "tocco_dynasty": "Tocco", "cerda_dynasty": "Cerda",
    "lodi_dynasty": "Lodi", "yamato_dynasty": "Yamato",
    "savoie_vaud_dynasty": "Savoy", "tocco_dynasty": "Tocco", "cerda_dynasty": "Cerda",
    "lodi_dynasty": "Lodi", "yamato_dynasty": "Yamato",
    "langah_dynasty": "Langa",
    "ashikaga_dynasty": "Ashikaga",
    "burgundy_castile_dynasty": "Burgundy-Castile",
    "trastamara_dynasty": "de Trastámara", "manuel_dynasty": "Manuel",
    "valencia_campos_dynasty": "Valencia", "enriquez_dynasty": "Enriquez",
    "enriquez_castile_dynasty": "Enriquez", "castile_ponthieu_dynasty": "Ponthieu",
    "sanchez_castile_dynasty": "Sanchez", "tellez_castile_dynasty": "Tellez",
    "savoy_achaia_dynasty": "Savoy", "deste_dynasty": "d'Este", "palaiologos_dynasty": "Palaiologos",
    "hunyadi_dynasty": "Hunyadi", "gediminid_dynasty": "Jagiellon", "percy_dynasty": "Percy",
    "o_brien_dynasty": "O'Brien",
    "bourbon_dynasty": "de Bourbon", "capet_dynasty": "Capetian", "de_evreux_dynasty": "d'Evreux",
    "valois_orleans_dynasty": "de Valois", "valois_alencon_dynasty": "de Valois",
    "nasser_dynasty": "Nasrid", "merinid_dynasty": "Marinid", "hafsids_dynasty": "Hafsid",
    "yi_dynasty": "Yi", "wang_dynasty": "Wang", "jochi_dynasty": "Genghisid",
    "wattasid_dynasty": "Marinid", "hafsid_dynasty": "Hafsid",
    "zayyanid_dynasty": "Zayyanid", "nasrid_dynasty": "Nasrid",
    "giray_dynasty": "Giray", "ottomans_dynasty": "Osmanoglu",
    "rinpungpa_dynasty": "Rinpungpa", "phagmodrupa_dynasty": "Lang",
    # Added from audit_dynasties evidence (EU4 1444 ruler dynasty strings):
    "burgundy_portuguese_dynasty": "de Avis", "gryf_dynasty": "Gryf",
    "rasulid_dynasty": "Rasulid", "lusignan_dynasty": "de Lusignan",
    "borjigin_dynasty": "Borjigin", "timurid_dynasty": "Timurid",
    "o_donnell_dynasty": "Ó Domhnaill", "o_neill_dynasty": "O'Neill",
    "wittelsbach_palatinate_dynasty": "von Wittelsbach",
    "saadi_dynasty": "Saadi", "saadiid_dynasty": "Saadi", "saedisid_dynasty": "Saadi",
    "dughlat_dynasty": "Dughlat", "frankopan_dynasty": "Frankopan",
    "hohenzollern_dynasty": "von Hohenzollern",
    "hohenzollern_brandenburg_dynasty": "von Hohenzollern",
    "hohenzollern_nurnberg_dynasty": "von Hohenzollern",
}
SUBJECT_TYPE_MAP = {
    "vassal": "is_subject_of_type = vassal",
    "colonial_nation": "is_colonial_nation = yes",
    "conquistador": "is_colonial_nation = yes",
    "trade_company": "has_reform = trade_company_government",
}

# ---------------- EU5 scripted triggers ----------------
def load_scripted_triggers():
    """Extract top-level coa_* trigger definitions by brace counting
    (robust against odd syntax elsewhere in the files). Vanilla main_menu
    wins over vanilla in_game (the in_game copies use a different scope
    dialect); the mod overwrites both."""
    from parse_eu5 import Parser, tokenize
    def load_paths(paths, into, overwrite):
        for p in paths:
            try:
                text = open(p, encoding="utf-8-sig", errors="ignore").read()
            except Exception:
                continue
            text = re.sub(r"(?m)^@.*$", "", text)
            for m in re.finditer(r"(?m)^(coa_(?:def_)?[A-Za-z0-9_]+)\s*=\s*\{", text):
                name = m.group(1)
                if name in into and not overwrite:
                    continue
                brace = text.index("{", m.start())
                depth, j = 0, brace
                while j < len(text):
                    if text[j] == "{": depth += 1
                    elif text[j] == "}":
                        depth -= 1
                        if depth == 0: break
                    j += 1
                body = text[brace+1:j]
                try:
                    parsed = Parser(tokenize(body)).parse_block()
                except Exception:
                    continue
                into[name] = [parsed]
        return into

    trig = {}
    load_paths(glob.glob(f"{EU5_GAME}/main_menu/common/scripted_triggers/*.txt"), trig, overwrite=True)
    load_paths(glob.glob(f"{EU5_GAME}/in_game/common/scripted_triggers/*.txt"), trig, overwrite=False)
    load_paths(glob.glob(f"{EU5_MOD}/main_menu/common/scripted_triggers/*.txt"), trig, overwrite=True)
    load_paths(glob.glob(f"{EU5_MOD}/in_game/common/scripted_triggers/*.txt"), trig, overwrite=False)
    return trig

SCRIPTED = load_scripted_triggers()

def _load_age_years():
    """EU5 age start years (mod age file wins over vanilla per age)."""
    years = {}
    for root in (f"{EU5_GAME}/in_game/common/age", f"{EU5_MOD}/in_game/common/age"):
        for path in sorted(glob.glob(f"{root}/*.txt")):
            cur = None
            for line in open(path, errors="ignore"):
                m = re.match(r"^(age_[a-z0-9_]+)\s*=\s*\{", line)
                if m:
                    cur = m.group(1)
                    continue
                if cur:
                    ym = re.search(r"^\s*year\s*=\s*(\d+)", line)
                    if ym:
                        years[cur] = int(ym.group(1))
                        cur = None
    return years

AGE_YEARS = _load_age_years()
# coa_def age-gate scripted triggers -> EU4 is_year threshold (EU4 is_year
# is >= : is_year = Y means current year at least Y)
AGE_TRIGGER_YEARS = {
    "coa_def_renaissance_age_2_trigger": AGE_YEARS.get("age_2_renaissance"),
    "coa_def_discovery_age_3_trigger": AGE_YEARS.get("age_3_discovery"),
    "coa_def_reformation_age_4_trigger": AGE_YEARS.get("age_4_reformation"),
    "coa_def_absolutism_age_5_trigger": AGE_YEARS.get("age_5_absolutism"),
    "coa_def_revolutions_age_6_trigger": AGE_YEARS.get("age_6_revolutions"),
}

# ---------------- translator ----------------
class Unmapped(Exception):
    pass

def scalar(v):
    return v[0] if isinstance(v, list) and v else v

def as_block(v):
    x = scalar(v)
    return x if isinstance(x, dict) else {}

# When True (names porter only), unmapped OR children become always-false
# sentinel branches instead of dropping the whole text. Flags keep the
# strict behaviour (their verified resolutions depend on it).
OR_SENTINEL = False

def _free_city_tags():
    """EU4 tags that are HRE free cities: EU5-1444 setup countries with the
    catholic_free_city template (via tag_index bound inverse) plus EU4
    tags whose history head carries the free_city reform."""
    tags = set()
    try:
        txt = open(f"{EU5_MOD}/main_menu/setup/1337/10_countries.txt", errors="ignore").read()
        codes = set()
        for m in re.finditer(r"(?m)^    ([A-Z0-9_]+) = \{(.*?)^    \}", txt, re.S):
            if "catholic_free_city" in m.group(2):
                codes.add(m.group(1))
        idx_path = os.path.join(HERE, "tools", "tag_index.tsv")
        with open(idx_path) as f:
            hdr = f.readline().rstrip("\n").split("\t")
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) == len(hdr):
                    row = dict(zip(hdr, p))
                    if row.get("bound") in codes or row.get("bound", "").split("_")[0] in codes:
                        tags.add(p[0])
    except Exception:
        pass
    for p in glob.glob(f"{EU4_GAME}/history/countries/*.txt"):
        try:
            head = open(p, encoding="latin-1", errors="ignore").read().split("\n\n")[0]
        except OSError:
            continue
        if re.search(r"(?m)^add_government_reform\s*=\s*free_city\b", head) or \
           re.search(r"(?m)^\s*add_government_reform\s*=\s*free_city\b", head):
            tags.add(os.path.basename(p).split(" - ")[0])
    return tags

FREE_CITY_TAGS = _free_city_tags()

def _inv_bound():
    """EU5 code -> EU4 tags bound to it (tag_index bound col + split base).
    Generic EU5 construction/rank/flag triggers reference EU5 codes
    (tag = GLH); in EU4 those must map to every EU4 tag bound to the code
    (GLH -> GLH+GOL), or they never fire for remapped tags."""
    inv = {}
    try:
        with open(os.path.join(HERE, "tools", "tag_index.tsv")) as f:
            hdr = f.readline().rstrip("\n").split("\t")
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) == len(hdr):
                    row = dict(zip(hdr, p))
                    b = row.get("bound", "")
                    for key in {b, b.split("_")[0]}:
                        if key:
                            inv.setdefault(key, set()).add(p[0])
    except Exception:
        pass
    return {k: sorted(v) for k, v in inv.items()}

INV_BOUND = _inv_bound()

def _load_tag_index():
    with open(os.path.join(HERE, "tools", "tag_index.tsv"), encoding="utf-8") as f:
        return {r["tag"]: r for r in csv.DictReader(f, delimiter="\t")}

TAG_INDEX = _load_tag_index()
INDEX_BOUND = {tag: row["bound"] for tag, row in TAG_INDEX.items() if row["bound"]}

def indexed_flag(tag, defs, setup_tags):
    """Use verified base arms before guessing from same-code or name matches."""
    row = TAG_INDEX.get(tag)
    if not row or not row["verdict"].startswith("OK"):
        return None
    key = row["defkey"]
    if row["source"].endswith("-scripted"):
        if key not in defs:
            raise ValueError(f"{tag}: indexed flag {key} missing from EU5 and EU5-1444")
        return key
    if row["source"] in ("template-EU5", "template-1444") and (key in defs or key in setup_tags):
        return key
    return None

_EU4_CULT_BY_NAME = None
_EU5_CULT_NAMES = None

def _culture_loc_names(paths, restrict=None):
    out = {}
    for p in paths:
        for line in open(p, encoding="utf-8-sig", errors="ignore"):
            m = re.match(r'\s*([A-Za-z0-9_]+):\d*\s+"((?:[^"\\]|\\.)*)"', line)
            if m and (restrict is None or m.group(1) in restrict):
                out.setdefault(m.group(1), m.group(2))
    return out

def _eu4_cultures_by_name():
    """EU4 culture loc name (casefolded) -> culture id, from EU4 loc."""
    global _EU4_CULT_BY_NAME
    if _EU4_CULT_BY_NAME is None:
        by_id = _culture_loc_names(sorted(glob.glob(f"{EU4_GAME}/localisation/*_l_english.yml")), EU4_CULTURES)
        _EU4_CULT_BY_NAME = {}
        for cid in sorted(by_id):
            _EU4_CULT_BY_NAME.setdefault(by_id[cid].casefold(), cid)
    return _EU4_CULT_BY_NAME

def _eu5_culture_names():
    """EU5 culture id -> loc name, from EU5 (+1444 mod) loc."""
    global _EU5_CULT_NAMES
    if _EU5_CULT_NAMES is None:
        paths = sorted(glob.glob(f"{EU5_GAME}/main_menu/localization/english/*.yml")) \
            + sorted(glob.glob(f"{EU5_MOD}/main_menu/localization/english/*.yml"))
        _EU5_CULT_NAMES = _culture_loc_names(paths)
    return _EU5_CULT_NAMES

def _map_eu5_culture(name):
    """EU5 culture id -> EU4 culture id by alias/exact match, else by
    loc-name equality (EU5 nogai \"Nogai\" <-> EU4 nogaybak \"Nogai\").
    No per-culture rules: the mapping is derived from both games' loc."""
    base = name[:-8] if name.endswith("_culture") else name
    if base in CULTURE_ALIASES and CULTURE_ALIASES[base] in EU4_CULTURES:
        return CULTURE_ALIASES[base]
    if name in EU4_CULTURES: return name
    if base in EU4_CULTURES: return base
    ename = _eu5_culture_names().get(base) or _eu5_culture_names().get(name)
    if ename:
        hit = _eu4_cultures_by_name().get(ename.casefold())
        if hit: return hit
    return None

# EU5 countries with no EU4 counterpart whose code is another country in EU4:
# Arborea/Arabia, Hansca/Gaeldom, Kashin/Yarkand, Klin/Keladi, Pronsk/Perak,
# Tarusa/Transoxiana. A condition on one of them is always false.
FOREIGN_CODES = {"ARB", "HSC", "KAS", "KLN", "PRK", "TRS"}

def _tag_leaves(x, kind="tag"):
    """EU4 leaf conds for an EU5 tag code (remapped via INV_BOUND).
    A leading "@EU4@" marks an already-EU4 tag: emit it verbatim
    (used by the name porter for per-tag generated texts)."""
    if x.startswith("@EU4@"):
        return [f"{kind} = {x[5:]}"]
    mapped = INV_BOUND.get(x)
    if not mapped and x in FOREIGN_CODES:
        return ["is_year = 9999"]
    if not mapped or mapped == [x]:
        return [f"{kind} = {x}"]
    if len(mapped) == 1:
        return [f"{kind} = {mapped[0]}"]
    return ["OR = { " + " ".join(f"{kind} = {t}" for t in mapped) + " }"]

def translate_block(node, depth=0, seen=None):
    """node: OrderedDict EU5 -> list of EU4 condition strings (AND semantics). Raises Unmapped."""
    if seen is None: seen = set()
    if depth > 8: raise Unmapped("depth")
    out = []
    for key, vals in node.items():
        op = None
        k = key
        if "@OP@" in key:
            k, op = key.split("@OP@", 1)
        for val in vals:
            out.extend(translate_cond(k, op, val, depth, seen))
    return out

def wrap_not(conds, negate):
    if not negate: return conds
    # EU5 NOT rank_county (via scripted =no) == duchy-or-higher == EU4 >=1.
    if conds == ["government_rank = 0"]: return ["government_rank = 1"]
    if not conds: return []
    if len(conds) == 1: return [f"NOT = {{ {conds[0]} }}"]
    return ["NOT = { " + " ".join(conds) + " }"]

def group_and(conds):
    if len(conds) <= 1: return conds
    return ["AND = { " + " ".join(conds) + " }"]

def translate_cond(key, op, val, depth, seen):
    # logic blocks
    if key in ("AND", "OR", "NAND", "NOR", "NOT") and isinstance(val, dict):
        # ANJ distinguishes both houses. The general dynasty mapping
        # collapses Valois-Anjou into Valois for vanilla countries.
        if key == "OR" and val == {"coa_def_valois_dynasty_trigger": ["yes"],
                                  "coa_def_valois_anjou_dynasty_trigger": ["yes"]}:
            return ['OR = { dynasty = "de Valois" dynasty = "de Valois-Anjou" }']
        if key == "OR" and OR_SENTINEL:
            # Per-branch sentinel: an unmapped OR child becomes always-false
            # (is_year>=9999) instead of dropping the whole text (e.g.
            # lordship's Wales branch, adjective_rank's pop/clan branches).
            try:
                inner = translate_block(val, depth+1, seen)
            except Unmapped:
                inner = []
                for k2, vals2 in val.items():
                    op2 = None; kk2 = k2
                    if "@OP@" in k2:
                        kk2, op2 = k2.split("@OP@", 1)
                    for v2 in vals2:
                        try:
                            inner.extend(translate_cond(kk2, op2, v2, depth+1, seen))
                        except Unmapped:
                            inner.append("is_year = 9999")
            if inner and all(x == "is_year = 9999" for x in inner):
                raise Unmapped("or all-unmapped")
            return [f"{key} = {{ " + " ".join(inner) + " }"]
        inner = translate_block(val, depth+1, seen)
        # EU4 government_rank is a >= threshold: NOT(rank>=0) is always
        # false. EU5 NOT rank_county means duchy-or-higher -> rank>=1.
        if key in ("NOT", "not") and inner == ["government_rank = 0"]:
            return ["government_rank = 1"]
        if key == "NOT" and not inner: return []
        if key == "AND": return ["AND = { " + " ".join(inner) + " }"] if len(inner) != 1 else inner
        if key == "NOT": return ["NOT = { " + " ".join(inner) + " }"]
        # NAND/NOR: unmapped children raise (sentinel would invert wrongly)
        return [f"{key} = {{ " + " ".join(inner) + " }"]
    if key in ("or", "and", "not"):
        if key == "or" and isinstance(val, dict) and OR_SENTINEL:
            try:
                inner = translate_block(val, depth+1, seen)
            except Unmapped:
                inner = []
                for k2, vals2 in val.items():
                    op2 = None; kk2 = k2
                    if "@OP@" in k2:
                        kk2, op2 = k2.split("@OP@", 1)
                    for v2 in vals2:
                        try:
                            inner.extend(translate_cond(kk2, op2, v2, depth+1, seen))
                        except Unmapped:
                            inner.append("is_year = 9999")
            if inner and all(x == "is_year = 9999" for x in inner):
                raise Unmapped("or all-unmapped")
            return [f"OR = {{ " + " ".join(inner) + " }"]
        inner = translate_block(val, depth+1, seen) if isinstance(val, dict) else []
        if key == "not" and inner == ["government_rank = 0"]:
            return ["government_rank = 1"]
        if key == "not" and not inner: return []
        kk = {"or": "OR", "and": "AND", "not": "NOT"}[key]
        return [f"{kk} = {{ " + " ".join(inner) + " }"]
    # scripted coa_def calls
    if key.startswith("coa_def_") or key.startswith("coa_"):
        base = key
        truthy = not (isinstance(val, str) and val == "no")
        if base in AGE_TRIGGER_YEARS and AGE_TRIGGER_YEARS[base]:
            leaf = f"is_year = {AGE_TRIGGER_YEARS[base]}"
            return [leaf] if truthy else wrap_not([leaf], True)
        if base == "coa_def_aragon_dynasty_trigger":
            # EU5's list (Barcelona/Fadrique/Urgell) omits Trastámara,
            # yet both 1444 setups seat Trastámara rulers: Alfonso V in
            # Naples, Juan II in Navarre. EU4's NAV ruler is Juan II
            # "de Trastámara", so NAV_aragon can only fire in EU4 if
            # Trastámara is included here.
            _or = ('OR = { ' + " ".join(_dynasty_cond(d) for d in
                   ("d'Aragó", "Fadrique", "Urgell", "de Trastámara")) + ' }')
            return [_or] if truthy else wrap_not([_or], True)
        if base in ("coa_def_wittelsbach_dynasty_trigger",
                    "coa_def_wittelsbach_palatinate_dynasty_trigger"):
            # Kalmar PU: SWE/NOR juniors share DEN's Wittelsbach monarch in
            # EU5 (own ruler), but in EU4 they have no monarch block of
            # their own at 1444, so the senior partner's dynasty must count.
            _or = ('OR = { ' + _dynasty_cond("von Wittelsbach") +
                   ' overlord = { dynasty = "von Wittelsbach" } }')
            return [_or] if truthy else wrap_not([_or], True)
        # Manual definitions for coa_def triggers that EU5/EU5-1444
        # leave undefined (their own bug list flags these): give them
        # the obvious EU4 equivalents so the variants can actually fire.
        _MANUAL_COA = {
            "coa_def_spanish_cross_trigger": _dynasty_cond("von Habsburg"),
            "coa_def_SPA_is_monarchy_trigger": "exists = SPA",
            "coa_def_danish_trigger": "primary_culture = danish",
            "coa_def_swedish_trigger": "primary_culture = swedish",
            "coa_def_norwegian_trigger": "primary_culture = norwegian",
            "coa_def_SKE_trigger": ("AND = { primary_culture = danish "
                                    "any_owned_province = { area = skaneland_area } }"),
            "coa_def_own_ireland": ("OR = { any_owned_province = { area = leinster_area } "
                                    "any_owned_province = { area = ulster_area } "
                                    "any_owned_province = { area = munster_area } "
                                    "any_owned_province = { area = connacht_area } }"),
        }
        if base in _MANUAL_COA:
            _m = _MANUAL_COA[base]
            return [_m] if truthy else wrap_not([_m], True)
        # *_or_higher: EU5 defines these as NOT exact-lower-tier(s); with
        # EU4's >= threshold semantics the exact-tier approximation
        # (>=k for tier k) makes kingdom_or_higher expand to the
        # contradiction rank>=1 AND NOT rank>=1. Map directly to >=k.
        if base in ("coa_def_county_or_higher_trigger",
                    "coa_def_duchy_or_higher_trigger",
                    "coa_def_kingdom_or_higher_trigger",
                    "coa_def_empire_or_higher_trigger"):
            _k = {"coa_def_county_or_higher_trigger": 0,
                  "coa_def_duchy_or_higher_trigger": 1,
                  "coa_def_kingdom_or_higher_trigger": 2,
                  "coa_def_empire_or_higher_trigger": 3}[base]
            if _k == 0:
                return [] if truthy else ["is_year = 9999"]
            _leaf = f"government_rank = {_k}"
            return [_leaf] if truthy else wrap_not([_leaf], True)
        if base in seen: raise Unmapped(f"cycle {base}")
        if base not in SCRIPTED: raise Unmapped(f"undefined {base}")
        inner = translate_block(as_block(SCRIPTED[base]), depth+1, seen | {base})
        if truthy: return group_and(inner)
        return wrap_not(group_and(inner), True)
    # scopes
    if key == "scope:actor" or key == "scope:root":
        if not isinstance(val, dict): raise Unmapped(key)
        return group_and(translate_block(val, depth+1, seen))
    if key == "scope:overlord" and isinstance(val, dict):
        inner = translate_block(val, depth+1, seen)
        return ["overlord = { " + " ".join(inner) + " }"]
    if key == "scope:overlord" and isinstance(val, str) and val.startswith("scope:"):
        ref = val[6:]
        if ref in SAVED_SCOPES:
            return [f"overlord = {{ tag = {SAVED_SCOPES[ref]} }}"]
        raise Unmapped(f"scope:overlord = {val}")
    if key in ("scope:actor.ruler.dynasty", "ruler.dynasty") or key.endswith(".dynasty"):
        if isinstance(val, str) and val.startswith("dynasty:"):
            dkey = val.split(":", 1)[1].split("@OP@")[0]
            name = DYNASTY_MAP.get(dkey)
            if not name: raise Unmapped(f"dynasty {dkey}")
            return [f'dynasty = "{name}"']
        return translate_dynasty_block(val)
    if key in ("is_female", "is_subject", "has_heir"):
        return [f"{key} = {scalar(val)}"]
    if key == "has_variable":
        # EU5-internal variables are never set in EU4: condition is always
        # false here. Sentinel: EU4 is_year is a >= threshold, so 9999 is
        # always false (NOT wraps it to always-true, correct for
        # NOT has_variable; OR branches simply never take this path).
        # Two named variables have direct EU4 equivalents:
        _vn = str(scalar(val))
        if _vn == "has_had_war_of_the_roses_disaster":
            return ["is_year = 1455"]
        if _vn == "hab_imperial_flag":
            _y = AGE_TRIGGER_YEARS.get("coa_def_revolutions_age_6_trigger") or 1715
            return [f"AND = {{ is_emperor = yes is_year = {_y} }}"]
        return ["is_year = 9999"]
    if key == "dynasty" and isinstance(val, dict):
        return translate_dynasty_block(val)
    # --- reachability fixes for EU5-only trigger shapes ---
    if key == "this":
        _tv = str(scalar(val))
        if _tv.startswith("religion:"):
            _rn = _tv.split(":", 1)[1]
            if _rn in EU4_RELIGIONS: return [f"religion = {_rn}"]
            raise Unmapped(f"religion {_rn}")
        if _tv.startswith("culture:"):
            _cn = _tv.split(":", 1)[1]
            _mapped = _map_eu5_culture(_cn)
            if _mapped: return [f"primary_culture = {_mapped}"]
            raise Unmapped(f"culture {_cn}")
        if _tv.startswith("c:"):
            return _tag_leaves(_tv[2:], "tag")
        if _tv.startswith("country_rank:"):
            _rk = _tv.split(":", 1)[1]
            if _rk in RANK_MAP: return [f"government_rank = {RANK_MAP[_rk]}"]
            raise Unmapped(f"rank {_rk}")
        raise Unmapped(f"this {_tv}")
    if key.endswith("ruler.culture"):
        _cv = str(scalar(val))
        _cn = _cv.split(":", 1)[1] if ":" in _cv else _cv
        _mapped = _map_eu5_culture(_cn)
        if _mapped: return [f"primary_culture = {_mapped}"]
        raise Unmapped(f"ruler culture {_cn}")
    if key in ("is_regent", "has_regent"):
        return [f"has_regency = {scalar(val)}"]
    if key == "any_area_with_core" and isinstance(val, dict):
        for _k, _v in val.items():
            if _k.startswith("count"):
                _op = _k.split("@OP@", 1)[1] if "@OP@" in _k else ">"
                _n = int(str(scalar(_v[0] if isinstance(_v, list) else _v)))
                return [f"owned_provinces {_op} {_n}"]
        raise Unmapped("any_area_with_core non-count form")
    if key == "any_overlord_or_above":
        _vv = str(scalar(val))
        return ["is_subject = yes"] if _vv != "no" else ["NOT = { is_subject = yes }"]
    if key == "has_special_status_in_international_organization":
        _vv = str(scalar(val))
        return ["is_elector = yes"] if _vv != "no" else ["NOT = { is_elector = yes }"]
    if key == "is_country_religion_pagan":
        _vv = str(scalar(val))
        _leaf = "religion_group = pagan"
        return [_leaf] if _vv != "no" else wrap_not([_leaf], True)
    if key == "own_entire_area":
        _av = val
        if isinstance(_av, dict):
            _av = scalar(_av.get("area", [None])[0]) if _av.get("area") else None
        _an = str(scalar(_av)) if _av is not None else ""
        _an = _an.split(":", 1)[1] if ":" in _an else _an
        _provs = None
        if _an == "pomerania_area":
            # EU4 has no pomerania/pomerelia area with provinces
            # (pomerelia_area is empty in area.txt); Pomerania coats
            # Vorpommern + West Prussia areas.
            _provs = set()
            for _sub in ("vorpommern_area", "west_prussia_area"):
                _provs |= _area_provinces().get(_sub, set())
        else:
            _provs = _area_provinces().get(_an)
        if not _provs: raise Unmapped(f"own_entire_area {_an}")
        return group_and([f"owns = {_p}" for _p in sorted(_provs)])
    if key == "capital":
        if isinstance(val, dict) and val.get("continent"):
            _cont = str(scalar(val["continent"][0] if isinstance(val["continent"], list) else val["continent"]))
            _cont = _cont.split(":", 1)[1] if ":" in _cont else _cont
            return [f"capital_scope = {{ continent = {_cont} }}"]
        if isinstance(val, dict) and val.get("sub_continent"):
            _sub = str(scalar(val["sub_continent"][0] if isinstance(val["sub_continent"], list) else val["sub_continent"]))
            _sub = _sub.split(":", 1)[1] if ":" in _sub else _sub
            if _sub.endswith("_africa"):
                return ["capital_scope = { continent = africa }"]
            if "america" in _sub:
                return ["capital_scope = { continent = america }"]
            raise Unmapped(f"capital sub_continent {_sub}")
        if isinstance(val, dict) and val.get("OR"):
            _conts = []
            for _blk in val["OR"]:
                _b = _blk if isinstance(_blk, dict) else {}
                _sv = _b.get("sub_continent") or _b.get("continent")
                if not _sv: raise Unmapped("capital OR non-continent branch")
                _sn = str(scalar(_sv[0] if isinstance(_sv, list) else _sv))
                _sn = _sn.split(":", 1)[1] if ":" in _sn else _sn
                _conts.append("africa" if _sn.endswith("_africa") else
                              "america" if "america" in _sn else _sn)
            _uniq = sorted(set(_conts))
            if len(_uniq) == 1:
                return [f"capital_scope = {{ continent = {_uniq[0]} }}"]
            return ["OR = { " + " ".join(f"capital_scope = {{ continent = {_c} }}" for _c in _uniq) + " }"]
        _cv = val
        if isinstance(_cv, dict):
            _cv = scalar((_cv.get("location") or _cv.get("province_id") or [None])[0])
        _cs = str(scalar(_cv)) if _cv is not None else ""
        if _cs.startswith("location:"): _cs = _cs.split(":", 1)[1]
        _pid = LOC2PROV_REV.get(_cs) or LOC_ALIASES.get(_cs)
        if _pid is None and _cs.isdigit(): _pid = int(_cs)
        if _pid is None: raise Unmapped(f"capital {_cs}")
        return [f"capital = {_pid}"]
    if key.startswith("scope:"):
        raise Unmapped(key)
    # owns
    if key == "owns":
        return [translate_owns(val)]
    if key in ("any_subject_or_below", "any_subject"):
        # { this = c:TAG }: the subject is that specific country. In
        # EU4 that is any_subject_country tag check (dead when the EU5
        # tag has no EU4 counterpart, e.g. MVA Moravia: EU4 has no MVA
        # country tag, so the clause correctly never fires in-engine).
        if isinstance(val, dict) and list(val.keys()) == ["this"]:
            _tv = str(scalar(val["this"][0]))
            _tagv = _tv[2:] if _tv.startswith("c:") else _tv
            return ["any_subject_country = { " + " ".join(_tag_leaves(_tagv)) + " }"]
        inner = translate_block(val, depth+1, seen)
        return ["any_subject_country = { " + " ".join(inner) + " }"]
    if key == "any_union_partner":
        inner = translate_block(val, depth+1, seen)
        return ["any_subject_country = { is_subject_of_type = personal_union " + " ".join(inner) + " }"]
    if key == "in_union_with":
        # A named crown partner can be either side of an EU4 personal union.
        # EU5 unions can have multiple peers. Keep the two direct relationships.
        if not isinstance(val, str) or not re.fullmatch(r"c:[A-Z0-9]{3}", val):
            raise Unmapped(f"in_union_with {val}")
        junior, = _tag_leaves(val[2:], "junior_union_with")
        partner, = _tag_leaves(val[2:])
        return [f"OR = {{ {junior} any_subject_country = {{ {partner} is_subject_of_type = personal_union }} }}"]
    if key == "country_exists":
        v = str(scalar(val))
        return _tag_leaves(v[2:] if v.startswith("c:") else v, "exists")
    if key == "has_or_had_tag":
        v = str(scalar(val))
        return _tag_leaves(v[2:] if v.startswith("c:") else v, "was_tag")
    if key == "save_temporary_scope_as":
        if CURRENT_CTAG[0]:
            SAVED_SCOPES[str(scalar(val))] = CURRENT_CTAG[0]
        return []
    if key.startswith("scope:") and key not in ("scope:actor", "scope:root", "scope:overlord") and isinstance(val, dict):
        ref = key[6:].split("@OP@")[0]
        if ref in SAVED_SCOPES:
            inner = translate_block(val, depth+1, seen)
            saved = SAVED_SCOPES[ref]
            return [f"{saved} = {{ " + " ".join(inner) + " }"] if inner else [f"exists = {saved}"]
        raise Unmapped(key)
    if key == "scope:overlord" and isinstance(val, str) and val.startswith("scope:"):
        ref = val[6:]
        if ref in SAVED_SCOPES:
            return [f"overlord = {{ tag = {SAVED_SCOPES[ref]} }}"]
        raise Unmapped(f"scope:overlord = {val}")
    if re.match(r"^c:[A-Z]{3}$", key):
        prev = CURRENT_CTAG[0]
        CURRENT_CTAG[0] = key[2:]
        try:
            inner = translate_block(val, depth+1, seen)
        finally:
            CURRENT_CTAG[0] = prev
        if not inner:
            return [f"exists = {key[2:]}"]
        return [f"{key[2:]} = {{ " + " ".join(inner) + " }"]
    if key == "any_area_with_core":
        # EU5 iterator: { count > N } means at least N+1 matching areas.
        # Approximate with total province count (EU4 num_of_provinces),
        # keeping any geography conditions as an additional owned check.
        conds = []
        for subk, subv in (val.items() if isinstance(val, dict) else []):
            sk = subk.split("@OP@")[0]
            sop = subk.split("@OP@", 1)[1] if "@OP@" in subk else "="
            if sk == "count":
                # EU4 defined_text parser rejects num_of_provinces (verified
                # in error.log): area-count conditions are not expressible.
                # Skip the entry (-> fallback flag) instead of emitting an
                # unknown trigger the engine would ignore.
                raise Unmapped("any_area_with_core count")
            else:
                inner = translate_province_block({subk: subv}, depth, seen)
                conds.append("any_owned_province = { " + " ".join(inner) + " }")
        if not conds: raise Unmapped("any_area_with_core empty")
        return conds
    if key in ("any_owned_location", "any_core_location"):
        inner = translate_province_block(val, depth, seen)
        APPROXIMATIONS.append(key)
        return ["any_owned_province = { " + " ".join(inner) + " }"]
    if key == "is_leader_of_international_organization":
        APPROXIMATIONS.append(key)
        # Emperor of China (middle kingdom) in EU4 = celestial_empire reform
        # holder (MNG/QNG); other orgs keep the HRE-emperor approximation.
        if "middle_kingdom" in str(scalar(val)):
            return ["has_reform = celestial_empire"]
        return ["is_emperor = yes"]
    if key == "is_member_of_international_organization":
        _io = str(scalar(val)).split(":", 1)[-1]
        if _io not in INTERNATIONAL_ORGANIZATIONS:
            raise Unmapped(f"{key} {_io}")
        if _io != "hre":
            APPROXIMATIONS.append(f"{key} {_io}")
        return [INTERNATIONAL_ORGANIZATIONS[_io]]
    if key == "exists":
        v = scalar(val)
        if isinstance(v, str) and v == "scope:overlord":
            # coa_def_ensign_trigger: exists-check is redundant next to the
            # scope:overlord = scope:custom_overlord assertion that follows.
            return []
        if isinstance(v, str) and "middle_kingdom" in v:
            return ["has_reform = celestial_empire"]
        if isinstance(v, str) and v.startswith("scope:"):
            raise Unmapped(f"exists {v}")
        if isinstance(v, str) and v.startswith("c:") and re.match(r"^c:[A-Z]{3}$", v):
            return _tag_leaves(v[2:], "exists")
        if isinstance(v, str) and v.startswith("dynasty:"):
            # Dynasty-existence gate: implied by the adjacent
            # ruler/heir dynasty clauses (e.g. KOR JOE Yi trigger).
            return []
        if v in ("religion", "culture", "yes"): return []
        if re.match(r"^[A-Z]{3}$", str(v)): return _tag_leaves(str(v), "exists")
        raise Unmapped(f"exists={v}")
    if key == "culture":
        if isinstance(val, dict):
            return translate_block(val, depth+1, seen)
        v = str(scalar(val))
        name = v.split(":", 1)[1] if ":" in v else v
        # EU5 culture -> EU4 culture renames (EU4 spellings differ):
        # portuguese_culture -> portugese, castilian -> castillian.
        # Without these, EU5 texts keyed on them (POR dukedom rank,
        # SPA purple tricolor) were dropped as unmapped. (high_alemannic
        # -> swiss deliberately NOT aliased: it resurrects county-canton
        # rank texts that mis-title TTL in the offline simulator.)
        # (CULTURE_ALIASES defined at module level.)
        _mapped = _map_eu5_culture(name)
        if _mapped: return [f"primary_culture = {_mapped}"]
        raise Unmapped(f"culture {name}")
    if key == "has_culture_group":
        v = str(scalar(val)); name = v.split(":", 1)[1] if ":" in v else v
        return [group_expr(name)]
    if key in ("court_language", "language"):
        # EU4 has no court language: approximate with primary culture's
        # language (same culture list as culture.language).
        APPROXIMATIONS.append(key)
        if isinstance(val, dict):
            # { language_family ?= language_family:chinese_language_family }
            def _find_fam(node):
                if isinstance(node, dict):
                    for kk, vv in node.items():
                        if "language_family" in kk:
                            return str(scalar(vv[0])) if isinstance(vv, list) and vv else None
                        r = _find_fam(vv)
                        if r is not None: return r
                elif isinstance(node, list):
                    for vv in node:
                        r = _find_fam(vv)
                        if r is not None: return r
                return None
            fam = _find_fam(val)
            if fam:
                base = fam.split(":", 1)[1] if ":" in fam else fam
                base = base[:-len("_language_family")] if base.endswith("_language_family") else base
                for cand in (base, base + "_language", fam):
                    if cand in LANGUAGE_CULTURES:
                        return [language_expr(cand, depth, seen)]
            raise Unmapped(f"language_family {fam}")
        v = str(scalar(val)); name = v.split(":", 1)[1] if ":" in v else v
        return [language_expr(name, depth, seen)]
    if key == "culture.language" or key.endswith(".language"):
        v = str(scalar(val)); name = v.split(":", 1)[1] if ":" in v else v
        return [language_expr(name, depth, seen)]
    if key == "religion.group":
        v = str(scalar(val)); name = v.split(":", 1)[1] if ":" in v else v
        g = RELIGION_GROUP_MAP.get(name)
        if g: return [f"religion_group = {g}"]
        raise Unmapped(f"religion.group {name}")
    if key == "religion":
        if isinstance(val, dict) and "this" in val:
            return translate_cond("this", op, scalar(val["this"]), depth, seen)
        if isinstance(val, list):
            _leaves = []
            for _x in val:
                _leaves.extend(translate_cond("religion", op, _x, depth, seen))
            return ["OR = { " + " ".join(_leaves) + " }"] if len(_leaves) > 1 else _leaves
        v = str(scalar(val)); name = v.split(":", 1)[1] if ":" in v else v
        if name in EU4_RELIGIONS: return [f"religion = {name}"]
        raise Unmapped(f"religion {name}")
    if key == "government_type":
        v = str(scalar(val)); name = v.split(":", 1)[1] if ":" in v else v
        if name in GOV_TYPE_MAP:
            kk, vv = GOV_TYPE_MAP[name]; return [f"{kk} = {vv}"]
        raise Unmapped(f"govtype {name}")
    if key == "country_rank":
        v = str(scalar(val)); name = v.split(":", 1)[1] if ":" in v else v
        if name in RANK_MAP: return [f"government_rank = {RANK_MAP[name]}"]
        raise Unmapped(f"rank {name}")
    if key == "country_rank_is_county":
        # EU5 exact county tier; EU4 government_rank is >= threshold, so
        # exact county == NOT government_rank>=1 (rank field 0).
        return ["NOT = { government_rank = 1 }"] if not (isinstance(val, str) and val == "no") else ["government_rank = 1"]
    if key == "country_rank_is_duchy":
        return ["government_rank = 1"]
    if key == "country_rank_is_kingdom":
        return ["government_rank = 2"]
    if key == "country_rank_is_empire":
        return ["government_rank = 3"]
    if key == "has_reform":
        v = str(scalar(val)); name = v.split(":", 1)[1] if ":" in v else v
        if name in EU4_REFORMS: return [f"has_reform = {name}"]
        if name in REFORM_APPROX:
            APPROXIMATIONS.append(f"reform {name}")
            return [REFORM_APPROX[name]]
        # EU5 flavor reforms with no EU4 counterpart: the EU4 tags
        # whose EU5-1444 setup countries hold the reform (margraviate/
        # landgraviate county flavor titles, Frisian Freedom).
        _REFORM_TAGS = {
            "margraviate": ["BAD", "BRA", "LDB", "MEI", "MFA", "MVA", "SZO", "SAX", "SOR", "VYB"],
            "landgraviate": ["HES", "LEU", "THU"],
            "frisian_freedom_reform": ["FRI"],
        }
        if name in _REFORM_TAGS:
            _leaves = []
            for _t in _REFORM_TAGS[name]:
                _leaves.extend(_tag_leaves(_t, "tag"))
            return _leaves if len(_leaves) == 1 else ["OR = { " + " ".join(_leaves) + " }"]
        raise Unmapped(f"reform {name}")
    if key == "current_age":
        # EU5 age triggers use exact-age semantics (NOT age1/age2 for >=3).
        # age1/age2 never occur in EU4's timeframe: sentinel false condition
        # (NOT wraps it to always-true, matching EU5 NOT age1/age2).
        v = str(scalar(val)); name = v.split(":", 1)[1] if ":" in v else v
        if name in AGE_EXACT:
            exact = AGE_EXACT[name]
            if exact is None: return ["is_year = 1"]
            return [f"current_age = {exact}"]
        raise Unmapped(f"age {name}")
    if key == "current_date":
        v = str(scalar(val))
        year = v.split(".")[0]
        if op in (">", ">=", "="): return [f"is_year = {year}"]
        if op == "<": return [f"NOT = {{ is_year = {year} }}"]
        raise Unmapped(f"date op {op}")
    if key == "at_war":
        return [f"is_at_war = {scalar(val)}"]
    if key == "is_subject_type":
        v = str(scalar(val))
        if v in SUBJECT_TYPE_MAP: return [SUBJECT_TYPE_MAP[v]]
        if v == "appanage": return []
        raise Unmapped(f"subject_type {v}")
    if key == "tag":
        return _tag_leaves(str(scalar(val)).strip('"'), "tag")
    if key == "dynasty":
        raise Unmapped("dynasty bare")
    if key == "ruler" and isinstance(val, dict):
        conds = []
        for subk, subv in val.items():
            sk = subk.split("@OP@")[0]
            if sk == "dynasty":
                conds.extend(translate_dynasty_block(scalar(subv)))
            else:
                # other ruler attributes: flatten to country scope (EU4
                # triggers like is_female evaluate the ruler in country scope)
                conds.extend(translate_block({subk: subv}, depth+1, seen))
        return group_and(conds)
    if key.startswith("heir"):
        raise Unmapped(key)
    if key in ("has_regent", "regency_type", "is_rebel_country"):
        raise Unmapped(key)
    if key == "capital":
        if isinstance(val, dict):
            inner = translate_province_block(val, depth, seen)
            return ["capital_scope = { " + " ".join(inner) + " }"]
        v = str(scalar(val))
        if v.startswith("location:"):
            loc = v.split(":", 1)[1]
            pid = LOC2PROV_REV.get(loc) or LOC_ALIASES.get(loc)
            if pid is None: raise Unmapped(f"capital location {loc}")
            return [f"capital_scope = {{ province_id = {pid} }}"]
        if v.startswith("area:"):
            return [f"capital_scope = {{ area = {v.split(':',1)[1]} }}"]
        if v.startswith("region:"):
            return [f"capital_scope = {{ region = {v.split(':',1)[1]} }}"]
        if v.startswith("sub_continent:"):
            return [f"capital_scope = {{ superregion = {v.split(':',1)[1]} }}"]
        raise Unmapped(f"capital {v}")
    if key == "has_ruler":
        APPROXIMATIONS.append("has_ruler")
        return []
    if key in ("any_primary_or_accepted_culture", "any_primary_culture"):
        APPROXIMATIONS.append(key)
        return translate_block(val, depth+1, seen)
    if key == "has_core":
        v = str(scalar(val))
        if v.startswith("location:"):
            loc = v.split(":", 1)[1]
            pid = LOC2PROV_REV.get(loc) or LOC_ALIASES.get(loc)
            if pid is None: raise Unmapped(f"has_core {loc}")
            # EU4 parser rejects has_core_on in defined_text (error.log);
            # province-scope is_core = ROOT (core of actor) is equivalent.
            return [f"any_owned_province = {{ province_id = {pid} is_core = ROOT }}"]
        raise Unmapped(f"has_core {v}")
    if key == "has_game_rule":
        raise Unmapped("game_rule")
    if key in ("scope_type",):
        v = scalar(val)
        if v == "country": return []
        raise Unmapped(f"scope_type {v}")
    if key == "gfx_culture_applicable":
        # EU5: country culture (and religion) gfx tags include the value.
        # Cultures carry most *_gfx tags; religions carry the rest
        # (christian_gfx etc). NEVER drop silently: an empty return made
        # gfx-gated flag texts unconditional (e.g. GRA_spanish firing for
        # Muslim Granada at 1444). Unmappable -> Unmapped (text dropped).
        gtag = str(scalar(val)).strip('"')
        APPROXIMATIONS.append(f"gfx_culture_applicable={gtag}")
        cultures = gfx_culture_map().get(gtag) or []
        if cultures:
            if len(cultures) == 1:
                return [f"primary_culture = {cultures[0]}"]
            return ["OR = { " + " ".join(f"primary_culture = {c}" for c in cultures) + " }"]
        if gtag in GFX_RELIGION_MAP:
            return [GFX_RELIGION_MAP[gtag]]
        fb = [c for c in GFX_FALLBACK_CULTURES.get(gtag, []) if c in EU4_CULTURES]
        if fb:
            if len(fb) == 1:
                return [f"primary_culture = {fb[0]}"]
            return ["OR = { " + " ".join(f"primary_culture = {c}" for c in fb) + " }"]
        raise Unmapped(f"gfx_culture_applicable={gtag}")
    if "international_organization" in key or key in ("is_member_of_international_organization",):
        # EU5 HRE special_status free_city -> EU4 free_city reform only.
        # Every EU5-1444 setup free city bound here (FREE_CITY_TAGS) carries
        # the EU4 free_city reform at start, so a tag-list fallback adds
        # nothing at start and breaks the dynamic case: a tag must gain
        # Free City on taking the reform and lose it on dropping it.
        _fc = None
        if isinstance(val, dict):
            for _v in val.get("country_has_special_status", []):
                if isinstance(_v, dict) and "type" in _v:
                    _fc = str(scalar(_v["type"][0]))
        if _fc and "free_city" in _fc:
            return ["has_reform = free_city"]
        raise Unmapped(key)
    if key == "this":
        return []  # ?= this comparisons handled in dynasty context
    raise Unmapped(key)

def _dynasty_cond(name):
    # EU5 ruler_or_heir_if_regent.dynasty: a Timurid heir in regency counts
    # as Timurid on the throne. EU4's ruler during a regency is the heir,
    # so plain `dynasty =` already covers it mechanically; spell the
    # regency case out so the generated rule is explicit (and stays
    # correct if evaluated in a context where the regent is the ruler).
    return f'OR = {{ dynasty = "{name}" AND = {{ has_regency = yes dynasty = "{name}" }} }}'

def translate_dynasty_block(val):
    # val: {dynasty:X ?= this} or {OR = {...}}
    conds = []
    def walk(node):
        if isinstance(node, dict):
            for k, vs in node.items():
                if k == "this":
                    # reversed form: this = dynasty:X
                    for vv in vs:
                        if isinstance(vv, str) and vv.startswith("dynasty:"):
                            dkey = vv.split(":", 1)[1].split("@OP@")[0]
                            name = DYNASTY_MAP.get(dkey)
                            if not name: raise Unmapped(f"dynasty {dkey}")
                            conds.append(_dynasty_cond(name))
                        else:
                            raise Unmapped(f"dynasty block this={vv}")
                elif k.startswith("dynasty:"):
                    dkey = k.split(":", 1)[1].split("@OP@")[0]
                    name = DYNASTY_MAP.get(dkey)
                    if not name: raise Unmapped(f"dynasty {dkey}")
                    conds.append(_dynasty_cond(name))
                elif k in ("OR", "AND") and isinstance(scalar(vs), dict):
                    sub = []
                    save = list(conds)
                    try:
                        for vv in vs: walk(vv if isinstance(vv, dict) else {})
                    except Unmapped:
                        conds[:] = save; raise
                    if conds[len(save):]:
                        conds[len(save):] = [f"{k} = {{ " + " ".join(conds[len(save):]) + " }"]
                else:
                    raise Unmapped(f"dynasty block {k}")
    walk(val if isinstance(val, dict) else {})
    if not conds: raise Unmapped("dynasty empty")
    return conds

def group_expr(name):
    g = GROUP_MAP.get(name)
    if g and g.startswith("__OR_PRIMARY__:"):
        lst = g.split(":", 1)[1].split(",")
        return "OR = { " + " ".join(f"primary_culture = {c}" for c in lst if c in EU4_CULTURES) + " }"
    if g and g.startswith("__GROUP__:"):
        gg = g.split(":", 1)[1]
        return f"culture_group = {gg}" if gg in EU4_GROUPS else (_ for _ in ()).throw(Unmapped(f"group {gg}"))
    if g:
        return f"culture_group = {g}" if g in EU4_GROUPS else (_ for _ in ()).throw(Unmapped(f"group {g}"))
    if name in EU4_GROUPS: return f"culture_group = {name}"
    raise Unmapped(f"group {name}")

def language_expr(name, depth, seen):
    lst = LANGUAGE_CULTURES.get(name)
    if not lst: raise Unmapped(f"language {name}")
    parts = []
    for c in lst:
        if c.startswith("__GROUP__:"):
            gg = c.split(":", 1)[1]
            parts.append(f"culture_group = {gg}")
        elif c in EU4_CULTURES:
            parts.append(f"primary_culture = {c}")
    if not parts: raise Unmapped(f"language {name} empty")
    if len(parts) == 1: return parts[0]
    return "OR = { " + " ".join(parts) + " }"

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

# EU5 regions with no EU4 region counterpart -> OR of their EU4 areas
# (areas of british_isles_region in EU4 map/region.txt).
EU5_REGION_AREAS = {
    "ireland_region": ["leinster_area", "munster_area", "connacht_area", "ulster_area"],
    "great_britain_region": ["east_midlands_area", "west_midlands_area", "yorkshire_area",
                             "scottish_marches_area", "wessex_area", "home_counties_area",
                             "east_anglia_area", "wales_area", "lowlands_area",
                             "highlands_area", "kingdom_of_the_isles_area"],
}
EU5_SUPERREGION_MAP = {
    "west_africa": "africa_superregion", "east_africa": "africa_superregion",
    "central_africa": "africa_superregion", "southern_africa": "africa_superregion",
}

def translate_owns(val):
    v = str(scalar(val))
    if v.startswith("location:"):
        loc = v.split(":", 1)[1]
        pid = LOC2PROV_REV.get(loc) or LOC_ALIASES.get(loc)
        if pid is None: raise Unmapped(f"owns location {loc}")
        return f"owns = {pid}"
    _areas, _regions, _supers = eu4_map_names()
    if v.startswith("area:"):
        name = v.split(":", 1)[1]
        if name in _areas:
            return "any_owned_province = { area = " + name + " }"
        if name + "_area" in _areas:
            return "any_owned_province = { area = " + name + "_area }"
        raise Unmapped(f"owns area {name}")
    if v.startswith("region:"):
        name = v.split(":", 1)[1]
        if name in EU5_REGION_AREAS:
            return "OR = { " + " ".join(
                f"any_owned_province = {{ area = {a} }}" for a in EU5_REGION_AREAS[name]) + " }"
        if name in _regions:
            return "any_owned_province = { region = " + name + " }"
        if name + "_region" in _regions:
            return "any_owned_province = { region = " + name + "_region }"
        raise Unmapped(f"owns region {name}")
    if v.startswith("superregion:") or v.startswith("sub_continent:"):
        name = v.split(":", 1)[1]
        if name in _supers:
            return "any_owned_province = { superregion = " + name + " }"
        if name + "_superregion" in _supers:
            return "any_owned_province = { superregion = " + name + "_superregion }"
        if name in EU5_SUPERREGION_MAP:
            return "any_owned_province = { superregion = " + EU5_SUPERREGION_MAP[name] + " }"
        raise Unmapped(f"owns superregion {name}")
    raise Unmapped(f"owns {v}")

def translate_province_block(val, depth, seen):
    # capital ?= { sub_continent = sub_continent:x / region = region:y / area = area:z / continent = continent:w }
    def walk(node):
        if not isinstance(node, dict): raise Unmapped("capital block")
        out = []
        for k, vs in node.items():
            kk = k.split("@OP@")[0]
            for v in vs:
                if kk in ("OR", "AND", "NOT") and isinstance(v, dict):
                    inner = walk(v)
                    out.append(f"{kk} = {{ " + " ".join(inner) + " }")
                    continue
                vv = str(scalar(v))
                name = vv.split(":", 1)[1] if ":" in vv else vv
                if kk == "sub_continent":
                    out.append(f"superregion = {name}")
                elif kk == "region":
                    out.append(f"region = {name}")
                elif kk == "area":
                    out.append(f"area = {name}")
                elif kk == "continent":
                    if name == "america":
                        out.append("OR = { continent = north_america continent = south_america }")
                    else:
                        out.append(f"continent = {name}")
                else:
                    raise Unmapped(f"capital {kk}")
        return out
    out = walk(val)
    if not out: raise Unmapped("capital empty")
    return out

def translate_trigger(node):
    """Returns (eu4_text or None if unmapped, reason)."""
    SAVED_SCOPES.clear()
    CURRENT_CTAG[0] = None
    try:
        conds = translate_block(node)
    except Unmapped as e:
        return None, str(e)
    if not conds:
        return "always = yes", ""
    if len(conds) == 1:
        return conds[0], ""
    return "\n".join(conds), ""

# ---------------- generation ----------------
def get_scalar(fd, key, default=None):
    v = fd.get(key)
    if not v: return default
    x = scalar(v)
    return x[1].strip('"') if isinstance(x, tuple) else x

def flag_text_entry(name, body):
    lines = ["defined_text = {", f"\tname = {name}", ""]
    for coa, text in body:
        lines.extend(["\ttext = {", f"\t\tlocalisation_key = {coa}"])
        if text != "always = yes":
            indented = "\n".join("\t\t" + line.strip() for line in text.split("\n"))
            lines.extend(["\t\ttrigger = {", indented, "\t\t}"])
        lines.extend(["\t}", ""])
    return lines + ["}", ""]


def main():
    global OR_SENTINEL
    OR_SENTINEL = True  # flags: unmapped OR branches become always-false instead of dropping the row
    dry = "--dry-run" in sys.argv
    revolutionary_only = "--revolutionary-only" in sys.argv
    # load definitions: vanilla then 1444 (REPLACE overwrites list)
    lists = {}  # tag -> list of raw definition dicts in load order
    replaced = set()
    for path in [f"{EU5_GAME}/main_menu/common/flag_definitions/00_flag_definitions.txt",
                 f"{EU5_MOD}/main_menu/common/flag_definitions/000_1444_flag_definitions.txt"]:
        parsed = parse_file(path)
        for name, is_rep, fd in flag_defs_from(parsed):
            if is_rep and name not in replaced:
                lists[name] = []
                replaced.add(name)
            lists.setdefault(name, []).append(fd)
    # Renderable defs: scripted bodies loadable by our composer
    # (incl. EU5-1444-added defs with no EU5 PNG, e.g. MFA_paleologos).
    try:
        import coa_compose as _cc0
        _renderable_defs = set(_cc0.load_defs().keys())
    except Exception:
        _renderable_defs = set()
    # template lists: name -> first coa key
    templates = {}
    for p in glob.glob(f"{EU5_GAME}/main_menu/common/coat_of_arms/template_lists/coa_templates.txt") + glob.glob(f"{EU5_MOD}/main_menu/common/coat_of_arms/template_lists/coa_templates.txt"):
        try: tp = parse_file(p)
        except Exception: continue
        def walk(node):
            if isinstance(node, dict):
                for k, vals in node.items():
                    if k.startswith("template_"):
                        best, bestw = None, -1
                        for v in vals:
                            if isinstance(v, dict):
                                for kk, vv in v.items():
                                    try: w = int(kk)
                                    except Exception: continue
                                    for x in (vv if isinstance(vv, list) else [vv]):
                                        if isinstance(x, str) and x and w > bestw:
                                            best, bestw = x.strip('"'), w
                        if best: templates[k] = best
                    for v in vals if isinstance(vals, list) else []:
                        walk(v)
            elif isinstance(node, list):
                for x in node: walk(x)
        walk(tp)
    print("template lists resolved:", len(templates))
    default_defs = lists.get("DEFAULT", [])
    out_lines = []
    revolutionary_lines = []
    report = []
    needed_coa = {}  # EU4 file stem -> EU5 coat-of-arms key
    tags_done = 0

    def translate_fd(fd):
        coa_raw = get_scalar(fd, "coa")
        if coa_raw is None: return None
        if isinstance(fd.get("coa"), list) and isinstance(scalar(fd["coa"]), tuple):
            tname = scalar(fd["coa"])[1].strip('"')
            coa = templates.get(tname)
            if not coa: return ("template " + tname)
        else:
            coa = str(coa_raw).strip('"')
        prio = get_scalar(fd, "priority", "0")
        try: prio_i = int(str(prio))
        except Exception: prio_i = 0
        # EU5-1444 raises the broad Valois rule above its dated variant.
        # Keep EU5's ordering so the three-fleurs rule can match first.
        if coa == "ANJ_valois":
            prio_i = 3
        trig_node = as_block(fd.get("trigger", []))
        if coa == "BLG_guelphs":
            # EU5 gives Bologna's Guelph arms (Angevin chief) to Ghibellines.
            trig_node = {"coa_def_guelphs_trigger": ["yes"]}
        if coa in ("PLC_lithuania_ruthenia_coa", "PLC_ruthenia_coa") and isinstance(trig_node, dict):
            # Coa variants: drop only the culture gate (EU4 PLC culture
            # is polish in vanilla/CL); absolutist/year gates stay EU5.
            trig_node = {k: v for k, v in trig_node.items() if "primary_culture" not in repr(v)}
        elif coa in ("PLC_ruthenia", "PLC_lithuania_ruthenia_novgorod", "PLC_lithuania_ruthenia") and isinstance(trig_node, dict):
            # Plain ruthenia variants: Kiev-as-subject only (direct
            # ownership leaves the regular flag in place; the variant
            # marks Kiev held as a subject). EU4-compatible gates only.
            _subj = {"AND": [{"any_subject_or_below": [{"owns": ["location:kyiv"]}]},
                             {"any_subject_or_below": [{"this": ["c:KIE"]}]}]}
            if coa == "PLC_lithuania_ruthenia_novgorod":
                # The Novgorod gate is a scripted-trigger reference whose
                # *name* (not its value) carries "novgorod": keep it so the
                # variant stays stricter than the plain Ruthenia flag.
                for _k, _v in trig_node.items():
                    if "310" in repr(_v) or "novgorod" in _k or "novgorod" in repr(_v):
                        _subj["AND"].append(_v if isinstance(_v, dict) else {_k: _v})
                        break
            trig_node = _subj
        # EU4's dynasty already uses the heir during a regency. Translating
        # the two EU5 branches separately repeats the same country check,
        # and has_heir would check for a successor to the child in regency.
        _dyn_key = None
        for _dk in ("wittelsbach_dynasty", "hohenzollern_brandenburg_dynasty"):
            _d = f"dynasty:{_dk}"
            if trig_node == {
                "exists": [_d],
                "OR": [{"AND": [
                    {"has_ruler": ["yes"], "ruler.dynasty@OP@?=": [_d]},
                    {"has_ruler": ["no"], "has_heir": ["yes"],
                     "heir.dynasty@OP@?=": [_d]},
                ]}],
            }:
                _dyn_key = _dk
        if _dyn_key:
            text, why = f'dynasty = "{DYNASTY_MAP[_dyn_key]}"', ""
        elif trig_node:
            text, why = translate_trigger(trig_node)
        else:
            text, why = "always = yes", ""
        return (prio_i, coa, text, why)

    default_rows = []
    for fd in default_defs:
        r = translate_fd(fd)
        if r is None: continue
        if isinstance(r, str):
            report.append(f"DEFAULT: {r} unresolved"); continue
        default_rows.append(r)
        if r[2] is None:
            report.append(f"DEFAULT: coa={r[1]} prio={r[0]} UNMAPPED ({r[3]})")

    # SKIP_TAGS / TAG_REMAP defined at module level (shared with name porter).
    base_map = {}  # EU4 tag -> EU5 default coa key (for <TAG>.tga base flags)
    for eu5_tag in sorted(lists.keys()):
        tag = TAG_REMAP.get(eu5_tag, eu5_tag)
        if eu5_tag == "DEFAULT" or tag not in EU4_TAGS or (eu5_tag in SKIP_TAGS and eu5_tag not in TAG_REMAP):
            continue
        row = TAG_INDEX.get(tag)
        if row and not row["bound"]:
            continue
        if eu5_tag in HISTORICAL_BOUND and INDEX_BOUND.get(eu5_tag) not in (None, eu5_tag):
            # Cross-code HET bind: this EU5 list is a different country
            # (e.g. EU5 KRN is a SE-Asian pop, HET KRN is Carniola -> CAR).
            # Skip it; the bound code's list is unreachable here (its EU4
            # tag is the HET code), so the bound tag gets a static stem.
            continue
        if tag in FLAG_TIE:
            # Flag-only tie (e.g. TUS->FLO): the tie def always wins; do
            # not emit the EU5 list's entry for this tag (its variants
            # would override the tie at runtime).
            continue
        rows = []
        for fd in lists[eu5_tag]:
            r = translate_fd(fd)
            if r is None: continue
            if isinstance(r, str):
                report.append(f"{tag}: {r} unresolved"); continue
            rows.append(r)
        tag_rows = list(rows)
        # EU5 default flag: lowest-priority unconditional definition,
        # else lowest-priority definition overall (tag's own list only).
        always_rows = [r for r in tag_rows if r[2] == "always = yes"]
        pool = always_rows if always_rows else tag_rows
        if pool:
            base_map[tag] = min(pool, key=lambda r: r[0])[1]
        rows.extend(r for r in default_rows if r[2] is not None)
        rows.sort(key=lambda r: -r[0])
        # build defined_text body
        body = []
        seen_coa = set()
        stems = FLAG_STEMS.get(tag, {})
        for prio, coa, text, why in rows:
            if text is None:
                report.append(f"{tag}: coa={coa} prio={prio} UNMAPPED ({why})")
                continue
            if coa in seen_coa: continue
            seen_coa.add(coa)
            if not os.path.exists(os.path.join(EU5FLAGS_DIR, coa + ".png")) and coa not in _renderable_defs:
                # No EU5 PNG and no scripted def body our composer can
                # render (EU5 generates it procedurally at runtime):
                # skip the entry instead of a dead reference.
                report.append(f"{tag}: coa={coa} prio={prio} MISSING-RENDER skipped")
                continue
            stem = stems.get(coa, coa)
            needed_coa[stem] = coa
            body.append((stem, text))
        if not body:
            continue
        # fallback: ensure last is unconditional text. Use the EU5
        # unconditional row's coa (e.g. NAP_civic), not the tag name: the
        # unconditional row may have been deduped by a triggered row with
        # the same coa at higher priority.
        if body[-1][1] != "always = yes":
            unc = [r for r in tag_rows if r[2] == "always = yes"]
            fb_coa = max(unc, key=lambda r: r[0])[1] if unc else tag
            if fb_coa in _renderable_defs or os.path.exists(os.path.join(EU5FLAGS_DIR, fb_coa + ".png")):
                stem = stems.get(fb_coa, fb_coa)
                needed_coa[stem] = fb_coa
                body.append((stem, "always = yes"))
            else:
                body.append((tag, "always = yes"))
        out_lines.extend(flag_text_entry(f"flag_{tag}", body))
        # A normal republic or base fallback must never displace EU4's tricolor.
        # Keep the existing priority and other requirements of explicit reform rows.
        legacy = "has_reform = revolutionary_republic"
        republican_reforms = ("OR = { has_reform = revolutionary_republic "
                              "has_reform = revolutionary_republic_reform "
                              "has_reform = junior_revolutionary_republic_reform }")
        revolutionary = [
            (coa, "\n".join(republican_reforms if line.strip() == legacy else line
                            for line in text.splitlines()))
            for coa, text in body if any(line.strip() == legacy for line in text.splitlines())
        ]
        if revolutionary:
            revolutionary_lines.extend(flag_text_entry(f"flag_revolutionary_{tag}", revolutionary))
        tags_done += 1

    if not dry:
        revolution_path = os.path.join(HERE, "customizable_localization", "dynamic_flags_revolutionary.txt")
        with open(revolution_path, "w", encoding="latin-1") as out:
            out.write("### Generated by tools/port_eu5_flags.py from explicit revolutionary flag conditions.\n\n")
            out.write("\n".join(revolutionary_lines))
    if revolutionary_only:
        return

    # --- Account for EVERY EU4 vanilla tag ---
    # Tags without an EU5 flag_definition list (e.g. POL: EU5 has a default
    # CoA named POL but no list) get a base <TAG>.tga from the EU5 default
    # render when identity is proven by localisation name equality:
    #   1. same code in EU5 with same name (POL=Poland both sides)
    #   2. reverse-name: EU5-only code whose name matches the EU4 tag name
    #      (e.g. EU5 ATR Astrakhan -> EU4 AST)
    # SKIP_TAGS never take the same-code render (different country).
    # Next: same-code EU5 render when names are fuzzy-equal (ratio>=0.8 or
    # substring, e.g. AZT Aztec/Aztecs) — EU5 building-block art first.
    # Anything still unaccounted falls back to its vanilla EU4 flag art,
    # stretched to the wide cell (no EU5 counterpart exists for it).
    import unicodedata
    def load_names(paths):
        out = {}
        for p in paths:
            try: s = open(p, encoding="utf-8-sig", errors="ignore").read()
            except Exception: continue
            for m in re.finditer(r'(?m)^\s*([A-Z]{2,5}):\d*\s+"([^"]*)"', s):
                out[m.group(1)] = m.group(2)
        return out
    def norm_name(s):
        return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())
    eu4_names = load_names([f"{EU4_GAME}/localisation/countries_l_english.yml"])
    for f in glob.glob(f"{EU4_GAME}/common/country_tags/*.txt"):
        for line in open(f, errors="ignore"):
            m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', line)
            if m and m.group(1) not in eu4_names:
                eu4_names[m.group(1)] = m.group(2).replace("_", " ")
    if HET_DIR:
        _het_loc = load_names(glob.glob(f"{HET_DIR}/localisation/**/*.yml", recursive=True))
        eu4_names.update({k: v for k, v in _het_loc.items() if k in HISTORICAL_BOUND})
    eu5_names = load_names(
        glob.glob(f"{EU5_GAME}/main_menu/localization/english/*country_names*_l_english.yml") +
        glob.glob(f"{EU5_MOD}/main_menu/localization/english/*country_names*_l_english.yml"))
    eu5_by_name = {}
    for code, nm in eu5_names.items():
        eu5_by_name.setdefault(norm_name(nm), code)
    n_listed = len(base_map)
    n_identity = n_reverse = n_samecode = n_remap = n_template = n_template_eu4 = 0
    inv_remap = {v: k for k, v in TAG_REMAP.items()}
    # IDENTITY_OK / ACCOUNT_REMAP defined at module level.
    try:
        import coa_compose as _cc
        defs_keys = set(_cc.load_defs().keys())
        setup_tags = set(_cc._setup_contexts().keys())
    except Exception:
        defs_keys, setup_tags = set(), set()
    fallback_tags = set()
    force_template = set()
    import difflib
    for tag in sorted(EU4_TAGS):
        if tag in ACCOUNT_REMAP or tag in FLAG_TIE:
            # Verified tie wins over flag-def base (e.g. KOR->JOE); targets
            # without a scripted def (LUB->LBA) are template-generated by
            # the exporter, so no defs_keys gate here.
            base_map[tag] = ACCOUNT_REMAP.get(tag) or FLAG_TIE[tag]
            continue
        if tag in HISTORICAL_BOUND and INDEX_BOUND.get(tag) not in (None, tag):
            # Cross-code HET bind: resolve defkey/template via the bound
            # EU5 code (e.g. KRN -> CAR), never the EU4 tag's own EU5 namesake.
            _bc = INDEX_BOUND[tag]
            base_map[tag] = _bc
            if _bc in defs_keys:
                n_identity += 1
            elif _bc in setup_tags:
                n_template += 1
            else:
                n_template_eu4 += 1
                force_template.add(tag)
            continue
        if tag in base_map:
            continue
        row = TAG_INDEX.get(tag)
        if row and not row["bound"]:
            # An empty binding records a reviewed absence. PNG filenames
            # and name heuristics must not override it.
            base_map[tag] = tag
            force_template.add(tag)
            n_template_eu4 += 1
            continue
        # Scripted arms are renderable directly. A missing optional PNG
        # must not demote a reviewed mapping (e.g. MLH -> MUL) to a template.
        indexed = indexed_flag(tag, _renderable_defs, setup_tags)
        if indexed:
            base_map[tag] = indexed
            if indexed in _renderable_defs:
                n_identity += 1
            else:
                n_template += 1
            continue
        src = None
        eu4n = norm_name(eu4_names.get(tag, ""))
        eu5n = norm_name(eu5_names.get(tag, ""))
        has_png = os.path.exists(os.path.join(EU5FLAGS_DIR, tag + ".png"))
        if tag in ACCOUNT_REMAP:
            src = ACCOUNT_REMAP[tag]; n_identity += 1
        elif (tag in IDENTITY_OK or tag in HISTORICAL_BOUND) and tag in defs_keys:
            src = tag; n_identity += 1
        elif tag in inv_remap and os.path.exists(os.path.join(EU5FLAGS_DIR, inv_remap[tag] + ".png")):
            src = inv_remap[tag]; n_remap += 1
        elif tag not in SKIP_TAGS and eu4n and eu5n == eu4n and has_png:
            src = tag; n_identity += 1
        elif eu4n:
            code = eu5_by_name.get(eu4n)
            if code and code != tag and os.path.exists(os.path.join(EU5FLAGS_DIR, code + ".png")):
                src = code; n_reverse += 1
        if not src and tag not in SKIP_TAGS and eu4n and eu5n and has_png:
            # fuzzy same-code: name variants of the same country
            ratio = difflib.SequenceMatcher(None, eu4n, eu5n).ratio()
            shorter = min(len(eu4n), len(eu5n))
            if ratio >= 0.8 or (shorter >= 3 and (eu4n in eu5n or eu5n in eu4n)):
                src = tag; n_samecode += 1
        if not src and tag not in SKIP_TAGS and tag in setup_tags and eu4n and eu5n and (eu4n in eu5n or eu5n in eu4n or eu4n == eu5n):
            # EU5-1444/EU5 generates this country's CoA from template lists
            # at runtime (no scripted def): exporter generates it the same
            # way. Name-similarity guard: same code but different EU5
            # country (e.g. TRS Tarusa vs Transoxiana) must not use it.
            src = tag; n_template += 1
        if not src:
            # Last resort: EU5 template generation with EU4 context
            # (culture/religion/government from EU4 history). Every EU4 tag
            # must compose from EU5 blocks; no EU4 vanilla flag files.
            # Force-listed so the exporter generates this def instead of
            # reusing a same-code scripted def of a different country.
            src = tag; n_template_eu4 += 1
            force_template.add(tag)
        if src:
            base_map[tag] = src
        else:
            fallback_tags.add(tag)
    verify_tie_uniqueness()
    # per-tag source audit: every EU4 tag from EU5-1444 / EU5, in that order
    try:
        import coa_compose as _cc2
        _origins = {}
        for _t, _dk in base_map.items():
            _origins[_t] = _cc2.def_origin(_dk) or "template"
    except Exception:
        _origins = {}
    with open(os.path.join(HERE, "tools", "tag_sources.txt"), "w") as _sf:
        for _t in sorted(EU4_TAGS):
            _sf.write(f"{_t} {_origins.get(_t, 'fallback')}\n")
    print(f"tag accounting (EU4 vanilla tags={len(EU4_TAGS)}): EU5-list={n_listed} "
          f"identity={n_identity} reverse-name={n_reverse} samecode-fuzzy={n_samecode} remap={n_remap} template={n_template} templateEU4ctx={n_template_eu4} EU4-art-fallback={len(fallback_tags)}")

    header = "### Generated by tools/port_eu5_flags.py from EU5 flag_definitions.\n### EU5 priority order: first matching text wins (highest priority first).\n\n"
    content = header + "\n".join(out_lines)
    print(f"tags generated: {tags_done}, coa keys needed: {len(needed_coa)}")
    print("unmapped entries:", len(report))
    if dry:
        for r in report[:60]: print(" ", r)
        open(os.path.join(HERE, "tools", "port_report.txt"), "w").write("\n".join(report))
        return
    out_path = os.path.join(HERE, "customizable_localization", "dynamic_flags_eu5.txt")
    # EU4 reads script files as latin-1: accented dynasty names in
    # triggers (d'Aragó, de Trastámara) must byte-match the engine's
    # strings, so write latin-1 (all non-ascii in this file is <= U+00FF).
    open(out_path, "w", encoding="latin-1").write(content)
    open(os.path.join(HERE, "tools", "port_report.txt"), "w").write("\n".join(report))
    # Flag files are composed at runtime by the shim (EU5-style) from
    # definitions + building blocks exported by export_coa_blocks.py.
    # This generator only writes the manifest: "<file_stem> <def_key>" for
    # every flag file the runtime must produce (needed coa keys plus each
    # EU5-accounted tag's base file, whose def may differ from the tag,
    # e.g. FRA.tga from FRA_white). EU4-fallback tags ship nothing: the
    # engine uses its own/other mods' files for them.
    file_map = dict(needed_coa)
    for tag_, dcoa in base_map.items():
        file_map[tag_] = dcoa  # base binding wins over dynamic-key self-map (e.g. KOR->JOE)
    manifest_path = os.path.join(HERE, "tools", "flag_keys.txt")
    n = 0
    with open(manifest_path, "w") as f:
        for dst_name in sorted(file_map):
            f.write(f"{dst_name} {file_map[dst_name]}\n")
            n += 1
    print(f"flag manifest: {n} files -> {manifest_path}")
    with open(os.path.join(HERE, "tools", "force_template.txt"), "w") as _ff:
        for _t in sorted(force_template): _ff.write(_t + "\n")
    print("run tools/export_coa_blocks.py to export defs + block textures")

if __name__ == "__main__":
    main()
    if "--dry-run" not in sys.argv:
        import shared_triggers
        shared_triggers.share()
