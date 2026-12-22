#!/usr/bin/env python3
"""Simulate shim name resolution for every EU4 tag at the 1444 start:
dynamic name entry (if any) -> base name, then EU5 construction entry +
rank entry substitution ($NAME$/$ADJ$/$RANK$), exactly as the shim does.
Context (rank/gov/culture/religion/reforms/dynasty) comes from EU4
history/countries files. Writes tools/audit_strings.tsv:
  tag  base_name  adj  rank_key  rank_text  construction_key  final_name
Usage: python3 tools/audit_strings.py
"""
import functools, glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import name_blocks
import port_eu5_names as pn
import port_eu5_flags as pf

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EU4 = pf.EU4_GAME
HET_DIR = getattr(pf, "HET_DIR", "")

def _hist_cands(tag):
    if HET_DIR:
        overrides = sorted(glob.glob(f"{HET_DIR}/history/countries/{tag}*.txt"))
        if overrides:
            return overrides
    return sorted(glob.glob(f"{EU4}/history/countries/{tag}*.txt"))

def scalar(v):
    return v[0] if isinstance(v, list) and v else v

REFORM_RANK = {}
def _walk_reforms(node, keyname=None):
    if isinstance(node, dict):
        if keyname and "fixed_rank" in node:
            try: REFORM_RANK[keyname] = int(str(scalar(node["fixed_rank"][0])))
            except Exception: pass
        for k, vals in node.items():
            for v in vals if isinstance(vals, list) else [vals]:
                _walk_reforms(v, k)
try:
    for _rp in sorted(glob.glob(f"{EU4}/common/government_reforms/*.txt")):
        _walk_reforms(pf.parse_file(_rp))
except Exception:
    pass

# Reform slot groups from EU4 governments files: sibling reform ids in
# one list share a slot - adding one replaces the others (engine
# behaviour, e.g. daimyo -> shogunate for TKG in 1600).
REFORM_GROUPS = {}
try:
    _reform_names = set(REFORM_RANK)
    for _rp in sorted(glob.glob(f"{EU4}/common/government_reforms/*.txt")):
        _reform_names.update(pf.parse_file(_rp).keys())
    def _walk_groups(node):
        if isinstance(node, dict):
            _keys = {k.split("@OP@")[0] for k in node.keys()}
            if len(_keys) >= 2 and _keys <= _reform_names:
                for _x in _keys: REFORM_GROUPS.setdefault(_x, set()).update(_keys)
            for _v in node.values(): _walk_groups(_v)
        elif isinstance(node, list):
            if len(node) >= 2 and all(isinstance(x, str) and x in _reform_names for x in node):
                _grp = frozenset(node)
                for _x in node: REFORM_GROUPS.setdefault(_x, set()).update(_grp)
            for _v in node: _walk_groups(_v)
    for _gp in sorted(glob.glob(f"{EU4}/common/governments/*.txt")):
        _walk_groups(pf.parse_file(_gp))
except Exception:
    pass

# Province ownership at 1444 (EU4 history/provinces first owner = tag),
# for owns-trigger evaluation in flag/name entries.
PROVINCE_OWNER = {}
PROV_DEV = {}
HRE_PROVS = set()
try:
    for _pp in sorted(glob.glob(f"{EU4}/history/provinces/*.txt")):
        if HET_DIR:
            _override = os.path.join(HET_DIR, "history/provinces", os.path.basename(_pp))
            if os.path.isfile(_override):
                _pp = _override
        _txt = open(_pp, encoding="latin-1", errors="ignore").read()
        _m = re.search(r"(?m)^\s*owner\s*=\s*([A-Z]{3})\b", _txt)
        _pid = re.search(r"(\d+) - ", os.path.basename(_pp))
        if _m and _pid:
            PROVINCE_OWNER[int(_pid.group(1))] = _m.group(1)
        if _pid:
            # Inline ownership changes can precede the province's static
            # development and HRE fields (Stargard in particular).
            _static = re.sub(r"(?m)^\s*\d{4}\.\d+\.\d+\s*=\s*\{[^{}\n]*\}", "", _txt)
            _top = re.split(r"(?m)^\s*\d{4}\.\d+\.\d+\s*=", _static)[0]
            _dev = 0
            for _k in ("base_tax", "base_production", "base_manpower"):
                _dm = re.search(rf"(?m)^\s*{_k}\s*=\s*(\d+)", _top)
                if _dm: _dev += int(_dm.group(1))
            PROV_DEV[int(_pid.group(1))] = _dev
            if re.search(r"(?m)^\s*hre\s*=\s*yes\b", _top):
                HRE_PROVS.add(int(_pid.group(1)))
except Exception:
    pass

HRE_TAGS = set()
try:
    for _pp in sorted(glob.glob(f"{EU4}/history/countries/*.txt")) + (sorted(glob.glob(f"{HET_DIR}/history/countries/*.txt")) if HET_DIR else []):
        _tm = re.match(r"([A-Z]{3})\s*-\s*", os.path.basename(_pp))
        if not _tm: continue
        _head = re.split(r"(?m)^\d{3,4}\.\d+\.\d+\s*=",
                         open(_pp, encoding="latin-1", errors="ignore").read())[0]
        _cm = re.search(r"(?m)^\s*capital\s*=\s*(\d+)", _head)
        if _cm and int(_cm.group(1)) in HRE_PROVS:
            HRE_TAGS.add(_tm.group(1))
except Exception:
    pass

# EU4 map membership for any_owned_province evaluation:
# AREA_PROVS area->provinces, REGION_PROVS region->provinces (via areas),
# SUPER_PROVS superregion->provinces (via regions).
def _brace_extract2(s, start_brace):
    d = 0; k = start_brace; in_str = False
    while k < len(s):
        c = s[k]
        if c == '"': in_str = not in_str
        elif not in_str:
            if c == "{": d += 1
            elif c == "}":
                d -= 1
                if d == 0: return s[start_brace+1:k]
        k += 1
    return ""

def _map_blocks(fname):
    out = {}
    try: s = open(os.path.join(EU4, "map", fname), encoding="utf-8-sig", errors="ignore").read()
    except OSError: return out
    s = re.sub(r"(?m)#.*$", "", s)
    for m in re.finditer(r"(?m)^([a-z0-9_]+)\s*=\s*\{", s):
        out[m.group(1)] = _brace_extract2(s, s.find("{", m.start()))
    return out

AREA_PROVS = {name: {int(x) for x in re.findall(r"\d+", body)}
              for name, body in _map_blocks("area.txt").items()}
