"""Translate EU5 conditions into EU4 conditions.

translate_trigger() turns one EU5 trigger block into EU4 text, or says which
part has no EU4 equivalent. Each EU5 condition has one small function below,
registered with @on(<name>, ...). The words themselves (cultures, dynasties,
reforms ...) come from eu5_vocabulary.py.

Rules every function follows:
- nothing is dropped silently: what cannot be said in EU4 raises Unmapped,
  which removes that OR branch, or the whole text;
- what is impossible in EU4 is NEVER, not a guess;
- EU5 ranks are exact, EU4 ranks are "at least": see rank().
"""
import functools, glob, re

import eu5_countries
import eu5_vocabulary as W
from eu4_data import (cultures_of, EU4_AREAS, EU4_CULTURES, EU4_GAME, EU4_GROUPS, EU4_REFORMS,
                      EU4_RELIGIONS, LOCATION_PROVINCE)
from eu5_data import AGE_TRIGGER_YEARS, EU5_GAME, EU5_MOD, SCRIPTED, setup_country_info
from places import areas_in, eu4_places
from tag_bindings import INV_BOUND

NEVER = "is_year = 9999"
MAX_DEPTH = 8
# Conditions translated by something close, not exact (for the reports).
APPROXIMATIONS = []
# `save_temporary_scope_as`: scope name -> country, and the country in scope.
SAVED_SCOPES = {}
CURRENT_CTAG = [None]


class Unmapped(Exception):
    """This EU5 condition has no EU4 equivalent."""


# ---------------- small helpers ----------------
def scalar(v):
    return v[0] if isinstance(v, list) and v else v

def as_block(v):
    x = scalar(v)
    return x if isinstance(x, dict) else {}

def word(val):
    """The value without its type: culture:english -> english."""
    v = str(scalar(val)).strip('"')
    return v.split(":", 1)[1] if ":" in v else v

def split_key(key):
    """parse_eu5 stores `a > b` under the key `a@OP@>`."""
    k, _, op = key.partition("@OP@")
    return k, op or None

def all_of(conds):
    if NEVER in conds:
        return [NEVER]
    return conds if len(conds) <= 1 else ["AND = { " + " ".join(conds) + " }"]

def any_of(conds):
    conds = [c for c in conds if c != NEVER] or [NEVER]
    return conds[0] if len(conds) == 1 else "OR = { " + " ".join(conds) + " }"

def negate(conds):
    """NOT (all conds); a double negation cancels out."""
    if not conds:  # always true
        return [NEVER]
    inner, = all_of(conds)
    if inner == NEVER:
        return []
    m = re.fullmatch(r"NOT = \{ (\w+ = \S+) \}", inner)
    return [m[1]] if m else ["NOT = { " + inner + " }"]

def yes_no(conds, val):
    """conds, or their negation for `condition = no`."""
    return conds if str(scalar(val)) != "no" else negate(conds)

def rank(tier, highest=None):
    """EU5 rank_x is exactly that rank; EU4 government_rank is at least it.
    With `highest`, any rank from tier to highest."""
    top = tier if highest is None else highest
    out = [f"government_rank = {tier}"] if tier else []
    return out + ([f"NOT = {{ government_rank = {top + 1} }}"] if top < 3 else [])

def join_ranks(branches):
    """OR branches with neighbouring exact ranks as one range of ranks."""
    exact = {all_of(rank(t))[0]: t for t in range(4)}
    tiers = sorted({exact[b] for b in branches if b in exact})
    if len(tiers) < 2 or tiers != list(range(tiers[0], tiers[-1] + 1)):
        return branches
    joined = all_of(rank(tiers[0], tiers[-1])) or ["always = yes"]
    first = next(i for i, b in enumerate(branches) if b in exact)
    return branches[:first] + joined + [b for b in branches[first:] if b not in exact]


