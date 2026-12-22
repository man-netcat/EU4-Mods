"""The EU4 world at a date, read from the history files: who owns what, ranks,
subjects, rulers. history_ctx(tag) is the country the simulator evaluates
conditions on.

The Historical European Tags companion overrides vanilla files of one name.
"""
import functools, glob, os, re

from eu4_data import EU4_AREAS, EU4_GAME, HERE, HET_DIR
from parse_eu5 import Parser, parse_file, tokenize

START = (1444, 11, 11)
DATE = re.compile(r"(\d+)\.(\d+)\.(\d+)$")


# ---------------- reading ----------------
def scalar(v):
    return v[0] if isinstance(v, list) and v else v

def text_value(v):
    """The first value as text without quotes, or None."""
    v = scalar(v)
    return v.strip('"') if isinstance(v, str) else None

def _folder(name):
    """file name -> path; the companion's files win."""
    out = {}
    for root in (EU4_GAME, HET_DIR):
        out.update((os.path.basename(p), p) for p in glob.glob(f"{root}/{name}/*.txt"))
    return out

def _dated(block):
    """[(date, block)] in time order."""
    out = [(tuple(map(int, m.groups())), b) for k, blocks in block.items()
           if (m := DATE.match(k)) for b in blocks if isinstance(b, dict)]
    return sorted(out, key=lambda x: x[0])

def _numbers(name):
    """tag -> number, from a "TAG n" file in tools/ that the shim reads too."""
    with open(os.path.join(HERE, "tools", name)) as f:
        rows = [line.split("#")[0].split() for line in f]
    return {r[0]: int(r[1]) for r in rows if len(r) == 2}

# ---------------- ranks ----------------
SETUP_RANKS = _numbers("setup_ranks.txt")  # EU5's starting ranks
EU4_RANKS = _numbers("eu4_ranks.txt")      # EU4's, as the running game has them
RANK_FLOORS = _numbers("rank_floors.txt")

@functools.cache
def _formed_ranks():
    """tag -> the rank that its formation decision gives (Mughals: empire)."""
    out = {}
    for path in sorted(glob.glob(f"{EU4_GAME}/decisions/*.txt")):
        tag = None
        with open(path, encoding="latin-1") as f:
            for m in re.finditer(r"change_tag\s*=\s*([A-Z]{3})|set_government_rank\s*=\s*(\d)", f.read()):
                if m[1]:
                    tag = m[1]
                elif tag:
                    out[tag] = int(m[2])
    return out

# ---------------- reforms, cultures, religions ----------------
def _reform_ranks():
    out = {}
    def walk(node, name):
        if isinstance(node, dict):
            if "fixed_rank" in node:
                out[name] = int(scalar(node["fixed_rank"]))
            for k, vals in node.items():
                for v in vals:
                    walk(v, k)
    for path in sorted(glob.glob(f"{EU4_GAME}/common/government_reforms/*.txt")):
        walk(parse_file(path), None)
    return out

REFORM_RANK = _reform_ranks()

def _dynastic_reforms():
    """The reforms that give a ruling dynasty: a monarchy's or devotion."""
    return {name for path in glob.glob(f"{EU4_GAME}/common/government_reforms/*.txt")
            for name, blocks in parse_file(path).items() for b in blocks if isinstance(b, dict)
            and "yes" in (scalar(b.get("monarchy")), scalar(b.get("has_devotion")))}

DYNASTIC_REFORMS = _dynastic_reforms()
BASIC_REFORMS = {gov: scalar(b["basic_reform"]) for path in glob.glob(f"{EU4_GAME}/common/governments/*.txt")
                 for gov, blocks in parse_file(path).items() for b in blocks
                 if isinstance(b, dict) and "basic_reform" in b}
COLONIAL_SUBJECTS = {name for path in glob.glob(f"{EU4_GAME}/common/subject_types/*.txt")
                     for name, blocks in parse_file(path).items() for b in blocks
                     if isinstance(b, dict) and scalar(b.get("has_colonial_parent")) == "yes"}

