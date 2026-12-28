"""Naming rules that are not in EU5's files, and why each exists.

EU5 has no rule for what only EU4 has (the Shan "Mong", stateless societies,
the HRE emperor's automatic empire rank), and some EU5 rules hold only because
of an EU5 mechanic. Conditions here are EU4 conditions. Countries are listed
only when the rule is about that one country; every other rule finds its
countries in the game files.
"""
import functools, glob, os, re

import greece
import localisation as L
import simulator as sim
from eu4_data import EU4_GAME
from eu4_state import RELIGION_GROUP
from name_entries import Pick, parsed
from name_sources import bound_code, conditions, entry_code, eu4_names
from trigger_translator import rank, translate_trigger

HERE = os.path.dirname(os.path.abspath(__file__))
C = "country_name_construction"
TIERS = ("county", "duchy", "kingdom", "empire")
JAPANESE = translate_trigger({"culture": [{"has_culture_group": ["culture_group:japanese_group"]}]})[0]
ELECTED_EMPEROR = "has_reform = monarchy_mechanic\nis_emperor = yes\nis_part_of_hre = yes"

# ---------------- conditions ----------------
def any_of(conds):
    conds = list(conds)
    return conds[0] if len(conds) == 1 else "OR = { " + " ".join(conds) + " }"

def any_tag(tags):
    return any_of(f"tag = {t}" for t in tags)

def exact_rank(tier):
    return "\n".join(rank(tier))

def _lines(*conds):
    return "\n".join(conds)

# EU4's own condition for the title Eyalet, for both kinds of eyalet
EYALET = any_of([f"is_subject_of_type = {t}" for t in ("eyalet", "core_eyalet")]
                + [f"has_reform = {r}" for r in ("eyalet_government", "barbary_eyalet_government")])
EYALET_TITLE = Pick("rank_eyalet", EYALET)

def _game_eyalet_names():
    """The names that EU4 gives (eyalet_dynamic_name_change_effect): {"TUN": "Tunus"}."""
    out = {}
    for path in glob.glob(f"{EU4_GAME}/common/scripted_effects/*.txt"):
        with open(path, encoding="latin-1") as f:
            for tag, key in re.findall(r"tag = (\w+) \} eyalet_name_effect = \{ tag = (\w+)", f.read()):
                out[tag] = L.eu4_loc()[key].removeprefix("Eyalet-i ")
    del out["SAV"]  # the game says Yemen by mistake
    return out

def eyalet_names():
    """{tag: its name as an eyalet}: EU4's, then those of eyalet_names.tsv"""
    with open(os.path.join(HERE, "eyalet_names.tsv"), encoding="utf-8") as f:
        own = dict(line.rstrip("\n").split("\t") for line in f if line.strip() and line[0] != "#")
    return {**_game_eyalet_names(), **own}

# ---------------- texts ----------------
def templates():
    """Name templates and words that EU5 does not have."""
    word = lambda key, default: L.eu5_loc().get(key, default)
    return {
        f"{C}_name_tribe": "$NAME$ Tribe",
        f"{C}_domain_of_the": "$RANK$ of the $NAME$",
        f"{C}_state_of_name": "State of $NAME$",
        f"{C}_name_state": f"$NAME$ {word('country_rank_state', 'State')}",
        f"{C}_people": f"$NAME$ {word('country_rank_people', 'People')}",
        f"{C}_name_rank": "$NAME$ $RANK$",
        f"{C}_tre_empire": f"$ADJ$ {word('rank_empire', 'Empire')}",
        f"{C}_ashikaga_shogunate": f"Ashikaga {word('rank_japanese_shogunate', 'Shogunate')}",
        f"{C}_hsa_league": "Hanseatic League",
        f"{C}_eyalet": "$RANK$-i $NAME$",
        f"{C}_eyalet_map": "$NAME$",
        "rank_eyalet": "Eyalet",
        "rank_peasant_republic_prefix": "Peasant",
        # EU4 calls the Shan confederation "Shan", EU5 the people.
        "SST": "Shan States",
        "DGL_THE": "$common_string_prefix_article$",
    }

# The user's choice of word: Dauphinate of Viennois.
TEXT_OVERRIDES = {"rank_duchy_dauphiny": "Dauphinate"}

