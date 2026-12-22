#!/usr/bin/env python3
"""Move conditions that repeat across customizable_localization/*.txt into
named scripted triggers, and write common/scripted_triggers/dti_triggers.txt.

EU4 loads scripted triggers before customizable localisation and expands them
when it reads a trigger, so an entry can use `dti_x_trigger = yes` anywhere.

Both porters call share() last. They write plain conditions; this step
simplifies them (a condition is never changed in meaning) and replaces every
repeated group with a trigger. A group takes the name of the EU5 trigger it
was ported from (coa_def_x_trigger -> dti_x_trigger), or a name from NAMED
or COMBINED below. To change what a shared trigger means, change the porter
and regenerate; never edit the generated file.

Usage:
  python3 tools/shared_triggers.py            # refold all files
  python3 tools/shared_triggers.py --report   # also list repeats with no name
"""
import glob, os, re, sys
from collections import Counter

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CL_GLOB = os.path.join(HERE, "customizable_localization", "*.txt")
OUT = os.path.join(HERE, "common", "scripted_triggers", "dti_triggers.txt")
PREFIX = "dti_"
MIN_USES = 2

# Repeated conditions that do not come from one EU5 trigger.
NAMED = {
    # cultures
    "latin_group": "OR = { culture_group = latin culture_group = french culture_group = iberian }",
    "japanese": "OR = { primary_culture = japanese primary_culture = togoku primary_culture = kyushuan }",
    "turkish": "OR = { primary_culture = turkish primary_culture = turkmeni }",
    "tatar": "OR = { primary_culture = kirgiz primary_culture = crimean }",
    "castilian": "OR = { primary_culture = castillian primary_culture = leonese }",
    "brythonic": "OR = { primary_culture = welsh primary_culture = cornish primary_culture = breton }",
    "scottish_country": "OR = { primary_culture = highland_scottish was_tag = SCO }",
    "welsh_country": "OR = { primary_culture = welsh was_tag = WLS }",
    "cornish_country": "OR = { primary_culture = cornish was_tag = CRN }",
    "irish_country": "OR = { primary_culture = irish primary_culture = highland_scottish was_tag = IRE }",
    "chinese_empire": "OR = { culture_group = east_asian has_reform = celestial_empire }",
    # governments and religion
    "revolutionary": "OR = { has_reform = revolutionary_republic has_reform = revolutionary_republic_reform"
                     " has_reform = junior_revolutionary_republic_reform }",
    "daimyo": "OR = { primary_culture = japanese primary_culture = togoku primary_culture = kyushuan }"
              " has_reform = daimyo",
    "shogunate": "OR = { primary_culture = japanese primary_culture = togoku primary_culture = kyushuan }"
                 " has_reform = shogunate",
    "theocratic": "OR = { government = theocracy has_reform = feudal_theocracy }",
    "christian_theocracy": "government = theocracy religion_group = christian",
    "dharmic_theocracy": "government = theocracy religion_group = eastern",
    "imperial_republic": "government_rank = 3 government = republic",
    "protestant": "OR = { religion = protestant religion = reformed religion = anglican }",
    "late_absolute_monarchy": "is_year = 1637 government = monarchy has_reform = absolutist_france_reform",
    "early_modern_republic": "OR = { is_year = 1537 government = republic }",
    # dynasties
    "valois_houses": 'OR = { dynasty = "de Valois" dynasty = "de Bourgogne" }',
    "valois_anjou_houses": 'OR = { dynasty = "de Valois" dynasty = "de Valois-Anjou" }',
    "valois_or_angevine": 'OR = { dynasty = "de Valois" dynasty = "d\'Anjou" }',
    "late_capetian_houses": 'OR = { dynasty = "d\'Anjou" dynasty = "Artois" dynasty = "de Bourbon"'
                            ' dynasty = "Capetian" dynasty = "de Valois" dynasty = "de Bourgogne" }',
    "genghisid_houses": 'OR = { dynasty = "Genghisid" dynasty = "Giray" }',
    "timurid_dynasty": 'dynasty = "Timurid"',
    "ottoman_dynasty": 'dynasty = "Osmanoglu"',
    "hohenzollern_dynasty": 'dynasty = "von Hohenzollern"',
    "jagiellon_dynasty": 'dynasty = "Jagiellon"',
    "wittelsbach_ruler": 'dynasty = "von Wittelsbach"',
    "percy_dynasty": 'dynasty = "Percy"',
    "lang_dynasty": 'dynasty = "Lang"',
    "rinpungpa_dynasty": 'dynasty = "Rinpungpa"',
    "marinid_morocco": 'tag = MOR dynasty = "Marinid" religion_group = muslim',
    "saadi_morocco": 'tag = MOR dynasty = "Saadi" religion_group = muslim',
    "zayyanid_tlemcen": 'tag = TLC dynasty = "Zayyanid" religion_group = muslim',
    "hafsid_tunis": 'tag = TUN dynasty = "Hafsid" religion_group = muslim',
    "nasrid_granada": 'tag = GRA dynasty = "Nasrid" religion_group = muslim',
    # dates and land
    "wars_of_the_roses": "is_year = 1455",
    "owns_french_land": "any_owned_province = { region = france_region }",
    "kiev_subject": "any_subject_country = { owns = 280 } any_subject_country = { tag = KIE }",
    # groups of countries
    "BYZ_ensign": "exists = BYZ overlord = { tag = BYZ }",
    "despotate_tags": "OR = { tag = SER tag = EPI tag = MOE tag = LOV tag = DOB }",
    "american_republic_tags": "OR = { tag = USA tag = MEX }",
}
# Repeats built from other shared triggers.
COMBINED = {
    "french_arms": "OR = { dti_capetian_trigger = yes dti_FRA_ensign_trigger = yes }",
    "three_fleurs": "OR = { dti_capetian_trigger = yes dti_FRA_ensign_trigger = yes }"
                    " dti_discovery_age_3_trigger = yes",
    "habsburg_arms": "OR = { dti_HAB_ensign_trigger = yes dti_habsburg_dynasty_trigger = yes }",
    "spanish_arms": "OR = { dti_ARA_ensign_trigger = yes dti_CAS_ensign_trigger = yes"
                    " dti_aragon_dynasty_trigger = yes dti_castile_dynasty_trigger = yes }",
    "sicilian_arms": "OR = { dti_sicily_ownership_trigger = yes dti_aragonese_sicily_trigger = yes }",
    "overseas_colonies": "OR = { dti_american_colonies_trigger = yes dti_african_colonies_trigger = yes }",
    "british_subject": "OR = { dti_GBR_ensign_trigger = yes dti_ENG_ensign_trigger = yes"
                       " dti_SCO_ensign_trigger = yes }",
}

