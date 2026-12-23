"""Flags of Poland and Poland-Lithuania under an elected king. Only EU4 has them.

The land decides the quarters, the king's house the shield in the middle. Every
house in HOUSES gets a flag for Poland and one for each land flag of the
Commonwealth. Those come from the list in EU5-1444, so a new one there gets its
kings by itself. Jagiellon and Piast are not in the list: under them the usual
flag stays. So does the one of an absolute monarchy.

ruler_shields.py paints the shields and calls add().
"""
import re

# name -> (EU5's arms, EU5 dynasties; "" is <name>_dynasty)
HOUSES = {
    # kings of history
    "valois": ("valois_dynasty", "valois valois_anjou valois_orleans valois_alencon"),
    "bathory": ("Bathory", ""), "vasa": ("Vasa", ""), "wisniowiecki": ("Wisniowiecki", ""),
    "sobieski": ("sobieski_dynasty", ""), "wettin": ("wettin_dynasty", ""),
    "leszczynski": ("Leszczynski", ""), "poniatowski": ("Poniatowski", ""),
    # families that the Sejm can raise from the Polish nobility
    "zamoyski": ("zamoyski_dynasty", ""), "radziwill": ("radziwill_dynasty", ""), "potocki": ("Potocki", ""),
    "lubomirski": ("Lubomirski", ""), "czartoryski": ("Czartoryski", ""), "sapieha": ("Sapieha", ""),
    "tarnowski": ("Tarnowski", ""), "teczynski": ("Teczynski", ""), "lanckoronski": ("Lanckoronski", ""),
    "mielzynski": ("Mielzynski", ""), "chodkiewicz": ("Chodkiewicz", ""), "opalinski": ("Opalinski", ""),
    "taczanowski": ("Taczanowski", ""), "pac": ("Pac", ""), "sanguszko": ("Sanguszko", ""),
    "tyszkiewicz": ("Tyszkiewicz", ""), "kurnatowski": ("Kurnatowski", ""),
    "podebrad": ("podebrad_dynasty", ""), "premyslid": ("premyslid_dynasty", ""), "gryf": ("gryf_dynasty", ""),
    # foreign houses with a throne of their own
    "habsburg": ("habsburg_dynasty", ""),
    "hohenzollern": ("hohenzollern_dynasty", "hohenzollern hohenzollern_nurnberg hohenzollern_brandenburg"),
    "wittelsbach": ("wittelsbach_dynasty", "wittelsbach wittelsbach_palatinate"),
    "bourbon": ("bourbon_dynasty", ""), "hunyadi": ("hunyadi_dynasty", ""), "rurikovich": ("rurikovich_dynasty", ""),
    "oldenburg": ("oldenburg_dynasty", ""), "savoy": ("savoy_dynasty", ""), "gonzaga": ("gonzaga_dynasty", ""),
    "trastamara": ("trastamara_dynasty", ""), "avis": ("avis_dynasty", ""), "lancaster": ("lancaster_dynasty", ""),
    "stewart": ("stewart_dynasty", ""), "burgundy": ("burgundy_dynasty", "burgundy valois_burgundy"),
    "dreux": ("dreux_dynasty", ""), "mecklenburg": ("mecklenburg_dynasty", ""), "askanier": ("askanier_dynasty", ""),
    "hessen": ("hessen_dynasty", ""), "wurttemberg": ("wurttemberg_dynasty", ""), "nassau": ("nassau_dynasty", "nassau orange"),
    "schauenburg": ("schauenburg_dynasty", ""), "egmond": ("egmond_dynasty", ""), "foix": ("foix_dynasty", ""),
    "deste": ("deste_dynasty", ""), "visconti": ("visconti_dynasty", ""), "sforza": ("sforza_dynasty", ""),
    "palaiologos": ("palaiologos_dynasty", ""), "brankovic": ("brankovic_dynasty", ""),
    "kotromanic": ("kotromanic_dynasty", ""), "draculesti": ("draculesti_dynasty", ""), "bonde": ("Bonde", ""),
    "romanov": ("romanov_dynasty", ""), "tudor": ("tudor_dynasty", ""),
}

LILIES = """colored_emblem = { texture = "ce_fleur_de_lis.dds" color1 = "yellow" color2 = "yellow"
    instance = { position = { 0.38 0.31 } scale = { 0.42 0.42 } }
    instance = { position = { 0.62 0.31 } scale = { 0.42 0.42 } }
    instance = { position = { 0.5 0.66 } scale = { 0.42 0.42 } } }"""