class Scope:
    """Where a condition stands: nesting depth and the scripted triggers
    that are being expanded."""
    def __init__(self, depth=0, seen=frozenset()):
        self.depth, self.seen = depth, seen

    def block(self, node, inside=None):
        """EU4 conditions of a nested EU5 block (AND semantics)."""
        return translate_block(node, self.depth + 1, self.seen | ({inside} if inside else set()))


HANDLERS = {}

def on(*keys):
    def register(fn):
        for k in keys:
            HANDLERS[k] = fn
        return fn
    return register


def within(scope, conds):
    """EU4 `scope = { conds }`; false when a condition inside is."""
    return [NEVER] if NEVER in conds else [f"{scope} = {{ " + " ".join(conds) + " }"]

def translate_block(node, depth=0, seen=frozenset()):
    if depth > MAX_DEPTH:
        raise Unmapped("depth")
    out = []
    for key, vals in node.items():
        k, op = split_key(key)
        for val in vals:
            out += translate_cond(k, op, val, depth, seen)
    return out

def translate_cond(key, op, val, depth=0, seen=frozenset()):
    at = Scope(depth, seen)
    if key.startswith("coa_"):
        return scripted(key, val, at)
    if key in HANDLERS:
        return HANDLERS[key](val, op, at)
    if re.fullmatch(r"c:[A-Z]{3}", key):
        return in_country(key[2:], val, at)
    if key.endswith(".dynasty"):
        return ruler_dynasty(val, op, at)
    if key.endswith("ruler.culture"):
        return culture_is(word(val), "ruler culture")
    if key.endswith(".language"):
        return [language_expr(word(val))]
    if key.startswith("scope:"):
        return saved_scope(key[6:], val, at)
    raise Unmapped(key)

def translate_trigger(node):
    """(EU4 text, "") or (None, reason)."""
    SAVED_SCOPES.clear()
    CURRENT_CTAG[0] = None
    try:
        conds = translate_block(node)
    except Unmapped as e:
        return None, str(e)
    if NEVER in conds:
        return None, "never true in EU4"
    return "\n".join(conds) or "always = yes", ""


# ---------------- logic ----------------
@on("AND", "and")
def _and(val, op, at):
    return all_of(at.block(val))

@on("NOT", "not")
def _not(val, op, at):
    return negate(at.block(val))

@on("NAND")
def _nand(val, op, at):
    return negate(at.block(val))

@on("NOR")
def _nor(val, op, at):
    return [c for v in at.block(val) for c in negate([v])]

@on("OR", "or")
def _or(val, op, at):
    if val == W.TWO_VALOIS_HOUSES:
        return [W.TWO_VALOIS_TEXT]
    if at.depth >= MAX_DEPTH:
        raise Unmapped("depth")
    branches = []
    for key, vals in val.items():
        k, kop = split_key(key)
        for v in vals:
            try:
                conds = translate_cond(k, kop, v, at.depth + 1, at.seen)
            except Unmapped:  # this branch cannot happen in EU4
                continue
            if not conds:  # a branch that is always true
                return []
            branches += all_of(conds)
    return [any_of(join_ranks(branches))]


# ---------------- EU5 scripted triggers ----------------
def scripted(name, val, at):
    if AGE_TRIGGER_YEARS.get(name):
        return yes_no([f"is_year = {AGE_TRIGGER_YEARS[name]}"], val)
    if name in W.SCRIPTED_TEXT:
        return yes_no([W.SCRIPTED_TEXT[name]], val)
    m = re.fullmatch(r"coa_def_(\w+)_or_higher_trigger", name)
    if m and f"rank_{m[1]}" in W.RANK_MAP:
        tier = W.RANK_MAP[f"rank_{m[1]}"]
        if tier:
            return yes_no([f"government_rank = {tier}"], val)
        return yes_no([], val)
    if name in at.seen:
        raise Unmapped(f"cycle {name}")
    if name not in SCRIPTED:
        raise Unmapped(f"undefined {name}")
    inner = all_of(at.block(as_block(SCRIPTED[name]), inside=name))
    return yes_no(inner, val)


