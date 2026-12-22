"""One defined_text entry as a list of picks, and its EU4 text."""
from typing import NamedTuple, Optional

from parse_eu5 import Parser, tokenize
from trigger_translator import translate_trigger

ALWAYS = "always = yes"


class Pick(NamedTuple):
    """The key an entry gives when its EU4 condition holds (None: always).
    The first pick that holds wins."""
    key: str
    condition: Optional[str] = None

    def also(self, condition):
        """The same key under one more condition."""
        return Pick(self.key, "\n".join(filter(None, (self.condition, condition))) or None)


def translated(texts, report, label):
    """EU5 texts as picks; what EU4 cannot say is left out and reported."""
    out = []
    for text in texts:
        condition, why = (None, "") if text.trigger is None else translate_trigger(text.trigger)
        if why:
            report.append(f"{label}: key={text.key} UNMAPPED ({why})")
        else:
            out.append(Pick(text.key, None if condition == ALWAYS else condition))
    return out

def reachable(picks):
    """Without repeated picks and picks after an unconditional one."""
    out = []
    for pick in picks:
        if pick not in out:
            out.append(pick)
        if pick.condition is None:
            break
    return out

def parsed(condition):
    """The condition as nested blocks, for the simulator."""
    return Parser(tokenize(condition or ALWAYS)).parse_block()

def render(name, picks):
    lines = ["defined_text = {", f"\tname = {name}", ""]
    for key, condition in picks:
        lines += ["\ttext = {", f"\t\tlocalisation_key = {key}"]
        if condition:
            lines += ["\t\ttrigger = {", *("\t\t" + c.strip() for c in condition.split("\n")), "\t\t}"]
        lines += ["\t}", ""]
    return "\n".join([*lines, "}", "", ""])
