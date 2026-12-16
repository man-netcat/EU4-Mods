#!/usr/bin/env python3
"""Per-tag sequential audit of all 974 EU4 tags: binding correctness,
flag components, dynamic keys, name entries + loc. Writes
tools/audit_all_tags.tsv (one row per tag, EU4 file order).

Checks per tag:
 BIND  index bound code identity vs EU4 name (same-code name mismatch,
       possible missed EU5-1444/EU5 binding under a different code)
 FLAG  components-only: bound def exists in gfx/coa_blocks/defs.txt and
       renders non-blank via the Python composer, or (template-EU4ctx)
       tag is in tools/eu4ctx_stems.txt keeping vanilla disc art. No
       shipped gfx/flags/*.tga files exist. Dynamic flag_<TAG> keys in
       manifest/defs.
 NAME  generated entry presence iff porter binding has an entry;
       every key/_ADJ resolves; generated loc values byte-match EU5
       sources (mod wins), _ADJ fallback = base value allowed.

Usage: python3 tools/audit_all_tags.py   (exit 0 iff no REVIEW/FAIL)
"""
import glob, hashlib, os, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coa_compose as cc
import port_eu5_names as pn
import port_eu5_flags as pf
from PIL import Image, ImageChops, ImageStat

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def norm_tokens(s):
    s = (s or "").replace("–", " ").replace("—", " ").replace("‐", " ")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    stop = {"the", "of", "and", "de", "von", "van", "zu", "im", "am"}
    return [t for t in re.findall(r"[a-z0-9]+", s) if t not in stop]

def _lev(a, b):
    if abs(len(a) - len(b)) > 2: return 99
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]

def token_similar(a, b):
    if a == b: return True
    if min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)): return True
    lim = 2 if min(len(a), len(b)) >= 5 else 1
    return _lev(a, b) <= lim

def any_similar(tokens_a, text_b):
    tb = norm_tokens(text_b)
    return any(token_similar(a, b) for a in tokens_a for b in tb)

def overlap(a, b):
    A, B = set(norm_tokens(a)), set(norm_tokens(b))
    if not A or not B: return 0.0
    return len(A & B) / min(len(A), len(B))

def load_index():
    rows = {}
    with open(os.path.join(HERE, "tools", "tag_index.tsv")) as f:
        hdr = f.readline().rstrip("\n").split("\t")
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) == len(hdr):
                rows[p[0]] = dict(zip(hdr, p))
    return rows

def eu4_tags():
    """[(tag, eu4_name)] in EU4 file order."""
    loc = pn.load_loc(glob.glob(f"{pf.EU4_GAME}/localisation/*_l_english.yml"))
    out = []
    for f in sorted(glob.glob(f"{pf.EU4_GAME}/common/country_tags/*.txt")):
        for line in open(f, errors="ignore"):
            m = re.match(r'^\s*([A-Z]{3,})\s*=\s*"countries/([^"/]+)\.txt"', line)
            if m:
                tag = m.group(1)
                out.append((tag, loc.get(tag, m.group(2).replace("_", " "))))
    return out, loc