# ---------------- condition trees ----------------
# leaf: (key, op, value); block: (key, children)
_TOKEN = re.compile(r'"[^"]*"|[{}]|[<>!]=|[=<>]|[^\s{}=<>"]+')

def parse(text):
    toks = _TOKEN.findall(re.sub(r"#[^\n]*", "", text))
    pos = 0
    def block():
        nonlocal pos
        out = []
        while pos < len(toks) and toks[pos] != "}":
            key, op = toks[pos], toks[pos + 1]
            pos += 2
            if toks[pos] == "{":
                pos += 1
                out.append((key, block()))
                pos += 1
            else:
                out.append((key, op, toks[pos]))
                pos += 1
        return tuple(out)
    tree = block()
    if pos != len(toks):
        raise ValueError(f"unbalanced trigger: {text[:80]}")
    return tree

def fmt(n):
    if len(n) == 3:
        return " ".join(n)
    return f"{n[0]} = {{ " + " ".join(fmt(c) for c in n[1]) + " }"

def ident(n):
    """Order-free identity of a condition."""
    return n if len(n) == 3 else (n[0], frozenset(ident(c) for c in n[1]))

def leaves(n):
    return 1 if len(n) == 3 else sum(leaves(c) for c in n[1])

NEVER = ("is_year", "=", "9999")  # the porters' "always false"

def _simplify_children(children, joiner):
    """Flatten, deduplicate and absorb the children of an AND or an OR."""
    other = "OR" if joiner == "AND" else "AND"
    flat = []
    for c in children:
        c = simplify(c)
        flat.extend(c[1] if len(c) == 2 and c[0] == joiner else [c])
    out, seen = [], set()
    for c in flat:
        if ident(c) not in seen:
            seen.add(ident(c))
            out.append(c)
    # A or (A and B) = A;  A and (A or B) = A
    out = [c for c in out if not (len(c) == 2 and c[0] == other and
                                  any(ident(x) in seen for x in c[1]))]
    if joiner == "OR":
        out = [c for c in out if c != NEVER] or [NEVER]
    elif NEVER in out:
        out = [NEVER]
    return tuple(out)

def simplify(n):
    if len(n) == 3:
        return n
    key, children = n
    if key in ("AND", "OR"):
        children = _simplify_children(children, key)
        return children[0] if len(children) == 1 else (key, children)
    if key in ("NOT", "has_opinion"):
        return (key, tuple(simplify(c) for c in children))
    return (key, _simplify_children(children, "AND"))

