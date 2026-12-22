"""EU5 word -> EU4 word: the hand-checked part of the translation.

Knowledge that neither game's files hold. tests/test_vocabulary.py checks that
every EU4 name used here exists.
"""


REFORM_APPROX = {
    "pirate_brethren_reform": "OR = { has_reform = pirate_republic_reform has_reform = pirate_king_reform }",
    "french_centralized_monarchy": "has_reform = absolutist_france_reform",
    "centralization_of_power_act": "has_reform = absolutist_france_reform",
    # EU5 military_order_reform == EU4 monastic_order_reform (TEU/LIV/KNI
    # carry it in EU4 history). Exact mapping preserves EU5 exclusivity
    # (order rank texts before bishopric texts in country_ranks).
    "military_order_reform": "has_reform = monastic_order_reform",
    "nutsaldom": "government = tribal",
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
    "buddhist": "eastern", "dharmic": "eastern", "christian": "christian",
    "muslim": "muslim", "pagan": "pagan", "eastern": "eastern", "jewish": "pagan",
    "zoroastrian_group": "zoroastrian_group",
}
GOV_TYPE_MAP = {
    "monarchy": ("government", "monarchy"),
    "republic": ("government", "republic"),
    "theocracy": ("government", "theocracy"),
    "steppe_horde": ("has_reform", "steppe_horde"),
    "tribal": ("government", "tribal"),
    "native": ("government", "native"),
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
    "buddhist_gfx": "religion = buddhist",
    "judaism_gfx": "religion = jewish",
    "shinto_gfx": "religion = shinto",
    "sikhism_gfx": "religion = sikh",
    "folk_european_coa_gfx": "religion_group = pagan",
    "folk_african_gfx": "religion_group = pagan",
}
# Obscure religion-gfx tags (andean/argentinian/... coa families): EU4
# culture approximations (filtered to real EU4 cultures at use).
GFX_FALLBACK_CULTURES = {
    "andean_coa_gfx": ["aimara", "quechua", "inca", "chimu", "chachapoya", "huanca", "chanchan"],
    "argentinian_coa_gfx": ["mapuche", "tehuelche", "guarani"],
    "colombian_coa_gfx": ["muisca", "chibcha", "panama", "zenu"],
    "ecuadorian_coa_gfx": ["cara", "quitu", "canari"],
}