REGION_PROVS = {}
for _rn, _rb in _map_blocks("region.txt").items():
    _am = re.search(r"areas\s*=\s*\{([^}]*)\}", _rb)
    _provs = set()
    if _am:
        for _a in _am.group(1).split():
            _provs |= AREA_PROVS.get(_a, set())
    REGION_PROVS[_rn] = _provs
SUPER_PROVS = {}
for _sn, _sb in _map_blocks("superregion.txt").items():
    _provs = set()
    for _r in _sb.split():
        _provs |= REGION_PROVS.get(_r, set())
    SUPER_PROVS[_sn] = _provs

BOUND = {}
SETUP_DIFFICULTY = {}
try:
    with open(os.path.join(HERE, "tools", "tag_index.tsv")) as _f:
        _hdr = _f.readline().rstrip("\n").split("\t")
        for _line in _f:
            _p = _line.rstrip("\n").split("\t")
            if len(_p) == len(_hdr):
                BOUND[_p[0]] = dict(zip(_hdr, _p)).get("bound", "")
    for _root in (f"{pf.EU5_MOD}/in_game/setup/countries", f"{pf.EU5_GAME}/in_game/setup/countries"):
        for _path in sorted(glob.glob(f"{_root}/*.txt")):
            _cur = None
            for _line in open(_path, errors="ignore"):
                _m = re.match(r"^(?:REPLACE:)?([A-Z]{3})\s*=\s*\{", _line)
                if _m: _cur = _m.group(1)
                elif _cur:
                    _dm = re.search(r"^\s*difficulty\s*=\s*(\d+)", _line)
                    if _dm:
                        SETUP_DIFFICULTY.setdefault(_cur, int(_dm.group(1)))
                        _cur = None
except Exception:
    pass

# EU5 setup rank tiers by bound code (10_countries country_rank), mirroring
# the shim's bishopric re-evaluation (tools/setup_ranks.txt).
SETUP_RANKS = {}
try:
    _si = pf.setup_country_info()
    for _t, _b in BOUND.items():
        _info = _si.get(_b) or _si.get(_b.split("_")[0]) or {}
        _r = _info.get("rank")
        if _r is None and any("bishopric" in _inc for _inc in _info.get("includes", [])):
            # Bishopric-template setups without an explicit country_rank
            # (e.g. EU5-1444's BID/BIO/KUR) sit at the EU5 default tier,
            # county: generic duchy-tier evaluation would otherwise
            # inflate them to Prince-Archbishopric at EU4 rank 1.
            _r = 0
        if _r is not None:
            SETUP_RANKS[_t] = _r
except Exception:
    pass

CULTURE_GROUP = {}
try:
    for _p in sorted(glob.glob(f"{EU4}/common/cultures/*.txt")):
        _data = pf.parse_file(_p)
        for _gname, _gvals in _data.items():
            for _gv in _gvals:
                if isinstance(_gv, dict):
                    for _ck in _gv.keys():
                        if isinstance(_gv.get(_ck), list):
                            CULTURE_GROUP[_ck] = _gname
except Exception:
    pass
for _jc in ("togoku", "japanese", "kyushuan"):
    CULTURE_GROUP.setdefault(_jc, "japanese_g")

# EU4 government-name definitions in file order (the engine picks the
# first whose trigger passes; shim asks the engine directly via
# CCountry::GetGovernmentName, simulator replays the same picker here).
GOVNAME_DEFS = []
try:
    for _gp in sorted(glob.glob(f"{EU4}/common/government_names/*.txt")):
        _gd = pf.parse_file(_gp)
        for _gname, _gvals in _gd.items():
            for _gv in _gvals:
                if isinstance(_gv, dict):
                    GOVNAME_DEFS.append(_gv)
except Exception:
    pass

COUNTY_TIER_KEYS = {"COUNTY", "TRIBE", "CHIEFDOM", "HORDE", "DAIMYO",
                    "INDEP_DAIMYO", "COLONY", "IKKO_IKKI_COMMUNE"}


def eu4_govname_key(tag, ctx):
    """Replay EU4's government-name picker over a simulator ctx:
    first definition (file order) whose trigger passes and whose rank
    table has the ctx rank; returns its loc key or ""."""
    ctx2 = dict(ctx)
    if ctx2.get("gov") == "monarchy":
        # monarchy_mechanic is a basic (invisible) reform the engine
        # grants every monarchy-mechanic country; simulator reform sets
        # from history heads carry e.g. feudalism_reform instead.
        ctx2["reforms"] = set(ctx2.get("reforms", set())) | {"monarchy_mechanic"}
    if tag == "JAP":
        # shogunate is JAP's implicit starting reform (its history
        # head lists only feudalism_reform); ASK lists it explicitly.
        ctx2["reforms"] = set(ctx2.get("reforms", set())) | {"shogunate"}
    if ctx2.get("gov") == "tribal":
        # tribe_mechanic likewise: basic reform behind the tribal
        # govname defs (TRIBE/CHIEFDOM/TRIBAL_KINGDOM ladder).
        ctx2["reforms"] = set(ctx2.get("reforms", set())) | {"tribe_mechanic"}
    for _gv in GOVNAME_DEFS:
        _rank = pf.scalar(_gv.get("rank", [None])[0]) if _gv.get("rank") else None
        if not isinstance(_rank, dict):
            continue
        _key = pf.scalar(_rank.get(str(ctx2["rank"]), [None])[0]) if str(ctx2["rank"]) in _rank else None
        if not _key:
            continue
        _gr = _gv.get("government_reform")
        if _gr and str(pf.scalar(_gr[0])) not in ctx2.get("reforms", set()):
            continue
        _trig = _gv.get("trigger")
        if _trig and not eval_trigger(pf.as_block(pf.scalar(_trig[0])), tag, ctx2):
            continue
        return str(_key)
    return ""

_TAG_FILES = {}
try:
    for _p in sorted(glob.glob(f"{EU4}/common/country_tags/*.txt")):
        for _line in open(_p, errors="ignore"):
            _m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', _line)
            if _m:
                _TAG_FILES[_m.group(1)] = _m.group(2)
except Exception:
    pass

# EU5 setup rank tiers per EU4 tag (tools/setup_ranks.txt): effective
# rank floor mirroring the shim (EU5 tier at game start when higher than
# the EU4 rank field: SWE/NOR kingdom, MUG empire via formable).
SETUP_RANK = {}
try:
    for _ln in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "setup_ranks.txt")):
        _p = _ln.split()
        if len(_p) == 2:
            SETUP_RANK[_p[0]] = int(_p[1])
