"""EU5's countries at the start, and EU5's own triggers read for one of them.

The flag templates choose their charges by such triggers (coa_def_*). Here they
are evaluated in EU5's terms, not translated: the country has its EU5 culture,
religion and government.
"""
import functools, glob, re

from eu5_data import EU5_GAME, EU5_MOD, SCRIPTED, eu5_gov_class, setup_country_info
from parse_eu5 import blocks, parse_file, read

RANKS = ("rank_county", "rank_duchy", "rank_kingdom", "rank_empire")
FIRST_AGE = "age_2_renaissance"  # of the start in 1444


def _scripts(folder):
    return [path for root in (EU5_GAME, EU5_MOD) for path in sorted(glob.glob(f"{root}/in_game/{folder}/*.txt"))]

@functools.cache
def setup():
    """code -> {"culture", "religion"}"""
    out = {}
    for path in _scripts("setup/countries"):
        for code, body in blocks(read(path), "[A-Z][A-Z0-9]{2}"):
            out[code] = {key: m[1] if (m := re.search(rf"\b{key}_definition\s*=\s*(\w+)", body)) else None
                         for key in ("culture", "religion")}
    return out

@functools.cache
def things(folder):
    """culture or religion -> its block"""
    return {name.split(":")[-1]: block for path in _scripts(f"common/{folder}")
            for name, found in parse_file(path).items() for block in found if isinstance(block, dict)}

def names(block, key):
    """The words of tags = { a b }."""
    return {word for part in block.get(key, ()) if isinstance(part, dict) for word in part}

@functools.cache
def facts(code):
    """EU5 trigger -> the values it holds for at the start."""
    country, start = setup()[code], setup_country_info().get(code, {})
    culture = things("cultures").get(country["culture"], {})
    religion = things("religions").get(country["religion"], {})
    language = {str(x) for x in culture.get("language", ())}
    faith = {str(x) for x in religion.get("group", ())}
    return {
        "scope_type": {"country"},
        "culture": {country["culture"]},
        "has_culture_group": names(culture, "culture_groups"),
        "culture.language": languages_of(culture),
        "culture.dialect": language,
        "gfx_culture_applicable": names(culture, "tags") | names(religion, "tags"),
        "religion": {country["religion"]},
        "religion.group": faith,
        "is_country_religion_pagan": {"yes" if any(g.startswith("folk") for g in faith) else "no"},
        "government_type": {eu5_gov_class(start.get("includes", [])) or "monarchy"},
        "country_rank": {RANKS[start.get("rank", 0)]},
        "current_age": {FIRST_AGE},
        "exists": {"culture", "religion"},
    }

@functools.cache
def _languages():
    """dialect -> its language"""
    return {dialect: language for path in _scripts("common/languages") for language, found in parse_file(path).items()
            for block in found if isinstance(block, dict)
            for part in block.get("dialects", ()) if isinstance(part, dict) for dialect in part}

def languages_of(culture):
    """The dialect of an EU5 culture and the language it belongs to."""
    dialects = {str(x) for x in culture.get("language", ())}
    return dialects | {_languages()[d] for d in dialects if d in _languages()}

def holds(code, trigger, any_of=False):
    """Whether an EU5 trigger holds for the country. What the start does not
    decide (rebels, overlords, colonies, wars) does not hold."""
    results = (_holds(code, key.split("@OP@")[0], key.partition("@OP@")[2], value)
               for key, values in trigger.items() for value in values)
    return any(results) if any_of else all(results)

def _holds(code, key, op, value):
    if key.lower() in ("or", "and", "not", "nor"):
        found = holds(code, value, any_of=key.lower() in ("or", "nor"))
        return not found if key.lower() in ("not", "nor") else found
    if key == "scope:actor" or key == "culture" and isinstance(value, dict):
        return holds(code, value)
    if key in SCRIPTED:
        return all(holds(code, body) for body in SCRIPTED[key]) == (value != "no")
    held = str(value).split(":")[-1] in facts(code).get(key, ())
    return not held if op == "!=" else held