# ---------------- extra conditions on EU5 picks ----------------
EXTRA_CONDITIONS = {
    # The Gurkani name belongs to the Timurids; EU5 asks for the leader of an
    # organisation that only they can lead.
    "gurkani_unified": 'dynasty = "Timurid"',
    # EU5 names the Papal States plainly, so it needs no title for them.
    "rank_kingdom_bishopric": "NOT = { tag = PAP }",
    # The Sublime State is a kingdom in EU5; as an empire it is Ottoman.
    "rank_sublime_state": "NOT = { government_rank = 3 }",
    # The emperor's Japan has the shogunate reform in EU4 but is no shogunate.
    "rank_japanese_shogunate": "NOT = { tag = JAP }",
}
# A prefix that names a government needs that government: EU5's Phagmodrupa is
# a theocracy, EU4's a tribal kingdom.
GOVERNMENT_PREFIXES = {"Theocratic": "has_reform = theocracy_mechanic"}

# ---------------- countries at the start ----------------
@functools.cache
def start(tag):
    return sim.history_ctx(tag)

def start_title(tag):
    """The key of EU4's own title at the start."""
    return sim.eu4_govname_key(tag, dict(start(tag)))

@functools.cache
def archbishoprics():
    """Sees that are titled archbishopric already as a duchy, as in EU5. An
    imperial prince cannot be more than a duchy, so the rank cannot tell
    Salzburg from Augsburg (defines: HRE_MAX_RANK = 1, electors 2)."""
    return [t for t in eu4_names() if start(t)["gov"] == "theocracy" and t != "PAP"
            and sim.SETUP_RANKS.get(t, 0) >= 1 and RELIGION_GROUP.get(start(t)["religion"]) == "christian"
            and "monastic_order_reform" not in start(t)["reforms"]]

def county_republics():
    """City republics that are counties in EU5 but duchies in EU4."""
    return [t for t in eu4_names() if sim.SETUP_RANKS.get(t) == 0 and start_title(t) == "REPUBLIC"]

def named_as_order():
    """Knightly orders whose EU4 name already says so (Teutonic Order)."""
    return [t for t in eu4_names() if start(t)["gov"] == "theocracy"
            and "monastic_order_reform" in start(t)["reforms"]]

def shan_and_tai():
    """(plain, titled) states. A plain name holds the word for state itself
    (Mong Pai, Muang Phuan); the others are the State of Hsenwi."""
    plain, titled = [], []
    for tag, name in eu4_names().items():
        name = L.norm_name(L.base_names().get(tag, name))
        if start_title(tag) == "MONG":
            (titled if not name.startswith("mong") and bound_code(tag) == tag else plain).append(tag)
        elif name.startswith("muang"):
            plain.append(tag)
    return plain, titled

def suffix_states():
    """Shan states styled "Hsenwi State" instead of "State of Hsenwi"."""
    with open(os.path.join(HERE, "state_suffix_tags.txt")) as f:
        return set(f.read().split())


# ---------------- construction: how name and title are joined ----------------
def construction_picks(eu5_flavour):
    """Picks that come before EU5's own construction texts."""
    plain, titled = shan_and_tai()
    suffix = [t for t in titled if t in suffix_states()]
    infix = [t for t in titled if t not in suffix]
    of_name = f"{C}_prefix_rank_of_name"
    picks = [
        Pick(f"{C}_name_tribe", "government = native"),
        Pick(f"{C}_eyalet", EYALET),
        Pick(of_name, greece.MOUNT_ATHOS),
        # EU4 makes the elected emperor an empire at once. Below 1000
        # development the title follows the development (see EMPEROR_TITLES).
        Pick(of_name, _lines(ELECTED_EMPEROR, "NOT = { total_development = 1000 }")),
        Pick(f"{C}_name", _lines(any_tag(named_as_order()), "government = theocracy",
                                 "has_reform = monastic_order_reform")),
        Pick(of_name, _lines(any_tag(county_republics()), "government = republic", exact_rank(1))),
        Pick(f"{C}_domain_of_the", _lines(JAPANESE, "has_reform = daimyo")),
        Pick(f"{C}_name_state", any_tag(suffix)),
        Pick(f"{C}_state_of_name", any_tag(infix)),
        Pick(f"{C}_people", "has_reform = stateless_society"),
        Pick(f"{C}_name", any_tag(plain)),
        # A bishopric raised to empire rank is a kingdom's in EU5 (bishopric_titles).
        Pick(of_name, _lines("government_rank = 3", BISHOPRIC, f"NOT = {{ {_orthodox_ladder()[1]} }}")),
        *_horde_picks(eu5_flavour),
        Pick(f"{C}_tre_empire", "tag = TRE"),
        Pick(f"{C}_ashikaga_shogunate",
             'dynasty = "Ashikaga"\nhas_reform = shogunate\nNOT = { tag = JAP }'),
        Pick(of_name, "tag = JAP\ngovernment_rank = 3"),
        Pick(f"{C}_name_rank", _lines("has_reform = shogunate", JAPANESE, "NOT = { tag = JAP }")),
        Pick(f"{C}_hsa_league", "tag = HSA\ngovernment = republic"),
        Pick(f"{C}_name", any_tag(_names_with_a_title())),
        Pick(of_name, "tag = HAB\nhas_reform = austrian_archduchy_reform"),
    ]
    return picks

