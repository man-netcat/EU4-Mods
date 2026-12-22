"""Which EU5 country an EU4 tag is: the index and the reviewed exceptions.
"""
import csv, os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Same code, different country in EU4 vs EU5 (verified by name/setup checks).
SKIP_TAGS = {"ACH", "ARB", "BIJ", "BRR", "CEP", "CHE", "CHI", "CHL", "CNN", "COB", "FLO", "FRM",
             "GAZ", "HDA", "JAI", "LUB", "MGE", "MIS", "NSS", "PAD", "SAL", "SHO", "SLO", "SOM", "TRS", "VER", "YUA"}
# EU5 flag-list name -> EU4 tag (verified identities).
# PAD is Padua in EU5 and Paderborn in EU4.
# FLO is Florida and VER is Verden in EU4.
TAG_REMAP = {"CHI_Ming": "MNG", "JOE": "KOR", "MLL": "MJO", "PAD": "PDV",
             "FLO": "LAN", "VER": "VRN",
             "SFC": "ALS",  # Strasbourg; Alsace (ELS) has its own arms.
             # EU5 Kulmbach is the Hohenzollern margraviate = HET Bayreuth (BYT)
             "KUL": "BYT",
             # EU5-1444 formables added for EU4 Japanese tags with no EU5 equivalent
             "GHJ": "HJO", "KGM": "MAE"}
# EU5 coa key -> stem, per EU4 tag. Use the EU4 country stems for remapped
# tags. A coa named like its tag needs its own stem when it is not the tag's
# base flag, or <TAG>.tga (the base) would be drawn in its place.
FLAG_STEMS = {"ALS": {"SFC": "ALS", "SFC_bishopric": "ALS_bishopric"},
              "BEL": {"BEL_brabant": "BEL", "BEL": "BEL_tricolor"},
              "BYT": {"KUL": "BYT", "KUL_brandenburg": "BYT_brandenburg"},
              "ITA": {"ITA": "ITA_ghibelline"},
              "LAN": {"FLO": "LAN"},
              "PDV": {"PAD": "PDV"},
              "VEN": {"VEN": "VEN_war"},
              "VRN": {"VER": "VRN"}}

# EU4 tag -> EU5 def key for base flags (verified identities).
ACCOUNT_REMAP = {"GLG": "GLO", "TRS": "TIS", "SHY": "UZB", "GOL": "GTH", 
                 "CHE": "GDW",
                 "MAH": "MCN", "NTZ": "NCZ", "PEQ": "PQT", "POW": "TSN",
                 "OSA": "WZZ", "HNI": "CAD", "MCA": "ZIP", 
                 "TOT": "TOT", "HDA": "XDA",
                 "LAC": "LAC", "NAH": "DNE",
                 "MOH": "KKA", "ONE": "ONY", "SEN": "ONN", "CAY": "GYO", "AGG": "ATG",
                 "CAQ": "CSQ", "COF": "CFQ", "EJZ": "HUR", "HWK": "HAT", 
                 "LAK": "LKT", "NAK": "NKW", "NJR": "YAM", "OSH": "OSG", "QUI": "QUZ",
                 "ZIM": "MUP",
                 "CEY": "KTE", "AVI": "VNS", "AMA": "AMO", "BPI": "BIP",
                 "KNO": "KOO", "MSY": "MSS", "SIS": "MIH",
                 "TAU": "TNG", "HED": "MEC", 
                 "GZI": "ZMW", "MON": "ZTA", "YOR": "RDY",
                 "PGS": "PGS", "SLO": "SLO",
                 "CAO": "CHK", "CCA": "TSO",
                 "HST": "TZH", 
                 "KMC": "ITM", "KSK": "KKH", "LRI": "LCK", "MMI": "AKG",
                 "RTT": "RTP", "SDY": "CUT", "SUS": "AKY", "ABE": "SOK",
                 "TSC": "SKR", "OTT": "ODW", "WEN": "WRO", "TTT": "PUH", 
                 "CRE": "MCG", "CHY": "TTS",
                 "ASU": "ATS", "KOR": "JOE", "BYT": "KUL", "LUB": "LBA",
                 # 2026-12-15 rebinds of formerly nobound tags (tag_index
                 # bound/defkey/verdict evidence): endonym same-code
                 # identities + different-code countries/pops.
                 "KAS": "YKD", "KER": "KER", "CSU": "CSU", "CTM": "CTM",
                 "CYA": "CYA", "MBL": "BHP", "BSH": "BKA", "KLK": "KHL",
                 "TON": "TPN", "OTO": "XIL", "HDR": "KTH",
                 "SIB": "SBR", "ATT": "AGW", "KSP": "KPK", "STA": "STD",
                 "TAK": "NKH", "PTG": "POT", "CAD": "KDW", "PEO": "PEO",
                 "MIK": "MIK", "CHO": "CHC", "MLS": "MLS", "NTC": "NST",
                 "TAH": "TRT", "BHU": "LMN",
                 # TEU: stem holds plain TEU starting arms (BUR pattern);
                 # TEU_simple becomes a variant file.
                 "TEU": "TEU",
                 # LVA: stem holds plain LVA Livonia arms (TEU pattern).
                 "LVA": "LVA",
                 # LIV: stem holds plain LIV theocracy arms (starting
                 # pick for EU4 Livonian Order); LVA def is fallback.
                 "LIV": "LIV",
                 # ADU: stem holds plain ADU Al-Andalus arms (monarchy
                 # pick); ADU_ancient is fallback variant.
                 "ADU": "ADU",
                 # ROM: plain ROM def is the Roman Empire arms (EU5
                 # ROM formable restore); stem holds it.
                 "ROM": "ROM",
                 # NOV: stem holds plain NOV republic arms (starting
                 # pick); NOV_panther is fallback variant.
                 "NOV": "NOV",
                 # Stem-art audit 2026-12-16: plain def is the 1444
                 # starting pick (simulator dyn == tag) but stem file
                 # held the lowest-priority fallback variant instead.
                 "ALE": "ALE", "BOU": "BOU", "BYZ": "BYZ", "CRI": "CRI",
                 "ICE": "ICE", "KOL": "KOL", "MUN": "MUN", "SIC": "SIC",
                 "TRI": "TRI"}