def _government_lists():
    """(reform -> the reforms of its tier, one of which replaces the others;
    old government name -> government, for set_legacy_government)."""
    tiers, legacy = {}, {}
    def walk(node, government):
        for k, vals in node.items() if isinstance(node, dict) else ():
            for v in vals:
                if k in ("reforms", "legacy_government") and isinstance(v, dict):
                    for reform in v:
                        tiers.setdefault(reform, set()).update(v)
                        if k == "legacy_government":
                            legacy[reform] = government
                walk(v, government)
    for path in sorted(glob.glob(f"{EU4_GAME}/common/governments/*.txt")):
        for government, blocks in parse_file(path).items():
            for block in blocks:
                walk(block, government)
    return tiers, legacy

REFORM_GROUPS, LEGACY_GOVERNMENTS = _government_lists()

def _groups(pattern):
    """member -> group, for `group = { member = { ... } }` files."""
    out = {}
    for path in sorted(glob.glob(f"{EU4_GAME}/common/{pattern}")):
        for group, blocks in parse_file(path).items():
            for block in blocks:
                if isinstance(block, dict):
                    out.update((k, group) for k, v in block.items() if isinstance(v[0], dict))
    return out

CULTURE_GROUP = _groups("cultures/*.txt")
RELIGION_GROUP = _groups("religions/*.txt")

# ---------------- provinces ----------------
class Province:
    """A province at a date."""
    __slots__ = ("owner", "culture", "religion", "hre", "cores", "base")

    def __init__(self):
        self.owner = self.culture = self.religion = None
        self.hre, self.cores = False, set()
        self.base = dict.fromkeys(("base_tax", "base_production", "base_manpower"), 0)

    def apply(self, block):
        for key in ("owner", "culture", "religion"):
            if key in block:
                setattr(self, key, scalar(block[key][-1:]))
        if "hre" in block:
            self.hre = scalar(block["hre"][-1:]) == "yes"
        self.cores = (self.cores | set(filter(_is_text, block.get("add_core", [])))) - set(
            filter(_is_text, block.get("remove_core", [])))
        for key in self.base:
            if key in block:
                self.base[key] = int(float(scalar(block[key][-1:]) or 0))

    @property
    def development(self):
        return sum(self.base.values())

def _is_text(v):
    return isinstance(v, str)

@functools.cache
def _province_files():
    """province id -> [(date, block)] in time order, the undated part first."""
    out = {}
    for name, path in _folder("history/provinces").items():
        if pid := re.match(r"\s*(\d+)", name):
            with open(path, encoding="latin-1") as f:
                block = Parser(tokenize(f.read())).parse_block()
            out[int(pid[1])] = [((0, 0, 0), block)] + _dated(block)
    return out

@functools.cache
def provinces(date):
    """province id -> Province"""
    out = {}
    for pid, blocks in _province_files().items():
        out[pid] = Province()
        for when, block in blocks:
            if when <= date:
                out[pid].apply(block)
    return out

@functools.cache
def owned(date):
    """tag -> the ids of its provinces"""
    out = {}
    for pid, province in provinces(date).items():
        if province.owner:
            out.setdefault(province.owner, set()).add(pid)
    return out

def living_tags(date):
    return frozenset(owned(date))

# ---------------- diplomacy ----------------
def _date(value):
    m = DATE.match(text_value(value) or "")
    return tuple(map(int, m.groups())) if m else None

@functools.cache
def _treaties():
    """[(start, end, first, second, kind)]; a subject comes second."""
    out = []
    for path in _folder("history/diplomacy").values():
        for kind, blocks in parse_file(path).items():
            for b in blocks if kind in ("union", "vassal", "march", "dependency", "alliance") else ():
                name = {"union": "personal_union", "dependency": text_value(b.get("subject_type"))}
                out.append((_date(b.get("start_date")) or (0, 0, 0), _date(b.get("end_date")) or (9999, 1, 1),
                            scalar(b["first"]), scalar(b["second"]), name.get(kind, kind)))
    return out