# ---------------- countries and scopes ----------------
def tag_leaves(code, kind="tag"):
    """EU4 checks for an EU5 country: every EU4 tag bound to it. An EU5 country
    that no EU4 tag is bound to does not exist in EU4, even when EU4 uses the
    same three letters for another one. "@EU4@TAG" is already an EU4 tag
    (used by the name porter)."""
    tags = [code[5:]] if code.startswith("@EU4@") else INV_BOUND.get(code, ())
    return [any_of([f"{kind} = {t}" for t in tags])]

def country(val):
    """The code of a c:TAG value."""
    v = str(scalar(val)).strip('"')
    return v[2:] if v.startswith("c:") else v

@on("tag")
def _tag(val, op, at):
    return tag_leaves(country(val))

@on("country_exists")
def _country_exists(val, op, at):
    return tag_leaves(country(val), "exists")

@on("has_or_had_tag")
def _had_tag(val, op, at):
    return tag_leaves(country(val), "was_tag")

def in_country(code, val, at):
    before, CURRENT_CTAG[0] = CURRENT_CTAG[0], code
    try:
        inner = at.block(val)
    finally:
        CURRENT_CTAG[0] = before
    tags = INV_BOUND.get(code, ())
    return [any_of([c for t in tags for c in (within(t, inner) if inner else [f"exists = {t}"])])]

@on("scope:actor", "scope:root")
def _this_country(val, op, at):
    if not isinstance(val, dict):
        raise Unmapped("scope:actor")
    return all_of(at.block(val))

@on("scope:overlord")
def _overlord(val, op, at):
    if isinstance(val, dict):
        return within("overlord", at.block(val))
    ref = word(val)
    if ref not in SAVED_SCOPES:
        raise Unmapped(f"scope:overlord = {val}")
    return within("overlord", tag_leaves(SAVED_SCOPES[ref]))

def saved_scope(ref, val, at):
    raise Unmapped(f"scope:{ref}")

@on("save_temporary_scope_as")
def _save_scope(val, op, at):
    if CURRENT_CTAG[0]:
        SAVED_SCOPES[str(scalar(val))] = CURRENT_CTAG[0]
    return []

@on("any_subject", "any_subject_or_below")
def _any_subject(val, op, at):
    if list(val) == ["this"]:
        inner = tag_leaves(country(val["this"]))
    else:
        inner = at.block(val)
    return within("any_subject_country", inner)

@on("any_union_partner")
def _union_partner(val, op, at):
    return within("any_subject_country",
                  ["is_subject_of_type = personal_union"] + at.block(val))

@on("in_union_with")
def _in_union_with(val, op, at):
    # Either side of an EU4 personal union. EU5 unions can have several
    # peers; the two direct relationships are kept.
    if not isinstance(val, str) or not re.fullmatch(r"c:[A-Z0-9]{3}", val):
        raise Unmapped(f"in_union_with {val}")
    return [any_of(tag_leaves(val[2:], "junior_union_with") +
                   within("any_subject_country", tag_leaves(val[2:]) +
                          ["is_subject_of_type = personal_union"]))]

@on("any_overlord_or_above")
def _any_overlord(val, op, at):
    return yes_no(["is_subject = yes"], val)

@on("is_subject_type")
def _subject_type(val, op, at):
    v = word(val)
    if v not in W.SUBJECT_TYPE_MAP:
        raise Unmapped(f"subject_type {v}")
    return [W.SUBJECT_TYPE_MAP[v]]

@on("exists")
def _exists(val, op, at):
    v = str(scalar(val))
    if v.startswith(("c:",)) or re.fullmatch(r"[A-Z]{3}", v):
        return tag_leaves(country(v), "exists")
    if "middle_kingdom" in v:
        return [W.ORGANIZATION_LEADERS["middle_kingdom"]]
    # Existence checks that the next condition implies.
    if v in ("religion", "culture", "yes", "scope:overlord") or v.startswith("dynasty:"):
        return []
    raise Unmapped(f"exists {v}")

