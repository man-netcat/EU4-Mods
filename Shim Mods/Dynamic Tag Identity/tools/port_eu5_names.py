#!/usr/bin/env python3
"""Port EU5 + EU5-1444 dynamic country-name entries to EU4.

Sources: customizable_localization country entries (vanilla, then 1444 mod
overrides same-name entries; country_name_construction texts split by their
tag conditions into per-tag entries). Binding EU5 code -> EU4 tag mirrors
the flag pipeline (ACCOUNT_REMAP / TAG_REMAP / same-code / reverse-name).
tag_index bound is authoritative when present (e.g. GLG->GLO Glogow).

Outputs:
  customizable_localization/dynamic_names_core.txt   (defined_text per tag)
  localisation/dynamic_names_core_l_english.yml      (EU5 name strings + _ADJ)
  tools/port_names_report.txt                        (skipped texts + bindings)

Run from mod root: python3 tools/port_eu5_names.py
"""
import glob, os, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import port_eu5_flags as pf
from parse_eu5 import parse_file

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EU5_CL = f"{pf.EU5_GAME}/in_game/common/customizable_localization"
MOD_CL = f"{pf.EU5_MOD}/in_game/common/customizable_localization"
EU5_LOC = f"{pf.EU5_GAME}/main_menu/localization/english"
MOD_LOC = f"{pf.EU5_MOD}/main_menu/localization/english"
NAME_EXCLUDE = set()  # GLG->GLO is a true identity (was SIL flag remap)

def scalar(v):
    return v[0] if isinstance(v, list) and v else v

def load_entries():
    """name -> entry block dict (type/text/...), mod wins per entry name."""
    entries = {}
    files = [f"{EU5_CL}/countries.txt", f"{EU5_CL}/country_name_construction.txt",
             f"{EU5_CL}/country_ranks.txt",
             f"{EU5_CL}/00_customizable_localization.txt",
             f"{MOD_CL}/countries.txt", f"{MOD_CL}/country_name_construction.txt",
             f"{MOD_CL}/country_ranks.txt",
             f"{MOD_CL}/1444_localisations.txt", f"{MOD_CL}/00_customizable_localization.txt"]
    for path in files:
            try: data = parse_file(path)
            except Exception: continue
            for name, vals in data.items():
                if name.endswith("_ADJ"): continue
                for v in vals:
                    if not isinstance(v, dict): continue
                    typ = str(scalar(v.get("type", [None])[0])) if v.get("type") else None
                    if typ == "country" or name == "country_name_construction":
                        entries[name] = v
    return entries

def texts_of(entry):
    return [t for t in entry.get("text", []) if isinstance(t, dict)]

def tags_in_trigger(node, acc):
    if isinstance(node, dict):
        for k, vals in node.items():
            kk = k.split("@OP@")[0]
            for v in vals:
                if kk == "tag" and isinstance(v, str):
                    acc.add(v.strip('"'))
                else:
                    tags_in_trigger(v, acc)
    elif isinstance(node, list):
        for x in node: tags_in_trigger(x, acc)

def norm_name(s):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())

def load_loc(paths):
    out = {}
    for p in paths:
        try: s = open(p, encoding="utf-8-sig", errors="ignore").read()
        except Exception: continue
        for m in re.finditer(r'(?m)^\s*([A-Za-z0-9_]+):\d*\s+"((?:[^"\\]|\\.)*)"', s):
            out[m.group(1)] = m.group(2)
    return out

_index_bound_cache = None
def _index_bound():
    """tag -> bound EU5 code from tools/tag_index.tsv ('' = adjudicated
    no-bound: the EU5 code with this tag is a different country, so its
    name entry must never bind to this EU4 tag)."""
    global _index_bound_cache
    if _index_bound_cache is None:
        _index_bound_cache = {}
        _p = os.path.join(HERE, "tools", "tag_index.tsv")
        if os.path.exists(_p):
            with open(_p) as _f:
                _hdr = _f.readline().rstrip("\n").split("\t")
                for _line in _f:
                    _pp = _line.rstrip("\n").split("\t")
                    if len(_pp) == len(_hdr):
                        _index_bound_cache[_pp[0]] = dict(zip(_hdr, _pp)).get("bound", "")
    return _index_bound_cache

_TIER_NAMES = ["county", "duchy", "kingdom", "empire"]

def _eu5_rank_ok(node, tier):
    """Evaluate only the rank leaves of an EU5 trigger block at EU5 rank
    `tier` (1 county .. 4 empire); non-rank leaves count as satisfied.
    Used to decide which firing fields a copied prefix text can serve."""
    if isinstance(node, list):
        return all(_eu5_rank_ok(x, tier) for x in node)
    if not isinstance(node, dict):
        return True
    for k, vals in node.items():
        kk = k.split("@OP@")[0]
        op = "!=" if "@OP@!=" in k else "="
        if kk == "AND":
            if not all(_eu5_rank_ok(v, tier) for v in vals): return False
        elif kk == "OR":
            if not any(_eu5_rank_ok(v, tier) for v in vals): return False
        elif kk == "NOT":
            if all(_eu5_rank_ok(v, tier) for v in vals): return False
        elif kk == "country_rank":
            want = None
            for v in vals:
                if isinstance(v, str):
                    m = re.search(r"rank_(county|duchy|kingdom|empire)", v)
                    if m: want = _TIER_NAMES.index(m.group(1)) + 1
            if want is not None:
                if op == "!=" and tier == want: return False
                if op == "=" and tier != want: return False
        elif kk.startswith("country_rank_is_"):
            tname = kk[len("country_rank_is_"):]
            if tname in _TIER_NAMES:
                want = _TIER_NAMES.index(tname) + 1
                is_yes = str(scalar(vals[0])).lower() != "no" if vals else True
                if is_yes and tier != want: return False
                if not is_yes and tier == want: return False
    return True