except Exception:
    SETUP_RANK = {}
# File-derived ranks (incl. bishopric-default-county fallback for TNT)
# supplement the setup_country_info-derived SETUP_RANKS above.
SETUP_RANKS.update({k: v for k, v in SETUP_RANK.items() if k not in SETUP_RANKS})

# EU4 in-engine country ranks at game start (tools/eu4_ranks.txt,
# extracted by tools/make_eu4_ranks.py from a DYN_RANK_DUMP sweep log):
# the authoritative EU4 rank per tag -- NOT EU5 setup ranks. Shim reads
# the live country rank field; the simulator reads this table.
EU4_RANKS = {}
try:
    for _ln in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "eu4_ranks.txt")):
        _p = _ln.split()
        if len(_p) == 2:
            EU4_RANKS[_p[0]] = int(_p[1])
except Exception:
    EU4_RANKS = {}

# Shim data files (tools/shim_config.txt, tools/rank_floors.txt):
# tunables shared with the C++ shim so simulator and game agree.
SHIM_CFG = {}
try:
    for _ln in open(os.path.join(HERE, "tools", "shim_config.txt")):
        _ln = _ln.split("#")[0].strip()
        if "=" in _ln:
            _k, _v = _ln.split("=", 1)
            SHIM_CFG[_k.strip()] = _v.strip()
except Exception:
    pass
_DEV_TIER_STEP = int(SHIM_CFG.get("dev_tier_step", "100"))
EXOTIC_GOVNAMES = set()
try:
    for _ln in open(os.path.join(HERE, "tools", "exotic_govnames.txt")):
        _ln = _ln.strip()
        if _ln: EXOTIC_GOVNAMES.add(_ln)
except Exception:
    pass
# (reeval/plain-guard pattern lists removed: those cases are now
# per-tag texts in the generated entries, see port_eu5_names probe.)
RANK_FLOORS = {}
try:
    for _ln in open(os.path.join(HERE, "tools", "rank_floors.txt")):
        _ln = _ln.strip()
        if _ln and not _ln.startswith("#"):
            _p = _ln.split()
            if len(_p) == 2: RANK_FLOORS[_p[0]] = int(_p[1])
except Exception:
    pass

def virtual_flag_rank(tag, eu4_rank, dev=0):
    """EU5-equivalent rank for flag entry evaluation: setup rank plus
    EU4 rank delta from its start rank (mirrors dynname shim). Offset
    tags also gain a tier at >dev_tier_step total development (the
    EU4 ladder has no county->duchy step for them, so dev is the
    reachable EU5-duchy equivalent)."""
    if tag in SETUP_RANKS and tag in EU4_RANKS:
        v = SETUP_RANKS[tag] + (eu4_rank - EU4_RANKS[tag])
        if SETUP_RANKS[tag] != EU4_RANKS[tag] and dev > _DEV_TIER_STEP:
            v += 1
        return max(0, min(3, v))
    return eu4_rank

# Formation-decision ranks (EU4 decisions set_government_rank on
# change_tag): used for formable-only tags that own nothing at 1444
# (e.g. MUG: set_government_rank = 3 on forming -> Mughal Empire).
DECISION_RANKS = {}
try:
    for _p in sorted(glob.glob(f"{EU4}/decisions/*.txt")):
        _s = open(_p, errors="ignore").read()
        for _m in re.finditer(r"set_government_rank\s*=\s*(\d+)", _s):
            _win = _s[max(0, _m.start()-3000):_m.start()]
            _tags = re.findall(r"change_tag\s*=\s*([A-Z]{3,})", _win)
            if _tags:
                DECISION_RANKS[_tags[-1]] = int(_m.group(1))
except Exception:
    DECISION_RANKS = {}
_OWNED_AT_1444 = set(PROVINCE_OWNER.values())

# PU seniors active at 1444.11.11 from EU4 history/diplomacy union blocks:
# {junior_tag: senior_tag}. Used for overlord_dynasty in history_ctx so
# PU-senior dynasty triggers (e.g. Kalmar Wittelsbach variants for SWE/NOR)
# evaluate in the offline simulator as they do in-engine.
PU_SENIOR = {}
SUBJECT_OF = {}
SUBJECT_TYPE = {}
try:
    _diplomacy = sorted(glob.glob(f"{EU4}/history/diplomacy/*.txt"))
    if HET_DIR:
        _diplomacy += sorted(glob.glob(f"{HET_DIR}/history/diplomacy/*.txt"))
    for _p in _diplomacy:
        _s = open(_p, errors="ignore").read()
        for _m in re.finditer(r"(?m)^(\w+) = \{(.*?)^\}", _s, re.S):
            _kind = _m.group(1)
            if _kind not in ("union", "vassal", "march", "dependency"):
                continue
            _b = _m.group(2)
            _f = re.search(r"first = (\w+)", _b); _sec = re.search(r"second = (\w+)", _b)
            _sd = re.search(r"start_date = (\d+)\.(\d+)\.(\d+)", _b)
            _ed = re.search(r"end_date = (\d+)\.(\d+)\.(\d+)", _b)
            if not (_f and _sec): continue
            def _dt(mm): return (int(mm.group(1)), int(mm.group(2)), int(mm.group(3))) if mm else None
            if _sd and _dt(_sd) > (1444, 11, 11): continue
            if _ed and _dt(_ed) <= (1444, 11, 11): continue
            junior = _sec.group(1)
            SUBJECT_OF[junior] = _f.group(1)
            if _kind == "dependency":
                dependency_type = re.search(r"\bsubject_type\s*=\s*(\w+)", _b)
                SUBJECT_TYPE[junior] = dependency_type.group(1) if dependency_type else None
            else:
                SUBJECT_TYPE[junior] = "personal_union" if _kind == "union" else _kind
            if _kind == "union":
                PU_SENIOR[junior] = _f.group(1)
except Exception:
    PU_SENIOR = {}
    SUBJECT_OF = {}
    SUBJECT_TYPE = {}

@functools.cache
def _owner_history():
    """[(date, new owner)] of every EU4 province, in order."""
    out = []
    for path in glob.glob(f"{pf.EU4_GAME}/history/provinces/*.txt"):
        text = re.sub(r"#[^\n]*", "", open(path, encoding="latin-1").read())
        first = re.search(r"(?m)^\s*\d+\.\d+\.\d+\s*=", text)
        start = re.search(r"\bowner\s*=\s*(\w+)", text[:first.start()] if first else text)
        dated = re.findall(r"(?m)^(\d+)\.(\d+)\.(\d+)\s*=\s*\{(?:[^{}]|\{[^{}]*\})*?\bowner\s*=\s*(\w+)", text)
        out.append(([((0, 0, 0), start[1])] if start else []) +
                   sorted(((int(y), int(m), int(d)), o) for y, m, d, o in dated))
    return out