@on("scope_type")
def _scope_type(val, op, at):
    if word(val) != "country":
        raise Unmapped(f"scope_type {word(val)}")
    return []


# ---------------- international organizations ----------------
@on("is_leader_of_international_organization")
def _organization_leader(val, op, at):
    org = word(val)
    if org not in W.ORGANIZATION_LEADERS:
        raise Unmapped(f"leader of {org}")
    return [W.ORGANIZATION_LEADERS[org]]

@on("is_member_of_international_organization")
def _organization_member(val, op, at):
    org = word(val)
    if org not in W.INTERNATIONAL_ORGANIZATIONS:
        raise Unmapped(f"member of {org}")
    return [W.INTERNATIONAL_ORGANIZATIONS[org]]

def status(val):
    """{ type = special_status:x } or its name."""
    name = word(val["type"] if isinstance(val, dict) and "type" in val else val)
    if name not in W.ORGANIZATION_STATUSES:
        raise Unmapped(f"special status {name}")
    return [W.ORGANIZATION_STATUSES[name]]

@on("has_special_status_in_international_organization")
def _special_status(val, op, at):
    return status(val)

@on("international_organization:hre")
def _hre(val, op, at):
    if not isinstance(val, dict) or list(val) != ["country_has_special_status"]:
        raise Unmapped("international_organization:hre")
    return [c for v in val["country_has_special_status"] for c in status(v)]


# ---------------- ruler ----------------
def dynasty_is(name):
    # EU4's country dynasty is the heir's during a regency, as in EU5's
    # ruler_or_heir_if_regent.
    return [f'dynasty = "{name}"']

def house(key):
    name = W.DYNASTY_MAP.get(split_key(word(key))[0])
    if not name:
        raise Unmapped(f"dynasty {split_key(word(key))[0]}")
    return dynasty_is(name)

@on("dynasty", "ruler.dynasty")
def ruler_dynasty(val, op, at):
    if isinstance(val, str) and val.startswith("dynasty:"):
        return house(val)
    if not isinstance(val, dict):
        raise Unmapped("dynasty bare")
    def houses(node):  # { dynasty:x ?= this } or { this = dynasty:x }
        out = []
        for key, vals in node.items():
            k = split_key(key)[0]
            if k.startswith("dynasty:"):
                out += house(k)
            elif k == "this" and all(str(v).startswith("dynasty:") for v in vals):
                out += [c for v in vals for c in house(v)]
            elif k in ("OR", "AND"):
                inner = [c for v in vals for c in houses(v)]
                out.append(any_of(inner) if k == "OR" else all_of(inner)[0])
            else:
                raise Unmapped(f"dynasty block {k}")
        return out
    out = houses(val)
    if not out:
        raise Unmapped("dynasty empty")
    return out

@on("ruler")
def _ruler(val, op, at):
    # EU4 evaluates the ruler's attributes in country scope.
    if not isinstance(val, dict):
        raise Unmapped("ruler")
    return all_of(at.block(val))

for _k in ("is_female", "is_subject", "has_heir"):
    HANDLERS[_k] = lambda val, op, at, k=_k: [f"{k} = {scalar(val)}"]

@on("is_regent", "has_regent")
def _regent(val, op, at):
    return [f"has_regency = {scalar(val)}"]

@on("has_ruler")
def _has_ruler(val, op, at):
    return yes_no([], val)


# ---------------- culture, language and religion ----------------
def culture_is(name, what="culture"):
    mapped = eu4_culture(name)
    if not mapped:
        raise Unmapped(f"{what} {name}")
    return [f"primary_culture = {mapped}"]

@on("culture")
def _culture(val, op, at):
    return at.block(val) if isinstance(val, dict) else culture_is(word(val))

@on("has_culture_group")
def _culture_group(val, op, at):
    return [group_expr(word(val))]

