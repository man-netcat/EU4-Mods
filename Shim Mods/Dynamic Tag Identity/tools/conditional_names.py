"""Names that a country bears only under a certain culture.

A country normally takes its EU5 name outright (make_eu5_base_names.py). Two
kinds of EU5 name depend on the culture and leave the EU4 name otherwise:
- a dynastic name that contains a culture (Bavaria-Landshut while Bavarian,
  Pomerania-Stettin while Pomeranian);
- the Latin name of a bishopric whose plain name EU5 gives to the city itself
  (Augusta Vindelicorum beside Augsburg), under Latin cultures.
Both are found in the EU5 data; no country is listed.
"""
import functools
from typing import NamedTuple

import eu5_countries
import localisation as L
from eu4_data import EU4_CULTURES, EU4_GROUPS
from eu5_data import eu5_gov_class, setup_country_info
from name_sources import bound_code, entry_code, eu4_names

LATIN_GROUPS = [g for g in ("latin", "french", "italian", "iberian") if g in EU4_GROUPS]


class ConditionalName(NamedTuple):
    key: str        # localisation key of the special name
    name: str
    adjective: str
    condition: str  # EU4 condition under which it is used
    plain: str      # the EU4 name used otherwise
    plain_adjective: str


@functools.cache
def _setup_cultures():
    """EU5 country -> its culture at the start."""
    return {code: c["culture"] for code, c in eu5_countries.setup().items() if c["culture"]}

def _distance(a, b, most):
    """Edit distance, or most + 1 when it is larger."""
    if abs(len(a) - len(b)) > most:
        return most + 1
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]

def _culture_in(name):
    """The EU4 culture that a word of the name is spelled like."""
    for word in map(L.norm_name, L.words(name)):
        if len(word) < 7:
            continue
        for culture in sorted(EU4_CULTURES):
            for spelling in (culture, L.eu4_loc().get(culture, "")):
                spelling = L.norm_name(spelling)
                if len(spelling) >= 5 and _distance(word, spelling, 2) <= 2:
                    return culture
    return None

def _is_bishopric_beside_city(code, plain):
    """A theocracy whose plain name another country of its culture bears."""
    if eu5_gov_class(setup_country_info().get(code, {}).get("includes", [])) != "theocracy":
        return False
    cultures = _setup_cultures()
    return any(c != code and cultures[c] == cultures.get(code)
               and L.norm_name(L.eu5_loc().get(c)) == L.norm_name(plain) for c in cultures)

def _special_name(tag, plain):
    """(EU5 code, name, adjective): an EU5 name of this country that is neither its EU4
    name nor the name of a place."""
    bound, entry = bound_code(tag), entry_code(tag)
    if not bound and not entry:
        return None
    cultures = _setup_cultures()
    for code in dict.fromkeys(filter(None, (bound, entry, tag))):
        if code != bound:
            # The tag's own code may be another country in EU5 (KAZ is Kazakh,
            # BAD is Baudh): it counts only when EU5-1444 has it and it shares the
            # bound country's culture.
            if code != entry and cultures.get(code) != cultures.get(bound):
                continue
            if code not in L.mod_loc() and code not in setup_country_info():
                continue
        # EU5-1444 calls the bishopric of Augsburg after its city; EU5's own
        # name for it (Augusta Vindelicorum) still counts.
        for loc in (L.eu5_loc(), L.eu5_loc_vanilla()):
            for key in (code, code.split("_")[0]):
                name = loc.get(key)
                if name and L.norm_name(name) != L.norm_name(plain) and \
                        L.norm_name(name) not in L.eu5_place_names():
                    return key, name, loc.get(key + "_ADJ")
    return None

def _plain_adjective(tag, code, plain):
    """EU5's adjective when EU5 has the plain name too (Augsburger), else EU4's."""
    same = L.norm_name(L.eu5_loc().get(code)) == L.norm_name(plain)
    return (same and L.eu5_loc().get(code + "_ADJ")) or L.eu4_loc().get(tag + "_ADJ") or plain

@functools.cache
def conditional_names():
    """EU4 tag -> ConditionalName."""
    out = {}
    for tag in eu4_names():
        plain = L.eu4_loc().get(tag, "")
        if L.norm_name(plain) not in L.eu5_place_names():
            continue
        found = _special_name(tag, plain)
        if not found:
            continue
        code, name, adjective = found
        culture = _culture_in(name)
        if culture:
            condition = f"primary_culture = {culture}"
        elif _is_bishopric_beside_city(code, plain):
            condition = "OR = { " + " ".join(f"culture_group = {g}" for g in LATIN_GROUPS) + " }"
        else:
            continue
        out[tag] = ConditionalName(f"{tag}_{culture or 'ancient'}", name, adjective or plain, condition,
                                   plain, _plain_adjective(tag, code, plain))
    return out
