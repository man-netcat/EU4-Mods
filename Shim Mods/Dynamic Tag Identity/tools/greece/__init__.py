"""Athens, Epirus and Naxos: more flags, and the name of Mount Athos. Only EU4 has them.

EU5 gives Athens one flag, the arms of the Acciaioli who ruled it in 1444, and Epirus
those of the Tocco and of the Doukas. Naxos has those of the Sanudo there, whom the
Crispo overthrew in 1383. A country that none of FLAGS fits keeps these.
The arms are in arms.txt, with a note on what is historical, their emblems in
colored_emblems. port_eu5_flags.py and port_eu5_names.py put it all in the mod.
"""
import os

ARMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arms.txt")

GREEK = "primary_culture = greek"
ORTHODOX = "government = theocracy\nreligion = orthodox"

BYZANTINE = f'{GREEK}\nOR = {{ dynasty = "Palaiologos" overlord = {{ tag = BYZ }} }}'
OTTOMAN = f"{GREEK}\noverlord = {{ tag = TUR }}"
NOT_TOCCO = 'NOT = { dynasty = "Tocco" }'  # their own arms have the eagle already

# tag: [(arms, condition)], before the flags that the country has otherwise
FLAGS = {
    "ATH": (
        ("ATH_athos", ORTHODOX),
        ("ATH_republic", f"{GREEK}\ngovernment = republic"),
        ("ATH_byzantine", BYZANTINE),
        ("ATH_ottoman", OTTOMAN),
        ("ATH_greek", GREEK),
        ("ATH_catalan", "OR = { overlord = { tag = ARA } primary_culture = catalan primary_culture = aragonese }")),
    "EPI": (
        ("EPI_komnenos", 'government = monarchy\ndynasty = "Komnenos"'),
        ("EPI_angelos", 'government = monarchy\ndynasty = "Angelos"'),
        ("EPI_byzantine", f"{BYZANTINE}\n{NOT_TOCCO}"),
        ("EPI_ottoman", f"{OTTOMAN}\n{NOT_TOCCO}")),
    "NAX": (
        ("NAX_venetian", 'government = monarchy\ndynasty = "Crispo"\noverlord = { tag = VEN }'),
        ("NAX_crispo", 'government = monarchy\ndynasty = "Crispo"')),
}

# The monks' own state: the mountain lies in EU4's province of Macedonia.
MACEDONIA = 148
MOUNT_ATHOS = f"tag = ATH\n{ORTHODOX}\nhas_reform = monastic_order_reform\nowns = {MACEDONIA}"
NAME, TITLE = "ATH_mount_athos", "rank_monastic_state"
TEXTS = {NAME: "Mount Athos", NAME + "_ADJ": "Athonite", TITLE: "Monastic State"}


def arms():
    with open(ARMS, encoding="utf-8") as f:
        return f.read()