def main():
    index = load_index()
    tags, eu4_loc = eu4_tags()
    print(f"EU4 tags: {len(tags)}")
    # EU5 names: vanilla + 1444 mod (mod wins for display), setup info
    eu5_names = {}
    for p in sorted(glob.glob(f"{pn.EU5_LOC}/*country_names*_l_english.yml")):
        eu5_names.update(pn.load_loc([p]))
    mod_names_1444 = {}
    for p in sorted(glob.glob(f"{pn.MOD_LOC}/*country_names*_l_english.yml")):
        mod_names_1444.update(pn.load_loc([p]))
    setup1444 = {}
    for p in glob.glob(f"{pf.EU5_MOD}/in_game/setup/countries/*tags.info"):
        for line in open(p, errors="ignore"):
            m = re.match(r"^([A-Z0-9]{3,})\s*-\s*(.+)$", line.strip())
            if m: setup1444[m.group(1)] = m.group(2)
    # --- per-tag identity evidence loaders ---
    def load_def_comments():
        """code -> (source_label, comment) from EU5 vanilla + EU5-1444 CoA defs."""
        out = {}
        files = [(p, "eu5") for p in sorted(glob.glob(f"{pf.EU5_GAME}/main_menu/common/coat_of_arms/**/*.txt", recursive=True))]
        files += [(p, "1444") for p in sorted(glob.glob(f"{pf.EU5_MOD}/main_menu/common/coat_of_arms/**/*.txt", recursive=True))]
        for path, label in files:
            lines = open(path, errors="ignore").read().splitlines()
            for i, line in enumerate(lines):
                m = re.match(r"^([A-Z0-9_]{3,})\s*=\s*\{\s*(?:#\s*(.+?))?\s*$", line)
                if not m: continue
                comment = (m.group(2) or "").strip()
                if not comment:
                    for nxt in lines[i + 1:i + 3]:
                        cm = re.match(r"^\s*#\s*(.+?)\s*$", nxt)
                        if cm: comment = cm.group(1).strip(); break
                        if nxt.strip(): break
                out.setdefault(m.group(1), (f"{label}:{os.path.basename(path)}:{i + 1}", comment))
        return out

    def load_setup_entries():
        """code -> (file, comment) from EU5-1444 setup country files."""
        out = {}
        for path in sorted(glob.glob(f"{pf.EU5_MOD}/in_game/setup/countries/*.txt")):
            for i, line in enumerate(open(path, errors="ignore")):
                m = re.match(r"^([A-Z0-9_]{3,})\s*=\s*\{\s*(?:#\s*(.+?))?\s*$", line.rstrip("\n"))
                if m:
                    out.setdefault(m.group(1), (os.path.basename(path), (m.group(2) or "").strip()))
        return out

    def_comments = load_def_comments()
    setup_entries = load_setup_entries()
    # Manual identity adjudications with concrete source citations
    # (def comment file:line / setup evidence), for same-code rows where
    # EU5 uses a historical/transliteration variant of the EU4 name.
    ADJUDICATIONS = {
        "CRT": "def[eu5:pre_scripted_countries.txt:9824]:Candia - Venetian name for Crete, same polity; not in EU5-1444 setup, EU5 vanilla def authoritative",
        "KIE": "def[eu5:pre_scripted_countries.txt:20658]:Kyiv - transliteration variant of Kiev, same polity",
        "GEL": "def[eu5:pre_scripted_countries.txt:14507]:Guelders - English exonym of Gelre, same duchy",
        "HSA": "def[eu5:pre_scripted_countries.txt:17319]:Hanseatic League - EU4 display name Lubeck is the Hansa city-state, same polity",
        "UBV": "def[eu5:pre_scripted_countries.txt:42267]:Upper Bavaria - Munich is the Upper Bavarian residence, same duchy",
        "LBV": "def[eu5:pre_scripted_countries.txt:22398]:Lower Bavaria - Landshut is the Lower Bavarian capital, same duchy",
        "MNG": "bound CHI_Ming def[eu5:pre_scripted_countries.txt:8107]:China - Ming - Ming-specific def; generic CHI def (ibid:8092) is Qing, bound is more correct",
        "KOR": "tied to JOE per EU5-1444 flag_definitions KOR.coa=JOE (000_1444_flag_definitions.txt:1149, Yi condition); generic KOR def (pre_scripted:21497) is Goryeo/Wang",
        "HSN": "EU5-1444 HSN setup capital hasankeyf + EU4 HSN capital 4295 Hisn Kayfa, dynasty Ayyubid both sides: same Ayyubid emirate, EU5 name Ayyubids",
    }
    # manifest (stem -> resolution key) + scripted EU5 defs (tools-side)
    manifest = {}
    for line in open(os.path.join(HERE, "tools/flag_manifest.txt")):
        p = line.split()
        if len(p) == 2: manifest[p[0]] = p[1]
    defkeys = set(cc.load_defs().keys())
    eu4ctx_stems = set()
    _eu4ctx_p = os.path.join(HERE, "tools", "eu4ctx_stems.txt")
    if os.path.exists(_eu4ctx_p):
        eu4ctx_stems = {ln.strip() for ln in open(_eu4ctx_p) if ln.strip()}
    _render_cache = {}
    # dynamic flag entries: tag -> keys
    dynflags = {}
    gen_flags = open(os.path.join(HERE, "customizable_localization", "dynamic_flags_eu5.txt")).read()
    for tag, body in re.findall(r"name = flag_([A-Z0-9_]+)\s*(.*?)(?=defined_text = \{\s*name = |\Z)", gen_flags, re.S):
        dynflags[tag] = re.findall(r"localisation_key = (\S+)", body)
    # name bindings (porter logic, recomputed)
    entries = pn.load_entries()
    eu5_all_names = dict(eu5_names); eu5_all_names.update(mod_names_1444)
    bindings = pn.bind([t for t, _ in tags], dict(tags), eu5_all_names, entries)
    gen_names = {}
    gen_txt = open(os.path.join(HERE, "customizable_localization", "dynamic_names_flags.txt")).read()
    for tag, body in re.findall(r"name = ([A-Z0-9_]+)\s*(.*?)(?=defined_text|\Z)", gen_txt, re.S):
        if tag.startswith("flag_") or tag in ("country_name_construction", "country_rank_name"): continue
        gen_names[tag] = re.findall(r"localisation_key = (\S+)", body)
    dropped_tags = set()
    try:
        for _ln in open(os.path.join(HERE, "tools", "port_names_report.txt")):
            _m = re.match(r"^([A-Z0-9_]+)\((\w+)\): all texts dropped", _ln)
            if _m: dropped_tags.add(_m.group(1))
    except Exception:
        pass
    mod_loc = pn.load_loc([os.path.join(HERE, "localisation", "dynamic_names_flags_l_english.yml")])
    eu5_loc_all = {}
    for p in sorted(glob.glob(f"{pn.EU5_LOC}/*.yml")) + sorted(glob.glob(f"{pn.MOD_LOC}/*.yml")):
        eu5_loc_all.update(pn.load_loc([p]))

    rows_out = []
    n_pass = n_review = n_fail = 0
    for n, (tag, eu4name) in enumerate(tags, 1):
        ix = index.get(tag, {})
        bound = ix.get("bound", "?")
        source = ix.get("source", "?")
        defkey = ix.get("defkey", "?")
        problems = []
        # --- BIND identity (with per-tag evidence) ---
        evidence = []
        eu5name_bound = eu5_names.get(bound) or mod_names_1444.get(bound) or setup1444.get(bound) or ""
        if eu5name_bound:
            evidence.append(f"eu5name='{eu5name_bound}'")
        defsrc = def_comments.get(bound)
        if defsrc:
            evidence.append(f"def[{defsrc[0]}]:{defsrc[1]}")
        setupsrc = setup_entries.get(bound)
        if setupsrc:
            evidence.append(f"setup1444[{setupsrc[0]}]:{setupsrc[1]}")
        def overlaps_eu4(text):
            return bool(set(norm_tokens(text)) & set(norm_tokens(eu4name))) if text else False
        def similar_eu4(text):
            return any_similar(norm_tokens(eu4name), text) if text else False
        if tag in ADJUDICATIONS:
            evidence.append("ADJUDICATED BIND: " + ADJUDICATIONS[tag])
        if bound == "":
            evidence.append("no EU5 bound (adjudicated same-code collision; EU4 name kept)")
        if bound == tag and source in ("EU5-scripted", "1444-scripted") and eu5name_bound and tag not in ADJUDICATIONS:
            if overlap(eu4name, eu5name_bound) == 0:
                if (defsrc and (overlaps_eu4(defsrc[1]) or similar_eu4(defsrc[1]))) or \
                   (setupsrc and (overlaps_eu4(setupsrc[1]) or similar_eu4(setupsrc[1]))) or \
                   similar_eu4(eu5name_bound):
                    evidence.append("BIND verified via def/setup/name token similarity")
                else:
                    problems.append(f"BIND same-code name mismatch: EU4 '{eu4name}' vs EU5 '{eu5name_bound}'")
        # missed binding: EU5-1444 setup country with matching name, different code
        if bound != "" and (bound != tag or source.startswith("template")) and tag not in ADJUDICATIONS:
            for code, nm in setup1444.items():
                if code != bound and norm_tokens(eu4name) and set(norm_tokens(eu4name)) == set(norm_tokens(nm)):
                    cand_def = def_comments.get(code)
                    cand_setup = setup_entries.get(code)
                    evidence.append(f"cand1444 {code}='{nm}' def={cand_def} setup={cand_setup}")
                    if cand_def and bound.startswith(code) and defsrc and similar_eu4(defsrc[1]):
                        evidence.append(f"BIND verified-family: bound {bound} is the specific def of candidate {code} family")
                    elif cand_def:
                        problems.append(f"BIND possible missed 1444 binding: EU5-1444 {code} '{nm}' has scripted def {cand_def}")
                    elif source == "template-EU4ctx":
                        evidence.append("BIND verified-no-def: 1444 country exists, no scripted def in EU5/1444; EU4 art retained")
                    else:
                        problems.append(f"BIND possible missed 1444 binding (no def): EU5-1444 {code} '{nm}'")
                    break
        # --- FLAG (pre-rendered TGA on disc) ---
        flag_verdict = "ok"
        flagpath = os.path.join(HERE, "gfx", "flags", tag + ".tga")
        if not os.path.exists(flagpath):
            flag_verdict = "FAIL missing pre-rendered TGA"
            problems.append(flag_verdict)
        elif source == "template-EU4ctx" and defkey == tag:
            if tag not in eu4ctx_stems:
                flag_verdict = "FAIL EU4ctx tag missing from eu4ctx_stems.txt"
                problems.append(flag_verdict)
            else:
                flag_verdict = "ok (EU4ctx: vanilla art conversion)"
                disc = Image.open(flagpath).convert("RGB")
                if disc.size != (192, 128):
                    flag_verdict = f"FAIL size {disc.size}"
                    problems.append(flag_verdict)
        elif defkey not in defkeys and manifest.get(tag) is None:
            flag_verdict = f"FAIL defkey {defkey} not in EU5 defs and not in manifest"
            problems.append(flag_verdict)
        else:
            ckey = (defkey, tag != defkey)
            try:
                if ckey not in _render_cache:
                    _render_cache[ckey] = cc.flag_final(cc.render(defkey, 384, 256, force_real=(tag != defkey)))
                disc = Image.open(flagpath).convert("RGB")
                if disc.size != (192, 128):
                    flag_verdict = f"FAIL size {disc.size}"
                    problems.append(flag_verdict)
                else:
                    mad = sum(ImageStat.Stat(ImageChops.difference(disc, _render_cache[ckey])).mean) / 3
                    if mad > 2.0:
                        flag_verdict = f"REVIEW MAD {mad:.2f} vs {defkey} render"
                        problems.append(flag_verdict)
                    # Blank check only where the def should have detail:
                    # solid EU5 defs (pattern_solid, <=1 layer, e.g.
                    # BEI/KDH/NAU/TMB) legitimately render as one colour.
                    _pd = cc.parse_def(defkey, force_real=(tag != defkey))
                    _layers = sum(len(_pd.get(kk, [])) for kk in ("colored_emblem", "textured_emblem", "sub"))
                    _solid = str(cc.scalar(_pd["pattern"][0])).strip('"') == "pattern_solid.dds" and _layers <= 1 if _pd.get("pattern") else _layers == 0
                    if not _solid and sum(ImageStat.Stat(_render_cache[ckey]).stddev) < 5:
                        flag_verdict = "FAIL blank-ish render"
                        problems.append(flag_verdict)
            except Exception as e:
                flag_verdict = f"REVIEW render {defkey} failed: {e}"
                problems.append(flag_verdict)
        # dynamic flag keys resolve (plain defkey or stem in manifest)
        _man_plain = {v[:-9] if v.endswith("_template") else v for v in manifest.values()}
        for k in dynflags.get(tag, []):
            if k not in manifest and k not in _man_plain and k not in defkeys:
                problems.append(f"FLAG dynkey {k} unresolvable")
                flag_verdict = "FAIL dynkey"
        # --- NAME ---
        name_verdict = "ok(none)"
        exp_entry = bindings.get(tag, (None, None))[0] is not None
        if exp_entry and tag not in gen_names and tag in dropped_tags:
            evidence.append(f"NAME entry all-texts-dropped in porter (bound {bindings.get(tag, (None,))[0]})")
            exp_entry = False
        if exp_entry and tag not in gen_names:
            problems.append("NAME entry missing")
            name_verdict = "FAIL missing entry"
        elif tag in gen_names:
            name_verdict = "ok"
            for key in gen_names[tag]:
                for kk in (key, key + "_ADJ"):
                    if kk not in mod_loc and kk not in eu4_loc:
                        problems.append(f"NAME unresolved loc {kk}")
                        name_verdict = "FAIL loc"
                    elif kk in mod_loc:
                        base = kk[:-4] if kk.endswith("_ADJ") else kk
                        if kk.endswith("_ADJ") and kk not in eu5_loc_all and eu5_loc_all.get(base) == mod_loc[kk]:
                            pass  # documented _ADJ fallback
                        elif kk in ("TRE_empire", "TRE_empire_ADJ"):
                            pass  # user-directed synthesized explicit-empire rule
                        elif eu5_loc_all.get(kk) != mod_loc[kk]:
                            problems.append(f"NAME loc value mismatch {kk}")
                            name_verdict = "FAIL locval"
        verdict = "PASS"
        if problems:
            verdict = "FAIL" if any(p.startswith("FAIL") for p in problems) else "REVIEW"
        if verdict == "PASS": n_pass += 1
        elif verdict == "REVIEW": n_review += 1
        else: n_fail += 1
        rows_out.append((tag, eu4name, bound, source, defkey, flag_verdict, name_verdict, verdict, "; ".join(problems), " | ".join(evidence)))
        if n % 100 == 0:
            print(f"...{n}/{len(tags)} pass={n_pass} review={n_review} fail={n_fail}", flush=True)

    outp = os.path.join(HERE, "tools", "audit_all_tags.tsv")
    with open(outp, "w") as f:
        f.write("n\ttag\teu4_name\tbound\tsource\tdefkey\tflag\tname\tverdict\tproblems\tevidence\n")
        for i, r in enumerate(rows_out, 1):
            f.write(f"{i}\t" + "\t".join(r) + "\n")
    print(f"TOTAL {len(rows_out)} PASS={n_pass} REVIEW={n_review} FAIL={n_fail}")
    print(f"report: {outp}")
    return 0 if (n_review == 0 and n_fail == 0) else 1

if __name__ == "__main__":
    sys.exit(main())