@functools.cache
def living_tags(year):
    """Countries that own a province on 11 November of that year."""
    owners = ([o for date, o in changes if date <= (year, 11, 11)] for changes in _owner_history())
    return frozenset(o[-1] for o in owners if o)

def history_ctx(tag, _pu_depth=0):
    _owns0 = {pid for pid, t in PROVINCE_OWNER.items() if t == tag}
    ctx = {"rank": 1, "gov": "monarchy", "culture": None, "religion": None,
           "dynasty": None, "overlord_dynasty": None, "is_subject": tag in SUBJECT_OF,
           "subject_type": SUBJECT_TYPE.get(tag),
           "is_elector": False,
           "reforms": set(), "found": False, "culture_group": None,
           "owns": _owns0, "existing_tags": living_tags(1444),
           "dev": sum(PROV_DEV.get(_p, 0) for _p in _owns0)}
    cands = _hist_cands(tag)
    # Disambiguate same-prefix files (LUB - Lubeck vs LUB - Luba) via the
    # country_tags filename for this tag. Filename spacing varies in
    # vanilla ("KER- Keres.txt", "PGS  - Pangasinan.txt"): match loosely.
    if _TAG_FILES.get(tag):
        _exact = [c for c in cands
                  if re.match(rf"^{re.escape(tag)}\s*-\s*{re.escape(_TAG_FILES[tag])}\.txt$",
                              os.path.basename(c))]
        if _exact:
            cands = _exact
    if not cands:
        return ctx
    ctx["found"] = True
    s = open(cands[0], encoding="latin-1", errors="ignore").read()
    head = re.split(r"(?m)^\d{3,4}\.\d+\.\d+\s*=", s)[0]
    m = re.search(r"(?m)^\s*government_rank\s*=\s*(\d+)", head)
    if m: ctx["rank"] = int(m.group(1))
    m = re.search(r"(?m)^\s*government\s*=\s*([a-z_]+)", head)
    if m: ctx["gov"] = m.group(1)
    m = re.search(r"(?m)^\s*capital\s*=\s*(\d+)", head)
    if m: ctx["capital"] = int(m.group(1))
    m = re.search(r"(?m)^\s*primary_culture\s*=\s*([a-z_]+)", head)
    if m: ctx["culture"] = m.group(1)
    m = re.search(r"(?m)^\s*religion\s*=\s*([a-z_]+)", head)
    if m: ctx["religion"] = m.group(1)
    if re.search(r"(?m)^\s*elector\s*=\s*yes\b", head):
        ctx["is_elector"] = True
    for m in re.finditer(r"(?m)^\s*add_government_reform\s*=\s*([a-z_]+)", head):
        ctx["reforms"].add(m.group(1))
    # rank from reforms when history omits it (engine: max fixed_rank wins)
    if not re.search(r"(?m)^\s*government_rank\s*=", head):
        ranks = [REFORM_RANK[r] for r in ctx["reforms"] if r in REFORM_RANK]
        if ranks: ctx["rank"] = max(ranks)
        elif ctx["gov"] in ("monarchy", "theocracy"):
            ctx["rank"] = 1
    # Ruler dynasty at 1444.11.11: latest dated monarch block <= start
    # (first-match would take the earliest monarch in the file, e.g.
    # Navarre's Carlos III d'Evreux instead of Juan II de Trastámara).
    _dyn = None
    _hdrs = list(re.finditer(r"(?m)^(\d{3,4})\.(\d{1,2})\.(\d{1,2})\s*=", s))
    for _i, _hm in enumerate(_hdrs):
        _dt = (int(_hm.group(1)), int(_hm.group(2)), int(_hm.group(3)))
        if _dt > (1444, 11, 11):
            break
        _seg_end = _hdrs[_i + 1].start() if _i + 1 < len(_hdrs) else len(s)
        _seg = s[_hm.start():_seg_end]
        _mm = re.search(r"(?m)^\s*monarch\s*=\s*\{", _seg)
        if _mm:
            _mseg = _seg[_mm.start():]
            _dm = re.search(r"(?m)^\s*dynasty\s*=\s*\"([^\"]+)\"", _mseg)
            if _dm:
                _dyn = _dm.group(1)
                # Regency: EU5 ruler_or_heir_if_regent triggers (Timurid
                # prince flavour) read the HEIR's dynasty while a regent
                # rules (e.g. FRS 1442 Simnani regent, Timurid heir).
                _heir_at = _mseg.find("heir")
                _mon_part = _mseg[:_heir_at] if _heir_at >= 0 else _mseg
                if re.search(r"\bregent\s*=\s*yes\b", _mon_part):
                    _hm = re.search(r"(?m)^\s*heir\s*=\s*\{", _mseg)
                    if _hm:
                        _hd = re.search(r"(?m)^\s*dynasty\s*=\s*\"([^\"]+)\"",
                                        _mseg[_hm.start():])
                        if _hd:
                            _dyn = _hd.group(1)
    if _dyn is not None:
        ctx["dynasty"] = _dyn
    else:
        m = re.search(r"(?m)^\s*dynasty\s*=\s*\"([^\"]+)\"", s)
        if m: ctx["dynasty"] = m.group(1)
    ctx["culture_group"] = CULTURE_GROUP.get(ctx["culture"] or "")
    # EU4 in-engine rank wins (rank-dump table); formable-only tags take
    # their formation-decision rank; otherwise dated government_rank
    # blocks <=1444.11.11 (latest wins) as fallback inference.
    if tag in EU4_RANKS:
        ctx["rank"] = EU4_RANKS[tag]
    else:
        _cur_date = (0, 0, 0)
        for _ln in s.splitlines():
            _dm = re.match(r"\s*(\d{3,4})\.(\d{1,2})\.(\d{1,2})\s*=", _ln)
            if _dm:
                _cur_date = (int(_dm.group(1)), int(_dm.group(2)), int(_dm.group(3)))
                continue
            _rm = re.search(r"government_rank\s*=\s*(\d+)", _ln)
            if _rm and _cur_date <= (1444, 11, 11):
                ctx["rank"] = int(_rm.group(1))
    if tag not in _OWNED_AT_1444 and tag in DECISION_RANKS:
        ctx["rank"] = DECISION_RANKS[tag]
    if _pu_depth == 0 and tag in PU_SENIOR:
        ctx["overlord_dynasty"] = history_ctx(PU_SENIOR[tag], _pu_depth=1)["dynasty"]
    return ctx

