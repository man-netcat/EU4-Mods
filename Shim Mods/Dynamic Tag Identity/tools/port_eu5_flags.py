#!/usr/bin/env python3
"""Port EU5 dynamic flags to EU4 Dynamic Names Core data.

Inputs (EU5 install + the EU5-1444 mod),
outputs (in this mod):
  customizable_localization/dynamic_flags_eu5.txt  (flag_<TAG> defined_text entries)
  gfx/flags/<coa_key>.tga                           (192x128 wide, converted from EU5 renders)
  tools/port_report.txt                             (unmapped triggers/definitions)

EU5 flag_definitions are priority-ordered with scripted `coa_def_*` triggers.
We expand scripted triggers, translate EU5 trigger syntax to EU4, sort by
priority descending (first match wins in EU4 defined_text, last = fallback).

Render PNGs are expected in EU5FLAGS_DIR (paths.ini eu5flags_dir, produced
by the Go exporter built from kaiser-chris/pdx-flag-builder). All machine
paths come from paths.ini / env vars via tools/modpaths.py.

Run from the mod root:  python3 tools/port_eu5_flags.py [--dry-run]
"""
import collections, glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modpaths
from eu4_data import *
from eu5_data import *
from eu5_vocabulary import *
from tag_bindings import *
from trigger_translator import *
from parse_eu5 import flag_defs_from, parse_file

EU5FLAGS_DIR = modpaths.optional("eu5flags_dir")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------- generation ----------------
def get_scalar(fd, key, default=None):
    v = fd.get(key)
    if not v: return default
    x = scalar(v)
    return x[1].strip('"') if isinstance(x, tuple) else x

def flag_text_entry(name, body):
    lines = ["defined_text = {", f"\tname = {name}", ""]
    for coa, text in body:
        lines.extend(["\ttext = {", f"\t\tlocalisation_key = {coa}"])
        if text != "always = yes":
            indented = "\n".join("\t\t" + line.strip() for line in text.split("\n"))
            lines.extend(["\t\ttrigger = {", indented, "\t\t}"])
        lines.extend(["\t}", ""])
    return lines + ["}", ""]


