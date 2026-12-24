"""Which EU5 country an EU4 tag is: tools/tag_index.tsv, reviewed by hand.

  bound    the EU5 country (or one version of it, CHI_Ming); empty when EU5
           has none: the EU5 country with the same code is then another one
  defkey   the arms that it has without a flag list
  source   where those are: scripted in EU5 or EU5-1444, made from templates
           there, or not in EU5 at all (template-EU4ctx: EU4's flag stays;
           template-own: drawn in colonial_arms/formable_arms.txt)
  verdict  the reason
To change what a tag is, change its row, then regenerate.
"""
import csv, os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _index():
    with open(os.path.join(HERE, "tools", "tag_index.tsv"), encoding="utf-8") as f:
        return {row["tag"]: row for row in csv.DictReader(f, delimiter="\t")}

def _tags_by_code():
    """EU5 code -> the EU4 tags bound to it. A condition on the code
    (tag = GLH) has to hold for all of them (GLH and GOL)."""
    out = {}
    for tag, row in TAG_INDEX.items():
        for code in {row["bound"], row["bound"].split("_")[0]} - {""}:
            out.setdefault(code, []).append(tag)
    return {code: sorted(tags) for code, tags in out.items()}

TAG_INDEX = _index()
INV_BOUND = _tags_by_code()
