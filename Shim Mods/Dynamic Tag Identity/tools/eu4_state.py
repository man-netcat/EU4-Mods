"""The EU4 world at a date, read from the history files: who owns what, ranks,
subjects, rulers. history_ctx(tag) is the country the simulator evaluates
conditions on.

The Historical European Tags companion overrides vanilla files of one name.
"""
import functools, glob, os, re

from eu4_data import EU4_GAME, HERE, HET_DIR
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
@functools.cache
def _provinces():
    """province id -> (development, in the HRE, [(date, owner)])."""
    out = {}
    for name, path in _folder("history/provinces").items():
        pid = re.match(r"\s*(\d+)", name)
        if not pid:
            continue
        with open(path, encoding="latin-1") as f:
            block = Parser(tokenize(f.read())).parse_block()
        number = lambda key: int(float(scalar(block.get(key, ["0"])) or 0))
        owners = [((0, 0, 0), o) for o in block.get("owner", [])[-1:]]
        owners += [(date, o) for date, b in _dated(block) for o in b.get("owner", [])[-1:]]
        out[int(pid[1])] = (sum(map(number, ("base_tax", "base_production", "base_manpower"))),
                            scalar(block.get("hre")) == "yes", owners)
    return out

def _owner_at(changes, date):
    return next((o for when, o in reversed(changes) if when <= date), None)

@functools.cache
def living_tags(year):
    """Countries that own a province on 11 November of that year."""
    owners = (_owner_at(changes, (year, 11, 11)) for _, _, changes in _provinces().values())
    return frozenset(filter(None, owners))

@functools.cache
def _owned():
    out = {}
    for pid, (_, _, changes) in _provinces().items():
        out.setdefault(_owner_at(changes, START), set()).add(pid)
    return out

# ---------------- diplomacy ----------------
@functools.cache
def _treaties():
    """[(start, end, junior, overlord, subject type)]"""
    out = []
    for path in _folder("history/diplomacy").values():
        for kind, blocks in parse_file(path).items():
            for b in blocks if kind in ("union", "vassal", "march", "dependency") else ():
                dates = (DATE.match(text_value(b.get(k)) or "") for k in ("start_date", "end_date"))
                begin, end = (tuple(map(int, d.groups())) if d else None for d in dates)
                name = {"union": "personal_union", "dependency": text_value(b.get("subject_type"))}
                out.append((begin or (0, 0, 0), end or (9999, 1, 1), scalar(b["second"]),
                            scalar(b["first"]), name.get(kind, kind)))
    return out

@functools.cache
def subjects(date):
    """junior -> (overlord, subject type)"""
    return {junior: (overlord, kind) for begin, end, junior, overlord, kind in _treaties()
            if begin <= date < end}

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

def _ruler_house(block):
    """The dynasty of a new monarch; of the heir while a regent rules."""
    monarch = scalar(block.get("monarch"))
    if not isinstance(monarch, dict):
        return None
    if scalar(monarch.get("regent")) == "yes" and "heir" in block:
        heir = text_value(scalar(block["heir"]).get("dynasty"))
        if heir:
            return heir
    return text_value(monarch.get("dynasty"))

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
    ctx["dynasty"] = _ruler_house(block) or ctx["dynasty"]

def history_ctx(tag):
    """The country at the start of the game."""
    history = _country_history(tag)
    owned = _owned().get(tag, set())
    ctx = {"rank": None, "gov": "monarchy", "culture": None, "religion": None, "dynasty": None,
           "reforms": set(), "is_elector": False, "found": history is not None,
           "owns": owned, "dev": sum(_provinces()[p][0] for p in owned),
           "existing_tags": living_tags(START[0]),
           **_overlord(tag, START)}
    if history:
        _apply(ctx, history)
        for date, block in _dated(history):
            if date <= START:
                _apply(ctx, block)
        if ctx["dynasty"] is None:  # not yet ruled: its first ruler
            ctx["dynasty"] = next(filter(None, (_ruler_house(b) for _, b in _dated(history))), None)
    fixed = [REFORM_RANK[r] for r in ctx["reforms"] if r in REFORM_RANK]
    ctx["rank"] = EU4_RANKS.get(tag) or ctx["rank"] or max(fixed, default=1)
    if not owned and tag in _formed_ranks():
        ctx["rank"] = _formed_ranks()[tag]
    ctx["culture_group"] = CULTURE_GROUP.get(ctx["culture"])
    ctx["in_hre"] = _in_hre(ctx.get("capital"))
    return ctx

def _overlord(tag, date):
    overlord, kind = subjects(date).get(tag, (None, None))
    house = history_ctx_at(overlord, date)["dynasty"] if kind == "personal_union" else None
    return {"is_subject": overlord is not None, "subject_of": overlord, "subject_type": kind,
            "overlord_dynasty": house}

def _in_hre(capital):
    return capital in _provinces() and _provinces()[capital][1]

def history_ctx_at(tag, date):
    """history_ctx with the later history blocks up to a date. The provinces
    stay as they are in 1444."""
    ctx = {**history_ctx(tag), **(_overlord(tag, date) if date > START else {})}
    for when, block in _dated(_country_history(tag) or {}):
        if START < when <= date:
            _apply(ctx, block)
    ctx["culture_group"] = CULTURE_GROUP.get(ctx["culture"])
    ctx["year"] = date[0]
    return ctx