def simplify_list(conds):
    return _simplify_children(conds, "AND")

# ---------------- shared triggers ----------------
def _read(path):
    with open(path, encoding="latin-1", newline="") as f:
        return f.read()

def _blocks(text, opener):
    """(name, start, end) of the body of each `opener { ... }`."""
    for m in re.finditer(opener, text):
        depth, i = 1, m.end()
        while depth:
            m2 = re.compile(r'"[^"\n]*"|#[^\n]*|[{}]').search(text, i)
            i = m2.end()
            depth += {"{": 1, "}": -1}.get(m2.group(), 0)
        yield (m.group(1) if m.groups() else None), m.end(), i - 1

def definitions(path=OUT):
    if not os.path.exists(path):
        return {}
    text = _read(path)
    return {n: parse(text[a:b]) for n, a, b in _blocks(text, r"(?m)^(\w+) = \{")}

def expand(conds, defs):
    out = []
    for c in conds:
        if len(c) == 2:
            out.append((c[0], expand(c[1], defs)))
        elif c[0] in defs:
            body = expand(defs[c[0]], defs)
            node = body[0] if len(body) == 1 else ("AND", body)
            out.append(node if c[2] == "yes" else ("NOT", (node,)))
        else:
            out.append(c)
    return tuple(out)

def _map_triggers(text, fn):
    out, last = [], 0
    for _, a, b in _blocks(text, r"\btrigger\s*=\s*\{"):
        old = parse(text[a:b])
        new = fn(old)
        if new == old:
            continue
        indent = re.search(r"[ \t]*$", text[:b]).group()
        out += [text[last:a], "\n", "".join(f"{indent}{fmt(c)}\n" for c in new), indent]
        last = b
    return "".join(out) + text[last:]

def _drop_unreachable(text):
    """Remove texts whose condition repeats an earlier one: the first wins."""
    out, last = [], 0
    for _, a, b in _blocks(text, r"\bdefined_text\s*=\s*\{"):
        seen = set()
        for m in re.finditer(r"[ \t]*\btext\s*=\s*\{", text[a:b]):
            start = a + m.start()
            _, ta, tb = next(_blocks(text[start:b], r"\btext\s*=\s*\{"))
            body = text[start + ta:start + tb]
            conds = [parse(body[x:y]) for _, x, y in _blocks(body, r"\btrigger\s*=\s*\{")]
            key = ident(("AND", conds[0] if conds else ()))
            if key in seen:
                end = re.compile(r"\}[ \t]*\r?\n(?:[ \t]*\r?\n)?").match(text, start + tb)
                out.append(text[last:start])
                last = end.end() if end else start + tb + 1
            seen.add(key)
    return "".join(out) + text[last:]

class Folder:
    def __init__(self, library):
        # Largest first, so a group is not broken up by a smaller one.
        self.items = sorted(library.items(), key=lambda kv: (-sum(map(leaves, kv[1])), kv[0]))
        self.pats = []
        self.single = {c[0]: n for n, c in library.items() if len(c) == 1 and len(c[0]) == 3}
        for name, conds in self.items:
            node = conds[0] if len(conds) == 1 else ("AND", conds)
            self.pats.append((name, node, ident(node),
                              frozenset(ident(c) for c in node[1]) if node[0] in ("AND", "OR") else None))

    def _group(self, children, joiner, skip):
        """Replace members of an AND/OR that together form a shared trigger."""
        for name, node, _, members in self.pats:
            if name == skip or node[0] != joiner or members is None:
                continue
            ids = [ident(c) for c in children]
            if members <= set(ids):
                at = min(i for i, x in enumerate(ids) if x in members)
                kept = [(i, c) for i, c in enumerate(children) if ids[i] not in members]
                children = tuple([c for i, c in kept if i < at] + [(name, "=", "yes")] +
                                 [c for i, c in kept if i > at])
        return children

    def node(self, n, skip=None):
        if len(n) == 3:
            name = self.single.get(n)
            return (name, "=", "yes") if name and name != skip else n
        me = ident(n)
        for name, _, pid, _ in self.pats:
            if name != skip and pid == me:
                return (name, "=", "yes")
        key, children = n
        if key == "has_opinion":
            return n
        if key != "NOT":
            children = self._group(children, "OR" if key == "OR" else "AND", skip)
        # An OR of several houses is itself a list: keep it readable.
        listed = key == "OR" and sum(c[0] == "dynasty" for c in children) > 1
        children = tuple(c if listed and c[0] == "dynasty" else self.node(c, skip)
                         for c in children)
        if key in ("AND", "OR") and len(children) == 1:
            return children[0]
        return (key, children)

    def conds(self, conds, skip=None):
        return tuple(self.node(c, skip) for c in self._group(conds, "AND", skip))

    def definition(self, name, conds):
        # A trigger may use smaller triggers, never itself.
        return self.conds(conds, skip=name) if len(conds) > 1 else \
            tuple(self._inside(c, name) for c in conds)

    def _inside(self, n, skip):
        return self.node(n, skip)