@on("any_primary_culture", "any_primary_or_accepted_culture")
def _primary_culture(val, op, at):
    APPROXIMATIONS.append("accepted culture")
    return at.block(val)

@on("court_language", "language")
def _court_language(val, op, at):
    # EU4 has no court language: the primary culture's language.
    APPROXIMATIONS.append("court_language")
    if not isinstance(val, dict):
        return [language_expr(word(val))]
    family = next((word(v) for k, vs in val.items() if "language_family" in k for v in vs), None)
    name = re.sub(r"_language_family$", "", str(family))
    for cand in (name, name + "_language"):
        if cand in W.LANGUAGE_CULTURES:
            return [language_expr(cand)]
    raise Unmapped(f"language_family {family}")

def _cultures(names):
    """EU4 checks for a list of cultures and "group:x" culture groups."""
    return [f"culture_group = {n[6:]}" if n.startswith("group:") else f"primary_culture = {n}"
            for n in names]

@functools.cache
def _eu5_cultures():
    """(EU4 cultures that EU5 has too, language or group -> those that have it)"""
    known, holders = set(), {}
    for name, block in eu5_countries.things("cultures").items():
        if culture := eu4_culture(name):
            known.add(culture)
            for word_ in eu5_countries.languages_of(block) | eu5_countries.names(block, "culture_groups"):
                holders.setdefault(word_, set()).add(culture)
    return known, holders

def _members(name, table):
    """The cultures that a table gives for an EU5 language or group."""
    return {c for n in table.get(name, ()) for c in (cultures_of(n[6:]) if n.startswith("group:") else [n])}

def _speakers(name, table):
    """EU4 cultures of an EU5 language or culture group. EU5's files decide for
    the cultures that both games have. The table adds those that only EU4 has,
    and stands alone for a word that no such culture carries."""
    known, holders = _eu5_cultures()
    kept = _members(name, table) or cultures_of(name)
    if name in holders and name not in W.COURT_LANGUAGES:
        kept = kept - known | holders[name]
    out = []
    for group in sorted(EU4_GROUPS):  # a whole group is one condition
        members = cultures_of(group)
        if members and kept >= members:
            out.append(f"group:{group}")
            kept -= members
    return out + sorted(kept)

def group_expr(name):
    parts = _cultures(_speakers(name, W.GROUP_MAP))
    if not parts:
        raise Unmapped(f"group {name}")
    return any_of(parts)

def language_expr(name):
    parts = _cultures(_speakers(name, W.LANGUAGE_CULTURES))
    if not parts:
        raise Unmapped(f"language {name}")
    return any_of(parts)

@on("religion")
def _religion(val, op, at):
    if isinstance(val, dict):
        return at.block(val)
    if word(val) not in EU4_RELIGIONS:
        raise Unmapped(f"religion {word(val)}")
    return [f"religion = {word(val)}"]

@on("religion.group")
def _religion_group(val, op, at):
    if word(val) not in W.RELIGION_GROUP_MAP:
        raise Unmapped(f"religion.group {word(val)}")
    return [f"religion_group = {W.RELIGION_GROUP_MAP[word(val)]}"]

@on("is_country_religion_pagan")
def _pagan(val, op, at):
    return yes_no(["religion_group = pagan"], val)

@on("gfx_culture_applicable")
def _gfx(val, op, at):
    # The look of a country's culture (most *_gfx words) or religion.
    name = word(val)
    APPROXIMATIONS.append(f"gfx_culture_applicable={name}")
    parts = _cultures(gfx_culture_map().get(name) or [])
    if not parts and name in W.GFX_RELIGION_MAP:
        return [W.GFX_RELIGION_MAP[name]]
    parts = parts or _cultures(W.GFX_FALLBACK_CULTURES.get(name, []))
    if not parts:
        raise Unmapped(f"gfx_culture_applicable={name}")
    return [any_of(parts)]

