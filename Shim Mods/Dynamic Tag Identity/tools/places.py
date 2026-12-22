"""EU5 areas, regions and continents on the EU4 map.

An EU5 place that EU4 also has by name is that place. Any other is the EU4
areas that lie mostly inside it, found through the location -> province map.
"""
import collections, functools

from eu4_data import EU4_AREAS, EU4_CONTINENTS, EU4_REGIONS, LOCATION_PROVINCE
from eu5_data import EU5_GAME, EU5_MOD
from parse_eu5 import parse_file

# EU5's map tree: continent > sub-continent > region > area > province > location.
LEVELS = ("continent", "sub_continent", "region", "area")
# EU4's America is two continents.
CONTINENTS = {"america": ("north_america", "south_america")}


@functools.cache
def _location_places():
    """location -> (continent, sub-continent, region, area)"""
    out = {}
    def walk(node, path):
        for name, vals in node.items():
            for v in vals:
                if isinstance(v, dict):
                    walk(v, path + [name])
                else:
                    out[name] = tuple(path[:len(LEVELS)])
    for root in (EU5_GAME, EU5_MOD):
        try:
            walk(parse_file(f"{root}/in_game/map_data/definitions.txt"), [])
        except FileNotFoundError:  # the mod keeps vanilla's map
            pass
    return out

@functools.cache
def _province_place(level):
    """EU4 province -> the EU5 place holding most of its locations."""
    votes = collections.defaultdict(collections.Counter)
    for loc, path in _location_places().items():
        if loc in LOCATION_PROVINCE and len(path) > level:
            votes[LOCATION_PROVINCE[loc]][path[level]] += 1
    return {p: max(sorted(c), key=c.get) for p, c in votes.items()}

@functools.cache
def areas_in(kind, name):
    """EU4 areas with most of their (mapped) provinces in an EU5 place."""
    place_of = _province_place(LEVELS.index(kind))
    out = []
    for area, provinces in EU4_AREAS.items():
        known = [place_of[p] for p in provinces if p in place_of]
        if known and known.count(name) * 2 > len(known):
            out.append(area)
    return sorted(out)

def eu4_places(kind, name):
    """[(EU4 trigger, name), ...]: an OR of EU4 places covering the EU5 one."""
    if kind == "continent":
        names = CONTINENTS.get(name, (name,))
        return [("continent", n) for n in names if n in EU4_CONTINENTS]
    for word, known in {"area": [("area", EU4_AREAS)],
                        "region": [("region", EU4_REGIONS)],
                        "sub_continent": [("continent", EU4_CONTINENTS)]}[kind]:
        for cand in (name, f"{name}_{word}"):
            if known.get(cand):
                return [(word, cand)]
    if kind == "sub_continent":  # too coarse for areas: its whole continent
        parent = next((p[0] for p in _location_places().values() if p[1:2] == (name,)), None)
        return eu4_places("continent", parent) if parent else []
    areas = set(areas_in(kind, name))
    out = []
    for region, members in EU4_REGIONS.items():  # whole regions first
        members = {a for a in members if EU4_AREAS.get(a)}
        if members and members <= areas:
            out.append(("region", region))
            areas -= members
    return sorted(out) + [("area", a) for a in sorted(areas)]