def refs(conds, library):
    for c in conds:
        if len(c) == 2:
            yield from refs(c[1], library)
        elif c[0] in library:
            yield c[0]

def library():
    """name -> simplified conditions, from EU5's own triggers and NAMED."""
    import port_eu5_flags as pf
    lib, by_id = {}, {}
    named = {f"{PREFIX}{n}_trigger": parse(t) for n, t in NAMED.items()}
    given = set(named)
    sentinel, pf.OR_SENTINEL = pf.OR_SENTINEL, True
    try:
        for name in sorted(pf.SCRIPTED, key=lambda n: (len(n), n)):
            if not name.startswith("coa_"):
                continue
            pf.SAVED_SCOPES.clear()
            pf.CURRENT_CTAG[0] = None
            try:
                conds = pf.translate_cond(name, "=", "yes", 0, set())
            except (pf.Unmapped, AttributeError, TypeError, ValueError, KeyError):
                continue
            named.setdefault(PREFIX + re.sub(r"^coa_(def_)?", "", name), parse(" ".join(conds)))
    finally:
        pf.OR_SENTINEL = sentinel
    for n, t in COMBINED.items():
        named[f"{PREFIX}{n}_trigger"] = expand(parse(t), named)
    for name, conds in named.items():
        conds = simplify_list(conds)
        node = ident(("AND", conds))
        # A single check is worth a name when it is a house or a date, or
        # when it was given one above.
        worth = (sum(map(leaves, conds)) >= 2 or name in given or
                 (conds and conds[0][0] in ("dynasty", "is_year") and conds[0] != NEVER))
        if worth and node not in by_id:
            by_id[node] = name
            lib[name] = conds
    return lib

def share(report=False):
    old = definitions()
    texts = {}
    for path in sorted(glob.glob(CL_GLOB)):
        texts[path] = _drop_unreachable(
            _map_triggers(_read(path), lambda c: simplify_list(expand(c, old))))
    trees = [parse(t[a:b]) for t in texts.values() for _, a, b in _blocks(t, r"\btrigger\s*=\s*\{")]
    lib = library()
    while True:  # drop triggers that are not shared
        folder = Folder(lib)
        defs = {n: folder.definition(n, c) for n, c in lib.items()}
        uses = Counter(r for t in trees for r in refs(folder.conds(t), lib))
        live, todo = set(), list(uses)
        while todo:
            n = todo.pop()
            if n not in live:
                live.add(n)
                inner = list(refs(defs[n], lib))
                uses.update(inner)
                todo += inner
        keep = {n: c for n, c in lib.items() if uses[n] >= MIN_USES}
        if len(keep) == len(lib):
            break
        lib = keep
    for path, text in texts.items():
        new = _map_triggers(text, folder.conds)
        if new != _read(path):
            with open(path, "w", encoding="latin-1", newline="") as f:
                f.write(new)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    lines = ["### Generated by tools/shared_triggers.py: conditions shared by the entries in",
             "### customizable_localization/. Change the porters and regenerate; do not edit this file.", ""]
    order = []
    def place(n):  # a trigger comes after the ones it uses
        if n not in order:
            for r in refs(defs[n], lib):
                place(r)
            order.append(n)
    for n in sorted(lib):
        place(n)
    for n in order:
        lines += [f"{n} = {{"] + ["\t" + fmt(c) for c in defs[n]] + ["}", ""]
    with open(OUT, "w", encoding="latin-1", newline="") as f:
        f.write("\n".join(lines))
    print(f"shared triggers: {len(lib)}, used {sum(uses[n] for n in lib)} times -> {OUT}")
    if report:
        rep = Counter()
        def walk(conds):
            for c in conds:
                if len(c) == 2 and c[0] != "has_opinion":
                    if c[0] in ("AND", "OR"):
                        rep[c] += 1
                    walk(c[1])
                elif c[0] in ("dynasty", "is_year"):
                    rep[c] += 1
        for t in trees:
            walk(folder.conds(t))
        for n, k in rep.most_common():
            if k >= MIN_USES:
                print(k, fmt(n))

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    share("--report" in sys.argv)