def _construction_probe(tags):
    """Probe the previously generated entries (via the audit_strings
    simulator) for the per-tag cases the shim used to special-case in
    code: bishopric tier re-evaluation, setup-county republics,
    military-order plain guard, and flavour-prefix tier-drop /
    govname-startswith strip. The porter re-emits these cases as
    per-tag texts in the generated entries, so runtime code needs no
    branches. rank_prefix_none texts are skipped when finding the
    generic firing prefix text, keeping regeneration stable."""
    import audit_strings as A
    entries, loc_of, dyn_loc = A.load_name_simulator()
    rank_entry = entries.get("country_rank_name")
    prefix_entry = entries.get("country_flavor_prefix")
    flavour_entry = entries.get("country_flavor")
    def first_key(entry, tag, ctx, skip=None):
        if not entry: return ""
        for t in entry.get("text", []):
            if not isinstance(t, dict): continue
            lk = t.get("localisation_key") or t.get("localization_key")
            if not lk: continue
            key = str(scalar(lk[0])).strip('"')
            if skip and key == skip: continue
            if t.get("fallback") and str(scalar(t["fallback"][0])) == "yes":
                return key
            trig = t.get("trigger")
            if not trig: return key
            if A.eval_trigger(A.pf.as_block(A.scalar(trig[0])), tag, ctx):
                return key
        return ""
    def tier_of(key):
        for pref, tv in (("rank_empire_", 3), ("rank_kingdom_", 2), ("rank_duchy_", 1), ("rank_county_", 0)):
            if key.startswith(pref): return tv
        return None
    def _leaves(node, acc):
        if isinstance(node, dict):
            for kk, vv in node.items():
                acc.add(kk.split("@OP@")[0]); _leaves(vv, acc)
        elif isinstance(node, list):
            for x in node: _leaves(x, acc)
    def _rank_match(tag, ctx):
        if not rank_entry: return "", None
        for t in rank_entry.get("text", []):
            if not isinstance(t, dict): continue
            lk = t.get("localisation_key") or t.get("localization_key")
            if not lk: continue
            key = str(scalar(lk[0])).strip('"')
            trig = t.get("trigger")
            if t.get("fallback") and str(scalar(t["fallback"][0])) == "yes":
                return key, trig
            if not trig: return key, trig
            if A.eval_trigger(A.pf.as_block(A.scalar(trig[0])), tag, ctx):
                return key, trig
        return "", None
    _src_rank_texts = []
    try:
        _src_rank_texts = texts_of(load_entries().get("country_flavor") or {})
    except Exception:
        _src_rank_texts = []
    def _is_specific_rank(rkey):
        # Specific EU5 rank words (Commonwealth, Provinces, Dauphinate)
        # must beat the EU4 govname word. Specific = EU5 SOURCE entry
        # trigger with a top-level tag condition (not nested under OR:
        # VEN/ANT-style multi-tag conditional entries stay govname-led),
        # a tier condition anywhere, and no dynasty condition.
        if not rkey: return False
        for _t in _src_rank_texts:
            _lk = _t.get("localisation_key") or _t.get("localization_key")
            if not _lk or str(scalar(_lk[0])).strip('"') != rkey: continue
            _trig = _t.get("trigger")
            if not _trig: return False
            blk = A.pf.as_block(A.scalar(_trig[0]))
            if not isinstance(blk, dict): return False
            top = {k.split("@OP@")[0] for k in blk.keys()}
            # Tag must be conjunctively required: top-level tag, or a
            # pure-tag OR branch (DAU/DAV); tag mixed with other
            # conditions inside OR (VEN has_variable, multi-tag
            # principality lists) is a conditional-variant entry.
            _tag_req = "tag" in top
            if not _tag_req:
                for kk, vv in blk.items():
                    if kk.split("@OP@")[0] != "OR": continue
                    for _br in vv:
                        if isinstance(_br, dict):
                            _bk = {x.split("@OP@")[0] for x in _br.keys()}
                            if _bk and _bk <= {"tag"}: _tag_req = True
            if not _tag_req: return False
            acc = set(); _leaves(blk, acc)
            if any("dynasty" in k for k in acc): return False
            if not any(k.startswith("country_rank_is_") or k in ("country_rank", "government_rank") for k in acc): return False
            return True
        return False
    def _dyn_text(key):
        v = dyn_loc.get(key, "")
        for _ in range(4):
            if isinstance(v, str) and v.startswith("$") and v.endswith("$"):
                v = dyn_loc.get(v[1:-1], "") or loc_of(v[1:-1]) or ""
            else: break
        return v or ""
    constr_entry = entries.get("country_name_construction")
    def eval_at(tag, base_ctx, field):
        ctx = dict(base_ctx); ctx["rank"] = field
        gn = A.eu4_govname_key(tag, ctx)
        c = dict(ctx)
        if c["rank"] == 1 and gn == "COUNTY": c["rank"] = 0
        if tag in A.RANK_FLOORS: c["rank"] = max(c["rank"], A.RANK_FLOORS[tag])
        rkey = A.entry_key(rank_entry, tag, c)
        is_bishop = "_bishopric" in rkey
        is_crep = (tag in A.SETUP_RANKS and A.SETUP_RANKS[tag] == 0 and gn == "REPUBLIC")
        # Construction key with porter-generated per-tag bishop texts
        # skipped (trigger exactly {tag, government_rank}): without
        # the skip, regeneration oscillates (probe sees its own output
        # and stops emitting the texts).
        def constr_key(ctx2):
            if not constr_entry: return ""
            for t in constr_entry.get("text", []):
                if not isinstance(t, dict): continue
                lk = t.get("localisation_key") or t.get("localization_key")
                if not lk: continue
                key = str(scalar(lk[0])).strip('"')
                trig = t.get("trigger")
                if trig:
                    blk = A.pf.as_block(A.scalar(trig[0]))
                    if isinstance(blk, dict) and set(blk.keys()) == {"tag", "government_rank"}:
                        continue
                    if t.get("fallback") and str(scalar(t["fallback"][0])) == "yes":
                        return key
                    if A.eval_trigger(blk, tag, ctx2):
                        return key
                else:
                    return key
            return ""
        ckey_real = constr_key(c)
        ckey_virt = ckey_real
        if (is_bishop or is_crep) and tag in A.SETUP_RANKS:
            c = dict(c)
            c["rank"] = max(0, min(3, A.SETUP_RANKS[tag] + (c["rank"] - A.EU4_RANKS.get(tag, c["rank"]))))
            ckey_virt = constr_key(c)
        pkey = first_key(prefix_entry, tag, c, skip="rank_prefix_none")
        fkey = A.entry_key(flavour_entry, tag, c)
        _rk2, _rtrig = _rank_match(tag, c)
        _spec = _is_specific_rank(_rk2) if _rk2 == rkey else False
        return gn, rkey, pkey, fkey, ckey_real, ckey_virt, is_bishop, _spec
    bishop, countyrep, order = [], [], {}
    plain_identity = []
    state_titled = []
    stateless_people = []
    bishop_constr = {}
    prefix_groups = {}
    rank_override = {}
    metropolis_fields = {}
    theocracy_fields = {}
    for tag in tags:
        base_ctx = A.history_ctx(tag)
        gn0 = A.eu4_govname_key(tag, dict(base_ctx))
        c0 = dict(base_ctx)
        if c0["rank"] == 1 and gn0 == "COUNTY": c0["rank"] = 0
        if tag in A.RANK_FLOORS: c0["rank"] = max(c0["rank"], A.RANK_FLOORS[tag])
        rkey0 = A.entry_key(rank_entry, tag, c0)
        _theo_ctx = dict(base_ctx); _theo_ctx["gov"] = "theocracy"
        _gn_theo = A.eu4_govname_key(tag, dict(_theo_ctx))
        _is_metro = _gn_theo.startswith("METROPOLIS")
        # EU4's own govname word for metropolitan theocracies
        # (Metropolis/Great Metropolis) already encodes the tier:
        # EU5 bishopric flavour texts must not override it
        # (Montenegro -> "Metropolis of Montenegro", not
        # Prince-Archbishopric). Generic by govname family.
        for _mf in range(4):
            _mc = dict(base_ctx); _mc["gov"] = "theocracy"; _mc["rank"] = _mf
            _mgn = A.eu4_govname_key(tag, _mc)
            if _mgn.startswith("METROPOLIS"):
                metropolis_fields[(tag, _mf)] = _mgn
        # Principality-family EU4 govnames for theocracy govform
        # (Holy Principality etc.) stack with EU5 theocracy prefixes
        # ("High Holy Principality"); EU5 theocracy rank words apply
        # per-tag only for this family. Other theocracy govname words
        # (Imamate/Holy State/Sheikhdom/Metropolis) stand as-is.
        for _tf in range(4):
            _tc2 = dict(base_ctx); _tc2["gov"] = "theocracy"; _tc2["reforms"] = set(); _tc2["rank"] = _tf
            _tgn = A.eu4_govname_key(tag, dict(_tc2))
            if _tgn in ("PRINCIPALITY", "HOLY_PRINCIPALITY", "GRAND_PRINCIPALITY", "GREAT_PRINCIPALITY", "PRINCEDOM", "GRAND_PRINCEDOM", "GREAT_PRINCEDOM"):
                for _cand in (f"rank_{_TIER_NAMES[_tf]}_theocracy_dharmic", f"rank_{_TIER_NAMES[_tf]}_theocracy"):
                    if _dyn_text(_cand):
                        theocracy_fields[(tag, _tf)] = _cand; break
        if "_bishopric" in rkey0 and not _is_metro and tag in A.SETUP_RANKS and tag in A.EU4_RANKS:
            bishop.append(tag)
        if "_order" in rkey0:
            order[tag] = rkey0
        if tag in A.SETUP_RANKS and A.SETUP_RANKS[tag] == 0 and gn0 == "REPUBLIC":
            countyrep.append(tag)
        _base0 = loc_of(tag)
        _norm0 = unicodedata.normalize("NFKD", _base0 or "")
        _norm0 = "".join(c for c in _norm0 if not unicodedata.combining(c)).lower()
        if gn0 == "MONG":
            if (not _norm0.startswith("mong")
                    and A.BOUND.get(tag) == tag):
                # Same-code Shan polity whose name is not already
                # Mong-prefixed: keep a title (State of X, generated
                # below) instead of the plain base name.
                state_titled.append(tag)
            else:
                plain_identity.append(tag)
        elif _norm0.startswith("muang "):
            # Tai muang polity: the base name already carries the
            # polity word (Muang Phuan), like the Mong-prefixed Shan
            # names above - keep it plain.
            plain_identity.append(tag)
        if gn0 == "STATELESS_SOCIETY":
            # Generic construction at start (skipping our own People
            # templates for regen stability) puts the govname word
            # first: "Stateless Society of X" -> "<X> People" via a
            # per-tag construction template generated below.
            _ck0 = first_key(constr_entry, tag, c0, skip="country_name_construction_people")
            _fk0 = A.entry_key(flavour_entry, tag, c0)
            if _ck0 == "country_name_construction_prefix_rank_of_name" and not _fk0:
                stateless_people.append(tag)
        for field in range(4):
            gn, rkey, pkey, fkey, ckey_real, ckey_virt, is_bishop_f, _spec = eval_at(tag, base_ctx, field)
            if is_bishop_f and not _is_metro and ckey_virt and ckey_virt != ckey_real:
                bishop_constr[(tag, field)] = ckey_virt
            # Specific EU5 rank words (tag/dynasty/culture-conditioned
            # entries: Commonwealth, Provinces, ...) override the EU4
            # govname word via per-tag flavour texts. Evaluated under
            # the tag's EU4 govform and, for republic-conditioned
            # entries (United Provinces), a republic variant ctx.
            # Tribal/native govforms keep the govname word (EU5 pops
            # take people/plain constructions there).
            if base_ctx.get("gov") not in ("tribal", "native"):
             for _govvar in (None, "republic"):
                _bctx = dict(base_ctx)
                if _govvar: _bctx["gov"] = _govvar
                if _govvar is None:
                    _gn2, _rk2, _spec2 = gn, rkey, _spec
                else:
                    _gn2, _rk2, _p2, _f2, _c2, _cv2, _ib2, _spec2 = eval_at(tag, _bctx, field)
                if not _spec2 or not _rk2 or _rk2 == "rank_duchy_archduchy": continue
                if (tag, field) in metropolis_fields: continue
                # Flavour-class keys already override via the flavour
                # entry with porter tier guards (bishopric/daimyo/
                # timurid/theocracy/japanese-shogunate).
                if any(_x in _rk2 for _x in ("bishopric", "daimyo", "timurid", "theocracy")) or _rk2.startswith("rank_japanese_"): continue
                if not _gn2 or _gn2 in A.EXOTIC_GOVNAMES or _gn2 == "STATELESS_SOCIETY": continue
                _dt = _dyn_text(_rk2); _gt = loc_of(_gn2) or ""
                if not _dt or "$" in _dt or "[" in _dt: continue
                # Tier-word guard: a rank text naming a different tier
                # (Dukedom at kingdom field, from EU5 exact-tier entries
                # flattened by >=-threshold translation) must not
                # override the govname word at this field.
                _dtl = _dt.lower()
                _TIERW = {0: ("county",), 1: ("duchy", "dukedom", "principality", "princedom"), 2: ("kingdom",), 3: ("empire",)}
                if any(_t != field and any(_w in _dtl for _w in _ws) for _t, _ws in _TIERW.items()): continue
                # Substring guard: rank word already inside the govname
                # word with no EU5 prefix to reconstruct it (Palatinate
                # inside Electoral Palatinate) loses information - skip.
                if _gt and _dt.strip().lower() in _gt.strip().lower() and not _dyn_text(_rk2 + "_prefix"): continue
                if _gt and _dt.strip().lower() != _gt.strip().lower():
                    rank_override[(tag, field)] = _rk2
            # Theocracy-prefix guard: evaluate the prefix entry under a
            # theocracy-govform ctx; if the firing prefix is an EU5
            # theocracy prefix but the bound EU5 entity's gov class is
            # not theocracy, suppress it with a per-tag empty text.
            _tc = dict(base_ctx); _tc["gov"] = "theocracy"; _tc["reforms"] = set(); _tc["rank"] = field
            _tpkey = first_key(prefix_entry, tag, _tc, skip="rank_prefix_none")
            _tgn2 = A.eu4_govname_key(tag, dict(_tc))
            if _tpkey and "theocracy" in _tpkey and _tgn2 in ("PRINCIPALITY", "HOLY_PRINCIPALITY", "GRAND_PRINCIPALITY", "GREAT_PRINCIPALITY", "PRINCEDOM", "GRAND_PRINCEDOM", "GREAT_PRINCEDOM"):
                _bcode = A.BOUND.get(tag, tag)
                _bclass = A.pf.eu5_gov_class(A.pf.setup_country_info().get(_bcode, {}).get("includes", []))
                if _bclass != "theocracy":
                    prefix_groups.setdefault((tag, _tpkey), set()).add(field)
            # Variant strip: prefix texts that duplicate the govname
            # word under a different govform (republic/theocracy
            # variants of this tag) get empty per-tag texts too
            # ("Grand" prefix + "Grand Republic" govname, etc.).
            for _gv in ("republic", "theocracy"):
                _vc = dict(base_ctx); _vc["gov"] = _gv; _vc["rank"] = field
                _vp = first_key(prefix_entry, tag, _vc, skip="rank_prefix_none")
                if not _vp or _vp == "rank_prefix_none": continue
                _vpt = dyn_loc.get(_vp, "").strip('" ')
                if not _vpt: continue
                _vgn = A.eu4_govname_key(tag, dict(_vc))
                _vt = loc_of(_vgn) if _vgn else ""
                _veff = _dyn_text(rkey) if (tag, field) in rank_override else _vt
                if _veff and (set(re.findall(r"[a-z]{4,}", _veff.lower())) & set(re.findall(r"[a-z]{4,}", _vpt.lower()))):
                    prefix_groups.setdefault((tag, _vp), set()).add(field)
            if not pkey or fkey: continue
            ptext = dyn_loc.get(pkey, "").strip('" ')
            if not ptext: continue
            pt = tier_of(pkey)
            virt = None
            if tag in A.SETUP_RANKS and tag in A.EU4_RANKS:
                virt = max(0, min(3, A.SETUP_RANKS[tag] + (field - A.EU4_RANKS[tag])))
            drop = pt is not None and virt is not None and pt > virt
            gtext = loc_of(gn) if gn else ""
            _eff = _dyn_text(rkey) if (tag, field) in rank_override else gtext
            strip = (not drop) and bool(set(re.findall(r"[a-z]{4,}", _eff.lower())) & set(re.findall(r"[a-z]{4,}", ptext.lower())))
            if drop or strip:
                prefix_groups.setdefault((tag, pkey), set()).add(field)
    return {"bishop": bishop, "countyrep": countyrep, "order": order,
            "plain_identity": plain_identity, "state_titled": state_titled,
            "stateless_people": stateless_people,
            "bishop_constr": bishop_constr,
            "rank_override": rank_override,
            "metropolis": metropolis_fields,
            "theocracy": theocracy_fields,
            "prefix": prefix_groups, "setup": dict(A.SETUP_RANKS),
            "eu4start": dict(A.EU4_RANKS)}

