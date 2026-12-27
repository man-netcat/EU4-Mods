"""EU5 word -> EU4 word: the hand-checked part of the translation.

Knowledge that neither game's files hold. tests/test_vocabulary.py checks that
every EU4 name used here exists. A culture list may hold "group:x" for a
whole EU4 culture group.
"""
from eu5_data import AGE_YEARS


REFORM_APPROX = {
    "pirate_brethren_reform": "OR = { has_reform = pirate_republic_reform has_reform = pirate_king_reform }",
    "french_centralized_monarchy": "has_reform = absolutist_france_reform",
    "centralization_of_power_act": "has_reform = absolutist_france_reform",
    # EU5 military_order_reform == EU4 monastic_order_reform (TEU/LIV/KNI
    # carry it in EU4 history). Exact mapping preserves EU5 exclusivity
    # (order rank texts before bishopric texts in country_ranks).
    "military_order_reform": "has_reform = monastic_order_reform",
    "ambrosian_republic_reform": "has_reform = ambrosian_republic",
}

AGE_EXACT = {
    "age_1_traditions": None,
    "age_2_renaissance": None,
    "age_3_discovery": "age_of_discovery",
    "age_4_reformation": "age_of_reformation",
    "age_5_absolutism": "age_of_absolutism",
    "age_6_revolutions": "age_of_revolutions",
}
RELIGION_GROUP_MAP = {
    "buddhist": "eastern", "dharmic": "dharmic", "christian": "christian",
    "muslim": "muslim", "pagan": "pagan", "eastern": "eastern", "jewish": "jewish_group",
    "zoroastrian_group": "zoroastrian_group",
}
GOV_TYPE_MAP = {
    "monarchy": "government = monarchy",
    "republic": "government = republic",
    "theocracy": "government = theocracy",
    "steppe_horde": "has_reform = steppe_horde",
    "tribal": "government = tribal",
    "native": "government = native",
}
# EU5 ranks are one higher than EU4's (EU5 county=1 ~ EU4 local=0).
RANK_MAP = {"rank_empire": 3, "rank_kingdom": 2, "rank_duchy": 1, "rank_county": 0, "rank_principality": 0}

# These are the only definitions; every party flag expands one of them.
# The Ghibelline ties are those of vanilla's will_leave_for_shadow_kingdom_
# trigger; reined_in_for_shadow_kingdom is set when the emperor beats an
# Italian prince in war. As in EU5 the parties are Christian and Italian,
# exclude each other, and also admit the emperor as a Ghibelline.
GHIBELLINE_TRIGGER = (
    "AND = { religion_group = christian hre_size = 1 OR = { is_emperor = yes "
    "AND = { capital_scope = { region = italy_region } OR = { "
    "is_subject_of = emperor alliance_with = emperor "
    "has_opinion = { who = emperor value = 150 } "
    "AND = { is_part_of_hre = yes has_country_flag = reined_in_for_shadow_kingdom } "
    "} } } }")
GUELPH_TRIGGER = (
    "AND = { religion_group = christian exists = PAP "
    "capital_scope = { region = italy_region } OR = { "
    "is_subject_of = PAP alliance_with = PAP is_papal_controller = yes "
    "has_opinion = { who = PAP value = 150 } } "
    "NOT = { " + GHIBELLINE_TRIGGER + " } }")
INTERNATIONAL_ORGANIZATIONS = {
    "hre": "is_part_of_hre = yes",
    "ghibellines_io": GHIBELLINE_TRIGGER,
    "guelphs_io": GUELPH_TRIGGER,
}

# EU5 culture -> EU4 culture renames (EU4 spellings differ).
CULTURE_ALIASES = {"portuguese": "portugese", "castilian": "castillian",
                   "kyrgyz": "kirgiz"}
# EU5 gfx_culture_applicable values that live on RELIGION entries (EU5
# religions carry *_gfx tags): translate to EU4 religion conditions.
GFX_RELIGION_MAP = {
    "christian_gfx": "religion_group = christian",
    "western_christian_gfx": "religion_group = christian",
    "eastern_christian_gfx": "religion_group = christian",
    "catholic_gfx": "religion = catholic",
    "protestant_gfx": "OR = { religion = protestant religion = reformed religion = anglican }",
    "orthodox_gfx": "religion = orthodox",
    "muslim_gfx": "religion_group = muslim",
    "abrahamic_gfx": "OR = { religion_group = christian religion_group = muslim religion = jewish }",
    "dharmic_gfx": "religion_group = dharmic",
    "buddhist_gfx": "religion_group = eastern",
    "judaism_gfx": "religion = jewish",
    "shinto_gfx": "religion = shinto",
    "sikhism_gfx": "religion = sikhism",
    "folk_european_coa_gfx": "religion_group = pagan",
    "folk_african_gfx": "religion_group = pagan",
}
# *_gfx tags that no EU5 culture carries: the peoples they were drawn for.
GFX_FALLBACK_CULTURES = {
    "andean_coa_gfx": ["aimara", "inca", "chimuan", "chachapoyan"],
    "argentinian_coa_gfx": ["mapuche", "guarani"],
    "colombian_coa_gfx": ["muisca"],
    "ecuadorian_coa_gfx": ["cara"],
}