def _treaties_at(date):
    """Both countries exist and the treaty runs (the game drops the others)."""
    living = living_tags(date)
    return [(first, second, kind) for begin, end, first, second, kind in _treaties()
            if begin <= date < end and first in living and second in living]

@functools.cache
def subjects(date):
    """junior -> (overlord, subject type)"""
    return {second: (first, kind) for first, second, kind in _treaties_at(date) if kind != "alliance"}

@functools.cache
def subjects_of(tag, date):
    return sorted(junior for junior, (overlord, _) in subjects(date).items() if overlord == tag)

@functools.cache
def _allies(date):
    out = {}
    for first, second, kind in _treaties_at(date):
        if kind == "alliance":
            out.setdefault(first, set()).add(second)
            out.setdefault(second, set()).add(first)
    return out

@functools.cache
def emperor(date):
    """Who leads the HRE, or None."""
    changes = _dated(parse_file(_folder("history/diplomacy")["hre.txt"]))
    tag = next((scalar(b["emperor"]) for when, b in reversed(changes) if when <= date), None)
    return tag if tag in living_tags(date) else None

@functools.cache
def at_war(date):
    """The countries in a war at the date."""
    out = set()
    for path in _folder("history/wars").values():
        with open(path, encoding="latin-1") as f:
            war, fighting = Parser(tokenize(f.read())).parse_block(), set()
        for when, block in _dated(war):
            if when <= date:
                fighting |= {t for k in ("add_attacker", "add_defender") for t in block.get(k, []) if _is_text(t)}
                fighting -= {t for k in ("rem_attacker", "rem_defender") for t in block.get(k, []) if _is_text(t)}
        out |= fighting
    return frozenset(out & living_tags(date))

SUBJECT_OF = {tag: overlord for tag, (overlord, _) in subjects(START).items()}
SUBJECT_TYPE = {tag: kind for tag, (_, kind) in subjects(START).items()}

# ---------------- countries ----------------
def _tag_files():
    """tag -> the file name in common/countries, without its ending."""
    out = {}
    for path in _folder("common/country_tags").values():
        with open(path, encoding="latin-1") as f:
            out.update(re.findall(r'(?m)^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', f.read()))
    return out

TAG_FILES = _tag_files()

@functools.cache
def _country_files():
    out = {}
    for name, path in _folder("history/countries").items():
        out.setdefault(name[:3], []).append(path)
    # The companion renames some files it replaces: only its own count then.
    return {tag: sorted([p for p in paths if p.startswith(HET_DIR)] or paths)
            for tag, paths in out.items()}

def companion_countries():
    """Tags whose history the companion mod changes or adds."""
    return {tag for tag, paths in _country_files().items() if paths[0].startswith(HET_DIR)}

@functools.cache
def _country_history(tag):
    """The country's history file; None without one. Two countries can share a
    tag prefix (LUB - Lubeck, LUB - Luba): the tag's own name decides."""
    paths = _country_files().get(tag)
    if not paths:
        return None
    own = re.compile(rf"{tag}\s*-\s*{re.escape(TAG_FILES.get(tag, ''))}\.txt$")
    path = next((p for p in paths if own.match(os.path.basename(p))), paths[0])
    with open(path, encoding="latin-1") as f:
        return Parser(tokenize(f.read())).parse_block()

FIELDS = {"government": "gov", "primary_culture": "culture", "religion": "religion"}

def _apply(ctx, block):
    """Change the country as one history block says."""
    if "set_legacy_government" in block:
        ctx["gov"] = LEGACY_GOVERNMENTS.get(block["set_legacy_government"][-1], ctx["gov"])
    for key, field in FIELDS.items():
        if key in block:
            ctx[field] = scalar(block[key][-1:])
    if "government_rank" in block:
        ctx["rank"] = int(block["government_rank"][-1])
    if "capital" in block:
        ctx["capital"] = int(block["capital"][-1])
    if "elector" in block:
        ctx["is_elector"] = block["elector"][-1] == "yes"
    for reform in block.get("add_government_reform", []):
        ctx["reforms"] = (ctx["reforms"] - REFORM_GROUPS.get(reform, set())) | {reform}
    ctx["reforms"] = ctx["reforms"] - set(block.get("remove_government_reform", []))
    ctx["country_flags"] = (ctx["country_flags"] | set(filter(_is_text, block.get("set_country_flag", [])))) - set(
        filter(_is_text, block.get("clr_country_flag", [])))
    # CMonarchChange::Execute takes the heir away, CHeirChange gives one.
    if isinstance(monarch := scalar(block.get("monarch")), dict):
        ctx["ruler"], ctx["heir"] = monarch, None
    if isinstance(heir := scalar(block.get("heir")), dict):
        ctx["heir"] = heir