# The eu4_ranks.txt sweep predates the HET binding, so bound companion
# tags are absent from it. Fill those from their EU4 history heads
# (history_ctx above: government_rank with the simulator's defaults) —
# every country carries a rank in engine/history data, no per-tag
# table entries needed.
for _t in list(BOUND):
    if _t not in EU4_RANKS:
        EU4_RANKS[_t] = history_ctx(_t)["rank"]

def history_ctx_at(tag, ymd):
    """history_ctx with EU4 dated history blocks applied up to ymd:
    govform/culture/religion/rank/reforms/elector/dynasty from dated
    blocks (1444 base from history_ctx; province ownership/dev keep
    1444 values - bookmark tests pin attribute-driven name rules)."""
    ctx = history_ctx(tag)
    cands = _hist_cands(tag)
    if _TAG_FILES.get(tag):
        _exact = [c for c in cands
                  if re.match(rf"^{re.escape(tag)}\s*-\s*{re.escape(_TAG_FILES[tag])}\.txt$",
                              os.path.basename(c))]
        if _exact:
            cands = _exact
    if not cands:
        return ctx
    s = open(cands[0], encoding="latin-1", errors="ignore").read()
    hdrs = list(re.finditer(r"(?m)^(\d{3,4})\.(\d{1,2})\.(\d{1,2})\s*=", s))
    segs = []
    for i, hm in enumerate(hdrs):
        dt = (int(hm.group(1)), int(hm.group(2)), int(hm.group(3)))
        if dt <= (1444, 11, 11) or dt > ymd:
            continue
        end = hdrs[i + 1].start() if i + 1 < len(hdrs) else len(s)
        segs.append((dt, s[hm.start():end]))
    segs.sort(key=lambda x: x[0])
    for _dt, seg in segs:
        m = re.search(r"(?m)^\s*government_rank\s*=\s*(\d+)", seg)
        if m: ctx["rank"] = int(m.group(1))
        m = re.search(r"(?m)(?:^\s*|^\d{3,4}\.\d+\.\d+\s*=\s*\{\s*)capital\s*=\s*(\d+)", seg)
        if m: ctx["capital"] = int(m.group(1))
        m = re.search(r"(?m)^\s*government\s*=\s*([a-z_]+)", seg)
        if m: ctx["gov"] = m.group(1)
        elif re.search(r"(?m)^\s*set_legacy_government\s*=\s*([a-z_]+)", seg):
            # Govform restorations via legacy switch (ENG 1660 etc.)
            ctx["gov"] = re.search(r"(?m)^\s*set_legacy_government\s*=\s*([a-z_]+)", seg).group(1)
        m = re.search(r"(?m)^\s*primary_culture\s*=\s*([a-z_]+)", seg)
        if m: ctx["culture"] = m.group(1)
        m = re.search(r"(?m)^\s*religion\s*=\s*([a-z_]+)", seg)
        if m: ctx["religion"] = m.group(1)
        if re.search(r"(?m)^\s*elector\s*=\s*yes\b", seg): ctx["is_elector"] = True
        if re.search(r"(?m)^\s*elector\s*=\s*no\b", seg): ctx["is_elector"] = False
        for m in re.finditer(r"(?m)^\s*add_government_reform\s*=\s*([a-z_]+)", seg):
            ctx["reforms"] -= REFORM_GROUPS.get(m.group(1), set())
            ctx["reforms"].add(m.group(1))
        for m in re.finditer(r"(?m)^\s*remove_government_reform\s*=\s*([a-z_]+)", seg):
            ctx["reforms"].discard(m.group(1))
        mm = re.search(r"(?m)^\s*monarch\s*=\s*\{", seg)
        if mm:
            mseg = seg[mm.start():]
            dm = re.search(r"(?m)^\s*dynasty\s*=\s*\"([^\"]+)\"", mseg)
            if dm:
                dyn = dm.group(1)
                heir_at = mseg.find("heir")
                mon_part = mseg[:heir_at] if heir_at >= 0 else mseg
                if re.search(r"\bregent\s*=\s*yes\b", mon_part):
                    hm2 = re.search(r"(?m)^\s*heir\s*=\s*\{", mseg)
                    if hm2:
                        hd = re.search(r"(?m)^\s*dynasty\s*=\s*\"([^\"]+)\"", mseg[hm2.start():])
                        if hd: dyn = hd.group(1)
                ctx["dynasty"] = dyn
    ctx["culture_group"] = CULTURE_GROUP.get(ctx["culture"] or "")
    return ctx

UNKNOWN = []

def _diplomatic_tag(sv, ctx):
    """Resolve the `emperor` target. ctx["emperor"] = None: no emperor."""
    return ctx.get("emperor", "HAB") if sv == "emperor" else sv

def _shared_triggers():
    path = os.path.join(HERE, "common", "scripted_triggers", "dti_triggers.txt")
    if not SHARED_TRIGGERS and os.path.exists(path):
        SHARED_TRIGGERS.update((k, v[0]) for k, v in pf.parse_file(path).items())
    return SHARED_TRIGGERS

SHARED_TRIGGERS = {}

def _with_arguments(node, args):
    if isinstance(node, dict):
        return {k: [_with_arguments(v, args) for v in vals] for k, vals in node.items()}
    return args.get(node, node) if isinstance(node, str) else node