_ARABIC = ["moroccan", "algerian", "tunisian", "al_misr_arabic", "al_suryah_arabic",
           "al_iraqiya_arabic", "gulf_arabic", "bedouin_arabic", "mahri_culture",
           "hejazi_culture", "omani_culture", "yemeni_culture"]
_JAPANESE = ["japanese", "togoku", "kyushuan"]
_GOIDELIC = ["irish", "highland_scottish"]
_FRENCH = ["cosmopolitan_french", "normand", "wallonian", "burgundian"]

# The next two tables are about cultures that only EU4 has, and languages and
# groups that no EU5 culture carries. EU5's culture files decide the rest.
# EU5 language -> EU4 cultures.
LANGUAGE_CULTURES = {
    "brythonic_language": ["welsh", "cornish", "breton"],
    "hibernian_language": _GOIDELIC,
    "gaelic_language": _GOIDELIC,
    "latin_language": ["group:latin"],
    "greek_language": ["greek"],
    "arabic_language": _ARABIC,
    "spanish_language": ["castillian", "leonese", "catalan", "galician"],
    "castilian_language": ["castillian", "leonese"],
    "portuguese_language": ["portugese", "galician"],
    "french_language": _FRENCH,
    "occitan_language": ["occitain", "gascon"],
    "italian_language": ["group:latin"],
    "german_language": ["group:germanic"],
    "dutch_language": ["dutch", "flemish", "frisian"],
    "flemish_language": ["flemish", "dutch"],
    "english_language": ["english", "anglois"],
    "scottish_language": ["scottish"],
    "danish_language": ["danish"],
    "scandinavian_language": ["group:scandinavian"],
    "swedish_language": ["swedish"],
    "norwegian_language": ["norwegian"],
    "finnish_language": ["finnish"],
    "chinese_language": ["group:east_asian"],
    "kipchak_language": ["kirgiz", "crimean"],
    "japanese_language": _JAPANESE,
    # Turkish and Turkmen dialects; Azeri is a language of its own in EU5.
    "turkish_language": ["turkish", "turkmeni"],
    "persian_language": ["persian"],
}
# Written at court, spoken by nobody (but EU5's revived Romans): the table
# alone says who used them.
COURT_LANGUAGES = {"latin_language"}
# EU5 culture group -> EU4 cultures.
GROUP_MAP = {
    "british_group": ["group:british"],
    "netherlandish_group": ["dutch", "flemish", "frisian"],
    "celtic_group": ["welsh", "cornish", "breton", "irish", "highland_scottish"],
    "hibernian_group": _GOIDELIC,
    "scottish_group": ["highland_scottish", "scottish"],
    "spanish_group": ["group:iberian"],
    "iberian_group": ["castillian", "catalan", "galician", "andalucian", "portugese"],
    "germanic_group": ["group:germanic"],
    "german_group": ["group:germanic"],
    "japanese_group": _JAPANESE,
    # EU4's own `slavic` group holds only cultures that no province has.
    "slavic_group": ["group:east_slavic", "group:west_slavic", "group:south_slavic"],
    "east_slavic_group": ["group:east_slavic"],
    "west_slavic_group": ["group:west_slavic"],
    "south_slavic_group": ["group:south_slavic"],
    "byzantine_group": ["group:byzantine"],
    "greek_group": ["group:byzantine"],
    "arabic_group": _ARABIC,
    "french_group": ["group:french"],
    "hungarian_group": ["hungarian"],
    # altaic_new: the sinicized Mongols of EU4's Yuan.
    "mongolian_group": ["mongol", "khalkha", "chahar", "oirats", "altaic_new"],
    "italian_group": ["tuscan", "venetian", "neapolitan", "sicilian", "lombard", "ligurian",
                      "piedmontese", "sardinian", "romagnan", "umbrian"],
    "latin_group": ["group:latin"],
    "lithuanian_group": ["lithuanian", "latvian", "prussian"],
}
# EU4 dynasty name -> the EU5 houses it stands for (tools/audit_dynasties.py
# checks them against the rulers of both games).
EU4_DYNASTIES = {
    "Artois": "artois",
    "Ashikaga": "ashikaga",
    "Askanier": "ascania askanier",
    "Balliol": "balliol",
    "Barcelona": "aragon aragonese",
    "Basarab": "basarab",
    "Bjälbo": "bjalbo",
    "Bonde": "bonde",
    "Borjigin": "borjigin",
    "Brankovic": "brankovic",
    "Bruce": "bruce",
    "Burgundy-Castile": "burgundy_castile",
    "Báthory": "bathory",
    "Capetian": "capet capetian",
    "Cerda": "cerda",
    "Chodkiewicz": "chodkiewicz",
    "Czartoryski": "czartoryski",
    "d'Anjou": "anjou",
    "d'Aragó": "barcelona",
    "d'Este": "deste",
    "Dampierre": "dampierre",
    "de Avis": "avis burgundy_portuguese",
    "de Bourbon": "bourbon",
    "de Bourgogne": "bourgogne burgundy valois_burgundy",
    "de Dreux": "dreux",
    "de Foix": "foix",
    "de Lusignan": "lusignan",
    "de Trastámara": "castile transtamara trastamara trgstamara",
    "de Valois": "valois valois_alencon valois_anjou valois_orleans",
    "de Évreux": "de_evreux",  # Navarre's kings; "d'Évreux" is only a queen of Brittany
    "de' Medici": "medici",
    "della Scala": "scala",
    "di Savoia": "savoy",
    "Draculesti": "draculesti",
    "Dughlat": "dughlat",
    "Enriquez": "enriquez enriquez_castile",
    "Fadrique": "fadrique",
    "Frankopan": "frankopan",
    "Genghisid": "jochi",
    "Giray": "giray",
    "Gonzaga": "gonzaga",
    "Gryf": "gryf",
    "Hafsid": "hafsid hafsids",
    "Het'umids": "hetumids",
    "Hunyadi": "hunyadi",
    "Jagiellon": "gediminid jagiellon",
    "Jimenez": "jimenez navarre",
    "Komnenos": "megas_komnenos",
    "Kotromanic": "kotromanic",
    "Kurnatowski": "kurnatowski",
    "Lancaster": "lancaster",
    "Lanckoronski": "lanckoronski",
    "Lang": "phagmodrupa",
    "Langa": "langah",
    "Leszczynski": "leszczynski",
    "Lodi": "lodi",
    "Lubomirski": "lubomirski",
    "Manuel": "manuel",
    "Marinid": "marinid merinid",
    "Mielzynski": "mielzynski",
    "Nasrid": "nasrid nasser",
    "O'Brien": "o_brien",
    "O'Conor": "o_conchobair",
    "O'Neill": "o_neill",
    "Opalinski": "opalinski",
    "Osmanoglu": "ottoman ottomans",
    "Pac": "pac",
    "Palaiologos": "palaeologos palaiologos palaiologos_monferrato",
    "Pepoli": "pepoli",
    "Percy": "percy",
    "Piast": "piast",
    "Plantagenet": "plantagenet",
    "Podebrad": "podebrad",
    "Poniatowski": "poniatowski",
    "Ponthieu": "castile_ponthieu",
    "Potocki": "potocki",
    "Premyslovci": "premyslid",  # EU4 never writes Premyslid
    "Radziwill": "radziwill",
    "Rasulid": "rasulid",
    "Rinpungpa": "rinpungpa",
    "Romanov": "romanov",
    "Rurikovich": "rurikovich",
    "Saadi": "saadi saadiid saedisid",
    "Sanchez": "sanchez_castile",
    "Sanguszko": "sanguszko",
    "Sapieha": "sapieha",
    "Savoy": "savoie_vaud savoy_achaia",
    "Savoy-Carignan": "savoie_carignan",
    "Sforza": "sforza",
    "Sobieski": "sobieski",
    "Stuart": "stewart",
    "Taczanowski": "taczanowski",
    "Tarnowski": "tarnowski",
    "Teczynski": "teczynski",
    "Tellez": "tellez_castile",
    "Timurid": "timurid",
    "Tocco": "tocco",
    "Tudor": "tudor",
    "Tyszkiewicz": "tyszkiewicz",
    "Urgell": "urgell",
    "Valencia": "valencia_campos",
    "van Egmond": "egmond",
    "von der Mark": "mark",
    "van Jülich-Hengebach": "julich",
    "van Oranje": "orange",
    "Vasa": "vasa",
    "Visconti": "visconti",
    "von Habsburg": "habsburg",
    "von Hannover": "hanover",
    "von Hessen": "hessen",
    "von Hohenzollern": "hohenzollern hohenzollern_brandenburg hohenzollern_nurnberg",
    "von Luxemburg": "luxembourg",
    "von Mecklenburg": "mecklenburg",
    "von Nassau": "nassau",
    "von Oldenburg": "oldenburg",
    "von Schauenburg": "schauenburg",
    "von Wettin": "wettin",
    "von Wittelsbach": "wittelsbach wittelsbach_palatinate",
    "von Württemberg": "wurttemberg",
    "Wang": "wang",
    "Wattasid": "wattasid",
    "Wisniowiecki": "wisniowiecki",
    "Yamato": "yamato",
    "Yi": "yi",
    "York": "york",
    "Zamoyski": "zamoyski",
    "Zayyanid": "zayyanid",
    "Ó Domhnaill": "o_donnell",
}
DYNASTY_MAP = {f"{house}_dynasty": name for name, houses in EU4_DYNASTIES.items() for house in houses.split()}
SUBJECT_TYPE_MAP = {
    "vassal": "is_subject_of_type = vassal",
    # A subject ruled by a member of the overlord's house. Only France grants
    # EU4's appanages; elsewhere such a subject is a vassal.
    "appanage": "OR = { is_subject_of_type = appanage is_subject_of_type = vassal }",
    "colonial_nation": "is_colonial_nation = yes",
    "conquistador": "is_colonial_nation = yes",
    "trade_company": "has_reform = trade_company_government",
}

