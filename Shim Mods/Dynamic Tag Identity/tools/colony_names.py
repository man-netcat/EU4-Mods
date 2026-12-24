"""Names of colonial nations that broke away (entry former_colony).

EU4 keeps a colony's name after independence ("New Spain"). Here it takes the name
that the country of that place had in history, if its people could have chosen it:
- a name from the land or its natives (Mexico, Peru, Cuba): any former colony, but
  only one per region. The historical colonists' country goes first.
- a name that the colonists made up (Colombia, Louisiana): only for their culture.
Without a text that holds the old name stays, also while the real country exists.
"""
from name_entries import Pick

ENTRY = "former_colony"
FORMER = "is_former_colonial_nation = yes"

# Before all other titles: a colony's government is a republic, and EU5 has titles for
# the republics of many cultures.
COLONY = Pick("country_rank_colony", "is_colonial_nation = yes")

# Texts that neither game has: key -> (name, adjective)
TEXTS = {
    "former_colony_central_america": ("Central America", "Central American"),
    "former_colony_santo_domingo": ("Santo Domingo", "Dominican"),
    "former_colony_new_zealand": ("New Zealand", "New Zealand"),
}

# The EU4 country that a name belongs to, where its key is not the tag. Yucatan and
# Santo Domingo have none.
COUNTRY = {
    "COLONIAL_MEXICO_Texas": "TEX",
    "COLONIAL_MEXICO_Yucatan": None,
    "former_colony_central_america": "CAM",
    "former_colony_santo_domingo": None,
    "former_colony_new_zealand": "NZL",
}

def _region(name):
    return f"colonial_region = colonial_{name}"

def _areas(*names):
    return " ".join(f"area = {name}_area" for name in names)

IBERIAN, BRITISH, FRENCH = (f"culture_group = {group}" for group in ("iberian", "british", "french"))
RUSSIAN = "OR = { primary_culture = russian primary_culture = russian_new }"
BRITISH_OR_FRENCH = f"OR = {{ {BRITISH} {FRENCH} }}"

# (name, where its capital lies, the historical colonists, can others have it?)
# Small places go before the region around them.
RULES = (
    ("CHL", _areas("northern_chile", "central_chile", "southern_chile"), IBERIAN, True),
    ("PRG", _areas("paraguay"), IBERIAN, True),
    ("LAP", _region("la_plata"), IBERIAN, False),
    ("COLONIAL_MEXICO_Texas", _areas("texas", "coastal_prarie", "texas_plains"), BRITISH, False),
    ("COLONIAL_MEXICO_Yucatan", _areas("yucatan", "east_yucatan", "campeche"), IBERIAN, True),
    ("former_colony_central_america",
     _areas("guatemala", "guatemala_lowlands", "chiapas", "honduras", "nicaragua", "costa_rica"), IBERIAN, False),
    ("MEX", _region("mexico"), IBERIAN, True),
    ("VNZ", _areas("venezuela", "maracaibo", "central_llanos", "coquivacoa"), IBERIAN, False),
    ("COL", _region("colombia"), IBERIAN, False),
    ("PEU", _region("peru"), IBERIAN, True),
    ("BRZ", _region("brazil"), IBERIAN, True),
    ("CUB", _areas("cuba", "east_cuba"), IBERIAN, True),
    ("former_colony_santo_domingo", _areas("hispaniola"), IBERIAN, False),
    ("HAT", _areas("hispaniola"), FRENCH, False),
    ("CAN", _region("canada"), BRITISH_OR_FRENCH, False),
    ("FLO", _areas("florida", "north_florida", "west_florida"), IBERIAN, False),
    ("USA", _region("eastern_america"), BRITISH, False),
    ("LOU", _region("louisiana"), FRENCH, False),
    ("CAL", _region("california"), IBERIAN, False),
    ("ALA", _region("alaska"), RUSSIAN, False),
    ("former_colony_new_zealand",
     _areas("te_waipounamu", "te_ika_a_maui_hauauru", "te_ika_a_maui_waho"), BRITISH, False),
    ("AUS", _region("australia"), BRITISH, False),
)

def _capital(where):
    return "capital_scope = { " + (f"OR = {{ {where} }}" if where.count("=") > 1 else where) + " }"

def picks():
    out = []
    for key, where, colonists, others in RULES:
        here = "\n".join((FORMER, _capital(where)))
        if country := COUNTRY.get(key, key):
            here += f"\nNOT = {{ exists = {country} }}"
        out.append(Pick(key, f"{here}\n{colonists}"))
        if others:
            alone = f"any_country = {{ NOT = {{ tag = ROOT }} num_of_cities = 1 {FORMER} {_capital(where)} }}"
            out.append(Pick(key, f"{here}\nNOT = {{ {alone} }}"))
    return out

def united_states():
    """"United States of America" for a republic by that name."""
    condition = next(p.condition for p in picks() if p.key == "USA")
    return Pick("rank_kingdom_united_states", f"government = republic\n{condition}")

def texts():
    return {key + ending: text for key, both in TEXTS.items() for ending, text in zip(("", "_ADJ"), both)}