def eval_trigger(node, tag, ctx):
    """Evaluate emitted EU4 trigger dict. node: dict of key->[values]."""
    if not isinstance(node, dict):
        return True
    for k, vals in node.items():
        kk = k.split("@OP@")[0]
        if kk in ("AND", "and"):
            for v in vals:
                if not eval_trigger(scalar(v) if not isinstance(v, dict) else v, tag, ctx):
                    return False
            continue
        if kk in ("OR", "or"):
            # OR block: any single clause (key/value entry) may satisfy it;
            # a multi-entry block is not AND semantics.
            def _any_clause(block):
                if not isinstance(block, dict):
                    return eval_trigger(block, tag, ctx)
                return any(eval_trigger({k2: [v2]}, tag, ctx)
                           for k2, vals2 in block.items() for v2 in vals2)
            # Parser merges repeated OR statements into one key with several
            # blocks: blocks AND together, clauses inside a block OR together.
            if not all(_any_clause(scalar(v) if not isinstance(v, dict) else v) for v in vals):
                return False
            continue
        if kk in ("NOT", "not"):
            for v in vals:
                if eval_trigger(scalar(v) if not isinstance(v, dict) else v, tag, ctx):
                    return False
            continue
        if kk in ("custom_trigger_tooltip", "hidden_effect", "always"):
            continue
        if kk in _shared_triggers():
            for v in vals:
                if isinstance(v, dict):  # { tag = ARA province = 213 }
                    args = {f"${k}$": scalar(x) for k, x in v.items()}
                    if not eval_trigger(_with_arguments(SHARED_TRIGGERS[kk], args), tag, ctx):
                        return False
                    continue
                want = str(scalar(v)) != "no"
                if eval_trigger(SHARED_TRIGGERS[kk], tag, ctx) != want:
                    return False
            continue
        if kk == "capital_scope":
            for v in vals:
                if not eval_trigger(scalar(v) if not isinstance(v, dict) else v, tag, ctx):
                    return False
            continue
        if kk == "has_opinion":
            # ctx["opinions"]: this country's opinion of others, by tag.
            for v in vals:
                who = _diplomatic_tag(scalar(v["who"][0]), ctx)
                if ctx.get("opinions", {}).get(who, 0) < int(scalar(v["value"][0])):
                    return False
            continue
        if kk == "overlord":
            _sub = dict(ctx); _sub["dynasty"] = ctx.get("overlord_dynasty")
            for v in vals:
                if not eval_trigger(scalar(v) if not isinstance(v, dict) else v, tag, _sub):
                    return False
            continue
        if kk in ("any_subject_country", "any_owned_subject_country"):
            _sub = dict(ctx); _sub["owns"] = ctx.get("subject_owns", set())
            _stag = ctx.get("subject_tag", tag)
            _sub["subject_type"] = ctx.get("subject_country_type", SUBJECT_TYPE.get(_stag))
            for v in vals:
                if not eval_trigger(scalar(v) if not isinstance(v, dict) else v, _stag, _sub):
                    return False
            continue
        if kk == "any_owned_province":
            for v in vals:
                blk = scalar(v) if not isinstance(v, dict) else v
                if not isinstance(blk, dict):
                    return False
                hit = False
                for sk, svs in blk.items():
                    skk = sk.split("@OP@")[0]
                    for sv in svs:
                        svv = str(scalar(sv)).strip('"')
                        if skk == "area":
                            provs = AREA_PROVS.get(svv, set())
                        elif skk == "region":
                            provs = REGION_PROVS.get(svv, set())
                        elif skk == "superregion":
                            provs = SUPER_PROVS.get(svv, set())
                        elif skk == "province_id":
                            provs = {int(svv)} if svv.isdigit() else set()
                        else:
                            continue
                        if ctx.get("owns", set()) & provs:
                            hit = True
                if not hit:
                    return False
            continue
        ok = True
        for v in vals:
            sv = scalar(v)
            sv = sv.strip('"') if isinstance(sv, str) else sv
            if kk == "tag":
                ok &= (sv == tag)
            elif kk == "government_rank":
                try: ok &= (ctx["rank"] >= int(sv))
                except Exception: ok = False
            elif kk == "government":
                ok &= (ctx["gov"] == sv)
            elif kk == "capital":
                ok &= (sv == str(ctx.get("capital")))
            elif kk == "was_tag":
                ok &= (sv in ctx.get("former_tags", set()))
            elif kk == "is_at_war":
                ok &= (bool(ctx.get("is_at_war")) == (sv in ("yes", True, "true")))
            elif kk == "region":
                # Only reached through capital_scope.
                ok &= (ctx.get("capital") is not None
                       and int(ctx["capital"]) in REGION_PROVS.get(sv, set()))
            elif kk == "dynasty":
                ok &= (ctx["dynasty"] == sv)
            elif kk == "primary_culture":
                ok &= (ctx["culture"] == sv)
            elif kk == "religion":
                ok &= (ctx["religion"] == sv)
            elif kk == "religion_group":
                ok &= (RELIGION_GROUP.get(ctx["religion"] or "") == sv)
            elif kk == "culture_group":
                ok &= (ctx.get("culture_group") == sv)
            elif kk == "has_reform":
                ok &= (sv in ctx["reforms"])
            elif kk == "exists":
                ok &= sv in ctx.get("existing_tags", ())
            elif kk == "is_year":
                try: ok &= (ctx.get("year", 1444) >= int(sv))
                except Exception: ok = False
            elif kk == "owns":
                try: ok &= (int(sv) in ctx.get("owns", set()))
                except Exception: ok = False
            elif kk == "has_regency":
                ok &= (bool(ctx.get("has_regency")) == (sv in ("yes", True, "true")))
            elif kk == "is_subject":
                ok &= (bool(ctx.get("is_subject")) == (sv in ("yes", True, "true")))
            elif kk == "is_subject_of_type":
                ok &= (ctx.get("subject_type") == sv)
            elif kk == "junior_union_with":
                ok &= (ctx.get("union_senior_tag") == sv)
            elif kk == "is_emperor":
                ok &= (bool(ctx.get("is_emperor")) == (sv in ("yes", True, "true")))
            elif kk == "is_elector":
                ok &= (bool(ctx.get("is_elector")) == (sv in ("yes", True, "true")))
            elif kk == "is_part_of_hre":
                ok &= (bool(ctx.get("in_hre", tag in HRE_TAGS)) == (sv in ("yes", True, "true")))
            elif kk == "hre_size":
                # The HRE is empty only once dismantled (no emperor).
                ok &= (ctx.get("emperor", "HAB") is not None)
            elif kk == "alliance_with":
                ok &= (_diplomatic_tag(sv, ctx) in ctx.get("allies", set()))
            elif kk == "is_subject_of":
                ok &= (ctx.get("subject_of", SUBJECT_OF.get(tag)) == _diplomatic_tag(sv, ctx)
                       and bool(ctx.get("is_subject")))
            elif kk == "is_papal_controller":
                ok &= (bool(ctx.get("is_papal_controller")) == (sv in ("yes", True, "true")))
            elif kk == "has_country_flag":
                ok &= (sv in ctx.get("country_flags", set()))
            elif kk == "total_development":
                # EU4 value trigger: = means >= (cf. estate agendas pairing
                # NOT { total_development = 50 } with thresholds).
                try: ok &= (ctx.get("dev", 0) >= int(sv))
                except Exception: ok = False
            else:
                UNKNOWN.append(kk)
                ok &= False
        if not ok:
            return False
    return True

