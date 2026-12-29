"""More flags for Anjou and Provence. Only EU4 has them.

EU5 gives Anjou the lilies with a red label, beside those with a red border
under the Valois, and Provence one lily under a label. King Rene rules both in
1444, so both show his arms. A country that none of FLAGS fits keeps these. The arms are in
arms.txt, with a note on who bore them. port_eu5_flags.py puts them in the mod.
"""
import os

from eu5_vocabulary import SCRIPTED_TEXT, TWO_VALOIS_TEXT

ARMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arms.txt")
NAPLES, JERUSALEM, LORRAINE = 121, 379, 189
ARAGON = SCRIPTED_TEXT["coa_def_aragon_dynasty_trigger"]


def holds(province):
    return f"OR = {{ owns = {province} any_subject_country = {{ owns = {province} }} }}"

ENGLAND = "overlord = { tag = ENG } overlord = { tag = GBR }"
# The game keeps both the plain and the full name of a ruler
RENE = TWO_VALOIS_TEXT + "\nOR = { " + " ".join(f'has_ruler = "{n}"' for n in ("Rene", "Rene I", "René", "René I")) + " }"
WITH_NAPLES = f"{TWO_VALOIS_TEXT}\n{holds(NAPLES)}"

# tag: [(arms, condition)], before the flags that the country has otherwise
FLAGS = {
    "ANJ": (
        ("ANJ_plantagenet", f'OR = {{ {ENGLAND} dynasty = "Plantagenet" dynasty = "Lancaster" dynasty = "York" }}'),
        ("ANJ_aragon", f"OR = {{ overlord = {{ tag = ARA }} {ARAGON} }}"),
        ("ANJ_bourbon", 'dynasty = "de Bourbon"'),
        ("ANJ_rene", RENE),
        ("ANJ_naples", WITH_NAPLES),
        ("ANJ_jerusalem", holds(JERUSALEM))),
    "PRO": (
        ("PRO_england", f"NOT = {{ government = republic }}\nOR = {{ {ENGLAND} }}"),
        ("PRO_lorraine", 'OR = { dynasty = "de Lorraine" dynasty = "de Vaudémont" }'),
        ("ANJ_rene", f"{RENE}\n{holds(LORRAINE)}"),
        ("PRO_rene", RENE),
        ("ANJ_naples", WITH_NAPLES)),
}


def arms():
    with open(ARMS, encoding="utf-8") as f:
        return f.read()