# Flag-only ties (NOT name binds: port_eu5_names.bind must not pick these
# EU5 entries; tag_index bound still drives names/zz bases):
#  KHA Mongolia -> EU5-1444 IMP (Imperial Yuan at Karakorum, Taisun Khan)
#    instead of the EU5-vanilla MGE bendy banner. Name bound stays MGE.
#  KHO Khorasan -> EU5-1444 TIG (Khurasan Timurids, Nishapur, Shah Rukh)
#    instead of the EU5 KHO Khoshut def. Name bound follows (see index).
#  LDK Ladakh -> EU5 MAR (Maryul/Ladakh; EU5-1444 Ladakh country, Leh/Shey)
#    instead of the EU5-vanilla LDK code (no scripted def). Name stays LDK.
#  QOM Ajam -> EU5-1444 TII (Iraq-i Ajam, Qom). FRS Fars -> EU5-1444 TIF
#    (Fars Timurids, Shiraz). AFG Afghanistan -> EU5-1444 TIK (Kabul
#    Timurids, Kabul). Name bounds follow in tag_index.
FLAG_TIE = {"KHA": "IMP", "KHO": "TIG", "LDK": "MAR",
            "QOM": "TII", "FRS": "TIF", "AFG": "TIK", "MLK": "KCN", "HRZ": "HUM",
            # NHX Orochoni -> EU5 ORC Oroch (lower-Amur Oroch people;
            # EU5 vanilla scripted def, unbound by any EU4 tag, absent
            # in EU5-1444 so vanilla fallback. NHX provinces (Iman,
            # Ulch, Wolanhe) match ORC pop territory; ORQ Oroqen sits
            # on the upper Amur/Zeya instead.)
            # Flag-only tie; name bound NHX in index.
            "NHX": "ORC",
            # SPI Sardinia-Piedmont -> EU5 SAR_piedmont formable def
            # (scripted Piedmont-Sardinia 18th c.); PIE was wrong entity.
            "SPI": "SAR_piedmont",
            # QNG Qing -> EU5 CHI def ("China - Qing" scripted dragon);
            # QNG itself has no EU5 def (template art was invented).
            "QNG": "CHI",
            # LAE (EU4 Latin Empire) -> EU5 LAT scripted cross def;
            # EU5 has no LAE code (LAT is the formable Latin Empire).
            # Flag-only tie; name bound LAE in index.
            "LAE": "LAT",
            # AVE shares England's default artwork, never its dynamic list.
            "AVE": "ENG_quarterly_france_ancient"}