def _trigger_has_culture(node):
    """True if an EU5 trigger block contains a culture leaf
    (key 'culture' with a culture: value), at any nesting depth."""
    if isinstance(node, dict):
        for k, vals in node.items():
            if k.split("@OP@")[0] == "culture":
                return True
            if _trigger_has_culture(vals):
                return True
    elif isinstance(node, list):
        return any(_trigger_has_culture(x) for x in node)
    return False

def bind(tags_eu4, eu4_names, eu5_names, entries):
    """EU4 tag -> (eu5_code, entry) or (None, None)."""
    by_name = {}
    for code, nm in eu5_names.items():
        by_name.setdefault(norm_name(nm), code)
    inv_tag_remap = {v: k for k, v in pf.TAG_REMAP.items()}
    ib = _index_bound()
    out = {}
    for tag in tags_eu4:
        if tag in NAME_EXCLUDE:
            out[tag] = (None, None); continue
        cands = []
        if tag in pf.ACCOUNT_REMAP:
            cands.append(pf.ACCOUNT_REMAP[tag].split("_")[0])
        _bound = ib.get(tag, tag)
        if _bound == "":
            # Adjudicated no-bound (same-code EU5 country is a different
            # polity): never bind the identity code's EU5 entry. An exact
            # EU4-name match below may still bind a correct EU5 code.
            pass
        elif _bound != tag:
            # tag_index bound is authoritative for cross-code binds
            # (e.g. KHO->TIG, QOM->TII): candidate is the bound code, not
            # the identity code (whose EU5 country may be a different
            # polity sharing the EU4 tag's letters).
            cands.append(_bound.split("_")[0])
        else:
            if tag not in pf.SKIP_TAGS:
                cands.append(tag)
            if tag in inv_tag_remap:
                cands.append(inv_tag_remap[tag].split("_")[0])
        code = by_name.get(norm_name(eu4_names.get(tag, "")))
        if code: cands.append(code)
        pick = None
        for c in dict.fromkeys(cands):
            if c in entries:
                pick = c; break
        out[tag] = (pick, entries.get(pick) if pick else None)
    return out