# Arms that differ from EU5's: the ones that this king bore in Poland, or ones
# that can still be read (or drawn at all) at the size of the shield.
OWN_ARMS = {
    "valois": 'color1 = "blue"' + LILIES,
    "bourbon": 'color1 = "blue"' + LILIES + ' colored_emblem = { texture = "ce_bend_thin_shield.dds" color1 = "red" color2 = "red" }',
    # a gold sheaf on a bend of blue, white and red
    "vasa": """color1 = "blue"
        colored_emblem = { texture = "ce_per_bend_shield.dds" color1 = "red" color2 = "blue" }
        colored_emblem = { texture = "ce_bend_shield.dds" color1 = "white" color2 = "white" }
        colored_emblem = { texture = "ce_wheat_garb_vasa_shield.dds" color1 = "yellow" color2 = "yellow"
            instance = { position = { 0.5 0.475 } scale = { 0.9 0.9 } } }""",
    # Saxony
    "wettin": """color1 = "black"
        colored_emblem = { texture = "ce_barry_10_shield.dds" color1 = "black" color2 = "yellow" }
        colored_emblem = { texture = "ce_bend_crancelin_saxony.dds" color1 = "green" color2 = "green"
            instance = { position = { 0.5 0.5 } scale = { 0.62 1.0 } } }""",
    "leszczynski": """color1 = "yellow"
        colored_emblem = { texture = "ce_bull_head_ringed.dds" color1 = "black" color2 = "yellow_pale" color3 = "white_secondary"
            instance = { position = { 0.5 0.475 } scale = { 0.9 0.9 } } }""",
    # Austria
    "habsburg": """color1 = "red"
        colored_emblem = { texture = "ce_solid.dds" color1 = "white" instance = { position = { 0.5 0.5 } scale = { 1.0 0.33 } } }""",
    # Bavaria
    "wittelsbach": 'color1 = "white" colored_emblem = { texture = "ce_lozengy_bend_shield.dds" color1 = "blue" color2 = "white" }',
    # The bars of EU5's version are masked to a half of the arms' own pattern.
    "draculesti": """color1 = "blue"
        colored_emblem = { texture = "ce_barry_08.dds" color1 = "yellow" color2 = "green"
            instance = { position = { 0.75 0.5 } scale = { 0.5 1.0 } } }
        colored_emblem = { texture = "ce_crescent_increscent_shield_charge.dds" color1 = "white" color2 = "white"
            instance = { position = { 0.355 0.265 } scale = { 0.425 0.425 } } }
        colored_emblem = { texture = "ce_star_06.dds" color1 = "yellow" color2 = "yellow"
            instance = { position = { 0.38 0.61 } scale = { 0.375 0.375 } } }""",
}


# ---------------- the lands ----------------
# EU5's Ruthenian flags have an arch with no room for a shield: there the
# archangel takes a quarter.
QUARTERED = {"PLC_ruthenia": ("POL", "LIT", "KIE", "POL"),
             "PLC_lithuania_ruthenia": ("LIT", "POL", "KIE", "LIT")}
# A flag of the land alone asks for nothing else.
LAND_CHECK = r"coa_def_(lithuanian|\w+_ownership)_trigger"
NOT_ABSOLUTE = "NOT = { AND = { coa_def_absolutism_age_5_trigger = yes coa_def_absolute_monarchy_trigger = yes } }"

def quartered(name, quarters):
    places = (("0.0", "0.0"), ("0.5", "0.0"), ("0.0", "0.5"), ("0.5", "0.5"))
    lines = [f"{name} = {{ # room for a shield in the middle", '\tpattern = "pattern_quarterly_flag.dds"',
             '\tcolor1 = "red"', '\tcolor2 = "white"']
    lines += [f'\tsub = {{ parent = "sub_{arms}" instance = {{ scale = {{ 0.5 0.5 }} offset = {{ {x} {y} }} }} }}'
              for arms, (x, y) in zip(quarters, places)]
    return "\n".join([*lines, '\tsub = { parent = "sub_quartered_plc" color1 = "yellow" color2 = "yellow" }', "}", ""])

def lands(script):
    return script.ranked("PLC", lambda trigger: all(re.fullmatch(LAND_CHECK, check)
                                                    for check in re.findall(r"(\w+)\s*=\s*yes", trigger)))

def add(script):
    script.coats += [quartered(f"{name}_quartered", quarters) for name, quarters in QUARTERED.items()]
    script.flag("POL", "POL", 1)  # EU5 has no list for Poland
    land_flags = lands(script)
    for house, (source, dynasties) in HOUSES.items():
        arms = OWN_ARMS.get(house)
        script.crown("POL", house, source, dynasties, [("POL", "")], arms)
        script.crown("PLC", house, source, dynasties, land_flags, arms, NOT_ABSOLUTE,
                     {name: f"{name}_quartered" for name in QUARTERED})
