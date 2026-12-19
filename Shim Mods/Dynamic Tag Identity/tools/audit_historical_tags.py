#!/usr/bin/env python3
"""Audit Historical European Tags (75 tags) for incorporation into DTi.

Per tag extracts:
  HET (Historical European Tags mod): country def, history file
    (rank/culture/religion/capital/releasable), flag TGA, loc name.
  EU5 vanilla + EU5-1444: setup/countries definition, 1337 setup entry
    (10_countries.txt: locations, capital, rank, dynasty), scripted coat def.
  EU4 validity: capital province exists, culture/religion/reform exist.

Scores (each /10):
  appropriateness: +4 EU5-1444 setup entry, +2 EU5 vanilla setup entry,
    +2 scripted coat def, +1 HET flag present, +1 HET loc name present.
  ease: +3 EU5-1444 setup entry, +2 EU5 vanilla setup entry (else),
    +2 scripted coat def, +1 setup-context entry, +1 HET history complete,
    +2 EU4-valid capital/culture/religion/reform, +1 HET loc name present.

Writes tools/historical_tags_audit.tsv and prints tier lists.
"""
import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coa_compose as cc

HERE = os.path.dirname(os.path.abspath(__file__))
HET = os.path.normpath(os.path.join(HERE, "..", "..", "..", "Historical European Tags"))
EU5_GAME = cc.EU5
EU5_MOD = cc.EU5MOD
try:
    import modpaths
    EU4_GAME = modpaths.eu4_game()
except Exception:
    EU4_GAME = "/mnt/data/SteamLibrary/steamapps/common/Europa Universalis IV"

def read(p):
    try:
        return open(p, encoding="utf-8-sig", errors="ignore").read()
    except OSError:
        return ""

# ---- HET tags -------------------------------------------------------------
tag2def = {}
for ln in read(os.path.join(HET, "common/country_tags/zzz_historical_european_tags.txt")).splitlines():
    m = re.match(r'^([A-Z][A-Z0-9_]{1,2})\s*=\s*"(countries/[^"]+)"', ln)
    if m:
        tag2def[m.group(1)] = m.group(2)
CODES = sorted(tag2def)

# HET loc names: any yml under localisation/, key == code
loc_name = {}
for p in glob.glob(os.path.join(HET, "localisation/**/*.yml"), recursive=True):
    for ln in read(p).splitlines():
        m = re.match(r'\s*([A-Z][A-Z0-9_]{1,2}):\d*\s*"([^"]+)"', ln)
        if m and m.group(1) in tag2def and m.group(1) not in loc_name:
            loc_name[m.group(1)] = m.group(2)

def het_history(code):
    hits = sorted(glob.glob(os.path.join(HET, f"history/countries/{code}*.txt")))
    if not hits:
        return {}
    s = read(hits[0])
    base = re.split(r"(?m)^\d{4}\.", s)[0]
    def field(k):
        m = re.search(rf"(?m)^{k}\s*=\s*(\S+)", base)
        return m.group(1) if m else ""
    return {
        "gov": field("government"),
        "rank": field("government_rank"),
        "culture": field("primary_culture"),
        "religion": field("religion"),
        "capital": field("capital"),
        "reform": field("add_government_reform"),
        "releasable": "releasable" in base.lower(),
        "dated_blocks": len(re.findall(r"(?m)^\d{4}\.", s)),
        "file": os.path.basename(hits[0]),
    }

# ---- EU5 setup entries (10_countries.txt) ---------------------------------
def setup_entries(path):
    """{code: {locations, capital, rank, dynasty, comment}} via block scan."""
    if not os.path.exists(path):
        return {}
    s = read(path)
    out = {}
    for code in CODES:
        m = re.search(rf"(?m)^[ \t]*{code} = \{{", s)
        if not m:
            continue
        body = cc._extract_block(s, s.find("{", m.start()))
        locs = []
        lm = re.search(r"own_control_core\s*=\s*\{([^}]*)\}", body)
        if lm:
            locs = [w for w in re.findall(r"[a-z][a-z0-9_]+", lm.group(1))]
        def sc(k):
            mm = re.search(rf"(?m)^[ \t]*{k}\s*=\s*(\S+)", body)
            return mm.group(1) if mm else ""
        comment = ""
        cm = re.search(r"(?m)^[ \t]*#(.*)$", body)
        if cm and cm.group(1).strip():
            comment = cm.group(1).strip()
        out[code] = {"locations": locs, "capital": sc("capital"),
                     "rank": sc("country_rank"), "dynasty": sc("dynasty"),
                     "comment": comment}
    return out