RELIGION_GROUP = {}
try:
    _rel = pf.parse_file(f"{EU4}/common/religions/00_religion.txt")
    for _gname, _gvals in _rel.items():
        for _gv in _gvals:
            if isinstance(_gv, dict):
                for _rname in _gv.keys():
                    RELIGION_GROUP[_rname] = _gname
except Exception:
    pass

def entry_key(entry, tag, ctx):
    if not entry:
        return ""
    for t in entry.get("text", []):
        if not isinstance(t, dict): continue
        lk = t.get("localisation_key") or t.get("localization_key")
        if not lk: continue
        key = str(scalar(lk[0])).strip('"')
        if t.get("fallback") and str(scalar(t["fallback"][0])) == "yes":
            return key
        trig = t.get("trigger")
        if not trig:
            return key
        if eval_trigger(pf.as_block(scalar(trig[0])), tag, ctx):
            return key
    return ""

def load_name_simulator():
    """(entries, loc_of, dyn_loc) for simulate_name; same loading as main()."""
    entries = {}
    for _f in ("dynamic_names_core.txt", "dyn_country_name_construction.txt",
               "dyn_country_flavor.txt"):
        _p = os.path.join(HERE, "customizable_localization", _f)
        if not os.path.exists(_p):
            continue
        gen = pf.parse_file(_p)
        for name, vals in gen.items():
            for v in vals:
                if isinstance(v, dict):
                    nm = v.get("name")
                    if nm:
                        entries[str(scalar(nm[0])).strip('"')] = v
                    else:
                        entries[name] = v
    eu4_loc = pn.load_loc(sorted(glob.glob(f"{EU4}/localisation/*_l_english.yml")))
    if HET_DIR:
        _het_loc = pn.load_loc(sorted(glob.glob(f"{HET_DIR}/localisation/**/*.yml", recursive=True)))
        _bound = set(getattr(pf, "HISTORICAL_BOUND", []))
        # Companion history can also override an existing vanilla country.
        _bound.update(os.path.basename(p)[:3] for p in sorted(glob.glob(f"{HET_DIR}/history/countries/*.txt")))
        eu4_loc.update({k: v for k, v in _het_loc.items() if k.split("_")[0] in _bound or k.split("_")[0] not in (set(pf.EU4_TAGS) - _bound)})
    dyn_loc = pn.load_loc([os.path.join(HERE, "localisation", "dynamic_names_core_l_english.yml")])
    zz_loc = pn.load_loc([os.path.join(HERE, "localisation", "zz_eu5_base_names_l_english.yml")])
    def loc_of(key):
        for d in (zz_loc, dyn_loc, eu4_loc):
            if key in d: return d[key]
        return key
    return entries, loc_of, dyn_loc

def simulate_name(tag, ctx, entries, loc_of, dyn_loc):
    """Final constructed name for one tag under a simulator ctx.
    Extracted verbatim from main(); main() and the conditional
    simulator-case tests share this single implementation."""
    ctx = dict(ctx)
    # Basic (invisible) gov reforms the engine grants implicitly
    # (mirrors eu4_govname_key): entry triggers like the HRE-emperor
    # flavour bands test has_reform = monarchy_mechanic in-engine.
    if ctx.get("gov") == "monarchy":
        ctx["reforms"] = set(ctx.get("reforms", set())) | {"monarchy_mechanic"}
    if tag == "JAP":
        ctx["reforms"] = set(ctx.get("reforms", set())) | {"shogunate"}
    if ctx.get("gov") == "tribal":
        ctx["reforms"] = set(ctx.get("reforms", set())) | {"tribe_mechanic"}
    # Virtual EU5 rank from EU4's own government-name picker (mirrors
    # shim virtualNameRank asking CCountry::GetGovernmentName): if the
    # engine-selected govname key is COUNTY (hre_county trigger:
    # monarchy_mechanic + in HRE + dev < 50), demote to EU5 county (0)
    # so EU5 county flavour titles fire.
    _gnkey = eu4_govname_key(tag, ctx)
    # County tier via EU4's hre_county trigger inside govname picker
    # (mirrors shim virtualNameRank): EU5 county (0) is EU4 duchy
    # rank (1) when the engine govname is COUNTY (dev < 50 inside).
    if ctx["rank"] == 1 and _gnkey == "COUNTY":
        ctx["rank"] = 0
    if tag in RANK_FLOORS:
        ctx["rank"] = max(ctx["rank"], RANK_FLOORS[tag])  # shim effective-rank floor (tools/rank_floors.txt)
    constr_entry = entries.get("country_name_construction")
    rank_entry = entries.get("country_rank_name")
    dyn_entry = entries.get(tag)
    dkey = entry_key(dyn_entry, tag, ctx) if dyn_entry else ""
    base_key = dkey if dkey else tag
    base_name = loc_of(base_key)
    base_adj = loc_of(base_key + "_ADJ")
    # lone $loc_key$ base values (EU5 scripted loc): resolve like shim
    for _side in ("base_name", "base_adj"):
        _v = base_name if _side == "base_name" else base_adj
        for _ in range(4):
            _m = re.fullmatch(r"\$([A-Za-z0-9_]+)\$", (_v or "").strip())
            if not _m: break
            _sub = dyn_loc.get(_m.group(1)) or loc_of(_m.group(1))
            if not _sub or _sub == _v: break
            _v = _sub
        if _side == "base_name": base_name = _v
        else: base_adj = _v
    ckey = entry_key(constr_entry, tag, ctx) if constr_entry else ""
    rkey = entry_key(rank_entry, tag, ctx) if rank_entry else ""
    # Bishopric/county-republic tier cases are per-tag texts in the
    # generated flavour/construction entries (porter probe); no
    # setup-rank re-evaluation here.
    rank_text = loc_of(rkey) if rkey else ""
    # Title word from the engine's govname selection (mirrors shim
    # applyConstruction override): no EU5 flavour rank texts. The EU5
    # flavour PREFIX (dynasty adjectives) is kept below on top of the
    # govname rank word, unless the govname already starts with it.
    # Flavour override entry (dyn_country_flavor.txt): exotic govname
    # titles revert to generic EU5 rank words there, Timurid prince
    # phrases keep EU5 rank text. If it fires, it wins over govname.
    _flavour_entry = entries.get("country_flavor")
    _fkey = entry_key(_flavour_entry, tag, ctx) if _flavour_entry else ""
    _gov_override = bool(_gnkey) and _gnkey != "nogovernmentname" and not _fkey and _gnkey not in EXOTIC_GOVNAMES  # exotic govname words fall through to the rank entry
    if _fkey:
        rank_text = loc_of(_fkey)
    elif _gov_override:
        rank_text = loc_of(_gnkey)
    for _ in range(4):
        _m = re.fullmatch(r"\$([A-Za-z0-9_]+)\$", (rank_text or "").strip())
        if not _m: break
        _sub = dyn_loc.get(_m.group(1)) or loc_of(_m.group(1))
        if not _sub or _sub == rank_text: break
        rank_text = _sub
    _pfx_entry = entries.get("country_flavor_prefix")
    _pkey = entry_key(_pfx_entry, tag, ctx) if _pfx_entry else ""
    prefix_text = dyn_loc.get(_pkey, "") if _pkey else ""
    for _ in range(4):  # nested $keys$, as in shim resolveNested
        prefix_text = re.sub(r"\$([A-Za-z0-9_]+)\$",
                             lambda m: dyn_loc.get(m[1]) or loc_of(m[1]), prefix_text)
    _bk = dkey if dkey else tag
    article_text = dyn_loc.get(_bk + "_THE") or loc_of(_bk + "_THE")
    if not article_text or article_text == _bk + "_THE":
        article_text = ""
        for _cand in (tag, BOUND.get(tag, "").split("_")[0], BOUND.get(tag, "")):
            if _cand and _cand != _bk and (_cand + "_THE") in dyn_loc:
                article_text = dyn_loc[_cand + "_THE"]
                _bk = _cand
                break
    for _ in range(4):
        _m = re.fullmatch(r"\$([A-Za-z0-9_]+)\$", (article_text or "").strip())
        if not _m: break
        _sub = dyn_loc.get(_m.group(1)) or loc_of(_m.group(1))
        if not _sub or _sub == article_text: break
        article_text = _sub
    if article_text == _bk + "_THE": article_text = ""
    final = base_name
    # Military-order plain names come from per-tag identity
    # construction texts in the entry (porter probe).
    # UI context: full title at every rank (map context handled in shim:
    # small tags plain on map only, simulated separately if needed)
    if ckey:
        text = dyn_loc.get(ckey, "") or loc_of(ckey)
        for _ in range(4):
            changed = False
            i = 0
            while True:
                a = text.find("$", i)
                if a < 0: break
                b = text.find("$", a + 1)
                if b < 0: break
                tok = text[a + 1:b]
                if tok in ("NAME", "ADJ", "RANK", "PREFIX", "ARTICLE"):
                    i = b + 1; continue
                sub = dyn_loc.get(tok) or loc_of(tok)
                if not sub or sub == tok:
                    i = b + 1; continue
                text = text[:a] + sub + text[b + 1:]
                changed = True
                i = a + len(sub)
            if not changed: break
        _prefix, _title = name_blocks.compose_title(prefix_text, _pkey.endswith("_grade"), rank_text)
        text = name_blocks.fill_template(text, {
            "NAME": base_name, "ADJ": base_adj, "RANK": _title,
            "PREFIX": _prefix, "ARTICLE": article_text or ""})
        if "$" in text:
            text = base_name  # unresolvable EU5 vars ($liege$ etc.): plain fallback
        if text and text != base_name:
            final = text
    return (final, base_name,
            base_adj if dkey else loc_of(tag + "_ADJ"),
            rkey, rank_text, ckey)