def with_republics(picks):
    """EU5 puts the adjective before the title of every empire. A republic keeps
    its name there: Most Serene Republic of Venice, not Venetian Most Serene
    Republic (the user's choice). SPQR Res Publica and Synthetic Machine
    Intelligence are whole names already."""
    at = next(i for i, p in enumerate(picks) if p.key == f"{C}_prefix_adjective_rank"
              and "government_rank = 3" in p.condition)
    return [*picks[:at], Pick(f"{C}_prefix_rank_of_name", _lines(
        "government = republic", exact_rank(3), "NOT = { OR = { tag = ROM tag = SYN } }")), *picks[at:]]

def _horde_picks(eu5_flavour):
    """EU5's culture-specific horde words (Nogai Yurt) as name templates."""
    out = []
    for text in eu5_flavour:
        if text.key.startswith("horde_") and any(k == "culture" for k, _ in conditions(text.trigger)):
            condition, why = translate_trigger(text.trigger)
            if not why:
                out.append(Pick(f"{C}_{text.key}", condition))
    return out

def horde_templates(picks):
    """The localisation of those templates: name, then EU5's word."""
    prefix = f"{C}_horde_"
    return {p.key: f"$NAME$ {L.eu5_loc()[p.key[len(C) + 1:]]}" for p in picks if p.key.startswith(prefix)}

@functools.cache
def _title_nouns():
    """The nouns EU5 uses as titles: kingdom, empire, league ..."""
    out = set()
    for key, text in L.eu5_loc().items():
        if key.startswith(("rank_", "country_rank_")) and not key.endswith("_ADJ") \
                and not any(x in key for x in ("_prefix", "_ruler_", "_desc")) \
                and not any(c in text for c in "$[]()<>!?.,:;"):
            words = L.words(text)
            if 0 < len(words) <= 3 and len(words[-1]) >= 3:
                out.add(words[-1].lower())
    return out

def _names_with_a_title():
    """Countries whose name ends in a title (Holy Roman Empire)."""
    out = []
    for tag, name in eu4_names().items():
        name = L.eu5_loc().get(entry_code(tag) or tag) or L.eu4_loc().get(tag, "")
        words = L.words(name.lower())
        if len(words) >= 2 and words[-1] in _title_nouns() and "$" not in name and "[" not in name:
            out.append(tag)
    return out


# ---------------- titles that replace EU4's own title ----------------
EMPEROR_TITLES = [Pick(key, _lines(ELECTED_EMPEROR, *development)) for key, development in (
    ("rank_county", ["NOT = { total_development = 50 }"]),
    ("rank_duchy", ["total_development = 50", "NOT = { total_development = 300 }"]),
    ("rank_kingdom", ["total_development = 300", "NOT = { total_development = 1000 }"]))]
# Austria stays an archduchy at every rank, also as emperor.
ARCHDUCHY = Pick("rank_duchy_archduchy", "tag = HAB\nhas_reform = austrian_archduchy_reform")
# EU5 titles used for every country, before EU4's.
EU5_TITLES = ("bishopric", "daimyo", "timurid", "rank_japanese_")
# EU4's title for these (High Holy Principality) already holds the EU5 prefix.
DHARMIC_THEOCRACY = "rank_duchy_theocracy_dharmic"
BUDDHIST_THEOCRACY = Pick("rank_duchy_theocracy", _lines("government = theocracy", "religion_group = eastern",
                                                         exact_rank(1)))

def _orthodox_ladder():
    """EU4's titles for orthodox theocracies: rank -> key, and the religions."""
    ladder = next(g for g in sim.GOVNAME_DEFS if g["rank"][0].get("1") == ["METROPOLIS"])
    religions = [r for block in ladder["trigger"][0]["OR"] for r in block["religion"]]
    return ladder["rank"][0], any_of(f"religion = {r}" for r in religions)

def orthodox_titles():
    """EU4's titles for orthodox theocracies (Metropolis), which are more
    precise than EU5's bishoprics."""
    ladder, religions = _orthodox_ladder()
    return [Pick(keys[0], _lines(religions, "government = theocracy", exact_rank(int(tier))))
            for tier, keys in ladder.items()]