van_setup = setup_entries(os.path.join(EU5_GAME, "setup/1337/10_countries.txt"))
mod_setup = setup_entries(os.path.join(EU5_MOD, "setup/1337/10_countries.txt"))
defs = cc.load_defs()
ctxs = cc._setup_contexts()

# ---- EU4 validity ----------------------------------------------------------
prov_ids = set()
defn = os.path.join(EU4_GAME, "map/definition.csv")
if os.path.exists(defn):
    for ln in read(defn).splitlines()[1:]:
        p = ln.split(";")
        if p and p[0].isdigit():
            prov_ids.add(int(p[0]))
def keyset(d, pat="*.txt"):
    keys = set()
    for p in glob.glob(os.path.join(d, pat)):
        keys |= set(re.findall(r"(?m)^\s*([a-z][a-z0-9_]+)\s*=\s*\{", read(p)))
    return keys
eu4_cultures = keyset(os.path.join(EU4_GAME, "common/cultures"))
eu4_religions = keyset(os.path.join(EU4_GAME, "common/religions"))
eu4_reforms = set()
for p in glob.glob(os.path.join(EU4_GAME, "common/government_reforms/*.txt")) + \
         glob.glob(os.path.join(EU4_GAME, "common/governments/*.txt")):
    eu4_reforms |= set(re.findall(r"(?m)^\s*([a-z][a-z0-9_]+)\s*=\s*\{", read(p)))

rows = []
for code in CODES:
    h = het_history(code)
    has_tga = os.path.exists(os.path.join(HET, f"gfx/flags/{code}.tga"))
    name = loc_name.get(code, "")
    vs, ms = van_setup.get(code), mod_setup.get(code)
    has_def = code in defs
    has_ctx = code in ctxs
    cap = h.get("capital", "")
    cap_ok = cap.isdigit() and int(cap) in prov_ids
    cult_ok = h.get("culture", "") in eu4_cultures
    rel_ok = h.get("religion", "") in eu4_religions
    ref_ok = (not h.get("reform")) or h["reform"] in eu4_reforms
    # appropriateness
    A = 0
    if ms: A += 4
    elif vs: A += 2
    if has_def: A += 2
    if has_tga: A += 1
    if name: A += 1
    # ease
    E = 0
    if ms: E += 3
    elif vs: E += 2
    if has_def: E += 2
    if has_ctx: E += 1
    if h: E += 1
    if cap_ok and cult_ok and rel_ok and ref_ok: E += 2
    if name: E += 1
    if A >= 7 and E >= 7: tier = "1-bind-now"
    elif A >= 4 or E >= 4: tier = "2-bind-with-work"
    elif h and has_tga: tier = "3-keep-unbound"
    else: tier = "4-exclude"
    rows.append({
        "code": code, "name": name, "tier": tier, "A": A, "E": E,
        "het_hist": h.get("file", ""), "het_rank": h.get("rank", ""),
        "het_capital": cap, "het_culture": h.get("culture", ""),
        "het_religion": h.get("religion", ""), "releasable": "yes" if h.get("releasable") else "",
        "het_tga": "yes" if has_tga else "",
        "eu5_vanilla_setup": "yes" if vs else "", "eu5_1444_setup": "yes" if ms else "",
        "setup_locations": ",".join((ms or vs or {}).get("locations", [])[:6]),
        "setup_rank": (ms or vs or {}).get("rank", ""),
        "setup_comment": (ms or vs or {}).get("comment", ""),
        "coat_def": ("1444" if has_def and cc.def_origin(code) == "1444" else "vanilla") if has_def else "",
        "setup_ctx": "yes" if has_ctx else "",
        "cap_ok": "yes" if cap_ok else "NO", "cult_ok": "yes" if cult_ok else "NO",
        "rel_ok": "yes" if rel_ok else "NO", "ref_ok": "yes" if ref_ok else "NO",
        "dated_blocks": str(h.get("dated_blocks", "")),
    })

cols = list(rows[0].keys())
outp = os.path.join(HERE, "historical_tags_audit.tsv")
with open(outp, "w", encoding="utf-8") as f:
    f.write("\t".join(cols) + "\n")
    for r in rows:
        f.write("\t".join(str(r[c]).replace("\t", " ").replace("\n", " ") for c in cols) + "\n")
print(f"wrote {outp} ({len(rows)} tags)")
for t in ("1-bind-now", "2-bind-with-work", "3-keep-unbound", "4-exclude"):
    sel = [r for r in rows if r["tier"] == t]
    print(f"{t}: {len(sel)}  {[r['code'] for r in sel]}")