def main():
    entries = {}
    for _f in ("dynamic_names_core.txt", "dyn_country_name_construction.txt",
               "dyn_country_flavor.txt"):
        _p = os.path.join(HERE, "customizable_localization", _f)
        if not os.path.exists(_p):
            continue
        gen = pf.parse_file(_p)
        for name, vals in gen.items():
            for v in vals:
                if isinstance(v, dict):
                    nm = v.get("name")
                    if nm:
                        entries[str(scalar(nm[0])).strip('"')] = v
                    else:
                        entries[name] = v
    eu4_loc = pn.load_loc(sorted(glob.glob(f"{EU4}/localisation/*_l_english.yml")))
    if HET_DIR:
        _het_loc = pn.load_loc(sorted(glob.glob(f"{HET_DIR}/localisation/**/*.yml", recursive=True)))
        _bound = set(getattr(pf, "HISTORICAL_BOUND", []))
        # Companion history can also override an existing vanilla country.
        _bound.update(os.path.basename(p)[:3] for p in sorted(glob.glob(f"{HET_DIR}/history/countries/*.txt")))
        eu4_loc.update({k: v for k, v in _het_loc.items() if k.split("_")[0] in _bound or k.split("_")[0] not in (set(pf.EU4_TAGS) - _bound)})
    dyn_loc = pn.load_loc([os.path.join(HERE, "localisation", "dynamic_names_core_l_english.yml")])
    zz_loc = pn.load_loc([os.path.join(HERE, "localisation", "zz_eu5_base_names_l_english.yml")])
    def loc_of(key):
        # mod loc load order: game < dynamic < zz (later file wins)
        for d in (zz_loc, dyn_loc, eu4_loc):
            if key in d: return d[key]
        return key
    def raw_template(key):
        return dyn_loc.get(key, "")
    tags = []
    for f in sorted(glob.glob(f"{EU4}/common/country_tags/*.txt")):
        for line in open(f, errors="ignore"):
            m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', line)
            if m: tags.append(m.group(1))
    tags += [t for t in getattr(pf, "HISTORICAL_BOUND", []) if t not in tags]
    constr_entry = entries.get("country_name_construction")
    rank_entry = entries.get("country_rank_name")
    rows = []
    for tag in tags:
        ctx = history_ctx(tag)
        _sim = simulate_name(tag, ctx, entries, loc_of, dyn_loc)
        # HAB: no rank override needed - generated rank entry puts
        # rank_duchy_archduchy first with rank condition stripped
        rows.append((tag, _sim[1], _sim[2], _sim[3], _sim[4], _sim[5], _sim[0],
                     "hist" if ctx["found"] else "nohist"))
    outp = os.path.join(HERE, "tools", "audit_strings.tsv")
    with open(outp, "w") as f:
        f.write("tag\tbase_name\tadj\trank_key\trank_text\tconstruction_key\tfinal_name\tctx\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    print(f"wrote {outp}: {len(rows)} tags")
    from collections import Counter
    print("unknown trigger keys:", Counter(UNKNOWN).most_common(8))
    for t in ("TEU", "ENG", "FRA", "KOR", "TUR", "CAS", "GOL", "SHY", "BYT", "HAB", "MNG"):
        r = next((x for x in rows if x[0] == t), None)
        if r: print(r)

if __name__ == "__main__":
    main()