def main():
    pf.OR_SENTINEL = True  # names only: resurrect texts with unmapped OR branches
    entries = load_entries()
    # construction splitting: assign tag-conditioned texts to per-tag entries
    construction = entries.pop("country_name_construction", None)
    # EU4 vendored name fallback keys are the tag loc keys themselves.
    eu4_names = {}
    eu4_loc = load_loc(glob.glob(f"{pf.EU4_GAME}/localisation/*_l_english.yml"))
    _het_dir = getattr(pf, "HET_DIR", "")
    if _het_dir:
        eu4_loc.update(load_loc(glob.glob(f"{_het_dir}/localisation/**/*.yml", recursive=True)))
    for line in open(os.path.join(HERE, "tools", "tag_sources.txt")) if os.path.exists(os.path.join(HERE, "tools", "tag_sources.txt")) else []:
        pass
    # EU4 names from loc keys "TAG" + country filename fallback (as in flags gen)
    for f in glob.glob(f"{pf.EU4_GAME}/common/country_tags/*.txt"):
        for line in open(f, errors="ignore"):
            m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', line)
            if m:
                t = m.group(1)
                eu4_names[t] = eu4_loc.get(t, m.group(2).replace("_", " "))
    # Historical European Tags companion: bound tags only (see pf.HISTORICAL_BOUND).
    _bound = set(getattr(pf, "HISTORICAL_BOUND", []))
    if _bound and _het_dir:
        _het_tf = os.path.join(_het_dir, "common/country_tags/zzz_historical_european_tags.txt")
        if os.path.exists(_het_tf):
            for line in open(_het_tf, errors="ignore"):
                m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', line)
                if m and m.group(1) in _bound:
                    t = m.group(1)
                    eu4_names[t] = eu4_loc.get(t, m.group(2).replace("_", " "))
    eu5_names = {}
    for p in glob.glob(f"{EU5_LOC}/*country_names*_l_english.yml") + glob.glob(f"{MOD_LOC}/*country_names*_l_english.yml"):
        eu5_names.update(load_loc([p]))
    tags = sorted(eu4_names.keys())
    bindings = bind(tags, eu4_names, eu5_names, entries)
    # Probe current generated entries for per-tag construction cases.
    # Must run before this main() mutates pf state (REFORM_APPROX pop
    # below changes audit trigger evaluation and corrupts the probe).
    _probe = _construction_probe(tags)
    report = []
    # construction texts per tag (prepended)
    constr_texts = {}
    assigned_constr_keys = set()
    if construction:
        for t in texts_of(construction):
            trig = t.get("trigger")
            if not trig: continue
            acc = set()
            tags_in_trigger(scalar(trig[0]) if trig else {}, acc)
            lk = str(scalar(t.get("localization_key", [None])[0])) if t.get("localization_key") else None
            # Full-name construction texts (per-tag keys) become per-tag name
            # entries below. Generic rank/prefix constructions are emitted
            # separately as the country_name_construction entry (applied by
            # the shim on top of the base/dynamic name, EU5-style).
            for tg in acc:
                if lk and lk.strip('"').startswith(f"country_name_construction_{tg}_"):
                    constr_texts.setdefault(tg, []).append(t)
                    assigned_constr_keys.add(lk.strip('"'))
            if not acc:
                report.append(f"construction text {lk}: no tag condition, generic entry")
    # generic construction texts (rank/prefix templates) + rank flavor texts
    CONSTRUCTION_SKIP_KEYS = {"country_name_construction_ROM_republic",
                              "country_name_construction_BYZ_greek"}
    generic_constr = []
    if construction:
        for t in texts_of(construction):
            lk = t.get("localization_key")
            if not lk: continue
            key = str(scalar(lk[0])).strip('"')
            if key in assigned_constr_keys or key in CONSTRUCTION_SKIP_KEYS:
                continue
            generic_constr.append(t)
    rank_entry = entries.pop("country_flavor", None)
    generic_rank = []
    if rank_entry:
        for t in texts_of(rank_entry):
            lk = t.get("localization_key")
            if not lk: continue
            key = str(scalar(lk[0])).strip('"')
            if key.startswith("rank_") or key.startswith("country_rank_"):
                generic_rank.append(t)
    # EU5 loc values (mod wins) for placeholder filtering
    _eu5_loc_all = {}
    for p in sorted(glob.glob(f"{EU5_LOC}/*.yml")) + sorted(glob.glob(f"{MOD_LOC}/*.yml")):
        _eu5_loc_all.update(load_loc([p]))
    _mod_loc_keys = set()
    for p in sorted(glob.glob(f"{MOD_LOC}/*.yml")):
        _mod_loc_keys.update(load_loc([p]).keys())
    _eu5_1444_setup_codes = set(pf.setup_country_info().keys())
    def _placeholder(key):
        v = _eu5_loc_all.get(key, "")
        return bool(re.fullmatch(r"\$[A-Z_]+\$", v or "")) or len(v or "") < 2
    # Ancient-name tags: EU5 country loc is a historical/Latin form that
    # is not a current EU5 place name, while the EU4 name is a real EU5
    # location name (Strasbourgum vs Strasbourg, Augusta Vindelicorum
    # vs Augsburg, Bavaria-Landshut vs Landshut). Synthesized dyn texts
    # (injected at body stage below) keep the vernacular name by
    # default and use the ancient form only under its associated
    # culture: a dynastic culture named in the ancient form (Bavaria-
    # Landshut while Bavarian, Pomerania-Stettin while Pomeranian), or
    # a Latin/Romance culture group otherwise (Strasbourgum when the
    # culture becomes French/Italian/Iberian/Latin). Detection is
    # purely from loc data - no per-tag list.
    def _norm_nm(s):
        import unicodedata as _ud
        s = _ud.normalize("NFKD", s or "")
        s = "".join(c for c in s if not _ud.combining(c)).lower()
        return re.sub(r"[^a-z0-9]", "", s)
    def _lev(a, b, cap=2):
        if abs(len(a) - len(b)) > cap: return cap + 1
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i]
            for j, cb in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j-1] + 1, prev[j-1] + (ca != cb)))
            prev = cur
        return prev[-1]
    _locnames_norm = set()
    for _p in glob.glob(f"{pf.EU5_GAME}/main_menu/localization/english/location_names/*.yml") + glob.glob(f"{MOD_LOC}/location_names/*.yml"):
        for _ln in open(_p, encoding="utf-8", errors="ignore"):
            _m = re.match(r'\s*[a-z][a-z0-9_]*:\d*\s+"((?:[^"\\]|\\.)*)"', _ln)
            if _m: _locnames_norm.add(_norm_nm(_m.group(1)))
    _eu4_real_groups = set()
    for _p in glob.glob(f"{pf.EU4_GAME}/common/cultures/*.txt"):
        try: _d = pf.parse_file(_p)
        except Exception: continue
        for _gname, _gvals in _d.items():
            for _gv in _gvals:
                if isinstance(_gv, dict): _eu4_real_groups.add(_gname)
    _LATIN_GROUPS = [g for g in ("latin", "french", "italian", "iberian") if g in _eu4_real_groups]
    _ancient_map = {}
    _zz_loc = {}
    _zz_path = os.path.join(HERE, "localisation", "zz_eu5_base_names_l_english.yml")
    if os.path.exists(_zz_path):
        _zz_loc = load_loc([_zz_path])
    _idx_bound0 = {}
    _idx0_path = os.path.join(HERE, "tools", "tag_index.tsv")
    if os.path.exists(_idx0_path):
        with open(_idx0_path) as _f:
            _hdr0 = _f.readline().rstrip("\n").split("\t")
            for _line in _f:
                _p0 = _line.rstrip("\n").split("\t")
                if len(_p0) == len(_hdr0):
                    _idx_bound0[_p0[0]] = dict(zip(_hdr0, _p0)).get("bound", "")
    for _tag in tags:
        if not bindings[_tag][0] and not _idx_bound0.get(_tag): continue
        _code = bindings[_tag][0] or _idx_bound0.get(_tag) or _tag
        # ancient form: first candidate key (porter binding, index
        # bound, tag/zz) whose loc differs from the vernacular and is
        # not a current EU5 place name
        _ancient = None; _acode = None
        # Candidates: bound code first, then porter binding code, then
        # tag. A non-bound candidate counts only if EU5-1444 has loc
        # for that code (EU5-1444-first): vanilla-only same-code forms
        # of a differently-bound tag are different countries (MPA bound
        # to EU5-1444 MGP 'Möng Pai' must not pick up vanilla EU5 MPA
        # 'Mpangu' as its ancient form).
        _cands = []
        for _c in (_idx_bound0.get(_tag), _code, _tag):
            if _c and _c not in _cands: _cands.append(_c)
        for _candk in _cands:
            if not _candk: continue
            # A known same-code collision cannot supply an ancient name for
            # the EU4 country after it binds to its real EU5 counterpart.
            if _candk == _tag and _tag in pf.SKIP_TAGS and _candk != _idx_bound0.get(_tag):
                continue
            if _candk != _idx_bound0.get(_tag) and _candk not in _mod_loc_keys and _candk not in _eu5_1444_setup_codes: continue
            _av = _eu5_loc_all.get(_candk) or _eu5_loc_all.get(_candk.split("_")[0])
            if _av and _norm_nm(_av) != _norm_nm(eu4_loc.get(_tag, "")) and _norm_nm(_av) not in _locnames_norm:
                _ancient = _av; _acode = _candk; break
        _code = _acode or _code
        _vern = eu4_loc.get(_tag, "")
        if not _ancient or not _vern: continue
        if _norm_nm(_ancient) == _norm_nm(_vern): continue
        if _norm_nm(_vern) not in _locnames_norm: continue
        if _norm_nm(_ancient) in _locnames_norm: continue
        _ruleA = None
        for _tok in re.findall(r"[A-Za-zÀ-ÿ']+", _ancient):
            _nt = _norm_nm(_tok)
            if len(_nt) < 7: continue
            for _cid in sorted(pf.EU4_CULTURES):  # sorted: set order is hash-randomized (slovak vs slovak_new flip)
                for _cand in (_cid, eu4_loc.get(_cid, "")):
                    if _cand and len(_norm_nm(_cand)) >= 5 and _lev(_nt, _norm_nm(_cand)) <= 2:
                        _ruleA = _cid; break
                if _ruleA: break
            if _ruleA: break
        if _ruleA:
            _trig = f"primary_culture = {_ruleA}"
            _cond_token = _ruleA
        elif _LATIN_GROUPS:
            _trig = "OR = { " + " ".join(f"culture_group = {g}" for g in _LATIN_GROUPS) + " }"
            _cond_token = "ancient"
        else:
            continue
        _ancient_adj = _eu5_loc_all.get(_acode + "_ADJ") or _eu5_loc_all.get(_acode.split("_")[0] + "_ADJ") or _vern
        _ancient_map[_tag] = (_vern, eu4_loc.get(_tag + "_ADJ") or _vern, _ancient, _ancient_adj, _trig, _cond_token)
    if _ancient_map:
        report.append(f"ancient-name tags: {sorted(_ancient_map)}")
    _overlays = pf.load_formable_overlays()
    _overlay_loc = {}
    out_lines = []
    used_keys = []
    for tag in tags:
        code, entry = bindings[tag]
        texts = []
        if tag in constr_texts:
            texts += constr_texts[tag]
        if entry:
            texts += texts_of(entry)
        if not texts and tag not in _ancient_map: continue
        body = []
        seen = set()
        for t in texts:
            lk = t.get("localization_key")
            if not lk: continue
            key = str(scalar(lk[0])).strip('"')
            if key in seen: continue
            seen.add(key)
            if _placeholder(key) and key not in ("TRE_empire", "HSA_league"):
                report.append(f"{tag}({code}): key={key} PLACEHOLDER-LOC dropped")
                continue
            if t.get("fallback") and str(scalar(t["fallback"][0])) == "yes":
                body.append((key, None)); used_keys.append(key); continue
            trig = t.get("trigger")
            if not trig:
                body.append((key, None)); used_keys.append(key); continue
            text, why = pf.translate_trigger(pf.as_block(scalar(trig[0])))
            if text is None:
                report.append(f"{tag}({code}): key={key} UNMAPPED ({why})")
                continue
            if key == "gurkani_unified":
                # Timurid unification name only with a Timurid on the
                # throne (EU5 source gates on org leadership + owns only;
                # dynasty gate added per user direction).
                dy = 'dynasty = "Timurid"'
                text = dy if text == "always = yes" else text + "\n" + dy
            if text == "always = yes":
                body.append((key, None))
            else:
                body.append((key, text))
            used_keys.append(key)
        if not body and tag not in _ancient_map:
            report.append(f"{tag}({code}): all texts dropped")
            continue
        if body and body[-1][1] is not None:
            body.append((tag, None))
        # Ancient/vernacular name texts (see _ancient_map detection):
        # ancient form first under its associated-culture trigger,
        # vernacular as fallback just before any trailing fallback.
        if tag in _ancient_map and not any(k in ("TRE_empire", "HSA_league") for k, _ in body):
            _vern, _vern_adj, _ancient_val, _ancient_adj, _atrig, _cond_token = _ancient_map[tag]
            _vkey = f"{tag}_local"
            _akey = f"{tag}_{_cond_token}"
            if not body:
                body = [(_akey, _atrig), (_vkey, None)]
            else:
                body.insert(0, (_akey, _atrig))
                if body[-1][1] is None and body[-1][0] in (_akey, tag, code):
                    body.insert(len(body) - 1, (_vkey, None))
                elif all(k != _vkey for k, _ in body):
                    body.append((_vkey, None))
            used_keys.append(_vkey); used_keys.append(_akey)
        # EU5 formable overlay (tools/formable_overlays.txt): while the tag
        # owns the formable's whole area it shows the formable's name.
        if tag in _overlays:
            _ftag = _overlays[tag]
            _okey = f"{tag}_{_ftag.lower()}"
            _oname = _eu5_loc_all.get(_ftag)
            try:
                _otrig = pf.formable_overlay_trigger(_ftag)
            except pf.Unmapped as _e:
                _otrig = None; report.append(f"{tag}: overlay {_ftag} UNMAPPED ({_e})")
            if _oname and _otrig:
                body.insert(0, (_okey, _otrig))
                used_keys.append(_okey)
                _overlay_loc[_okey] = _oname
                _overlay_loc[_okey + "_ADJ"] = _eu5_loc_all.get(_ftag + "_ADJ") or _oname
                report.append(f"{tag}: overlay {_ftag} key={_okey}")
            else:
                report.append(f"{tag}: overlay {_ftag} skipped (no loc or trigger)")
        lines = ["defined_text = {", f"\tname = {tag}", ""]
        for key, trig in body:
            lines.append("\ttext = {")
            lines.append(f"\t\tlocalisation_key = {key}")
            if trig:
                indented = "\n".join("\t\t" + ln.strip() for ln in trig.split("\n"))
                lines.append("\t\ttrigger = {")
                lines.append(indented)
                lines.append("\t\t}")
            lines.append("\t}")
            lines.append("")
        lines.append("}")
        lines.append("")
        out_lines.extend(lines)
        report.append(f"{tag}: bound={code} texts={len(body)}")
    # Generic EU5 construction + rank entries (evaluated by the shim and
    # substituted into the display name: $NAME$/$ADJ$/$RANK$).
    # EU5-1444 has dynasty-specific muslim rank texts (hafsid/zayyanid/
    # nasrid) whose locs are missing in EU5/1444 loc files; synthesize the
    # generic muslim tier values + dynasty prefixes (EU5-1444 is the
    # authority that these ranks exist; values follow rank_*_muslim tiers).
    EXTRA_LOC_SYNTH = {                       "country_name_construction_name_tribe": "$NAME$ Tribe",
                       "DGL_THE": "$common_string_prefix_article$",
                       "rank_peasant_republic_prefix": "Peasant",
                       # User-directed full name for SST (EU4 "Shan",
                       # EU5 SHA "Shan"): the Shan States confederation.
                       "SST": "Shan States",
                       # Empty-prefix marker for per-tag tier-drop texts in
                       # country_flavor_prefix (see _construction_probe).
                       "rank_prefix_none": ""}
    for _dyn, _pref in (("hafsid", "Hafsid"), ("zayyanid", "Zayyanid"), ("nasrid", "Nasrid")):
        EXTRA_LOC_SYNTH[f"rank_kingdom_muslim_{_dyn}s"] = "Sultanate"
        EXTRA_LOC_SYNTH[f"rank_empire_muslim_{_dyn}s"] = "Caliphate"
        EXTRA_LOC_SYNTH[f"rank_duchy_muslim_{_dyn}s"] = "Emirate"
        EXTRA_LOC_SYNTH[f"rank_kingdom_muslim_{_dyn}s_prefix"] = _pref
        EXTRA_LOC_SYNTH[f"rank_empire_muslim_{_dyn}s_prefix"] = _pref
        EXTRA_LOC_SYNTH[f"rank_duchy_muslim_{_dyn}s_prefix"] = _pref
    EXTRA_LOC_SYNTH.update(_overlay_loc)
    for _tg, (_vern, _vern_adj, _ancient_val, _ancient_adj, _atrig, _cond_token) in _ancient_map.items():
        EXTRA_LOC_SYNTH[f"{_tg}_local"] = _vern
        EXTRA_LOC_SYNTH[f"{_tg}_local_ADJ"] = _vern_adj
        EXTRA_LOC_SYNTH[f"{_tg}_{_cond_token}"] = _ancient_val
        EXTRA_LOC_SYNTH[f"{_tg}_{_cond_token}_ADJ"] = _ancient_adj

    def emit_generic(entry_name, texts, label, strip_rank_keys=frozenset(), not_empire_keys=frozenset(), allow_duplicate_keys=False):
        body = []
        seen = set()
        for t in texts:
            lk = t.get("localization_key")
            if not lk: continue
            key = str(scalar(lk[0])).strip('"')
            # country_name_construction_name ("$NAME$") is EU5's identity
            # construction text: emit it despite the placeholder shape.
            # _prefix keys with no EU5 loc are also emitted (empty prefix in
            # EU5's derived entry; skipping them would let later generic
            # prefix texts leak, e.g. "High" before Prince-Archbishopric).
            if _placeholder(key) and key not in EXTRA_LOC_SYNTH and key != "country_name_construction_name" and not key.endswith("_prefix"):
                report.append(f"{label}: key={key} PLACEHOLDER-LOC dropped")
                continue
            trig = t.get("trigger")
            # EU5 repeats flavor keys across tier sections with different
            # triggers (e.g. rank_duchy_frisian_freedom at kingdom+duchy):
            # dedupe by (key, trigger), not key alone.
            _sig = (key, repr(trig) if trig else "")
            if t.get("fallback") and str(scalar(t["fallback"][0])) == "yes":
                # fallback texts bypass dedup: EU5 repeats keys with an
                # unconditional fallback last (e.g. prefix_rank_of_name)
                body.append((key, None)); used_keys.append(key); seen.add(_sig); continue
            if _sig in seen and key != "country_name_construction_name" and not allow_duplicate_keys: continue
            if not trig:
                body.append((key, None)); used_keys.append(key); seen.add(_sig); continue
            text, why = pf.translate_trigger(pf.as_block(scalar(trig[0])))
            if text is None:
                report.append(f"{label}: key={key} UNMAPPED ({why})")
                continue
            if key in strip_rank_keys:
                # Exception: this rank text matches by tag/reform at ANY
                # engine rank (EU5 rank exclusivity doesn't hold in EU4
                # threshold translation): drop government_rank leaves.
                text = "\n".join(ln for ln in text.split("\n") if "government_rank" not in ln).strip()
                if not text:
                    text = "always = yes"
            if key in not_empire_keys:
                # Sublime-state rank text (TUR): EU5-1444 start flavour at
                # kingdom tier; at EU4 empire rank the generic Empire
                # construction (Ottoman Empire) takes over.
                text = "NOT = { government_rank = 3 }" if text == "always = yes" \
                    else text + "\nNOT = { government_rank = 3 }"
            if key == "rank_kingdom_bishopric":
                # Papal States is not a King-Archbishopric (its identity
                # construction makes the rank text dead in EU5 too); keep
                # the generic kingdom-bishopric text off PAP entirely.
                text = "NOT = { tag = PAP }" if text == "always = yes" \
                    else text + "\nNOT = { tag = PAP }"
            if text == "always = yes":
                body.append((key, None))
            else:
                body.append((key, text))
            used_keys.append(key); seen.add(_sig)
        if not body:
            report.append(f"{label}: no texts emitted")
            return
        lines = ["defined_text = {", f"\tname = {entry_name}", ""]
        for key, trig in body:
            lines.append("\ttext = {")
            lines.append(f"\t\tlocalisation_key = {key}")
            if trig:
                indented = "\n".join("\t\t" + ln.strip() for ln in trig.split("\n"))
                lines.append("\t\ttrigger = {")
                lines.append(indented)
                lines.append("\t\t}")
            lines.append("\t}")
            lines.append("")
        lines.append("}")
        lines.append("")
        out_lines.extend(lines)
        report.append(f"{label}: texts={len(body)}")

    # Strict reform handling for generic entries: the "nutsaldom" approx
    # (government=tribal) widens rank_duchy_nutsaldom to every tribal tag
    # (Oirat/Golden Horde/Shaybanids get "X Nutsaldom"). Pop it here so
    # nutsaldom texts drop instead of matching everyone.
    _saved_approx = pf.REFORM_APPROX.pop("nutsaldom", None)
    # EU5-style identity texts for tags whose base name already ends in a
    # rank head noun (Holy Roman Empire, Latin Empire...): EU5 suppresses
    # construction for such tags via country_name_construction_name
    # ("$NAME$") texts. The rank-head vocabulary is derived from EU5's own
    # rank loc values (final token of title-like rank_* values), and the
    # candidate name is the bound EU5 name (EU4 name if EU5 has none) --
    # no hardcoded word list. EU5's own identity texts above already cover
    # the tags EU5 lists explicitly.
    _rank_heads = set()
    for _k, _v in _eu5_loc_all.items():
        if not (_k.startswith("rank_") or _k.startswith("country_rank_")):
            continue
        if "_prefix" in _k or "_ruler_" in _k or "_desc" in _k or _k.endswith("_ADJ"):
            continue
        if any(c in _v for c in "$[]()<>!?.,:;"):
            continue
        _words = re.findall(r"[A-Za-zÀ-ÿ]+", _v)
        if not _words or len(_words) > 3:
            continue
        _h = _words[-1].lower()
        if len(_h) >= 3:
            _rank_heads.add(_h)
    _formable_names = set()
    for _fp in glob.glob(f"{pf.EU5_GAME}/in_game/common/formable_countries/*.txt") + glob.glob(f"{pf.EU5_MOD}/in_game/common/formable_countries/*.txt"):
        try: _ftxt = open(_fp, encoding="utf-8-sig", errors="ignore").read()
        except Exception: continue
        _formable_names.update(re.findall(r"(?m)^\s*name\s*=\s*([A-Za-z0-9_]+)\s*$", _ftxt))
    _eu5_identity_tags = set()
    for _t in generic_constr:
        _lk = _t.get("localization_key")
        if _lk and str(scalar(_lk[0])).strip('"') == "country_name_construction_name" and _t.get("trigger"):
            _acc = set()
            tags_in_trigger(scalar(_t["trigger"][0]), _acc)
            _eu5_identity_tags |= _acc
    _synth_identity = []
    for _tag in tags:
        if _tag in _eu5_identity_tags:
            continue
        _code = bindings.get(_tag, (None, None))[0] or _tag
        _bn = _eu5_loc_all.get(_code) or eu4_loc.get(_tag, "")
        if "$" in _bn or "[" in _bn:
            continue
        # Formable-bound tags with no EU5 country block (SPI bound to the
        # SAR_piedmont formable name): the bound loc is already the full
        # formed name - identity construction, no rank word.
        _words = re.findall(r"[A-Za-zÀ-ÿ]+", _bn.lower())
        if len(_words) >= 2 and _words[-1] in _rank_heads:
            _synth_identity.append({"localization_key": ['"country_name_construction_name"'],
                                    "trigger": [{"tag": [_tag]}]})
    # Austria stays Archduchy even as HRE emperor (EU4 rank 3): EU5's
    # archduchy flavour text has no rank condition, and the generic
    # adjective construction at empire field would mis-title it
    # "Austrian Empire" via the govname. Pair with the archduchy
    # flavour hand text below (rank word) so the name is
    # "Archduchy of Austria" at every rank.
    _synth_identity.append({"localization_key": ['"country_name_construction_prefix_rank_of_name"'],
                            "trigger": [{"tag": ["@EU4@HAB"],
                                         "has_reform": ["austrian_archduchy_reform"]}]})
    # Native-government nations take the suffix form "<X> Tribe"
    # (user-directed), ahead of EU5 prefix constructions. Synthesized
    # template loc is in EXTRA_LOC_SYNTH below.
    _synth_tribe = [{"localization_key": ['"country_name_construction_name_tribe"'],
                     "trigger": [{"government_type": ["government_type:native"]}]}]
    generic_constr = _synth_tribe + _synth_identity + generic_constr
    report.append(f"construction: synthesized identity texts={len(_synth_identity)}+tribe")
    _FLAVOUR_HAND_TEXTS = r"""text = {
		localisation_key = "rank_duchy_archduchy"
		trigger = {
			tag = HAB
			has_reform = austrian_archduchy_reform
		}
	}

	text = {
		localisation_key = "rank_county"
		trigger = {
			has_reform = monarchy_mechanic
			is_emperor = yes
			is_part_of_hre = yes
			NOT = { total_development = 50 }
		}
	}

	text = {
		localisation_key = "rank_duchy"
		trigger = {
			has_reform = monarchy_mechanic
			is_emperor = yes
			is_part_of_hre = yes
			total_development = 50
			NOT = { total_development = 300 }
		}
	}

	text = {
		localisation_key = "rank_kingdom"
		trigger = {
			has_reform = monarchy_mechanic
			is_emperor = yes
			is_part_of_hre = yes
			total_development = 300
			NOT = { total_development = 1000 }
		}
	}
"""


    # EU5 construction entry legitimately repeats keys with different
    # triggers (TUR-specific vs generic adjective_rank, horde variants):
    # first-match-wins needs every one of them. Emitted to its own file
    # (dyn_country_name_construction.txt), like EU5's separate
    # country_name_construction.txt; the engine resolves the entry by
    # name across all customizable_localization files.
    # Per-tag construction cases formerly special-cased in the shim:
    # military-order tags keep the plain name at every rank, and
    # setup-county republics (EU5 county tier at EU4 duchy field) take
    # the prefix-rank-of-name construction at their start field.
    _constr_ins = []
    for _tag in _probe["order"]:
        # Identity construction only under the order conditions that
        # select the order rank texts (theocracy + military order
        # reform); a monarchy TEU still takes the constructed name.
        _constr_ins.append({"localization_key": ['"country_name_construction_name"'],
                            "trigger": [{"AND": [{"tag": ["@EU4@" + _tag]},
                                                 {"government_type": ["government_type:theocracy"]},
                                                 {"has_reform": ["government_reform:military_order_reform"]}]}]})
    for _tag in _probe["countyrep"]:
        _start = _probe["eu4start"].get(_tag, 1)
        _constr_ins.append({"localization_key": ['"country_name_construction_prefix_rank_of_name"'],
                            "trigger": [{"AND": [{"tag": ["@EU4@" + _tag]},
                                                 {"government_type": ["government_type:republic"]},
                                                 {f"country_rank_is_{_TIER_NAMES[_start]}": ["yes"]}]}]})
    # Daimyo domains take the "Domain of the X" construction
    # (synth template below; $RANK$ = Domain from the flavour entry).
    EXTRA_LOC_SYNTH["country_name_construction_domain_of_the"] = "$RANK$ of the $NAME$"
    EXTRA_LOC_SYNTH["country_name_construction_domain_of_the_ADJ"] = "$RANK$ of the $NAME$"
    _constr_ins.append({"localization_key": ['"country_name_construction_domain_of_the"'],
                        "trigger": [{"AND": [{"culture": [{"has_culture_group": ["culture_group:japanese_group"]}]},
                                             {"has_reform": ["government_reform:daimyo"]}]}]})
    _state_suffix_tags = set()
    try:
        for _ln in open(os.path.join(HERE, "tools", "state_suffix_tags.txt")):
            _ln = _ln.strip()
            if _ln: _state_suffix_tags.add(_ln)
    except Exception:
        pass
    if _probe["state_titled"]:
        EXTRA_LOC_SYNTH["country_name_construction_state_of_name"] = "State of $NAME$"
        EXTRA_LOC_SYNTH["country_name_construction_state_of_name_ADJ"] = "State of $NAME$"
        _state_word = _eu5_loc_all.get("country_rank_state", "State")
        EXTRA_LOC_SYNTH["country_name_construction_name_state"] = f"$NAME$ {_state_word}"
        EXTRA_LOC_SYNTH["country_name_construction_name_state_ADJ"] = f"$NAME$ {_state_word}"
    for _tag in _probe["state_titled"]:
        _skey = "country_name_construction_name_state" if _tag in _state_suffix_tags else "country_name_construction_state_of_name"
        _constr_ins.append({"localization_key": ['"' + _skey + '"'],
                            "trigger": [{"tag": ["@EU4@" + _tag]}]})
    if _probe["stateless_people"]:
        _people_word = _eu5_loc_all.get("country_rank_people", "People")
        EXTRA_LOC_SYNTH["country_name_construction_people"] = f"$NAME$ {_people_word}"
        EXTRA_LOC_SYNTH["country_name_construction_people_ADJ"] = f"$NAME$ {_people_word}"
    for _tag in _probe["stateless_people"]:
        _constr_ins.append({"localization_key": ['"country_name_construction_people"'],
                            "trigger": [{"tag": ["@EU4@" + _tag]}]})
    for _tag in _probe["plain_identity"]:
        # Shan/Mong polities: EU4 govname word is part of the base name
        # itself (Mong Pai, Möng Yang); keep the plain base name.
        _constr_ins.append({"localization_key": ['"country_name_construction_name"'],
                            "trigger": [{"tag": ["@EU4@" + _tag]}]})
    for (_tag, _field), _ckey in sorted(_probe["bishop_constr"].items()):
        _constr_ins.append({"localization_key": [f'"{_ckey}"'],
                            "trigger": [{"AND": [{"tag": ["@EU4@" + _tag]},
                                                 {f"country_rank_is_{_TIER_NAMES[_field]}": ["yes"]}]}]})
    # Culture-specific horde tier suffixes from EU5's flavour entry
    # (e.g. nogai Yurt/Orda/Horde): ported as construction templates
    # "$NAME$ <EU5 loc value>" selected by the EU5 trigger itself, so
    # the rule lives in the construction entry, not in runtime code.
    import copy as _copy3
    def _min_rank_tier(node):
        tiers = []
        def _walk(n):
            if isinstance(n, dict):
                for kk, vv in n.items():
                    k0 = kk.split("@OP@")[0]
                    if k0.startswith("country_rank_is_"):
                        tn = k0[len("country_rank_is_"):]
                        if tn in _TIER_NAMES: tiers.append(_TIER_NAMES.index(tn) + 1)
                    elif k0 == "country_rank":
                        for v in vv:
                            if isinstance(v, str):
                                m = re.search(r"rank_(county|duchy|kingdom|empire)", v)
                                if m: tiers.append(_TIER_NAMES.index(m.group(1)) + 1)
                    _walk(vv)
            elif isinstance(n, list):
                for x in n: _walk(x)
        _walk(node)
        return min(tiers) if tiers else 1
    _horde_texts = []
    for _t in (texts_of(rank_entry) if rank_entry else []):
        _lk = _t.get("localization_key")
        if not _lk: continue
        _k = str(scalar(_lk[0])).strip('"')
        if not _k.startswith("horde_"): continue
        if not _t.get("trigger") or not _trigger_has_culture(scalar(_t["trigger"][0])): continue
        _val = _eu5_loc_all.get(_k)
        if not _val or "[" in _val or "$" in _val: continue
        _tmpl = f"country_name_construction_{_k}"
        EXTRA_LOC_SYNTH[_tmpl] = f"$NAME$ {_val}"
        EXTRA_LOC_SYNTH[_tmpl + "_ADJ"] = f"$NAME$ {_val}"
        _blk = _copy3.deepcopy(scalar(_t["trigger"][0]))
        # EU4 >=-threshold translation: order by descending minimum
        # EU5 tier so higher-tier texts win first-match (as in the
        # generic rank entry's empire->county section order).
        _horde_texts.append((-_min_rank_tier(_blk), {"localization_key": [f'"{_tmpl}"'], "trigger": [_blk]}))
    _horde_texts.sort(key=lambda x: x[0])
    _constr_ins.extend(t for _neg, t in _horde_texts)
    _horde_ins = len(_horde_texts)
    # Specific-country construction rules (prefix/suffix templates
    # in the construction entry; no dyn-entry name hardcodes):
    # Trebizond at its start field (EU5 empire tier) takes the
    # adjective construction (Trapezuntine Empire via TRE_ADJ loc);
    # Ashikaga shogunate is a literal dynasty+shogunate template,
    # other JAP empire forms use Empire of Japan; the Hansa league
    # name is a literal template for republic HSA.
    EXTRA_LOC_SYNTH["country_name_construction_tre_empire"] = f"$ADJ$ {_eu5_loc_all.get('rank_empire', 'Empire')}"
    EXTRA_LOC_SYNTH["country_name_construction_tre_empire_ADJ"] = f"$ADJ$ {_eu5_loc_all.get('rank_empire', 'Empire')}"
    _constr_ins.append({"localization_key": ['"country_name_construction_tre_empire"'],
                        "trigger": [{"tag": ["@EU4@TRE"]}]})
    _dyn_ash = pf.DYNASTY_MAP.get("ashikaga_dynasty", "Ashikaga")
    _shog = _eu5_loc_all.get("rank_japanese_shogunate", "Shogunate")
    EXTRA_LOC_SYNTH["country_name_construction_ashikaga_shogunate"] = f"{_dyn_ash} {_shog}"
    EXTRA_LOC_SYNTH["country_name_construction_ashikaga_shogunate_ADJ"] = f"{_dyn_ash} {_shog}"
    _constr_ins.append({"localization_key": ['"country_name_construction_ashikaga_shogunate"'],
                        "trigger": [{"AND": [{"ruler_or_heir_if_regent.dynasty@OP@?=": [{"dynasty:ashikaga_dynasty@OP@?=": ["this"]}]},
                                             {"has_reform": ["government_reform:shogunate"]},
                                             {"NOT": [{"tag": ["@EU4@JAP"]}]}]}]})
    _constr_ins.append({"localization_key": ['"country_name_construction_prefix_rank_of_name"'],
                        "trigger": [{"AND": [{"tag": ["@EU4@JAP"]},
                                             {"country_rank_is_empire": ["yes"]}]}]})
    # Generic shogunate postfix ("<Name> Shogunate"): EU5's
    # rank_japanese_shogunate conditions (shogunate reform + Japanese
    # culture group) take the postfix construction for any holder,
    # not only the Ashikaga dynasty literal above.
    EXTRA_LOC_SYNTH["country_name_construction_name_rank"] = "$NAME$ $RANK$"
    EXTRA_LOC_SYNTH["country_name_construction_name_rank_ADJ"] = "$NAME$ $RANK$"
    _constr_ins.append({"localization_key": ['"country_name_construction_name_rank"'],
                        "trigger": [{"AND": [{"has_reform": ["government_reform:shogunate"]},
                                             {"culture": [{"has_culture_group": ["culture_group:japanese_group"]}]},
                                             {"NOT": [{"tag": ["@EU4@JAP"]}]}]}]})
    EXTRA_LOC_SYNTH["country_name_construction_hsa_league"] = "Hanseatic League"
    EXTRA_LOC_SYNTH["country_name_construction_hsa_league_ADJ"] = "Hanseatic League"
    _constr_ins.append({"localization_key": ['"country_name_construction_hsa_league"'],
                        "trigger": [{"AND": [{"tag": ["@EU4@HSA"]},
                                             {"government_type": ["government_type:republic"]}]}]})
    generic_constr[1:1] = _constr_ins
    report.append(f"construction: per-tag order={len(_probe['order'])} countyrep={len(_probe['countyrep'])} bishop={len(_probe['bishop_constr'])} horde={_horde_ins} plain_identity={len(_probe['plain_identity'])} state_titled={len(_probe['state_titled'])} stateless_people={len(_probe['stateless_people'])}")

    # Exotic EU4 govname keys: culture-specific govname defs
    # (hungarian/czech/slovak/georgian/scanian primary_culture, or
    # the tag-keyed HRZ def) whose tier word differs from the
    # generic tier word for that rank - Kiralysag/Kralovstvi/
    # Samepo/Hercegseg style. Shipped as tools/exotic_govnames.txt;
    # the shim falls through to the rank entry for these instead of
    # showing them (next applicable rule decides: Kingdom for
    # Christians, Sultanate for Muslims, by the rank entry data).
    import audit_strings as _Aex
    _ex_entries, _ex_loc_of, _ex_dyn = _Aex.load_name_simulator()
    def _find_leaves(node, keyname, out):
        if isinstance(node, dict):
            for kk, vv in node.items():
                if kk.split("@OP@")[0] == keyname:
                    out.append(str(_Aex.pf.scalar(vv[0]) if isinstance(vv, list) and vv else vv))
                _find_leaves(vv, keyname, out)
        elif isinstance(node, list):
            for x in node:
                _find_leaves(x, keyname, out)
    _generic_tier = {0: _ex_loc_of("COUNTY"), 1: _ex_loc_of("DUCHY"),
                     2: _ex_loc_of("KINGDOM"), 3: _ex_loc_of("EMPIRE")}
    _exotic_keys = []
    for _gv in _Aex.GOVNAME_DEFS:
        _cults, _tags = [], []
        _find_leaves(_gv.get("trigger", {}), "primary_culture", _cults)
        _find_leaves(_gv.get("trigger", {}), "tag", _tags)
        if not (any(c in _cults for c in ("hungarian", "czech", "slovak", "georgian", "scanian")) or "HRZ" in _tags):
            continue
        _rank = _gv.get("rank", [None])[0] if _gv.get("rank") else None
        if not isinstance(_rank, dict):
            continue
        for _r, _kv in _rank.items():
            _k = str(_Aex.pf.scalar(_kv)).strip('"')
            _v = _ex_loc_of(_k)
            if _v and _v.casefold() != _generic_tier.get(int(_r), "").casefold() and _k not in _exotic_keys:
                _exotic_keys.append(_k)
    with open(os.path.join(HERE, "tools", "exotic_govnames.txt"), "w") as _f:
        _f.write("\n".join(sorted(_exotic_keys)) + "\n")
    report.append(f"govnames: exotic keys={len(_exotic_keys)}")

    _constr_before = len(out_lines)
    emit_generic("country_name_construction", generic_constr, "construction", allow_duplicate_keys=True)
    _constr_lines = out_lines[_constr_before:]
    del out_lines[_constr_before:]
    # HRE emperor construction (Dynamic Names Redux HRE_EMPEROR_*):
    # below 1000 dev the emperor keeps a dev-band tier name instead
    # of shooting to Empire at EU4 rank 3. Raw EU4 text inserted
    # after the tribe block (first text), before generic templates.
    _constr_hand = """\ttext = {
\t\tlocalisation_key = country_name_construction_prefix_rank_of_name
\t\ttrigger = {
\t\thas_reform = monarchy_mechanic
\t\tis_emperor = yes
\t\tis_part_of_hre = yes
\t\tNOT = { total_development = 1000 }
\t\t}
\t}

""".splitlines(True)
    _second_text = next(i for i, l in enumerate(_constr_lines) if l.startswith("\ttext = {") and i > 4)
    _constr_lines[_second_text:_second_text] = _constr_hand
    # rank_duchy_archduchy exception: EU5 ties it to duchy rank, but Austria
    # stays Archduchy even as HRE emperor (EU4 rank 3). Emit it FIRST with
    # its government_rank condition stripped (tag+reform still required),
    # so generic empire texts never shadow it.
    _arch_ids = {id(t) for t in generic_rank
                 if str(scalar(t.get("localization_key", [None])[0])).strip('"') == "rank_duchy_archduchy"}
    generic_rank = [t for t in generic_rank if id(t) in _arch_ids] + \
                   [t for t in generic_rank if id(t) not in _arch_ids]
    # EU5 order texts precede bishopric texts and are mutually exclusive
    # via has_reform (translated exactly to EU4 monastic_order_reform in
    # REFORM_APPROX), so Strasbourg (leading_clergy_reform) falls through
    # to bishopric while TEU/LIV/KNI match order.
    _used_before_rank = set(used_keys)
    emit_generic("country_rank_name", generic_rank, "rank", strip_rank_keys={"rank_duchy_archduchy"}, not_empire_keys={"rank_sublime_state"})
    _rank_emitted = set(used_keys) - _used_before_rank
    # EU5 derived entry country_flavor_prefix (parent=country_flavor,
    # suffix=_prefix): same rank triggers, _prefix loc keys. Materialized
    # as its own EU4 entry; shim substitutes it for $PREFIX$. ALL flavor
    # texts are included: EU5's derived entry has no "skip missing loc"
    # step, so a missing _prefix loc (e.g. rank_duchy_bishopric_prefix)
    # yields an empty prefix instead of falling through to later generic
    # prefix texts.
    prefix_texts = []
    for t in generic_rank:
        lk0 = t.get("localization_key")
        if not lk0: continue
        base_key = str(scalar(lk0[0])).strip('"')
        # Only for rank texts actually emitted above: a dropped rank text
        # (e.g. marinids, loc missing upstream) must not shadow later
        # prefix texts that EU4 can render (wattasids).
        if base_key not in _rank_emitted: continue
        pkey = base_key + "_prefix"
        nt = dict(t)
        nt["localization_key"] = [f'"{pkey}"']
        prefix_texts.append(nt)
    # Synthesized peasant-republic flavor prefix (EU5 has no such text;
    # EU4 peasants_republic reform holders are Peasant Republics).
    prefix_texts.insert(0, {"localization_key": ['"rank_peasant_republic_prefix"'],
                            "trigger": [{"AND": [{"has_reform": ["peasants_republic"]},
                                                 {"NOT": [{"tag": ["FRI"]}]},
                                                 {"NOT": [{"tag": ["EFR"]}]}]}]})
    # Per-tag empty-prefix texts for the tier-drop / govname-startswith
    # cases the shim used to compute in code: copies of the generic
    # prefix texts (original EU5 triggers + tag + exact EU5 tier for
    # the EU4 field where the drop applies), keyed rank_prefix_none
    # (empty loc). Inserted after the peasant text at [0].
    import copy as _copy2
    _prefix_empties = []
    for (_tag, _pkey), _fields in sorted(_probe["prefix"].items()):
        for _t in prefix_texts:
            _lk = _t.get("localization_key")
            if not _lk or str(scalar(_lk[0])).strip('"') != _pkey: continue
            _orig = scalar(_t["trigger"][0]) if _t.get("trigger") else None
            for _f in sorted(_fields):
                if _orig is not None and not _eu5_rank_ok(_orig, _f + 1): continue
                _blk = {"AND": ([_copy2.deepcopy(_orig)] if _orig is not None else []) +
                        [{"tag": ["@EU4@" + _tag]}, {f"country_rank_is_{_TIER_NAMES[_f]}": ["yes"]}] +
                        ([{"NOT": [{f"country_rank_is_{_TIER_NAMES[_f + 1]}": ["yes"]}]}] if _f < 3 else [])}
                _prefix_empties.append({"localization_key": ['"rank_prefix_none"'], "trigger": [_blk]})
    prefix_texts[1:1] = _prefix_empties
    # Gov-form prefix guard: EU5 flavour prefixes that name a government
    # form (e.g. "Theocratic" for rank_phagmodrupa, authored for EU5-1444's
    # theocratic PHA) must not fire for EU4 tags whose actual government
    # lacks that mechanic (EU4 PHA/UTS are tribal_kingdom, so the prefix
    # produced hybrids like "Theocratic Chiefdom"). Data table:
    # adjective -> EU4 reform mechanic that must be held for it to apply.
    _GOVFORM_PREFIX_GUARDS = {"theocratic": "theocracy_mechanic"}
    for _t in prefix_texts:
        _lk = _t.get("localization_key")
        if not _lk or not _t.get("trigger"):
            continue
        _k = str(scalar(_lk[0])).strip('"')
        if not _k.endswith("_prefix"):
            continue
        _adj = (_eu5_loc_all.get(_k) or "").strip().casefold()
        _mech = _GOVFORM_PREFIX_GUARDS.get(_adj)
        if not _mech:
            continue
        _blk = scalar(_t["trigger"][0])
        if isinstance(_blk, dict):
            _t["trigger"] = [_copy2.deepcopy(_blk)]
            _t["trigger"][0]["has_reform"] = [f"government_reform:{_mech}"]
            report.append(f"flavorprefix: govform guard {_k} requires {_mech}")
    report.append(f"flavorprefix: per-tag empty texts={len(_prefix_empties)}")
    emit_generic("country_flavor_prefix", prefix_texts, "flavorprefix", not_empire_keys={"rank_sublime_state_prefix"})
    # Flavour entry (dyn_country_flavor.txt): EU5 country_flavor texts
    # filtered to bishopric/daimyo/timurid flavour keys, emitted as the
    # country_flavor entry (shim/simulator evaluate it before the EU4
    # govname title). Hand-maintained exotic-culture generic-rank texts
    # are prepended (EU4 govname defs for Hungarian/Czech/Slovak/...).
    _flavour_texts = []
    for _t in generic_rank:
        _lk = _t.get("localization_key")
        if not _lk:
            continue
        _k = str(scalar(_lk[0])).strip('"')
        if "bishopric" in _k or "daimyo" in _k or "timurid" in _k or _k.startswith("rank_japanese_"):
            _flavour_texts.append(_t)
    # Timurid prince texts are tier-exact in EU5 but porter rank
    # translation is >=-threshold: guard kingdom/duchy texts with
    # NOT next-tier conditions so they cannot fire at empire rank
    # (no empire timurid text exists; generic empire tier wins there).
    import copy as _copy
    for _t in _flavour_texts:
        _lk = _t.get("localization_key")
        _k = str(scalar(_lk[0])).strip('"') if _lk else ""
        if "timurid_prince" in _k and _t.get("trigger"):
            _blk = scalar(_t["trigger"][0])
            if isinstance(_blk, dict):
                _t["trigger"] = [_copy.deepcopy(_blk)]
                _guards = []
                if "kingdom" in _k:
                    _guards.append({"country_rank_is_empire": ["yes"]})
                else:
                    _guards.append({"country_rank_is_kingdom": ["yes"]})
                    _guards.append({"country_rank_is_empire": ["yes"]})
                _t["trigger"][0]["NOT"] = _guards
        if _k == "rank_japanese_shogunate" and _t.get("trigger"):
            # JAP (Imperial Japan) is not the Ashikaga shogunate: keep
            # the Shogunate rank word off JAP so it reads Empire of
            # Japan via the generic empire construction rule.
            _blk = scalar(_t["trigger"][0])
            if isinstance(_blk, dict):
                _t["trigger"] = [_copy.deepcopy(_blk)]
                _t["trigger"][0]["NOT"] = _t["trigger"][0].get("NOT", []) + [{"tag": ["JAP"]}]
    # Timurid/bishopric flavour texts rely on EU5 file order
    # (empire -> kingdom -> duchy -> county sections, first match wins)
    # for exact-tier selection, as in the rank entry.
    # Per-tag bishopric texts (formerly the shim's setup-rank
    # re-evaluation): for each probed bishopric tag, tier t fires at
    # EU4 field t-setup+start, encoded as the EU5 tier for that field.
    _bishop_texts = []
    for _tag in _probe["bishop"]:
        _s = _probe["setup"][_tag]; _e = _probe["eu4start"][_tag]
        for _t in (3, 2, 1, 0):
            _f = _t - _s + _e
            if _f < 0 or _f > 3: continue
            _bishop_texts.append({"localization_key": [f'"rank_{_TIER_NAMES[_t]}_bishopric"'],
                "trigger": [{"tag": ["@EU4@" + _tag], f"country_rank_is_{_TIER_NAMES[_f]}": ["yes"],
                             "government_type": ["government_type:theocracy"],
                             "religion.group": ["religion_group:christian"]}]})
    _flavour_texts = _bishop_texts + _flavour_texts
    report.append(f"flavor: per-tag bishopric texts={len(_bishop_texts)} rank_override={len(_probe.get('rank_override', {}))} metropolis={len(_probe.get('metropolis', {}))}")
    _flavour_before = len(out_lines)
    emit_generic("country_flavor", _flavour_texts, "flavor", allow_duplicate_keys=True)
    _flavour_lines = out_lines[_flavour_before:]
    del out_lines[_flavour_before:]
    if _saved_approx is not None:
        pf.REFORM_APPROX["nutsaldom"] = _saved_approx
    header = "### Generated by tools/port_eu5_names.py from EU5 + EU5-1444 customizable_localization (countries.txt).\n### First matching text wins; last text unconditional fallback.\n\n"
    # preserve legacy flag_WLS block from previous file
    names_path = os.path.join(HERE, "customizable_localization", "dynamic_names_core.txt")
    legacy = ""
    if os.path.exists(names_path):
        old = open(names_path).read()
        i = old.find("name = flag_WLS")
        if i >= 0:
            j = old.rfind("defined_text = {", 0, i)
            legacy = old[j:].strip() + "\n"
    content = header + "\n".join(out_lines) + ("\n" + legacy if legacy else "")
    open(names_path, "w").write(content)
    constr_path = os.path.join(HERE, "customizable_localization", "dyn_country_name_construction.txt")
    constr_header = ("### Generated by tools/port_eu5_names.py: country_name_construction\n"
                     "### entry (EU5 templates, EU4-translated triggers). The engine\n"
                     "### resolves it by entry name across customizable_localization files.\n\n")
    open(constr_path, "w").write(constr_header + "\n".join(_constr_lines) + "\n")
    flavour_path = os.path.join(HERE, "customizable_localization", "dyn_country_flavor.txt")
    _flavour_out = list(_flavour_lines)
    _ins = _FLAVOUR_HAND_TEXTS.strip().splitlines()
    _first_text = next(i for i, l in enumerate(_flavour_out) if l.strip().startswith("text ="))
    _flavour_out[_first_text:_first_text] = _ins + [""]
    # Per-tag specific-rank-word overrides + metropolis texts, inserted
    # verbatim (translated triggers copied from this run's rank entry)
    # after the hand block: the flavour entry evaluates them before
    # the EU4 govname title, with the EU5 entry's full conditions.
    _raw_ins = []
    _core_txt = open(names_path, encoding="utf-8", errors="ignore").read()
    _sec0 = _core_txt.find("name = country_rank_name")
    _sec1 = _core_txt.find("\ndefined_text", _sec0 + 10)
    _sec = _core_txt[_sec0:_sec1 if _sec1 > 0 else len(_core_txt)]
    _rank_blocks = {}
    for _m in re.finditer(r"\ttext = \{", _sec):
        _depth = 0; _j = _m.start()
        while _j < len(_sec):
            if _sec[_j] == "{": _depth += 1
            elif _sec[_j] == "}":
                _depth -= 1
                if _depth == 0: break
            _j += 1
        _blk = _sec[_m.start():_j + 1]
        _km = re.search(r"localisation_key\s*=\s*(\S+)", _blk)
        if _km: _rank_blocks.setdefault(_km.group(1).strip('"'), []).append(_blk)
    for (_tag, _field), _rk in sorted(_probe.get("theocracy", {}).items(), key=lambda kv: (-kv[0][1], kv[0][0])):
        _pick = None
        for _b in _rank_blocks.get(_rk, []):
            _gm = re.search(r"government_rank\s*=\s*(\d+)", _b)
            if _gm and int(_gm.group(1)) == _field: _pick = _b; break
            if _gm is None and _pick is None: _pick = _b
        if _pick:
            if _field < 3:
                _pos = _pick.find("\n\t\t}")
                if _pos > 0:
                    _pick = _pick[:_pos] + "\n\t\tNOT = { government_rank = " + str(_field + 1) + " }" + _pick[_pos:]
            _raw_ins.append(_pick); used_keys.append(_rk)
    for (_tag, _field), _gnk in sorted(_probe.get("metropolis", {}).items(), key=lambda kv: (-kv[0][1], kv[0][0])):
        _raw_ins.append("\ttext = {\n\t\tlocalisation_key = " + _gnk + "\n\t\ttrigger = {\n\t\ttag = " + _tag + "\n\t\tgovernment_rank = " + str(_field) + "\n\t\tgovernment = theocracy\n\t\t}\n\t}")
        used_keys.append(_gnk)
    for (_tag, _field), _rk in sorted(_probe.get("rank_override", {}).items(), key=lambda kv: (-kv[0][1], kv[0][0])):
        _pick = None
        for _b in _rank_blocks.get(_rk, []):
            _gm = re.search(r"government_rank\s*=\s*(\d+)", _b)
            if _gm and int(_gm.group(1)) == _field: _pick = _b; break
            if _gm is None and _pick is None: _pick = _b
        if _pick:
            # Copied triggers use EU4 >=-threshold translation: pin the
            # exact tier with a NOT-next-tier guard (empire entries
            # need none), mirroring the timurid flavour guards.
            if _field < 3:
                _pos = _pick.find("\n\t\t}")
                if _pos > 0:
                    _pick = _pick[:_pos] + "\n\t\tNOT = { government_rank = " + str(_field + 1) + " }" + _pick[_pos:]
            _raw_ins.append(_pick); used_keys.append(_rk)
    if _raw_ins:
        _ins_at = _first_text + len(_ins) + 1
        _flavour_out[_ins_at:_ins_at] = _raw_ins + [""]
        report.append(f"flavor: raw override/metropolis texts={len(_raw_ins)}")
    flavour_header = ("### GENERATED by tools/port_eu5_names.py: country_flavor entry.\n"
                      "### Hand exotic block (_FLAVOUR_HAND_TEXTS in the porter) first,\n"
                      "### then EU5 bishopric/daimyo/timurid/nogai-horde flavour texts. First match wins;\n"
                      "### shim/simulator evaluate this before the EU4 govname title.\n\n")
    open(flavour_path, "w", encoding="latin-1").write(
        flavour_header + "\n".join(_flavour_out) + "\n")
    # localisation: EU5 strings (mod wins), incl _ADJ; skip keys EU4 already has with same value
    eu5_loc = {}
    for p in sorted(glob.glob(f"{EU5_LOC}/*.yml")):
        eu5_loc.update(load_loc([p]))
    for p in sorted(glob.glob(f"{MOD_LOC}/*.yml")):
        eu5_loc.update(load_loc([p]))
    loc_lines = ["l_english:"]
    nloc = 0
    # User-directed loc overrides (EU5 value kept nowhere else):
    # Dauphiné's rank word is "Dauphinate" (Dauphinate of Viennois).
    LOC_OVERRIDES = {"rank_duchy_dauphiny": "Dauphinate",
                     "METROPOLIS": "Metropolis", "GREAT_METROPOLIS": "Great Metropolis"}
    for key in sorted(set(used_keys)):
        for k in (key, key + "_ADJ"):
            # EU5 scripted-loc values ([ROOT...]) cannot render in EU4:
            # skip emission (shim treats missing _prefix loc as empty).
            if k in LOC_OVERRIDES:
                v = LOC_OVERRIDES[k].replace("\\", "\\\\").replace('"', '\\"')
                loc_lines.append(f' {k}:0 "{v}"')
                nloc += 1
            elif k in eu5_loc and eu4_loc.get(k) != eu5_loc[k] and "[" not in eu5_loc[k]:
                v = eu5_loc[k].replace("\\", "\\\\").replace('"', '\\"')
                loc_lines.append(f' {k}:0 "{v}"')
                nloc += 1
            elif k.endswith("_ADJ") and key in eu5_loc and k not in eu4_loc and "[" not in eu5_loc[key]:
                # no EU5 adjective: fall back to the noun form (better than
                # the raw key literal the shim would otherwise display)
                v = eu5_loc[key].replace("\\", "\\\\").replace('"', '\\"')
                loc_lines.append(f' {k}:0 "{v}"')
                nloc += 1
    # EU5 article keys: <namekey>_THE -> "$common_string_prefix_article$"
    # for name keys that take "the" (PAL_THE -> "the Rhine").
    emitted_so_far = {ln.split(":")[0].strip() for ln in loc_lines[1:]}
    # Article keys for used keys and EU4 tags, plus bound EU5 codes (the
    # shim resolves <basekey>_THE then <tag>_THE; bound-code _THE entries
    # cover tags whose EU5 code differs, e.g. TTS->TWS).
    _the_keys = set(used_keys) | set(tags)
    _index_bound = {}
    _idx_path = os.path.join(HERE, "tools", "tag_index.tsv")
    if os.path.exists(_idx_path):
        with open(_idx_path) as _f:
            _hdr = _f.readline().rstrip("\n").split("\t")
            for _line in _f:
                _p = _line.rstrip("\n").split("\t")
                if len(_p) == len(_hdr):
                    _index_bound[_p[0]] = dict(zip(_hdr, _p)).get("bound", "")
    for _tg in tags:
        for _bc in (bindings.get(_tg, (None, None))[0], _index_bound.get(_tg)):
            if _bc:
                _the_keys.add(_bc); _the_keys.add(_bc.split("_")[0])
    for key in sorted(_the_keys):
        k = key + "_THE"
        if k in eu5_loc and eu4_loc.get(k) != eu5_loc[k] and k not in emitted_so_far:
            v = eu5_loc[k].replace("\\", "\\\\").replace('"', '\\"')
            loc_lines.append(f' {k}:0 "{v}"')
            emitted_so_far.add(k); nloc += 1
    # Tag aliases: <EU4tag>_THE copying the bound code's _THE value when the
    # tag itself has no EU5 _THE entry (shim falls back to tag key).
    for _tg in tags:
        _bc = bindings.get(_tg, (None, None))[0] or _index_bound.get(_tg)
        _bk = _bc.split("_")[0] if _bc else None
        for _src in (_bc, _bk, _index_bound.get(_tg), (_index_bound.get(_tg, "").split("_")[0] if _index_bound.get(_tg) else None)):
            if _src and (_tg + "_THE") not in eu5_loc and (_src + "_THE") in eu5_loc \
                    and (_tg + "_THE") not in emitted_so_far:
                v = eu5_loc[_src + "_THE"].replace("\\", "\\\\").replace('"', '\\"')
                loc_lines.append(f' {_tg}_THE:0 "{v}"')
                emitted_so_far.add(_tg + "_THE"); nloc += 1
                break
    # nested-ref targets of emitted values ($mamluk$, $rank_*_prefix$ chains)
    emitted = {ln.split(":")[0].strip() for ln in loc_lines[1:]}
    changed = True
    while changed:
        changed = False
        for ln in list(loc_lines[1:]):
            v = ln[ln.find('"') + 1:ln.rfind('"')]
            m = re.fullmatch(r"\$([A-Za-z0-9_]+)\$", v)
            if not m: continue
            ref = m.group(1)
            for k in (ref, ref + "_ADJ"):
                if k not in emitted and k in eu5_loc and eu4_loc.get(k) != eu5_loc[k] and "[" not in eu5_loc[k]:
                    vv = eu5_loc[k].replace("\\", "\\\\").replace('"', '\\"')
                    loc_lines.append(f' {k}:0 "{vv}"')
                    emitted.add(k); nloc += 1; changed = True
    for k, v in EXTRA_LOC_SYNTH.items():
        if k not in emitted and eu4_loc.get(k) != v:
            vv = v.replace("\\", "\\\\").replace('"', '\\"')
            loc_lines.append(f' {k}:0 "{vv}"')
            emitted.add(k); nloc += 1
    loc_path = os.path.join(HERE, "localisation", "dynamic_names_core_l_english.yml")
    open(loc_path, "w", encoding="utf-8-sig").write("\n".join(loc_lines) + "\n")
    open(os.path.join(HERE, "tools", "port_names_report.txt"), "w").write("\n".join(report))
    print(f"name entries written: {len([l for l in out_lines if l.startswith(chr(9)+'name =')])}, loc lines: {nloc}")
    print(f"report: tools/port_names_report.txt")

if __name__ == "__main__":
    main()
