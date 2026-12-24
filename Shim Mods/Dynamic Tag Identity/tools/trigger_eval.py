"""Does an EU4 condition hold for a country?

The country is a dictionary as eu4_state.history_ctx() makes it; tests change
it to describe other situations. A condition that is not known here is false
and is noted in UNKNOWN; tests/test_engine_rules.py wants none of those.
ASSUMED conditions depend on facts that the history files do not give.
"""
import functools, os

from eu4_data import EU4_AREAS, EU4_CONTINENTS, EU4_REGIONS, HERE
from eu4_state import (COLONIAL_REGIONS, CULTURE_GROUP, REFORM_ATTRIBUTES, RELIGION_GROUP, START, colonies, history_ctx_at, provinces,
                       scalar, subjects_of, text_value)
from parse_eu5 import parse_file

UNKNOWN = []
CONDITIONS = {}
ASSUMED = {"has_idea": "none before 1583, then all the national ones", "has_opinion": "no opinions",
           "is_papal_controller": "nobody", "liberty_desire": "none", "num_of_states": "one for each area"}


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
    is_subject_of_type=_same("subject_type"), junior_union_with=_same("union_senior_tag"),
    government_rank=_at_least("rank"), is_year=_at_least("year", 1444),
    total_development=_at_least("dev"), num_of_states=_at_least("states"),
    liberty_desire=_at_least("liberty_desire"), num_of_cities=_at_least("cities"),
    has_reform=_member("reforms"), have_had_reform=_member("had_reforms"), exists=_member("existing_tags"), was_tag=_member("former_tags"),
    alliance_with=_member("allies"), has_country_flag=_member("country_flags"),
    has_ruler_flag=_member("ruler_flags"), has_country_modifier=_member("modifiers"), has_idea=_member("ideas"),
    is_part_of_hre=_yes_no("in_hre"),
    **{k: _yes_no(k) for k in ("is_at_war", "has_regency", "is_subject", "is_emperor", "is_elector",
                               "is_papal_controller", "is_female", "is_colonial_nation", "is_march",
                               "is_former_colonial_nation")})

def _date(ctx):
    return ctx.get("date", START)

def _tag(name, ctx):
    """`emperor` is whoever leads the HRE, None for nobody."""
    return ctx.get("emperor") if name == "emperor" else name

def _of_scope(field, ctx):
    """The culture or religion of the province in a province scope, else of the country."""
    province = provinces(_date(ctx)).get(ctx["province"]) if "province" in ctx else None
    return getattr(province, field) if province else ctx.get(field)

@condition("always")
def _always(value, tag, ctx):
    return value == "yes"

@condition("tag")
def _is_tag(value, tag, ctx):
    return tag == (ctx.get("root", tag) if value == "ROOT" else value)

@condition("capital")
def _capital(value, tag, ctx):
    return value == str(ctx.get("capital"))

@condition("owns")
def _owns(value, tag, ctx):
    return int(value) in ctx.get("owns", ())

@condition("is_revolutionary_republic_trigger")
def _revolutionary(value, tag, ctx):
    """EU4's scripted trigger; a test can also set the country's field."""
    holds = ctx.get("is_revolutionary_republic_trigger") or not {
        "revolutionary_republic_reform", "junior_revolutionary_republic_reform"}.isdisjoint(ctx.get("reforms", ()))
    return bool(holds) == (value == "yes")

@condition("has_government_attribute")
def _attribute(value, tag, ctx):
    return any(value in REFORM_ATTRIBUTES.get(r, ()) for r in ctx.get("reforms", ()))

def _person(field):
    """has_ruler / has_heir: somebody (yes, no) or the one of that name."""
    def holds(value, tag, ctx):
        who = ctx.get(field)
        return bool(who) == (value == "yes") if value in ("yes", "no") else \
            bool(who) and text_value(who.get("name")) == value
    return holds

CONDITIONS.update(has_ruler=_person("ruler"), has_heir=_person("heir"))

@condition("religion_group")
def _religion_group(value, tag, ctx):
    return RELIGION_GROUP.get(_of_scope("religion", ctx)) == value

@condition("religion")
def _religion(value, tag, ctx):
    return _of_scope("religion", ctx) == value

@condition("culture")
def _culture(value, tag, ctx):
    return _of_scope("culture", ctx) == value

@condition("culture_group")
def _culture_group(value, tag, ctx):
    if "province" in ctx:
        return CULTURE_GROUP.get(_of_scope("culture", ctx)) == value
    return ctx.get("culture_group") == value

@condition("hre_size")
def _hre_size(value, tag, ctx):
    return _tag("emperor", ctx) is not None  # without members it has no emperor

@condition("is_subject_of")
def _subject_of(value, tag, ctx):
    return bool(ctx.get("is_subject")) and ctx.get("subject_of") == _tag(value, ctx) is not None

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
    """CNotTrigger::Evaluate: none of the conditions holds."""
    return not _or(value, tag, ctx)

# ---------------- other countries ----------------
# Another country is read from the history at the same date. A test can
# describe it with overlord_*, subject_tag, subject_owns, subject_country_type.
def _other(other, tag, ctx, **changes):
    world = {k: ctx[k] for k in ("existing_tags", "emperor", "year") if k in ctx}
    return {**history_ctx_at(other, _date(ctx)), **world, "root": ctx.get("root", tag), **changes}

def overlord_of(tag, ctx):
    """(overlord, its state)"""
    overlord = ctx["subject_of"]
    changes = {k[9:]: v for k, v in ctx.items() if k.startswith("overlord_") and k != "overlord_tag"}
    return overlord, _other(overlord, tag, ctx, **changes)

@condition("overlord")
def _overlord(value, tag, ctx):
    return ctx.get("subject_of") is not None and eval_trigger(value, *overlord_of(tag, ctx))

@condition("any_country")
def _any_country(value, tag, ctx):
    """Only the former colonies that a test puts in the world: ctx["former_colonies"]."""
    return any(eval_trigger(value, other, {"root": tag, "is_former_colonial_nation": True, **state})
               for other, state in ctx.get("former_colonies", {}).items())

@condition("any_subject_country")
def _subjects(value, tag, ctx):
    if "subject_tag" in ctx:
        subject = ctx["subject_tag"]
        world = _other(subject, tag, ctx)
        return eval_trigger(value, subject, {**world, "owns": ctx.get("subject_owns", set()),
                                             "subject_type": ctx.get("subject_country_type", world["subject_type"])})
    return any(eval_trigger(value, s, _other(s, tag, ctx)) for s in subjects_of(tag, _date(ctx))
               if s in ctx["existing_tags"] or s in colonies(_date(ctx)))

# ---------------- provinces ----------------
@condition("any_owned_province")
def _owned_province(value, tag, ctx):
    return any(eval_trigger(value, tag, {**ctx, "province": p}) for p in ctx.get("owns", ()))

@condition("is_core")
def _is_core(value, tag, ctx):
    province = provinces(_date(ctx)).get(ctx.get("province"))
    return province is not None and (ctx.get("root", tag) if value == "ROOT" else value) in province.cores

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

@condition("colonial_region")
def _colonial_region(value, tag, ctx):
    return ctx.get("province") in COLONIAL_REGIONS.get(value, ())

@condition("continent")
def _continent(value, tag, ctx):
    return ctx.get("province") in EU4_CONTINENTS.get(value, ())
