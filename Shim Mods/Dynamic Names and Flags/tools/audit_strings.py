#!/usr/bin/env python3
"""Simulate shim name resolution for every EU4 tag at the 1444 start:
dynamic name entry (if any) -> base name, then EU5 construction entry +
rank entry substitution ($NAME$/$ADJ$/$RANK$), exactly as the shim does.
Context (rank/gov/culture/religion/reforms/dynasty) comes from EU4
history/countries files. Writes tools/audit_strings.tsv:
  tag  base_name  adj  rank_key  rank_text  construction_key  final_name
Usage: python3 tools/audit_strings.py
"""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import port_eu5_names as pn
import port_eu5_flags as pf

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EU4 = pf.EU4_GAME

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

# Province ownership at 1444 (EU4 history/provinces first owner = tag),
# for owns-trigger evaluation in flag/name entries.
PROVINCE_OWNER = {}
PROV_DEV = {}
HRE_PROVS = set()
try:
    for _pp in glob.glob(f"{EU4}/history/provinces/*.txt"):
        _txt = open(_pp, encoding="latin-1", errors="ignore").read()
        _m = re.search(r"(?m)^\s*owner\s*=\s*([A-Z]{3})\b", _txt)
        _pid = re.search(r"(\d+) - ", os.path.basename(_pp))
        if _m and _pid:
            PROVINCE_OWNER[int(_pid.group(1))] = _m.group(1)
        if _pid:
            _top = re.split(r"(?m)^\s*\d{4}\.\d+\.\d+\s*=", _txt)[0]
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
    for _pp in glob.glob(f"{EU4}/history/countries/*.txt"):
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
        for _path in glob.glob(f"{_root}/*.txt"):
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
        _r = _si.get(_b, {}).get("rank")
        if _r is None:
            _r = _si.get(_b.split("_")[0], {}).get("rank")
        if _r is not None:
            SETUP_RANKS[_t] = _r
except Exception:
    pass

CULTURE_GROUP = {}
try:
    for _p in glob.glob(f"{EU4}/common/cultures/*.txt"):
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

_TAG_FILES = {}
try:
    for _p in glob.glob(f"{EU4}/common/country_tags/*.txt"):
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

def virtual_flag_rank(tag, eu4_rank, dev=0):
    """EU5-equivalent rank for flag entry evaluation: setup rank plus
    EU4 rank delta from its start rank (mirrors dynname shim). Offset
    tags also gain a tier at >100 total development (the EU4 ladder
    has no county->duchy step for them, so dev is the reachable
    EU5-duchy equivalent)."""
    if tag in SETUP_RANKS and tag in EU4_RANKS:
        v = SETUP_RANKS[tag] + (eu4_rank - EU4_RANKS[tag])
        if SETUP_RANKS[tag] != EU4_RANKS[tag] and dev > 100:
            v += 1
        return max(0, min(3, v))
    return eu4_rank

# Formation-decision ranks (EU4 decisions set_government_rank on
# change_tag): used for formable-only tags that own nothing at 1444
# (e.g. MUG: set_government_rank = 3 on forming -> Mughal Empire).
DECISION_RANKS = {}
try:
    for _p in glob.glob(f"{EU4}/decisions/*.txt"):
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
SUBJECT_KIND = {}
try:
    for _p in glob.glob(f"{EU4}/history/diplomacy/*.txt"):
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
            SUBJECT_OF[_sec.group(1)] = _f.group(1)
            SUBJECT_KIND[_sec.group(1)] = "personal_union" if _kind == "union" else _kind
            if _kind == "union":
                PU_SENIOR[_sec.group(1)] = _f.group(1)
except Exception:
    PU_SENIOR = {}
    SUBJECT_OF = {}
    SUBJECT_KIND = {}

# HRE emperor / Emperor of China active at 1444.11.11 (history/diplomacy).
HRE_EMPEROR = None
EOC_EMPEROR = None
try:
    _s = open(f"{EU4}/history/diplomacy/hre.txt", errors="ignore").read()
    for _m in re.finditer(r"(?m)^\s*(\d+)\.(\d+)\.(\d+)\s*=\s*\{([^}]*)\}", _s):
        if (int(_m.group(1)), int(_m.group(2)), int(_m.group(3))) <= (1444, 11, 11):
            _em = re.search(r"emperor\s*=\s*(\w+)", _m.group(4))
            if _em and _em.group(1) != "---":
                HRE_EMPEROR = _em.group(1)
except Exception:
    pass
