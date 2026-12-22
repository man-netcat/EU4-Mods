#!/usr/bin/env python3
"""Generate localisation/zz_eu5_base_names_l_english.yml: for every EU4
tag, base name (and adjective) overridden with the EU5 name of its bound
code (per tools/tag_index.tsv), so EU5 names are the in-game base names.
Priority per bound code: EU5-1444 loc > EU5 vanilla loc > EU5-1444 setup
name. Emits only values that differ from EU4 vanilla loc and are not
placeholders/literal-code artifacts. Dynamic-name entries (shim) still
take precedence over these base names when they resolve.
"""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import port_eu5_names as pn
import port_eu5_flags as pf

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def placeholder(v):
    # EU5 scripted loc values ("$liege$", "$dali_province$", "[ROOT...]")
    # cannot render in EU4: skip them so the EU4 name remains.
    return not v or len(v) < 2 or bool(re.fullmatch(r"\$[A-Za-z0-9_]+\$", v)) or "[" in v

def main():
    index = {}
    with open(os.path.join(HERE, "tools", "tag_index.tsv")) as f:
        hdr = f.readline().rstrip("\n").split("\t")
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) == len(hdr):
                index[p[0]] = dict(zip(hdr, p))
    eu4_loc = pn.load_loc(sorted(glob.glob(f"{pf.EU4_GAME}/localisation/*_l_english.yml")))
    eu5_vanilla = {}
    for p in sorted(glob.glob(f"{pn.EU5_LOC}/*.yml")):
        eu5_vanilla.update(pn.load_loc([p]))
    eu5_mod = {}
    for p in sorted(glob.glob(f"{pn.MOD_LOC}/*.yml")):
        eu5_mod.update(pn.load_loc([p]))
    setup = {}
    for p in sorted(glob.glob(f"{pf.EU5_MOD}/in_game/setup/countries/*tags.info")):
        for line in open(p, errors="ignore"):
            m = re.match(r"^([A-Z0-9]{3,})\s*-\s*(.+)$", line.strip())
            if m: setup[m.group(1)] = m.group(2)

    def eu5_value(key):
        for src in (eu5_mod.get(key), eu5_vanilla.get(key)):
            if src and not placeholder(src):
                return src
        return None

    def eu5_1444_value(key):
        src = eu5_mod.get(key)
        return src if src and not placeholder(src) else None

    # EU5-1444 setup countries by normalized name: candidate code when the
    # bound code has no EU5-1444 loc (same-code collisions like AMA/Armagh
    # vs AMO/Amago, PAT/Patras vs PTI/Pattani, TTI/Otaheite vs TSU/Tsutsui).
    def norm_name(s):
        import unicodedata
        return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())

    setup_by_normname = {}
    for code, nm in setup.items():
        setup_by_normname.setdefault(norm_name(nm), []).append(code)
    # codes that actually have an EU5-1444 setup entry (tags.info is partial)
    setup_codes_1444 = set()
    for p in sorted(glob.glob(f"{pf.EU5_MOD}/in_game/setup/countries/*.txt")):
        for line in open(p, errors="ignore"):
            m = re.match(r"^(?:REPLACE:)?([A-Z]{3})\s*=\s*\{", line)
            if m: setup_codes_1444.add(m.group(1))

    # EU5 setup government classes (10_countries includes) + EU4 governments
    # (history heads): name-code selection by government-form match. The
    # flag binding (tag_index bound) can point at a same-city country of a
    # different form (EU4 ALS theocracy bound to EU5 SFC republic; the EU5
    # bishopric is ALS itself, "Strasbourgum").
    setup_info = pf.setup_country_info()
    eu4_gov = {}
    for _tag in index:
        for _p in sorted(glob.glob(f"{pf.EU4_GAME}/history/countries/{_tag} - *.txt")):
            _head = re.split(r"(?m)^\d{3,4}\.\d+\.\d+\s*=", open(_p, errors="ignore").read())[0]
            _m = re.search(r"(?m)^\s*government\s*=\s*([a-z_]+)", _head)
            if _m:
                eu4_gov[_tag] = _m.group(1)
                break

    keep_eu4 = set()
    with open(os.path.join(HERE, "tools", "keep_eu4_names.txt"), encoding="utf-8") as f:
        for line in f:
            if line.split("#")[0].strip():
                keep_eu4.add(line.split()[0])
    sharing = {}
    for tag, row in index.items():
        sharing.setdefault(row["bound"], []).append(tag)

    lines = ["l_english:", " # EU5 base names per bound mapping (tools/make_eu5_base_names.py)."]
    n_names = n_adjs = 0
    for tag in sorted(index):
        # Keep iconic EU4 names containing "Order" (Teutonic Order,
        # Livonian Order): EU5 loc names for these are bare people-names
        # ("Teutons", "Livonia") that read wrong as display names.
        if "order" in re.findall(r"[a-z]+", (eu4_loc.get(tag) or "").lower()):
            continue
        # Companion tags keep the names their own mod gives them, unless the
        # EU5 name was accepted for them (Upper Palatinate -> Neumarkt).
        if tag in pf.HISTORICAL_BOUND and not index[tag]["verdict"].startswith("OK-accepted"):
            continue
        if tag in keep_eu4:
            continue
        bound = index[tag]["bound"]
        if not bound:
            continue
        # EU5-1444-first name source selection:
        # - bound code has a 1444 loc AND is a 1444 setup country: use it,
        #   unless its name is a different country (norm mismatch) and an
        #   exact-norm candidate exists (TTI=Otaheite/Tahiti vs TSU/Tsutsui).
        # - bound code absent from 1444 setup: its 1444 loc (if any) is a
        #   leftover vanilla copy for a different country (MOE 'Achaea'):
        #   prefer an exact-norm candidate (ACH 'Morea' setup name).
        eu4nm_norm = norm_name(eu4_loc.get(tag, ""))
        cand = next((c for c in setup_by_normname.get(eu4nm_norm, [])
                     if c != bound and (eu5_1444_value(c) or setup.get(c))), None)
        b1444 = eu5_1444_value(bound)
        # Tags moved onto an EU5 country that others use too (Kikondja,
        # Kalundwe and Kazembe -> Luba) share its flag, not its name.
        if (index[tag]["verdict"].startswith("OK-rebound") and len(sharing[bound]) > 1
                and norm_name(b1444 or eu5_value(bound)) != eu4nm_norm):
            continue
        use_cand = False
        if cand:
            if not b1444:
                use_cand = bound not in setup_codes_1444
            elif norm_name(b1444) != eu4nm_norm and norm_name(eu5_1444_value(cand) or setup.get(cand, "")) == eu4nm_norm:
                use_cand = True
        name_code = cand if use_cand else bound
        # Government-form match (theocracies): bound code is a different
        # form of the same place (loc name equals EU4 name, EU5 gov class
        # is not theocracy) while the same-code EU5 country is the
        # theocracy form (bishopric includes): use its EU5 name.
        _gov_override = False
        if not use_cand and bound != tag and eu4_gov.get(tag) == "theocracy":
            _bcls = pf.eu5_gov_class(setup_info.get(bound, {}).get("includes", []))
            _scls = pf.eu5_gov_class(setup_info.get(tag, {}).get("includes", []))
            _bloc = b1444 or eu5_value(bound)
            if (_bcls and _bcls != "theocracy" and _scls == "theocracy" and _bloc
                    and norm_name(_bloc) == eu4nm_norm):
                use_cand = True; cand = tag; name_code = tag; _gov_override = True
        if use_cand:
            v = eu5_1444_value(cand) or setup.get(cand)
            if v is None and _gov_override:
                v = eu5_value(cand)
        else:
            v = b1444 or eu5_value(bound)
            if v is None and bound in setup and not placeholder(setup[bound]) and setup[bound] != bound:
                v = setup[bound]
        if v and v != eu4_loc.get(tag) and v != name_code:
            lines.append(f' {tag}:0 "{v.replace(chr(92), chr(92)*2).replace(chr(34), chr(92)+chr(34))}"')
            n_names += 1
        adj = eu5_1444_value(name_code + "_ADJ") or eu5_value(name_code + "_ADJ")
        if adj and adj != eu4_loc.get(tag + "_ADJ") and adj != bound + "_ADJ":
            lines.append(f' {tag}_ADJ:0 "{adj.replace(chr(92), chr(92)*2).replace(chr(34), chr(92)+chr(34))}"')
            n_adjs += 1
    out = os.path.join(HERE, "localisation", "zz_eu5_base_names_l_english.yml")
    with open(out, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines) + "\n")
    print(f"wrote {out}: names={n_names} adjectives={n_adjs}")

if __name__ == "__main__":
    main()
