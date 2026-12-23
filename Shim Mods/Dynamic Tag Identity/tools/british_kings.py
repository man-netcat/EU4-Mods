"""Flags of Great Britain under Nassau (William III) and Hanover. Only EU4 has them.

Each version of the royal arms in EU5's list gets the shield of the king's house
in the middle, also after 1600, when the usual flag is the Union Jack. Under any
other house the usual flag stays.

ruler_shields.py paints the shields and calls add().
"""
import re

# name -> (EU5's arms, EU5 dynasties; "" is <name>_dynasty)
HOUSES = {"nassau": ("nassau_dynasty", "nassau orange"), "hanover": ("HAN", "")}
# The white horse alone: Hanover's full arms can't be read at this size.
OWN_ARMS = {
    "hanover": 'color1 = "red" colored_emblem = { texture = "ce_horse_salient_shield.dds" color1 = "white" color2 = "white" }',
}
# The flags that are not the royal arms: Union Jacks and republics.
NOT_ROYAL = r"\bcoa_def_(date_after_1600|(revolutionary_)?republic_trigger)\b"

def royal_arms(script):
    return script.ranked("GBR", lambda trigger: not re.search(NOT_ROYAL, trigger))

def add(script):
    versions = royal_arms(script)
    for house, (source, dynasties) in HOUSES.items():
        script.crown("GBR", house, source, dynasties, versions, OWN_ARMS.get(house))