# ---------------- EU5 concepts with one EU4 condition ----------------
# Leaders of international organizations.
ORGANIZATION_LEADERS = {
    "hre": "is_emperor = yes",
    "middle_kingdom": "has_reform = celestial_empire",
    "timurid_empire": "is_emperor = yes",
}
# Special statuses in international organizations.
ORGANIZATION_STATUSES = {
    # A country gains the status with the reform and loses it with the reform.
    "free_city": "has_reform = free_city",
    "elector": "is_elector = yes",
    "archbishop_elector": "is_elector = yes",
}
# Country variables (EU5's own bookkeeping) with an EU4 equivalent.
VARIABLES = {
    "has_had_war_of_the_roses_disaster": "is_year = 1455",
    "hab_imperial_flag": f"AND = {{ is_emperor = yes is_year = {AGE_YEARS['age_6_revolutions']} }}",
}
# EU5 reforms with no EU4 counterpart that name what a country is: they hold
# for the countries that start with them.
STARTING_REFORMS = {"margraviate", "landgraviate", "frisian_freedom_reform"}
# Scripted triggers that mean something else in EU4.
SCRIPTED_TEXT = {
    # EU5 lists Barcelona, Fadrique and Urgell. The rulers of 1444 in Naples
    # and Navarre are Trastamaras in both games.
    "coa_def_aragon_dynasty_trigger":
        'OR = { dynasty = "d\'Aragó" dynasty = "Fadrique" dynasty = "Urgell" dynasty = "de Trastámara" }',
    # Only the Commonwealth's flags ask this. It stands for "was Lithuania";
    # all others are the flags of one that was Poland. Lithuania has to become
    # Poland before it can form the Commonwealth, so was_tag = POL alone does
    # not make it Polish. The culture decides where it was neither.
    "coa_def_lithuanian_trigger": "OR = { was_tag = LIT AND = { primary_culture = lithuanian NOT = { was_tag = POL } } }",
    # EU4 spells the house in the Polish way and in the Lithuanian one.
    "coa_def_czartoryski_dynasty_trigger": 'OR = { dynasty = "Czartoryski" dynasty = "Chartoryski" }',
    # Sweden and Norway share Denmark's king. EU4 gives them no ruler of
    # their own, so the senior partner's house counts.
    **dict.fromkeys(("coa_def_wittelsbach_dynasty_trigger",
                     "coa_def_wittelsbach_palatinate_dynasty_trigger"),
                    'OR = { dynasty = "von Wittelsbach" overlord = { dynasty = "von Wittelsbach" } }'),
}
# DYNASTY_MAP joins Valois-Anjou to Valois for vanilla countries. Anjou itself
# tells the two houses apart.
TWO_VALOIS_HOUSES = {"coa_def_valois_dynasty_trigger": ["yes"],
                     "coa_def_valois_anjou_dynasty_trigger": ["yes"]}
TWO_VALOIS_TEXT = 'OR = { dynasty = "de Valois" dynasty = "de Valois-Anjou" }'
