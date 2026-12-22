"""Translate EU5 conditions into EU4 conditions.

translate_trigger() turns one EU5 trigger block into EU4 text, or says which
part has no EU4 equivalent. The words themselves come from eu5_vocabulary.py.
"""
import glob, re

from eu4_data import *
from eu5_data import *
from eu5_vocabulary import *
from tag_bindings import INV_BOUND

APPROXIMATIONS = []
SAVED_SCOPES = {}
CURRENT_CTAG = [None]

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

class Unmapped(Exception):
    pass

def scalar(v):
    return v[0] if isinstance(v, list) and v else v

def as_block(v):
    x = scalar(v)
    return x if isinstance(x, dict) else {}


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
        if key == "OR":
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
        if key == "or" and isinstance(val, dict):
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
                _provs |= area_provinces().get(_sub, set())
        else:
            _provs = area_provinces().get(_an)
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