def main():
    dry = "--dry-run" in sys.argv
    revolutionary_only = "--revolutionary-only" in sys.argv
    # load definitions: vanilla then 1444 (REPLACE overwrites list)
    lists = {}  # tag -> list of raw definition dicts in load order
    replaced = set()
    for path in [f"{EU5_GAME}/main_menu/common/flag_definitions/00_flag_definitions.txt",
                 f"{EU5_MOD}/main_menu/common/flag_definitions/000_1444_flag_definitions.txt"]:
        parsed = parse_file(path)
        for name, is_rep, fd in flag_defs_from(parsed):
            if is_rep and name not in replaced:
                lists[name] = []
                replaced.add(name)
            lists.setdefault(name, []).append(fd)
    # Renderable defs: scripted bodies loadable by our composer
    # (incl. EU5-1444-added defs with no EU5 PNG, e.g. MFA_paleologos).
    try:
        import coa_compose as _cc0
        _renderable_defs = set(_cc0.load_defs().keys())
    except Exception:
        _renderable_defs = set()
    # template lists: name -> first coa key
    templates = {}
    for p in glob.glob(f"{EU5_GAME}/main_menu/common/coat_of_arms/template_lists/coa_templates.txt") + glob.glob(f"{EU5_MOD}/main_menu/common/coat_of_arms/template_lists/coa_templates.txt"):
        try: tp = parse_file(p)
        except Exception: continue
        def walk(node):
            if isinstance(node, dict):
                for k, vals in node.items():
                    if k.startswith("template_"):
                        best, bestw = None, -1
                        for v in vals:
                            if isinstance(v, dict):
                                for kk, vv in v.items():
                                    try: w = int(kk)
                                    except Exception: continue
                                    for x in (vv if isinstance(vv, list) else [vv]):
                                        if isinstance(x, str) and x and w > bestw:
                                            best, bestw = x.strip('"'), w
                        if best: templates[k] = best
                    for v in vals if isinstance(vals, list) else []:
                        walk(v)
            elif isinstance(node, list):
                for x in node: walk(x)
        walk(tp)
    print("template lists resolved:", len(templates))
    default_defs = lists.get("DEFAULT", [])
    out_lines = []
    revolutionary_lines = []
    report = []
    needed_coa = {}  # EU4 file stem -> EU5 coat-of-arms key
    tags_done = 0

    def translate_fd(fd):
        coa_raw = get_scalar(fd, "coa")
        if coa_raw is None: return None
        if isinstance(fd.get("coa"), list) and isinstance(scalar(fd["coa"]), tuple):
            tname = scalar(fd["coa"])[1].strip('"')
            coa = templates.get(tname)
            if not coa: return ("template " + tname)
        else:
            coa = str(coa_raw).strip('"')
        prio = get_scalar(fd, "priority", "0")
        try: prio_i = int(str(prio))
        except Exception: prio_i = 0
        # EU5-1444 raises the broad Valois rule above its dated variant.
        # Keep EU5's ordering so the three-fleurs rule can match first.
        if coa == "ANJ_valois":
            prio_i = 3
        trig_node = as_block(fd.get("trigger", []))
        if coa == "BLG_guelphs":
            # EU5 gives Bologna's Guelph arms (Angevin chief) to Ghibellines.
            trig_node = {"coa_def_guelphs_trigger": ["yes"]}
        if coa in ("PLC_lithuania_ruthenia_coa", "PLC_ruthenia_coa") and isinstance(trig_node, dict):
            # Coa variants: drop only the culture gate (EU4 PLC culture
            # is polish in vanilla/CL); absolutist/year gates stay EU5.
            trig_node = {k: v for k, v in trig_node.items() if "primary_culture" not in repr(v)}
        elif coa in ("PLC_ruthenia", "PLC_lithuania_ruthenia_novgorod", "PLC_lithuania_ruthenia") and isinstance(trig_node, dict):
            # Plain ruthenia variants: Kiev-as-subject only (direct
            # ownership leaves the regular flag in place; the variant
            # marks Kiev held as a subject). EU4-compatible gates only.
            _subj = {"AND": [{"any_subject_or_below": [{"owns": ["location:kyiv"]}]},
                             {"any_subject_or_below": [{"this": ["c:KIE"]}]}]}
            if coa == "PLC_lithuania_ruthenia_novgorod":
                # The Novgorod gate is a scripted-trigger reference whose
                # *name* (not its value) carries "novgorod": keep it so the
                # variant stays stricter than the plain Ruthenia flag.
                for _k, _v in trig_node.items():
                    if "310" in repr(_v) or "novgorod" in _k or "novgorod" in repr(_v):
                        _subj["AND"].append(_v if isinstance(_v, dict) else {_k: _v})
                        break
            trig_node = _subj
        # EU4's dynasty already uses the heir during a regency. Translating
        # the two EU5 branches separately repeats the same country check,
        # and has_heir would check for a successor to the child in regency.
        _dyn_key = None
        for _dk in ("wittelsbach_dynasty", "hohenzollern_brandenburg_dynasty"):
            _d = f"dynasty:{_dk}"
            if trig_node == {
                "exists": [_d],
                "OR": [{"AND": [
                    {"has_ruler": ["yes"], "ruler.dynasty@OP@?=": [_d]},
                    {"has_ruler": ["no"], "has_heir": ["yes"],
                     "heir.dynasty@OP@?=": [_d]},
                ]}],
            }:
                _dyn_key = _dk
        if _dyn_key:
            text, why = f'dynasty = "{DYNASTY_MAP[_dyn_key]}"', ""
        elif trig_node:
            text, why = translate_trigger(trig_node)
        else:
            text, why = "always = yes", ""
        return (prio_i, coa, text, why)

    default_rows = []
    for fd in default_defs:
        r = translate_fd(fd)
        if r is None: continue
        if isinstance(r, str):
            report.append(f"DEFAULT: {r} unresolved"); continue
        default_rows.append(r)
        if r[2] is None:
            report.append(f"DEFAULT: coa={r[1]} prio={r[0]} UNMAPPED ({r[3]})")

    # SKIP_TAGS / TAG_REMAP defined at module level (shared with name porter).
    base_map = {}  # EU4 tag -> EU5 default coa key (for <TAG>.tga base flags)
    for eu5_tag in sorted(lists.keys()):
        tag = TAG_REMAP.get(eu5_tag, eu5_tag)
        if eu5_tag == "DEFAULT" or tag not in EU4_TAGS or (eu5_tag in SKIP_TAGS and eu5_tag not in TAG_REMAP):
            continue
        row = TAG_INDEX.get(tag)
        if row and not row["bound"]:
            continue
        if eu5_tag in HISTORICAL_BOUND and INDEX_BOUND.get(eu5_tag) not in (None, eu5_tag):
            # Cross-code HET bind: this EU5 list is a different country
            # (e.g. EU5 KRN is a SE-Asian pop, HET KRN is Carniola -> CAR).
            # Skip it; the bound code's list is unreachable here (its EU4
            # tag is the HET code), so the bound tag gets a static stem.
            continue
        if tag in FLAG_TIE:
            # Flag-only tie (e.g. TUS->FLO): the tie def always wins; do
            # not emit the EU5 list's entry for this tag (its variants
            # would override the tie at runtime).
            continue
        rows = []
        for fd in lists[eu5_tag]:
            r = translate_fd(fd)
            if r is None: continue
            if isinstance(r, str):
                report.append(f"{tag}: {r} unresolved"); continue
            rows.append(r)
        tag_rows = list(rows)
        # EU5 default flag: lowest-priority unconditional definition,
        # else lowest-priority definition overall (tag's own list only).
        always_rows = [r for r in tag_rows if r[2] == "always = yes"]
        pool = always_rows if always_rows else tag_rows
        if pool:
            base_map[tag] = min(pool, key=lambda r: r[0])[1]
        rows.extend(r for r in default_rows if r[2] is not None)
        rows.sort(key=lambda r: -r[0])
        # build defined_text body
        body = []
        seen_coa = set()
        stems = FLAG_STEMS.get(tag, {})
        for prio, coa, text, why in rows:
            if text is None:
                report.append(f"{tag}: coa={coa} prio={prio} UNMAPPED ({why})")
                continue
            if coa in seen_coa: continue
            seen_coa.add(coa)
            if not os.path.exists(os.path.join(EU5FLAGS_DIR, coa + ".png")) and coa not in _renderable_defs:
                # No EU5 PNG and no scripted def body our composer can
                # render (EU5 generates it procedurally at runtime):
                # skip the entry instead of a dead reference.
                report.append(f"{tag}: coa={coa} prio={prio} MISSING-RENDER skipped")
                continue
            stem = stems.get(coa, coa)
            needed_coa[stem] = coa
            body.append((stem, text))
        if not body:
            continue
        # fallback: ensure last is unconditional text. Use the EU5
        # unconditional row's coa (e.g. NAP_civic), not the tag name: the
        # unconditional row may have been deduped by a triggered row with
        # the same coa at higher priority.
        if body[-1][1] != "always = yes":
            unc = [r for r in tag_rows if r[2] == "always = yes"]
            fb_coa = max(unc, key=lambda r: r[0])[1] if unc else tag
            if fb_coa in _renderable_defs or os.path.exists(os.path.join(EU5FLAGS_DIR, fb_coa + ".png")):
                stem = stems.get(fb_coa, fb_coa)
                needed_coa[stem] = fb_coa
                body.append((stem, "always = yes"))
            else:
                body.append((tag, "always = yes"))
        out_lines.extend(flag_text_entry(f"flag_{tag}", body))
        # A normal republic or base fallback must never displace EU4's tricolor.
        # Keep the existing priority and other requirements of explicit reform rows.
        legacy = "has_reform = revolutionary_republic"
        republican_reforms = ("OR = { has_reform = revolutionary_republic "
                              "has_reform = revolutionary_republic_reform "
                              "has_reform = junior_revolutionary_republic_reform }")
        revolutionary = [
            (coa, "\n".join(republican_reforms if line.strip() == legacy else line
                            for line in text.splitlines()))
            for coa, text in body if any(line.strip() == legacy for line in text.splitlines())
        ]
        if revolutionary:
            revolutionary_lines.extend(flag_text_entry(f"flag_revolutionary_{tag}", revolutionary))
        tags_done += 1

    if not dry:
        revolution_path = os.path.join(HERE, "customizable_localization", "dynamic_flags_revolutionary.txt")
        with open(revolution_path, "w", encoding="latin-1") as out:
            out.write("### Generated by tools/port_eu5_flags.py from explicit revolutionary flag conditions.\n\n")
            out.write("\n".join(revolutionary_lines))
    if revolutionary_only:
        return

    # --- Account for EVERY EU4 vanilla tag ---
    # Tags without an EU5 flag_definition list (e.g. POL: EU5 has a default
    # CoA named POL but no list) get a base <TAG>.tga from the EU5 default
    # render when identity is proven by localisation name equality:
    #   1. same code in EU5 with same name (POL=Poland both sides)
    #   2. reverse-name: EU5-only code whose name matches the EU4 tag name
    #      (e.g. EU5 ATR Astrakhan -> EU4 AST)
    # SKIP_TAGS never take the same-code render (different country).
    # Next: same-code EU5 render when names are fuzzy-equal (ratio>=0.8 or
    # substring, e.g. AZT Aztec/Aztecs) — EU5 building-block art first.
    # Anything still unaccounted falls back to its vanilla EU4 flag art,
    # stretched to the wide cell (no EU5 counterpart exists for it).
    import unicodedata
    def load_names(paths):
        out = {}
        for p in paths:
            try: s = open(p, encoding="utf-8-sig", errors="ignore").read()
            except Exception: continue
            for m in re.finditer(r'(?m)^\s*([A-Z]{2,5}):\d*\s+"([^"]*)"', s):
                out[m.group(1)] = m.group(2)
        return out
    def norm_name(s):
        return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower())
    eu4_names = load_names([f"{EU4_GAME}/localisation/countries_l_english.yml"])
    for f in glob.glob(f"{EU4_GAME}/common/country_tags/*.txt"):
        for line in open(f, errors="ignore"):
            m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', line)
            if m and m.group(1) not in eu4_names:
                eu4_names[m.group(1)] = m.group(2).replace("_", " ")
    if HET_DIR:
        _het_loc = load_names(glob.glob(f"{HET_DIR}/localisation/**/*.yml", recursive=True))
        eu4_names.update({k: v for k, v in _het_loc.items() if k in HISTORICAL_BOUND})
    eu5_names = load_names(
        glob.glob(f"{EU5_GAME}/main_menu/localization/english/*country_names*_l_english.yml") +
        glob.glob(f"{EU5_MOD}/main_menu/localization/english/*country_names*_l_english.yml"))
    eu5_by_name = {}
    for code, nm in eu5_names.items():
        eu5_by_name.setdefault(norm_name(nm), code)
    n_listed = len(base_map)
    n_identity = n_reverse = n_samecode = n_remap = n_template = n_template_eu4 = 0
    inv_remap = {v: k for k, v in TAG_REMAP.items()}
    # IDENTITY_OK / ACCOUNT_REMAP defined at module level.
    try:
        import coa_compose as _cc
        defs_keys = set(_cc.load_defs().keys())
        setup_tags = set(_cc._setup_contexts().keys())
    except Exception:
        defs_keys, setup_tags = set(), set()
    fallback_tags = set()
    force_template = set()
    import difflib
    for tag in sorted(EU4_TAGS):
        if tag in ACCOUNT_REMAP or tag in FLAG_TIE:
            # Verified tie wins over flag-def base (e.g. KOR->JOE); targets
            # without a scripted def (LUB->LBA) are template-generated by
            # the exporter, so no defs_keys gate here.
            base_map[tag] = ACCOUNT_REMAP.get(tag) or FLAG_TIE[tag]
            continue
        if tag in HISTORICAL_BOUND and INDEX_BOUND.get(tag) not in (None, tag):
            # Cross-code HET bind: resolve defkey/template via the bound
            # EU5 code (e.g. KRN -> CAR), never the EU4 tag's own EU5 namesake.
            _bc = INDEX_BOUND[tag]
            base_map[tag] = _bc
            if _bc in defs_keys:
                n_identity += 1
            elif _bc in setup_tags:
                n_template += 1
            else:
                n_template_eu4 += 1
                force_template.add(tag)
            continue
        if tag in base_map:
            continue
        row = TAG_INDEX.get(tag)
        if row and not row["bound"]:
            # An empty binding records a reviewed absence. PNG filenames
            # and name heuristics must not override it.
            base_map[tag] = tag
            force_template.add(tag)
            n_template_eu4 += 1
            continue
        # Scripted arms are renderable directly. A missing optional PNG
        # must not demote a reviewed mapping (e.g. MLH -> MUL) to a template.
        indexed = indexed_flag(tag, _renderable_defs, setup_tags)
        if indexed:
            base_map[tag] = indexed
            if indexed in _renderable_defs:
                n_identity += 1
            else:
                n_template += 1
            continue
        src = None
        eu4n = norm_name(eu4_names.get(tag, ""))
        eu5n = norm_name(eu5_names.get(tag, ""))
        has_png = os.path.exists(os.path.join(EU5FLAGS_DIR, tag + ".png"))
        if tag in ACCOUNT_REMAP:
            src = ACCOUNT_REMAP[tag]; n_identity += 1
        elif (tag in IDENTITY_OK or tag in HISTORICAL_BOUND) and tag in defs_keys:
            src = tag; n_identity += 1
        elif tag in inv_remap and os.path.exists(os.path.join(EU5FLAGS_DIR, inv_remap[tag] + ".png")):
            src = inv_remap[tag]; n_remap += 1
        elif tag not in SKIP_TAGS and eu4n and eu5n == eu4n and has_png:
            src = tag; n_identity += 1
        elif eu4n:
            code = eu5_by_name.get(eu4n)
            if code and code != tag and os.path.exists(os.path.join(EU5FLAGS_DIR, code + ".png")):
                src = code; n_reverse += 1
        if not src and tag not in SKIP_TAGS and eu4n and eu5n and has_png:
            # fuzzy same-code: name variants of the same country
            ratio = difflib.SequenceMatcher(None, eu4n, eu5n).ratio()
            shorter = min(len(eu4n), len(eu5n))
            if ratio >= 0.8 or (shorter >= 3 and (eu4n in eu5n or eu5n in eu4n)):
                src = tag; n_samecode += 1
        if not src and tag not in SKIP_TAGS and tag in setup_tags and eu4n and eu5n and (eu4n in eu5n or eu5n in eu4n or eu4n == eu5n):
            # EU5-1444/EU5 generates this country's CoA from template lists
            # at runtime (no scripted def): exporter generates it the same
            # way. Name-similarity guard: same code but different EU5
            # country (e.g. TRS Tarusa vs Transoxiana) must not use it.
            src = tag; n_template += 1
        if not src:
            # Last resort: EU5 template generation with EU4 context
            # (culture/religion/government from EU4 history). Every EU4 tag
            # must compose from EU5 blocks; no EU4 vanilla flag files.
            # Force-listed so the exporter generates this def instead of
            # reusing a same-code scripted def of a different country.
            src = tag; n_template_eu4 += 1
            force_template.add(tag)
        if src:
            base_map[tag] = src
        else:
            fallback_tags.add(tag)
    verify_tie_uniqueness()
    # per-tag source audit: every EU4 tag from EU5-1444 / EU5, in that order
    try:
        import coa_compose as _cc2
        _origins = {}
        for _t, _dk in base_map.items():
            _origins[_t] = _cc2.def_origin(_dk) or "template"
    except Exception:
        _origins = {}
    with open(os.path.join(HERE, "tools", "tag_sources.txt"), "w") as _sf:
        for _t in sorted(EU4_TAGS):
            _sf.write(f"{_t} {_origins.get(_t, 'fallback')}\n")
    print(f"tag accounting (EU4 vanilla tags={len(EU4_TAGS)}): EU5-list={n_listed} "
          f"identity={n_identity} reverse-name={n_reverse} samecode-fuzzy={n_samecode} remap={n_remap} template={n_template} templateEU4ctx={n_template_eu4} EU4-art-fallback={len(fallback_tags)}")

    header = "### Generated by tools/port_eu5_flags.py from EU5 flag_definitions.\n### EU5 priority order: first matching text wins (highest priority first).\n\n"
    content = header + "\n".join(out_lines)
    print(f"tags generated: {tags_done}, coa keys needed: {len(needed_coa)}")
    print("unmapped entries:", len(report))
    if dry:
        for r in report[:60]: print(" ", r)
        open(os.path.join(HERE, "tools", "port_report.txt"), "w").write("\n".join(report))
        return
    out_path = os.path.join(HERE, "customizable_localization", "dynamic_flags_eu5.txt")
    # EU4 reads script files as latin-1: accented dynasty names in
    # triggers (d'Aragó, de Trastámara) must byte-match the engine's
    # strings, so write latin-1 (all non-ascii in this file is <= U+00FF).
    open(out_path, "w", encoding="latin-1").write(content)
    open(os.path.join(HERE, "tools", "port_report.txt"), "w").write("\n".join(report))
    # Flag files are composed at runtime by the shim (EU5-style) from
    # definitions + building blocks exported by export_coa_blocks.py.
    # This generator only writes the manifest: "<file_stem> <def_key>" for
    # every flag file the runtime must produce (needed coa keys plus each
    # EU5-accounted tag's base file, whose def may differ from the tag,
    # e.g. FRA.tga from FRA_white). EU4-fallback tags ship nothing: the
    # engine uses its own/other mods' files for them.
    file_map = dict(needed_coa)
    for tag_, dcoa in base_map.items():
        file_map[tag_] = dcoa  # base binding wins over dynamic-key self-map (e.g. KOR->JOE)
    manifest_path = os.path.join(HERE, "tools", "flag_keys.txt")
    n = 0
    with open(manifest_path, "w") as f:
        for dst_name in sorted(file_map):
            f.write(f"{dst_name} {file_map[dst_name]}\n")
            n += 1
    print(f"flag manifest: {n} files -> {manifest_path}")
    with open(os.path.join(HERE, "tools", "force_template.txt"), "w") as _ff:
        for _t in sorted(force_template): _ff.write(_t + "\n")
    print("run tools/export_coa_blocks.py to export defs + block textures")

if __name__ == "__main__":
    main()
    if "--dry-run" not in sys.argv:
        import shared_triggers
        shared_triggers.share()