# EU5 language -> EU4 OR of primary_culture
LANGUAGE_CULTURES = {
    "brythonic_language": ["welsh", "cornish", "breton"],
    "hibernian_language": ["irish", "highland_scottish"],
    "gaelic_language": ["irish", "highland_scottish"],
    "latin_language": ["__GROUP__:latin"],
    "greek_language": ["greek"],
    "arabic_language": ["__GROUP__:arabic"],
    "spanish_language": ["castilian", "catalan", "galician", "asturian"],
    "french_language": ["cosmopolitan_french", "normand", "wallonian", "burgundian"],
    "occitan_language": ["occitan", "gascon", "provencal"],
    "german_language": ["__GROUP__:germanic"],
    "dutch_language": ["dutch", "flemish", "frisian", "gelrian", "hollander", "brabander"],
    "flemish_language": ["flemish", "dutch"],
    "english_language": ["english", "anglois", "northumbrian"],
    "scottish_language": ["highland_scottish", "lowlander"],
    "danish_language": ["danish"],
    "scandinavian_language": ["__GROUP__:scandinavian"],
    "swedish_language": ["swedish"],
    "norwegian_language": ["norwegian"],
    "finnish_language": ["finnish"],
    "portuguese_language": ["portugeuse", "galician"],
    "italian_language": ["__GROUP__:latin"],
    "castilian_language": ["castilian"],
    "chinese_language": ["__GROUP__:east_asian"],
    "kipchak_language": ["kirgiz", "crimean"],
    "japanese_language": ["japanese"],
    # EU5 turkish_language dialects: turkish_dialect (turkish_culture ->
    # EU4 turkish) + turkmen_dialect (turkmen/turkoman/qashqai cultures
    # -> EU4 turkmeni). Azeri is a separate EU5 language, excluded.
    # Missing here previously made rank_duchy_turkish untranslatable, so
    # it fell to the is_year=9999 sentinel and Anatolian Beyliks showed
    # as Emirate (CND/KAR/...).
    "turkish_language": ["turkish", "turkmeni"],
    "persian_language": ["persian"],
}
# EU5 culture group name -> EU4 expression (list of trigger texts, OR-ed by caller if needed)
GROUP_MAP = {
    "british_group": "british", "netherlandish_group": "__OR_PRIMARY__:dutch,flemish,frisian",
    "celtic_group": "__OR_PRIMARY__:welsh,cornish,breton,irish,highland_scottish",
    "hibernian_group": "__OR_PRIMARY__:irish,highland_scottish",
    "scottish_group": "__OR_PRIMARY__:highland_scottish,lowlander",
    "spanish_group": "iberian", "germanic_group": "germanic",
    "german_group": "germanic",
    "japanese_group": "__OR_PRIMARY__:japanese,togoku,kyushuan",
    "slavic_group": "slavic", "east_slavic_group": "east_slavic", "west_slavic_group": "west_slavic",
    "south_slavic_group": "south_slavic", "byzantine_group": "byzantine",
    "greek_group": "byzantine", "arabic_group": "__GROUP__:arabic",
    "iberian_group": "__OR_PRIMARY__:castillian,catalan,galician,andalucian,portugese",
    "french_group": "__OR_PRIMARY__:french",
    "hungarian_group": "__OR_PRIMARY__:hungarian",
    "mongolian_group": "__OR_PRIMARY__:mongol,khalkha",
    "italian_group": "__OR_PRIMARY__:tuscan,venetian,neapolitan,sicilian,lombard,ligurian,piedmontese,sardinian",
    "latin_group": "latin",
    "lithuanian_group": "__OR_PRIMARY__:lithuanian,latgalian,prussian",
}
# EU5 dynasty key -> EU4 dynasty display name (checked against EU4 usage)
DYNASTY_MAP = {
    "anjou_dynasty": "d'Anjou", "valois_anjou_dynasty": "de Valois", "valois_dynasty": "de Valois",
    "valois_burgundy_dynasty": "de Bourgogne", "burgundy_dynasty": "de Bourgogne",
    "dampierre_dynasty": "Dampierre", "capet_dynasty": "Capetian", "capetian_dynasty": "Capetian",
    "barcelona_dynasty": "d'Aragó", "fadrique_dynasty": "Fadrique", "urgell_dynasty": "Urgell",
    "aragon_dynasty": "Barcelona", "castile_dynasty": "de Trastámara", "transtamara_dynasty": "de Trastámara",
    "avis_dynasty": "de Avis", "bourgogne_dynasty": "de Bourgogne", "habsburg_dynasty": "von Habsburg",
    "medici_dynasty": "de' Medici", "scala_dynasty": "della Scala", "pepoli_dynasty": "Pepoli",
    "basarab_dynasty": "Basarab", "bjalbo_dynasty": "Bjälbo", "askanier_dynasty": "Askanier",
    "ascania_dynasty": "Askanier", "wittelsbach_dynasty": "von Wittelsbach", "wettin_dynasty": "von Wettin",
    "balliol_dynasty": "Balliol", "o_conchobair_dynasty": "O'Conor", "hetumids_dynasty": "Het'umids",
    "schauenburg_dynasty": "von Schauenburg", "mecklenburg_dynasty": "von Mecklenburg",
    "megas_komnenos_dynasty": "Komnenos", "marinid_dynasty": "Marinid",
    "palaeologos_dynasty": "Palaiologos", "palaiologos_monferrato_dynasty": "Palaiologos",
    "ottoman_dynasty": "Osmanoglu", "tudor_dynasty": "Tudor",
    "plantagenet_dynasty": "Plantagenet", "york_dynasty": "York", "lancaster_dynasty": "Lancaster",
    "stewart_dynasty": "Stuart", "bruce_dynasty": "Bruce", "oldenburg_dynasty": "von Oldenburg",
    "vasa_dynasty": "Vasa", "jagiellon_dynasty": "Jagiellon", "luxembourg_dynasty": "von Luxemburg",
    "nassau_dynasty": "von Nassau",
    "egmond_dynasty": "van Egmond", "julich_dynasty": "van Jülich-Hengebach",
    "piast_dynasty": "Piast", "premyslid_dynasty": "Premyslid", "aragonese_dynasty": "Barcelona",
    "navarre_dynasty": "Jimenez", "jimenez_dynasty": "Jimenez", "trgstamara_dynasty": "de Trastámara",
    "savoy_dynasty": "di Savoia", "dreux_dynasty": "de Dreux", "artois_dynasty": "Artois",
    "savoie_carignan_dynasty": "Savoy-Carignan", "visconti_dynasty": "Visconti",
    "savoie_vaud_dynasty": "Savoy", "tocco_dynasty": "Tocco", "cerda_dynasty": "Cerda",
    "lodi_dynasty": "Lodi", "yamato_dynasty": "Yamato",
    "savoie_vaud_dynasty": "Savoy", "tocco_dynasty": "Tocco", "cerda_dynasty": "Cerda",
    "lodi_dynasty": "Lodi", "yamato_dynasty": "Yamato",
    "langah_dynasty": "Langa",
    "ashikaga_dynasty": "Ashikaga",
    "burgundy_castile_dynasty": "Burgundy-Castile",
    "trastamara_dynasty": "de Trastámara", "manuel_dynasty": "Manuel",
    "valencia_campos_dynasty": "Valencia", "enriquez_dynasty": "Enriquez",
    "enriquez_castile_dynasty": "Enriquez", "castile_ponthieu_dynasty": "Ponthieu",
    "sanchez_castile_dynasty": "Sanchez", "tellez_castile_dynasty": "Tellez",
    "savoy_achaia_dynasty": "Savoy", "deste_dynasty": "d'Este", "palaiologos_dynasty": "Palaiologos",
    "hunyadi_dynasty": "Hunyadi", "gediminid_dynasty": "Jagiellon", "percy_dynasty": "Percy",
    "o_brien_dynasty": "O'Brien",
    "bourbon_dynasty": "de Bourbon", "capet_dynasty": "Capetian", "de_evreux_dynasty": "d'Evreux",
    "valois_orleans_dynasty": "de Valois", "valois_alencon_dynasty": "de Valois",
    "nasser_dynasty": "Nasrid", "merinid_dynasty": "Marinid", "hafsids_dynasty": "Hafsid",
    "yi_dynasty": "Yi", "wang_dynasty": "Wang", "jochi_dynasty": "Genghisid",
    "wattasid_dynasty": "Marinid", "hafsid_dynasty": "Hafsid",
    "zayyanid_dynasty": "Zayyanid", "nasrid_dynasty": "Nasrid",
    "giray_dynasty": "Giray", "ottomans_dynasty": "Osmanoglu",
    "rinpungpa_dynasty": "Rinpungpa", "phagmodrupa_dynasty": "Lang",
    # Added from audit_dynasties evidence (EU4 1444 ruler dynasty strings):
    "burgundy_portuguese_dynasty": "de Avis", "gryf_dynasty": "Gryf",
    "rasulid_dynasty": "Rasulid", "lusignan_dynasty": "de Lusignan",
    "borjigin_dynasty": "Borjigin", "timurid_dynasty": "Timurid",
    "o_donnell_dynasty": "Ó Domhnaill", "o_neill_dynasty": "O'Neill",
    "wittelsbach_palatinate_dynasty": "von Wittelsbach",
    "saadi_dynasty": "Saadi", "saadiid_dynasty": "Saadi", "saedisid_dynasty": "Saadi",
    "dughlat_dynasty": "Dughlat", "frankopan_dynasty": "Frankopan",
    "hohenzollern_dynasty": "von Hohenzollern",
    "hohenzollern_brandenburg_dynasty": "von Hohenzollern",
    "hohenzollern_nurnberg_dynasty": "von Hohenzollern",
}
SUBJECT_TYPE_MAP = {
    "vassal": "is_subject_of_type = vassal",
    "colonial_nation": "is_colonial_nation = yes",
    "conquistador": "is_colonial_nation = yes",
    "trade_company": "has_reform = trade_company_government",
}

# EU5 regions with no EU4 region counterpart -> OR of their EU4 areas
# (areas of british_isles_region in EU4 map/region.txt).
EU5_REGION_AREAS = {
    "ireland_region": ["leinster_area", "munster_area", "connacht_area", "ulster_area"],
    "great_britain_region": ["east_midlands_area", "west_midlands_area", "yorkshire_area",
                             "scottish_marches_area", "wessex_area", "home_counties_area",
                             "east_anglia_area", "wales_area", "lowlands_area",
                             "highlands_area", "kingdom_of_the_isles_area"],
}
EU5_SUPERREGION_MAP = {
    "west_africa": "africa_superregion", "east_africa": "africa_superregion",
    "central_africa": "africa_superregion", "southern_africa": "africa_superregion",
}