def _has_dynasty(gov, reforms):
    """CCountry::GetRulingDynasty: monarchies, tribes and theocracies have one."""
    basic = BASIC_REFORMS.get(gov)
    return any(r in DYNASTIC_REFORMS for r in (basic, *reforms))

def ruling_dynasty(ctx):
    """The ruler's dynasty; the heir's while a regent rules; None without one."""
    who = ctx["heir"] if _yes(ctx["ruler"], "regent") else ctx["ruler"]
    return text_value(who.get("dynasty")) if who and _has_dynasty(ctx["gov"], ctx["reforms"]) else None

def _yes(character, key):
    return bool(character) and scalar(character.get(key)) == "yes"

@functools.cache
def _country(tag, date):
    history, land = _country_history(tag), owned(date).get(tag, set())
    ctx = {"date": date, "year": date[0], "found": history is not None,
           "rank": None, "gov": "monarchy", "culture": None, "religion": None, "capital": None,
           "reforms": set(), "country_flags": set(), "is_elector": False, "ruler": None, "heir": None,
           "owns": land, "dev": sum(provinces(date)[p].development for p in land),
           "states": len({a for a, ids in EU4_AREAS.items() if land.intersection(ids)}),
           "existing_tags": living_tags(date), "allies": _allies(date).get(tag, set()),
           "is_at_war": tag in at_war(date), "emperor": emperor(date), "is_emperor": tag == emperor(date)}
    for when, block in [((0, 0, 0), history or {})] + _dated(history or {}):
        if when <= date:
            _apply(ctx, block)
    overlord, kind = subjects(date).get(tag, (None, None))
    ctx.update(is_subject=overlord is not None, subject_of=overlord, subject_type=kind,
               is_march=kind == "march", is_colonial_nation=kind in COLONIAL_SUBJECTS)
    if kind == "personal_union":  # the junior partner has the overlord's ruler and no heir
        senior = _country(overlord, date)
        ctx.update(ruler=senior["ruler"], heir=senior["heir"], union_senior_tag=overlord)
    ctx["rank"] = _start_rank(tag, ctx, land) if date <= START else _later_rank(tag, ctx, land)
    ctx.update(dynasty=ruling_dynasty(ctx), has_regency=_yes(ctx["ruler"], "regent"),
               is_female=_yes(ctx["ruler"], "female"), culture_group=CULTURE_GROUP.get(ctx["culture"]),
               in_hre=ctx["capital"] in provinces(date) and provinces(date)[ctx["capital"]].hre)
    return ctx

def _start_rank(tag, ctx, land):
    fixed = [REFORM_RANK[r] for r in ctx["reforms"] if r in REFORM_RANK]
    if not land and tag in _formed_ranks():
        return _formed_ranks()[tag]
    return EU4_RANKS.get(tag) or ctx["rank"] or max(fixed, default=1)

def _later_rank(tag, ctx, land):
    """The starting rank until the history gives another."""
    given = [b["government_rank"] for when, b in _dated(_country_history(tag) or {})
             if START < when <= ctx["date"] and "government_rank" in b]
    return ctx["rank"] if given else _country(tag, START)["rank"]

def history_ctx_at(tag, date):
    """The country at a date; the caller may change its copy."""
    return dict(_country(tag, date))

def history_ctx(tag):
    """The country at the start of the game."""
    return history_ctx_at(tag, START)