@on("this")
def _this(val, op, at):
    """{ this = religion:x } and the like, inside a scope block."""
    kind = str(scalar(val)).split(":", 1)[0]
    same = {"religion": "religion", "culture": "culture", "c": "tag", "country_rank": "country_rank"}
    if kind not in same:
        raise Unmapped(f"this {scalar(val)}")
    return HANDLERS[same[kind]](val, op, at)


# ---------------- government, rank and time ----------------
@on("government_type")
def _government(val, op, at):
    if word(val) not in W.GOV_TYPE_MAP:
        raise Unmapped(f"govtype {word(val)}")
    return [W.GOV_TYPE_MAP[word(val)]]

@on("country_rank")
def _rank(val, op, at):
    if word(val) not in W.RANK_MAP:
        raise Unmapped(f"rank {word(val)}")
    out = rank(W.RANK_MAP[word(val)])
    return negate(out) if op == "!=" else out

for _name, _tier in (("county", 0), ("duchy", 1), ("kingdom", 2), ("empire", 3)):
    def _is_rank(val, op, at, tier=_tier):
        return yes_no(rank(tier), val)
    HANDLERS[f"country_rank_is_{_name}"] = _is_rank

@on("has_reform")
def _reform(val, op, at):
    name = word(val)
    if name in EU4_REFORMS:
        return [f"has_reform = {name}"]
    if name in W.REFORM_APPROX:
        APPROXIMATIONS.append(f"reform {name}")
        return [W.REFORM_APPROX[name]]
    if name in W.STARTING_REFORMS:
        holders = [code for code, country in sorted(setup_country_info().items()) if name in country["reforms"]]
        return [any_of([c for code in holders for c in tag_leaves(code)])]
    raise Unmapped(f"reform {name}")

@on("has_variable")
def _variable(val, op, at):
    # EU5's own bookkeeping: never set in EU4, unless it has an equivalent.
    return [W.VARIABLES.get(word(val), NEVER)]

@on("current_age")
def _age(val, op, at):
    name = word(val)
    if name not in W.AGE_EXACT:
        raise Unmapped(f"age {name}")
    if W.AGE_EXACT[name] is None:  # over before 1444
        return [NEVER]
    return [f"current_age = {W.AGE_EXACT[name]}"]

@on("current_date")
def _date(val, op, at):
    year = f"is_year = {str(scalar(val)).split('.')[0]}"
    if op in (">", ">=", "=", None):
        return [year]
    if op == "<":
        return negate([year])
    raise Unmapped(f"date op {op}")

@on("at_war")
def _at_war(val, op, at):
    return [f"is_at_war = {scalar(val)}"]


# ---------------- land ----------------
def province(location):
    """EU4 province of an EU5 location."""
    pid = LOCATION_PROVINCE.get(location)
    if pid is None and location.isdigit():
        pid = int(location)
    if pid is None:
        raise Unmapped(f"location {location}")
    return pid

def place(kind, name):
    """EU4 province-scope check for an EU5 area, region or continent."""
    found = eu4_places(kind, name)
    if not found:
        raise Unmapped(f"{kind} {name}")
    return any_of([f"{k} = {n}" for k, n in found])

def in_place(val):
    """Province-scope conditions of a { region = region:x } block."""
    out = []
    for key, vals in val.items():
        k = split_key(key)[0]
        for v in vals:
            if k in ("OR", "AND", "NOT") and isinstance(v, dict):
                out.append(f"{k} = {{ " + " ".join(in_place(v)) + " }")
            elif k in ("area", "region", "sub_continent", "continent"):
                out.append(place(k, word(v)))
            else:
                raise Unmapped(f"place {k}")
    if not out:
        raise Unmapped("place empty")
    return out

@on("owns")
def _owns(val, op, at):
    kind, _, name = str(scalar(val)).partition(":")
    if kind == "location":
        return [f"owns = {province(name)}"]
    return ["any_owned_province = { " + place(kind, name) + " }"]

@on("any_owned_location", "any_core_location")
def _any_location(val, op, at):
    return ["any_owned_province = { " + " ".join(in_place(val)) + " }"]