try:
    _s = open(f"{EU4}/history/diplomacy/celestial_empire.txt", errors="ignore").read()
    for _m in re.finditer(r"(?m)^\s*(\d+)\.(\d+)\.(\d+)\s*=\s*\{([^}]*)\}", _s):
        if (int(_m.group(1)), int(_m.group(2)), int(_m.group(3))) <= (1444, 11, 11):
            _em = re.search(r"celestial_emperor\s*=\s*(\w+)", _m.group(4))
            if _em and _em.group(1) != "---":
                EOC_EMPEROR = _em.group(1)
except Exception:
    pass

# HRE tags at 1444 (tools/hre_tags.txt, from EU4 history/provinces hre=yes).
HRE_TAGS = set()
try:
    HRE_TAGS = {ln.split()[0] for ln in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hre_tags.txt")) if ln.strip()}
except Exception:
    pass

# Invisible "basic" government reforms active per EU4 government type.
GOV_MECHANIC = {"monarchy": "monarchy_mechanic", "republic": "republic_mechanic",
                "theocracy": "theocracy_mechanic", "tribal": "tribe_mechanic",
                "native": "native_basic_reform"}

# reform -> keys set to yes in its block (has_government_attribute support).
GOV_ATTRS = {}
def _collect_yes(node, acc):
    if isinstance(node, dict):
        for k, vals in node.items():
            for v in vals if isinstance(vals, list) else [vals]:
                if isinstance(v, dict):
                    _collect_yes(v, acc)
                elif str(v).strip('"') == "yes":
                    acc.add(k.split("@OP@")[0])
try:
    for _rp in glob.glob(f"{EU4}/common/government_reforms/*.txt"):
        _rd = pf.parse_file(_rp)
        for _rk, _rv in _rd.items():
            if isinstance(_rv, list) and _rv and isinstance(_rv[0], dict):
                _acc = set(); _collect_yes(_rv[0], _acc)
                GOV_ATTRS[_rk] = _acc
except Exception:
    pass

def _find_brace_block(s, brace_pos):
    """Return (start, end) content bounds of balanced block starting at brace_pos."""
    depth = 0; in_str = False; esc = False
    for i in range(brace_pos, len(s)):
        c = s[i]
        if in_str:
            if esc: esc = False
            elif c == "\\": esc = True
            elif c == '"': in_str = False
            continue
        if c == '"': in_str = True
        elif c == "{": depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return brace_pos + 1, i
    return brace_pos + 1, len(s)

def _active_history_text(s):
    """Top-level history plus dated blocks effective at 1444.11.11."""
    s = re.sub(r"(?m)#.*$", "", s)
    ms = list(re.finditer(r"(?m)^\s*(\d{3,4})\.(\d{1,2})\.(\d{1,2})\s*=\s*\{", s))
    head = s[:ms[0].start()] if ms else s
    parts = [head]
    for m in ms:
        if (int(m.group(1)), int(m.group(2)), int(m.group(3))) > (1444, 11, 11):
            continue
        a, b = _find_brace_block(s, m.end() - 1)
        parts.append(s[a:b])
    return "\n".join(parts)

def history_ctx(tag, _pu_depth=0):
    _owns0 = {pid for pid, t in PROVINCE_OWNER.items() if t == tag}
    ctx = {"tag": tag, "rank": 1, "gov": "monarchy", "culture": None, "religion": None,
           "dynasty": None, "overlord_dynasty": None, "overlord": None,
           "is_subject": tag in SUBJECT_OF, "subject_type": SUBJECT_KIND.get(tag),
           "is_march": SUBJECT_KIND.get(tag) == "march",
           "is_part_of_hre": tag in HRE_TAGS,
           "is_elector": False, "is_emperor": HRE_EMPEROR == tag,
           "is_emperor_of_china": EOC_EMPEROR == tag,
           "capital": None, "country_flags": set(), "ruler_flags": set(),
           "modifiers": set(), "ideas": set(), "ruler": None,
           "reforms": set(), "found": False, "culture_group": None,
           "owns": _owns0,
           "dev": sum(PROV_DEV.get(_p, 0) for _p in _owns0)}
    cands = sorted(glob.glob(f"{EU4}/history/countries/{tag} - *.txt"))
    # Disambiguate same-prefix files (LUB - Lubeck vs LUB - Luba) via the
    # country_tags filename for this tag.
    if _TAG_FILES.get(tag):
        _want = f"{EU4}/history/countries/{tag} - {_TAG_FILES[tag]}.txt"
        if _want in cands:
            cands = [_want]
    if cands:
        ctx["found"] = True
        s = open(cands[0], errors="ignore").read()
        head = re.split(r"(?m)^\d{3,4}\.\d+\.\d+\s*=", s)[0]
        active = _active_history_text(s)
        m = re.search(r"(?m)^\s*government_rank\s*=\s*(\d+)", head)
        if m: ctx["rank"] = int(m.group(1))
        m = re.search(r"(?m)^\s*government\s*=\s*([a-z_]+)", head)
        if m: ctx["gov"] = m.group(1)
        m = re.search(r"(?m)^\s*primary_culture\s*=\s*([a-z_]+)", head)
        if m: ctx["culture"] = m.group(1)
        m = re.search(r"(?m)^\s*religion\s*=\s*([a-z_]+)", head)
        if m: ctx["religion"] = m.group(1)
        for m in re.finditer(r"(?m)^\s*add_government_reform\s*=\s*([a-z_]+)", active):
            ctx["reforms"].add(m.group(1))
        if ctx["gov"] in GOV_MECHANIC:
            ctx["reforms"].add(GOV_MECHANIC[ctx["gov"]])
        # rank from reforms when history omits it (engine: max fixed_rank wins)
        if not re.search(r"(?m)^\s*government_rank\s*=", head):
            ranks = [REFORM_RANK[r] for r in ctx["reforms"] if r in REFORM_RANK]
            if ranks: ctx["rank"] = max(ranks)
            elif ctx["gov"] in ("monarchy", "theocracy"):
                ctx["rank"] = 1
        m = re.search(r'(?m)^\s*dynasty\s*=\s*"([^"]+)"', s)
        if m: ctx["dynasty"] = m.group(1)
        # Ruler name (last monarch block active at 1444.11.11).
        for _mm in re.finditer(r"monarch\s*=\s*\{([^{}]*)\}", active):
            _nm = re.search(r'(?m)^\s*name\s*=\s*"([^"]+)"', _mm.group(1))
            if _nm: ctx["ruler"] = _nm.group(1)
        # Capital province and elector status (last assignment wins).
        for _cp in re.finditer(r"(?m)^\s*capital\s*=\s*(\d+)", active):
            ctx["capital"] = int(_cp.group(1))
        for _el in re.finditer(r"(?m)^\s*elector\s*=\s*(yes|no)", active):
            ctx["is_elector"] = (_el.group(1) == "yes")
        for _fl in re.finditer(r"\bset_country_flag\s*=\s*([A-Za-z0-9_]+)", active):
            ctx["country_flags"].add(_fl.group(1))
        for _fl in re.finditer(r"\bset_ruler_flag\s*=\s*([A-Za-z0-9_]+)", active):
            ctx["ruler_flags"].add(_fl.group(1))
        for _md in re.finditer(r"\badd_country_modifier\s*=\s*\{?\s*(?:name\s*=\s*)?([A-Za-z0-9_]+)", active):
            ctx["modifiers"].add(_md.group(1))
        for _id in re.finditer(r"\badd_idea\s*=\s*([A-Za-z0-9_]+)", active):
            ctx["ideas"].add(_id.group(1))
    ctx["culture_group"] = CULTURE_GROUP.get(ctx["culture"] or "")
    if cands:
        # EU4 in-engine rank wins (rank-dump table); formable-only tags take
        # their formation-decision rank; otherwise dated government_rank
        # blocks <=1444.11.11 (latest wins) as fallback inference.
        if tag in EU4_RANKS:
            ctx["rank"] = EU4_RANKS[tag]
        else:
            _cur_date = (0, 0, 0)
            for _ln in s.splitlines():
                _dm = re.match(r"\s*(\d{3,4})\.(\d{1,2})\.(\d{1,2})\s*=\s*\{", _ln)
                if _dm:
                    _cur_date = (int(_dm.group(1)), int(_dm.group(2)), int(_dm.group(3)))
                    continue
                _rm = re.search(r"government_rank\s*=\s*(\d+)", _ln)
                if _rm and _cur_date <= (1444, 11, 11):
                    ctx["rank"] = int(_rm.group(1))
    if tag not in _OWNED_AT_1444 and tag in DECISION_RANKS:
        ctx["rank"] = DECISION_RANKS[tag]
    if _pu_depth < 4 and tag in SUBJECT_OF and SUBJECT_OF[tag] != tag:
        _ov = history_ctx(SUBJECT_OF[tag], _pu_depth + 1)
        ctx["overlord"] = _ov
        ctx["overlord_dynasty"] = _ov.get("dynasty")
    elif _pu_depth == 0 and tag in PU_SENIOR:
        ctx["overlord_dynasty"] = history_ctx(PU_SENIOR[tag], _pu_depth + 1)["dynasty"]
    return ctx

UNKNOWN = []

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
        if kk == "capital_scope":
            _sub = dict(ctx); _sub["scope_prov"] = ctx.get("capital")
            for v in vals:
                if not eval_trigger(scalar(v) if not isinstance(v, dict) else v, tag, _sub):
                    return False
            continue
        if kk == "overlord":
            _sub = dict(ctx.get("overlord") or ctx)
            _sub["dynasty"] = ctx.get("overlord_dynasty")
            _otag = _sub.get("tag", tag)
            for v in vals:
                if not eval_trigger(scalar(v) if not isinstance(v, dict) else v, _otag, _sub):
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
            elif kk == "is_year":
                # EU4 is_year is >= threshold (1444 context); porter sentinel
                # 9999 is therefore always false (NOT wraps to true).
                try: ok &= (1444 >= int(sv))
                except Exception: ok = False
            elif kk == "owns":
                try: ok &= (int(sv) in ctx.get("owns", set()))
                except Exception: ok = False
            elif kk == "has_regency":
                ok &= (bool(ctx.get("has_regency")) == (sv in ("yes", True, "true")))
            elif kk == "is_subject":
                ok &= (bool(ctx.get("is_subject")) == (sv in ("yes", True, "true")))
            elif kk == "is_vassal":
                ok &= ((ctx.get("subject_type") == "vassal") == (sv in ("yes", True, "true")))
            elif kk == "capital":
                try: ok &= (ctx.get("capital") == int(sv))
                except Exception: ok = False
            elif kk == "is_emperor":
                ok &= (bool(ctx.get("is_emperor")) == (sv in ("yes", True, "true")))
            elif kk == "culture":
                ok &= (ctx.get("culture") == sv)
            elif kk == "total_development":
                try: ok &= (ctx.get("dev", 0) >= int(sv))
                except Exception: ok = False
            elif kk == "num_of_provinces_in_states":
                # Offline approximation: owned province count (state setup not
                # modelled); only used as a >= threshold in Redux rules.
                try: ok &= (len(ctx.get("owns", ())) >= int(sv))
                except Exception: ok = False
            elif kk == "have_had_reform":
                ok &= (sv in ctx.get("reforms", set()))
            elif kk == "has_government_attribute":
                _rf = ctx.get("reforms", set())
                ok &= any(sv in GOV_ATTRS.get(r, set()) for r in _rf)
            elif kk == "has_country_flag":
                ok &= (sv in ctx.get("country_flags", set()))
            elif kk == "has_ruler_flag":
                ok &= (sv in ctx.get("ruler_flags", set()))
            elif kk == "has_country_modifier":
                ok &= (sv in ctx.get("modifiers", set()))
            elif kk == "has_idea":
                ok &= (sv in ctx.get("ideas", set()))
            elif kk == "has_ruler":
                ok &= (ctx.get("ruler") == sv)
            elif kk == "is_elector":
                ok &= (bool(ctx.get("is_elector")) == (sv in ("yes", True, "true")))
            elif kk == "is_emperor_of_china":
                ok &= (bool(ctx.get("is_emperor_of_china")) == (sv in ("yes", True, "true")))
            elif kk == "is_part_of_hre":
                ok &= (bool(ctx.get("is_part_of_hre")) == (sv in ("yes", True, "true")))
            elif kk == "is_march":
                ok &= bool(ctx.get("is_march")) == (sv in ("yes", True, "true"))
            elif kk == "is_subject_of_type":
                ok &= (ctx.get("subject_type") == sv)
            elif kk == "is_revolutionary_republic_trigger":
                _rev = bool(ctx.get("is_revolutionary_republic_trigger",
                              bool({"revolutionary_republic_reform", "junior_revolutionary_republic_reform"} & set(ctx.get("reforms", set())))))
                ok &= (_rev == (sv in ("yes", True, "true")))
            elif kk in ("is_monarchists_in_power", "is_statists_in_power"):
                ok &= bool(ctx.get(kk)) == (sv in ("yes", True, "true"))
            elif kk == "is_colonial_nation":
                ok &= bool(ctx.get("is_colonial_nation")) == (sv in ("yes", True, "true"))
            elif kk in ("area", "region", "superregion"):
                _sp = ctx.get("scope_prov")
                _m = AREA_PROVS if kk == "area" else (REGION_PROVS if kk == "region" else SUPER_PROVS)
                ok &= (_sp is not None and _sp in _m.get(sv, set()))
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
    gen = pf.parse_file(os.path.join(HERE, "customizable_localization", "dynamic_names_flags.txt"))
    entries = {}
    for name, vals in gen.items():
        for v in vals:
            if isinstance(v, dict):
                nm = v.get("name")
                if nm:
                    entries[str(scalar(nm[0])).strip('"')] = v
                else:
                    entries[name] = v
    eu4_loc = pn.load_loc(glob.glob(f"{EU4}/localisation/*_l_english.yml"))
    dyn_loc = pn.load_loc([os.path.join(HERE, "localisation", "dynamic_names_flags_l_english.yml")])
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
    if (SETUP_RANKS.get(tag) == 0 and EU4_RANKS.get(tag) == 1
            and tag in HRE_TAGS
            and "free_city" not in ctx.get("reforms", set()) and tag != "FRI"):
        # County-flavor demotion, HRE only (mirrors shim
        # virtualNameRank): EU5 setup county tags pick county flavor
        # titles; >100 dev steps back up a tier without EU4 kingdom.
        _virt = SETUP_RANKS[tag] + (ctx["rank"] - EU4_RANKS[tag])
        if ctx.get("dev", 0) > 100: _virt += 1
        ctx["rank"] = max(0, min(ctx["rank"], _virt))
    if tag == "MAM":
        ctx["rank"] = max(ctx["rank"], 2)  # shim effective-rank floor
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
    # shim bishopric re-evaluation with EU5 setup rank
    if "_bishopric" in rkey and tag in SETUP_RANKS and SETUP_RANKS[tag] != ctx["rank"]:
        ctx = dict(ctx); ctx["rank"] = SETUP_RANKS[tag]
        ckey = entry_key(constr_entry, tag, ctx) or ckey
        rkey = entry_key(rank_entry, tag, ctx) or rkey
    rank_text = loc_of(rkey) if rkey else ""
    for _ in range(4):
        _m = re.fullmatch(r"\$([A-Za-z0-9_]+)\$", (rank_text or "").strip())
        if not _m: break
        _sub = dyn_loc.get(_m.group(1)) or loc_of(_m.group(1))
        if not _sub or _sub == rank_text: break
        rank_text = _sub
    _pfx_entry = entries.get("country_flavor_prefix")
    _pkey = entry_key(_pfx_entry, tag, ctx) if _pfx_entry else ""
    prefix_text = dyn_loc.get(_pkey, "") if _pkey else ""
    for _ in range(4):
        _m = re.fullmatch(r"\$([A-Za-z0-9_]+)\$", (prefix_text or "").strip())
        if not _m: break
        _sub = dyn_loc.get(_m.group(1)) or loc_of(_m.group(1))
        if not _sub or _sub == prefix_text: break
        prefix_text = _sub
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
    # mirror shim guard: military-order ranks stay plain. Rank-word
    # names are handled by EU5-style identity construction texts in
    # the generated entry itself (no word list here).
    if "_order" in rkey:
        ckey = ""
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
        text = text.replace("$NAME$", base_name).replace("$ADJ$", base_adj) \
                   .replace("$RANK$", rank_text).replace("$PREFIX$", prefix_text) \
                   .replace("$ARTICLE$", article_text or "")
        text = re.sub(r"\s+", " ", text).strip()
        if "$" in text:
            text = base_name  # unresolvable EU5 vars ($liege$ etc.): plain fallback
        if text and text != base_name:
            final = text
    return (final, base_name,
            base_adj if dkey else loc_of(tag + "_ADJ"),
            rkey, rank_text, ckey)

def main():
    gen = pf.parse_file(os.path.join(HERE, "customizable_localization", "dynamic_names_flags.txt"))
    entries = {}
    for name, vals in gen.items():
        for v in vals:
            if isinstance(v, dict):
                nm = v.get("name")
                if nm:
                    entries[str(scalar(nm[0])).strip('"')] = v
                else:
                    entries[name] = v
    eu4_loc = pn.load_loc(glob.glob(f"{EU4}/localisation/*_l_english.yml"))
    dyn_loc = pn.load_loc([os.path.join(HERE, "localisation", "dynamic_names_flags_l_english.yml")])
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
