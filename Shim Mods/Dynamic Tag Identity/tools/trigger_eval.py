"""Does an EU4 condition hold for a country?

The country is a dictionary as eu4_state.history_ctx() makes it; tests change
it to describe other situations. A condition that is not known here is false
and is noted in UNKNOWN.
"""
import functools, os

from eu4_data import EU4_AREAS, EU4_CONTINENTS, EU4_REGIONS, HERE
from eu4_state import RELIGION_GROUP, SUBJECT_OF, SUBJECT_TYPE, scalar
from parse_eu5 import parse_file

UNKNOWN = []
CONDITIONS = {}


@functools.cache
def shared_triggers():
    """The mod's own scripted triggers."""
    path = os.path.join(HERE, "common", "scripted_triggers", "dti_triggers.txt")
    return {k: v[0] for k, v in parse_file(path).items()} if os.path.exists(path) else {}

def eval_trigger(node, tag, ctx):
    """All conditions of the block hold."""
    return all(_holds(key, value, tag, ctx) for key, values in (node or {}).items() for value in values)

def _holds(key, value, tag, ctx):
    if isinstance(value, str):
        value = value.strip('"')
    if key in CONDITIONS:
        return CONDITIONS[key](value, tag, ctx)
    if key in shared_triggers():
        body = shared_triggers()[key]
        if isinstance(value, dict):  # { tag = ARA province = 213 }
            return eval_trigger(_with_arguments(body, {f"${k}$": scalar(v) for k, v in value.items()}), tag, ctx)
        return eval_trigger(body, tag, ctx) == (value != "no")
    UNKNOWN.append(key)
    return False

def _with_arguments(node, args):
    if isinstance(node, dict):
        return {k: [_with_arguments(v, args) for v in vals] for k, vals in node.items()}
    return args.get(node, node) if isinstance(node, str) else node

def condition(*keys):
    def register(fn):
        CONDITIONS.update(dict.fromkeys(keys, fn))
        return fn
    return register

# ---------------- plain facts ----------------
def _same(field):
    return lambda value, tag, ctx: ctx.get(field) == value

def _at_least(field, default=0):
    return lambda value, tag, ctx: ctx.get(field, default) >= int(value)

def _yes_no(field):
    return lambda value, tag, ctx: bool(ctx.get(field)) == (value == "yes")

def _member(field):
    return lambda value, tag, ctx: _tag(value, ctx) in ctx.get(field, ())

CONDITIONS.update(
    government=_same("gov"), dynasty=_same("dynasty"), primary_culture=_same("culture"),
    religion=_same("religion"), culture_group=_same("culture_group"),
    is_subject_of_type=_same("subject_type"), junior_union_with=_same("union_senior_tag"),
    government_rank=_at_least("rank"), is_year=_at_least("year", 1444),
    total_development=_at_least("dev"), num_of_states=_at_least("states"),
    has_reform=_member("reforms"), exists=_member("existing_tags"), was_tag=_member("former_tags"),
    alliance_with=_member("allies"), has_country_flag=_member("country_flags"),
    is_part_of_hre=_yes_no("in_hre"),
    **{k: _yes_no(k) for k in ("is_at_war", "has_regency", "is_subject", "is_emperor", "is_elector",
                               "is_papal_controller", "is_female", "is_colonial_nation",
                               "is_revolutionary_republic_trigger", "is_march")})

def _tag(name, ctx):
    """`emperor` is whoever leads the HRE; ctx["emperor"] = None: nobody."""
    return ctx.get("emperor", "HAB") if name == "emperor" else name

@condition("always")
def _always(value, tag, ctx):
    return value == "yes"

@condition("tag")
def _is_tag(value, tag, ctx):
    return value == tag

@condition("capital")
def _capital(value, tag, ctx):
    return value == str(ctx.get("capital"))

@condition("owns")
def _owns(value, tag, ctx):
    return int(value) in ctx.get("owns", ())

@condition("religion_group")
def _religion_group(value, tag, ctx):
    return RELIGION_GROUP.get(ctx["religion"]) == value

@condition("hre_size")
def _hre_size(value, tag, ctx):
    return _tag("emperor", ctx) is not None  # without members it has no emperor

@condition("is_subject_of")
def _subject_of(value, tag, ctx):
    return bool(ctx.get("is_subject")) and ctx.get("subject_of", SUBJECT_OF.get(tag)) == _tag(value, ctx)

@condition("has_opinion")
def _opinion(value, tag, ctx):
    who = _tag(scalar(value["who"]), ctx)
    return ctx.get("opinions", {}).get(who, 0) >= int(scalar(value["value"]))

# ---------------- logic ----------------
@condition("AND")
def _and(value, tag, ctx):
    return eval_trigger(value, tag, ctx)

@condition("OR")
def _or(value, tag, ctx):
    return any(_holds(k, v, tag, ctx) for k, vals in value.items() for v in vals)

@condition("NOT")
def _not(value, tag, ctx):
    return not eval_trigger(value, tag, ctx)

# ---------------- other countries ----------------
@condition("overlord")
def _overlord(value, tag, ctx):
    return eval_trigger(value, ctx.get("subject_of", SUBJECT_OF.get(tag)),
                        {**ctx, "dynasty": ctx.get("overlord_dynasty")})

@condition("any_subject_country")
def _subjects(value, tag, ctx):
    subject = ctx.get("subject_tag")
    kind = ctx.get("subject_country_type", SUBJECT_TYPE.get(subject))
    return subject is not None and eval_trigger(
        value, subject, {**ctx, "owns": ctx.get("subject_owns", set()), "subject_type": kind})

# ---------------- provinces ----------------
@condition("any_owned_province")
def _owned_province(value, tag, ctx):
    return any(eval_trigger(value, tag, {**ctx, "province": p}) for p in ctx.get("owns", ()))

@condition("capital_scope")
def _capital_scope(value, tag, ctx):
    return eval_trigger(value, tag, {**ctx, "province": ctx.get("capital")})

@condition("province_id")
def _province_id(value, tag, ctx):
    return ctx.get("province") == int(value)

@condition("area")
def _area(value, tag, ctx):
    return ctx.get("province") in EU4_AREAS.get(value, ())

@condition("region")
def _region(value, tag, ctx):
    return any(ctx.get("province") in EU4_AREAS.get(a, ()) for a in EU4_REGIONS.get(value, ()))

@condition("continent")
def _continent(value, tag, ctx):
    return ctx.get("province") in EU4_CONTINENTS.get(value, ())