@on("own_entire_area")
def _entire_area(val, op, at):
    name = word(val.get("area", [None]) if isinstance(val, dict) else val)
    provs = {p for a in areas_in("area", name) for p in EU4_AREAS[a]}
    if not provs:
        raise Unmapped(f"own_entire_area {name}")
    return all_of([f"owns = {p}" for p in sorted(provs)])

@on("has_core")
def _has_core(val, op, at):
    # EU4 does not accept has_core_on here (error.log): ask the province.
    if not str(scalar(val)).startswith("location:"):
        raise Unmapped(f"has_core {scalar(val)}")
    return [f"any_owned_province = {{ province_id = {province(word(val))} is_core = ROOT }}"]

@on("any_area_with_core")
def _core_areas(val, op, at):
    # { count > N }: EU5 areas are EU4 states.
    count = [(split_key(k)[1], scalar(v)) for k, v in val.items() if split_key(k)[0] == "count"]
    if len(val) != 1 or len(count) != 1 or count[0][0] not in (">", ">="):
        raise Unmapped("any_area_with_core")
    more, n = count[0]
    return [f"num_of_states = {int(n) + (more == '>')}"]

@on("capital")
def _capital(val, op, at):
    if isinstance(val, dict) and not ("location" in val or "province_id" in val):
        return ["capital_scope = { " + " ".join(in_place(val)) + " }"]
    if isinstance(val, dict):
        val = scalar(val.get("location") or val["province_id"])
    return [f"capital = {province(word(val))}"]


# ---------------- EU5 cultures ----------------
def _loc_names(paths, only=None):
    out = {}
    for p in paths:
        for line in open(p, encoding="utf-8-sig", errors="ignore"):
            m = re.match(r'\s*([A-Za-z0-9_]+):\d*\s+"((?:[^"\\]|\\.)*)"', line)
            if m and (only is None or m.group(1) in only):
                out.setdefault(m.group(1), m.group(2))
    return out

@functools.cache
def _eu4_cultures_by_name():
    names = _loc_names(sorted(glob.glob(f"{EU4_GAME}/localisation/*_l_english.yml")), EU4_CULTURES)
    out = {}
    for culture in sorted(names):
        out.setdefault(names[culture].casefold(), culture)
    return out

@functools.cache
def _eu5_names():
    return _loc_names([p for root in (EU5_GAME, EU5_MOD)
                       for p in sorted(glob.glob(f"{root}/main_menu/localization/english/*.yml"))])

def eu4_culture(name):
    """EU5 culture -> EU4 culture: known respelling, same id, or same English
    name (EU5 nogai "Nogai" is EU4 nogaybak "Nogai"). None if there is none."""
    base = name.removesuffix("_culture")
    for cand in (W.CULTURE_ALIASES.get(base), name, base):
        if cand in EU4_CULTURES:
            return cand
    english = _eu5_names().get(base) or _eu5_names().get(name)
    return _eu4_cultures_by_name().get(english.casefold()) if english else None

@functools.cache
def gfx_culture_map():
    """EU5 *_gfx tag -> EU4 cultures, from the tags of EU5's culture files. A
    culture that only EU4 has takes the tags that most of its EU5 group has."""
    out, groups = {}, {}
    for name, block in eu5_countries.things("cultures").items():
        tags = {tag for tag in eu5_countries.names(block, "tags") if tag.endswith("_gfx")}
        for tag in tags:
            out.setdefault(tag, set())
            if culture := eu4_culture(name):
                out[tag].add(culture)
        for group in eu5_countries.names(block, "culture_groups"):
            groups.setdefault(group, []).append(tags)
    known, _ = _eu5_cultures()
    for group, members in groups.items():
        for tag in set().union(*members):
            if 2 * sum(tag in tags for tags in members) > len(members):
                out[tag] |= _members(group, W.GROUP_MAP) - known
    return {tag: sorted(cultures) for tag, cultures in out.items()}