def verify_tie_uniqueness():
    """Fail generation if a FLAG_TIE target EU5 code is already bound to a
    different EU4 tag in tools/tag_index.tsv (bound column).

    A manual flag tie must not steal another tag's EU5 entity (e.g. tying
    NHX to HXI, which is bound by MHX). Allowed claimants of the target
    code: the source tag itself, the EU4 namesake tag (tag == target
    code), and tags tied/remapped to the same target. ACCOUNT_REMAP is
    not checked: remap groups share targets by design."""
    bound_by_code = {}
    with open(os.path.join(HERE, "tools", "tag_index.tsv")) as _f:
        _hdr = _f.readline().rstrip("\n").split("\t")
        _ti, _bi = _hdr.index("tag"), _hdr.index("bound")
        for _ln in _f:
            _p = _ln.rstrip("\n").split("\t")
            if len(_p) == len(_hdr) and _p[_bi]:
                bound_by_code.setdefault(_p[_bi], []).append(_p[_ti])
    _ties = dict(ACCOUNT_REMAP)
    _ties.update(FLAG_TIE)
    _problems = []
    for _src, _dst in FLAG_TIE.items():
        for _other in bound_by_code.get(_dst, []):
            if _other != _src and _other != _dst and _ties.get(_other) != _dst:
                _problems.append(
                    f"FLAG_TIE {_src}->{_dst}: {_dst} already bound to {_other}")
    if _problems:
        raise SystemExit("tag connection uniqueness violations:\n" +
                         "\n".join(sorted(_problems)))
    print(f"tie uniqueness: OK ({len(FLAG_TIE)} FLAG_TIEs checked)")

# Same-code identities verified via setup culture/religion/colour despite
# name differences (used by flags accounting and the name porter).
IDENTITY_OK = {"GEL", "CRT", "KRY", "ACH", "AUG", "HSN", "MAM",
               "AYD", "ERE", "FRI", "ORM", "PCJ", "PEG", "ARK", "AFA", "CHR",
               "GUR", "KNI", "MGE", "MLB", "SUL", "MGD", "COI", "MIX", "ZAP",
               "ACO", "PIM"}

def _inv_bound():
    """EU5 code -> EU4 tags bound to it (tag_index bound col + split base).
    Generic EU5 construction/rank/flag triggers reference EU5 codes
    (tag = GLH); in EU4 those must map to every EU4 tag bound to the code
    (GLH -> GLH+GOL), or they never fire for remapped tags."""
    inv = {}
    try:
        with open(os.path.join(HERE, "tools", "tag_index.tsv")) as f:
            hdr = f.readline().rstrip("\n").split("\t")
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) == len(hdr):
                    row = dict(zip(hdr, p))
                    b = row.get("bound", "")
                    for key in {b, b.split("_")[0]}:
                        if key:
                            inv.setdefault(key, set()).add(p[0])
    except Exception:
        pass
    return {k: sorted(v) for k, v in inv.items()}

INV_BOUND = _inv_bound()

def _load_tag_index():
    with open(os.path.join(HERE, "tools", "tag_index.tsv"), encoding="utf-8") as f:
        return {r["tag"]: r for r in csv.DictReader(f, delimiter="\t")}

TAG_INDEX = _load_tag_index()
INDEX_BOUND = {tag: row["bound"] for tag, row in TAG_INDEX.items() if row["bound"]}

def indexed_flag(tag, defs, setup_tags):
    """Use verified base arms before guessing from same-code or name matches."""
    row = TAG_INDEX.get(tag)
    if not row or not row["verdict"].startswith("OK"):
        return None
    key = row["defkey"]
    if row["source"].endswith("-scripted"):
        if key not in defs:
            raise ValueError(f"{tag}: indexed flag {key} missing from EU5 and EU5-1444")
        return key
    if row["source"] in ("template-EU5", "template-1444") and (key in defs or key in setup_tags):
        return key
    return None