BISHOPRIC = "government = theocracy\nreligion_group = christian\nNOT = { tag = PAP }"

def bishopric_titles():
    """One ladder on EU4's ranks (1 to 3), the same for every country: EU5's
    county, duchy and kingdom titles. Archbishops keep theirs as a duchy."""
    return [Pick("rank_kingdom_bishopric", _lines(exact_rank(3), BISHOPRIC)),
            Pick("rank_duchy_bishopric", _lines(exact_rank(2), BISHOPRIC)),
            Pick("rank_duchy_bishopric", _lines(any_tag(archbishoprics()), exact_rank(1), BISHOPRIC)),
            Pick("rank_county_bishopric", _lines(exact_rank(1), BISHOPRIC))]

def country_titles(ranks, eu5_flavour, text):
    """EU5 titles written for one country (Polish-Lithuanian Commonwealth)
    replace EU4's title, unless EU4's says the same or more (Electoral
    Palatinate). `text` localises a key."""
    own = {t.key for t in eu5_flavour if _is_for_a_country(t.trigger)}
    own = {k for k in own if not any(x in k for x in EU5_TITLES) and k != ARCHDUCHY.key}
    blocks = [parsed(p.condition) for p in ranks]
    out = set()
    for tag in eu4_names():
        ctx = start(tag)
        if ctx["gov"] in ("tribal", "native"):
            continue
        for gov in {ctx["gov"], "republic"}:
            for tier in range(4):
                now = {**ctx, "gov": gov, "rank": tier}
                eu4 = sim.eu4_govname_key(tag, now)
                now["rank"] = sim.virtual_name_rank(tag, tier, eu4)
                if now["rank"] > tier:
                    continue  # raised by rank_floors.txt: EU4's title is one of a lower rank
                at = next((i for i, b in enumerate(blocks) if sim.eval_trigger(b, tag, now)), None)
                if not eu4 or at is None or ranks[at].key not in own:
                    continue
                if gov != ctx["gov"] and f"government = {gov}" not in ranks[at].condition:
                    continue
                mine, theirs = text(ranks[at].key).lower(), text(eu4).lower()
                if mine != theirs and (mine not in theirs or text(ranks[at].key + "_prefix")):
                    out.add(at)
    return [ranks[i] for i in sorted(out)]

def _is_for_a_country(trigger):
    """The EU5 condition asks for a country and a rank, and no dynasty."""
    asked = [k for k, _ in conditions(trigger)]
    alternatives = [b for b in (trigger or {}).get("OR", []) if isinstance(b, dict)]
    return (("tag" in (trigger or {}) or any(set(b) == {"tag"} for b in alternatives))
            and not any("dynasty" in k for k in asked)
            and any(k.startswith("country_rank") for k in asked))


# ---------------- EU4 titles written in the local language ----------------
# EU4 calls Hungary a Királyság; EU5 titles are in English. The files do not say
# which titles are foreign, so this names the languages. HRZ (Transylvania's
# Hercegseg) is chosen by tag in EU4.
NATIVE_TITLES = {"primary_culture": {"hungarian", "czech", "slovak", "georgian", "scanian"},
                 "tag": {"HRZ"}}

def title_words(texts, prefixes):
    """Every word of the titles that EU4 and this mod give, a title's last
    word marked "noun": the shim takes such a title out of a typed name."""
    eu4 = {key for ladder in sim.GOVNAME_DEFS for keys in ladder["rank"][0].values() for key in keys}
    titles = {L.eu4_loc().get(key, "") for key in eu4} | set(texts)
    titles = {t for t in titles if t and "$" not in t and " of " not in t}
    nouns = {t.split()[-1] for t in titles}
    words = {w for t in titles | set(prefixes) if "$" not in t for w in t.split()} - nouns
    return sorted(f"noun {n}" for n in nouns) + sorted(f"word {w}" for w in words)

# EU4 calls a former colony one until its government changes. The title of a
# present one is colony_names.COLONY.
COLONY_TITLE = "COLONY"

def native_titles():
    """Keys of the EU4 titles that the shim does not use: it takes the EU5 title."""
    out = {COLONY_TITLE}
    for ladder in sim.GOVNAME_DEFS:
        asked = conditions(ladder["trigger"][0]) if ladder.get("trigger") else ()
        if any(v in NATIVE_TITLES.get(k, ()) for k, v in asked if isinstance(v, str)):
            out.update(keys[0] for keys in ladder["rank"][0].values())
    return sorted(out)
