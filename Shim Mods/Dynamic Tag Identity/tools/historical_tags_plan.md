# Incorporate Historical European Tags into Dynamic Tag Identity — plan

Status: proposal, not started. Audit data: `tools/historical_tags_audit.tsv`
(rerun `python3 tools/audit_historical_tags.py` to regenerate).

## Verdict up front

Feasible and unusually clean. The Historical European Tags mod (HET, in the
repo root next to Shim Mods) adds **75 tags, none of which collide with EU4
vanilla tag codes**, and it is clearly EU5-derived (e.g. LIM's country color
`180 110 110` is exactly EU5's setup color). DTi ships no
`common/country_tags`, `common/countries`, or `history/` files at all, so the
merge is additive: only **8 flag TGAs** path-collide (HET copies for existing
EU4 tags BRU/IRE/KRL/NOR/SWA/SWE/THU/VOL — DTi's porter renders simply win),
plus `.gitignore`. The shim is tag-agnostic; the porter is the only piece
that needs to learn the new tag universe.

Headline audit result (75 tags):

- **Tier 1 bind-now: 38** — EU5-1444 setup entry + scripted coat def + HET
  flag/loc/history all present. Identity-bindable through the existing porter.
- **Tier 2 bind-with-work: 35** — partial EU5 evidence (vanilla-1337-only
  setup, coat def without setup, or valid HET data with no EU5 entity).
  Bind case-by-case in Phase 2; otherwise keep unbound.
- **Tier 3 keep-unbound: 1** (GTY — HET-complete except no flag art anywhere).
- **Tier 4 exclude: 1** (SXN — "Saxony" duplicate-code concept vs EU4 SAX,
  no EU5 evidence, no HET history file).

`LIM` is the perfect test case: tier 1, A8/E10 — EU5-1444 setup entry
(PU under Brabant, duchy), scripted vanilla coat def, HET history
(releasable duchy, capital 2974 Loon), flag and loc present.

## Final classification (post-grilling, supersedes tier labels above)

Decisions: separate companion mod (HET folder untouched except SXN removal,
DTi loads after it, descriptor dependency declared); names/flags ported from
EU5-1444 first, EU5 fallback, only where the EU5 entity is the *same* polity;
no substitute → list-only; HET EU4 data (history/ideas/decisions/events/
missions) kept as-is, including formable-only designs and releasable-core
status — no authored histories.

**Bind and port (27)** — `tools/historical_bound_tags.txt`:
ALV ARS BRL CIL FRE GOR GRL HOY JMT JUL LIM MRB MTZ NAM ORA OCC ORK RCB STG
SYE TCK VID WRC WRM ZUR ZWE. (OCC binds by EU5 formable def alone.)

**Original list-only recommendation (48, incl. URG unbound per user 2026-12-19)**: code collisions where EU5's code is a
different entity (FAE, KAK, KRN, KUY, KZN, NMB, PST, RAV, SKN, STR, TPL, WEI,
GTN, KTN, SLA, SML), tags with no EU5 entity (30 tier-2 tags incl. VBO), GTY.

HET `NMB` (Upper Palatinate) now binds to EU5-1444 `NMK` (Neumarkt).
Burglengenfeld in the Neumarkt setup maps to HET's Oberpfalz province (1757).
The audit below records EU5's same-code `NMB` (Naumburg).

**Excluded (1)**: SXN — removed from the companion entirely (tag line,
country def, decision, missions, flag, loc); base EU4 SAX remains the only
Saxony.

Map agreement audit: of the 36 tier-1 tags compared, 24 agree geographically
(mostly HET releasable-core vs EU5 owner), 12 are the code collisions above.

## Audit methodology

Script: `tools/audit_historical_tags.py`. Per tag it extracts, from HET
(country def, history file fields, flag, loc), from EU5 vanilla and EU5-1444
(setup/countries definition, `main_menu/setup/1337/10_countries.txt` entry:
owned locations/capital/rank/dynasty, scripted coat def + origin), and EU4
validity (capital province exists in `map/definition.csv`, primary culture /
religion / government reform exist in EU4 data).

Appropriateness (A/10) — is this a real EU5-era polity we want as a tag:
`+4 EU5-1444 setup entry, +2 EU5 vanilla setup entry (else), +2 scripted coat
def, +1 HET flag, +1 HET loc name`.

Incorporation ease (E/10) — cost to make it work end-to-end in DTi:
`+3 EU5-1444 setup entry, +2 vanilla setup entry (else), +2 scripted coat
def, +1 setup-context entry, +1 HET history file, +2 EU4-valid
capital/culture/religion/reform, +1 HET loc name`.

Tiers: `1-bind-now` A≥7 and E≥7 · `2-bind-with-work` A≥4 or E≥4 (not tier 1) ·
`3-keep-unbound` neither but HET history+flag present · `4-exclude` otherwise.

Limits: scores are a screening heuristic, not a binding ruling. Phase 2
re-verifies each tier-1/2 tag against the porter's own probe (scripted vs
template generation, province translation for its setup locations).

## Per-tag audit

| Code | Name | A | E | Tier | EU5-1444 setup | Coat def | HET hist | EU4-valid |
|---|---|---|---|---|---|---|---|---|
| ALV | Algarve | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| ARS | Arles | 8 | 7 | 1-bind-now | ✓ | vanilla | — | ✗ |
| ATN | Antioch | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| BRL | Brunswick-Lüneburg | 8 | 7 | 1-bind-now | ✓ | vanilla | — | ✗ |
| CGR | Granada | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| CIL | Cilicia | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| DOB | Dobruja | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| DOR | Dorpat | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| FAE | Faroe | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| FDA | Fulda | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| FRB | Freiburg | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| FRC | Franche-Comté | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| FRE | Freising | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| GOR | Görz | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| GRL | Greenland | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| GRN | Groningen | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| GTN | Göttingen | 6 | 8 | 2-bind-with-work | ✓ | — | ✓ | ✓ |
| GTY | Görz–Tirol | 2 | 2 | 3-keep-unbound | — | — | ✓ | ✗ |
| GZR | Gazaria | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| HLS | Hälsingland | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| HOY | Hoya | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| JMT | Jämtland | 8 | 10 | 1-bind-now | ✓ | 1444 | ✓ | ✓ |
| JUL | Jülich | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| KAK | Kakheti | 8 | 10 | 1-bind-now | ✓ | 1444 | ✓ | ✓ |
| KRB | Courland | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| KRN | Carniola | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| KTN | Carinthia | 6 | 8 | 2-bind-with-work | ✓ | — | ✓ | ✓ |
| KUY | Kuyavia | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| KZN | Katzenelnbogen | 8 | 10 | 1-bind-now | ✓ | 1444 | ✓ | ✓ |
| LGN | Liegnitz | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| LIM | Limburg | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| LUD | Ludowingia | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| LXM | Luxembourg-Moravia | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| MRB | Merseburg | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| MST | Mecklenburg-Stargard | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| MTZ | Metz | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| NAM | Namur | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| NMB | Upper Palatinate | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| NVO | Navarre-Normandy | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| OCC | Occitania | 4 | 3 | 2-bind-with-work | — | vanilla | — | ✗ |
| ORA | Orange | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| ORK | Orkney | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| OSL | Ösel-Wiek | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| OST | Östergötland | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| OVS | Oversticht | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| PBH | Pomerania-Barth | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| PSG | Pomerania-Stargard | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| PST | Pomerania-Stolp | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| RAV | Ravensberg | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| RCB | Racibórz | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| REV | Reval | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| SKN | Scania | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| SLA | Slavonia | 6 | 8 | 2-bind-with-work | ✓ | — | ✓ | ✓ |
| SML | Småland | 6 | 8 | 2-bind-with-work | ✓ | — | ✓ | ✓ |
| STG | St. Gallen | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| STR | Bavaria-Straubing | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| SXN | Saxony | 2 | 1 | 4-exclude | — | — | — | ✗ |
| SYE | Speyer | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| TCK | Tecklenburg | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| TPL | Tripoli | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| TSR | Trieste | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| URG | Urgell | 8 | 10 | 1-bind-now | ✓ | 1444 | ✓ | ✓ |
| URW | Urach | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| VBO | Viborg | 1 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| VBT | Västerbotten | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| VDN | Verdun | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| VGL | Västergötland | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| VID | Vidin | 8 | 10 | 1-bind-now | ✓ | 1444 | ✓ | ✓ |
| WEI | Saxe-Weimar | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| WRC | Wrocław | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| WRM | Worms | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| ZEA | Zeeland | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| ZEM | Samogitia | 2 | 4 | 2-bind-with-work | — | — | ✓ | ✓ |
| ZUR | Zürich | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |
| ZWE | Zweibrücken | 8 | 10 | 1-bind-now | ✓ | vanilla | ✓ | ✓ |

Notes on the outliers:

- **ARS, BRL** (tier 1, E7): full EU5 evidence but **no HET history file**
  (no capital/culture to validate). Incorporation needs an authored EU4
  history file built from the EU5-1444 setup entry (Phase 5).
- **OCC** (tier 2, A4/E3): EU5 coat def exists (formable-style entry) but no
  setup entry in either era and no HET history. Bind only if Phase 2 finds a
  generation path; else keep unbound (needs authored history either way).
- **GTY** (tier 3): no EU5 evidence and **no flag art anywhere** (HET ships
  none). Merging it flagless shows a blank/checker flag in EU4 — author a TGA
  or drop the tag.
- **SXN** (tier 4): no EU5 evidence, no HET history, and duplicates EU4's SAX
  concept ("Saxony"). Recommend excluding SXN's files from the merge.
- **VBO** (tier 2 via E4): valid HET data, but A1 — name only, no flag, no
  EU5 evidence. Keep unbound only if a flag is authored; else drop.

## Incorporation plan

### Phase 0 — decision and snapshot
- Decide merged-mod vs separate-mod dependency (recommendation: **merged** —
  one mod to load in Irony, porter can see the tags; the alternative keeps
  DTi's pipeline dependent on an external folder).
- Snapshot: clean git state in both repos; keep the pristine HET folder
  untouched as the merge source (work on copies inside DTi).

### Phase 1 — file merge (additive)
Copy from HET into `Shim Mods/Dynamic Tag Identity/`:
`common/country_tags/zzz_historical_european_tags.txt`,
`common/countries/`, `common/ideas/`, `common/government_names/`,
`common/on_actions/`, `history/{countries,provinces,diplomacy}/`,
`decisions/`, `events/`, `missions/`, `localisation/*.yml` (+ `replace/`),
`gfx/flags/<CODE>.tga` for the 75 codes.
Exclude: HET `tools/`, `.opencode/`, `.omo/`, `__pycache__`, descriptors,
and the 8 colliding base-tag TGAs (BRU/IRE/KRL/NOR/SWA/SWE/THU/VOL — DTi's
porter renders stay). Expected result: zero other path collisions (audited).

### Phase 2 — binding audit (per tag)
For tier 1 + tier 2 tags, verify with the porter's own machinery:
scripted EU5/1444 coat def? template-generated? setup locations translate to
EU4 provinces? Output: binding assignment per tag —
`identity` (EU4 code = EU5 code in `tools/tag_index.tsv`), `unbound`
(HET name/flag kept), or `exclude` (SXN; GTY/VBO unless flag authored).
Also decide per tag: releasable-only (most HET histories) vs starting —
that is HET's history/provinces data as copied; DTi does not change it.

### Phase 3 — porter universe extension
- `tools/port_eu5_flags.py` (EU4_TAGS glob at line 46) and
  `tools/port_eu5_names.py` (line 505): add DTi's own
  `common/country_tags/` as an additional tag-universe root so the 75 tags
  enter both pipelines. Keep vanilla adjudications pinned.
- Add Phase-2 identity bindings to `tools/tag_index.tsv`.
- Run porter; expect the known collateral drift on vanilla tags — apply the
  established surgical restoration (restore HEAD defkeys/blocks for vanilla
  tags; keep only additions for the new tags). Audit diff vs HEAD must show
  only intended additions.

### Phase 4 — flags and loc policy
- Targeted builds for newly bound stems (`build_flag_tgas.py <stems>`):
  porter EU5 renders **replace** HET TGAs for bound tags (delete/replace the
  copied HET `<CODE>.tga` so disc-atlas and shim use the EU5 render);
  unbound tags keep HET TGAs + manifest entries added manually/by porter
  pass-through for unbound stems.
- Loc: DTi generated loc (`localisation/zz_eu5_base_names…`, dynamic
  defined-text) and HET loc define the same `{CODE}` keys for bound tags —
  keep only DTi's for bound tags (drop those keys from the copied HET
  replace file) to avoid duplicate-key ambiguity; unbound tags keep HET loc.

### Phase 5 — history gaps
Author missing HET history files (ARS, BRL, OCC if bound) from EU5-1444
setup data: locations → EU4 provinces (porter province map), capital,
rank, dynasty, EU4 culture/religion mapped from EU5 setup context.
Validate with the audit script (cap/cult/rel/ref all yes).

### Phase 6 — goldens and tests
- `tools/audit_strings.py`: `history_ctx` reads EU4 vanilla
  `history/countries/{tag}*.txt` — extend with the merged DTi
  `history/countries/` root so new tags resolve.
- Regenerate `expected_picks.tsv` (+75 rows), `bookmark_picks.tsv`
  (new tags: 1444 base from HET history; dated bookmarks only where HET
  dated blocks exist), `test_report.txt`. Audit golden diff vs HEAD:
  vanilla-tag rows must be unchanged except LS-like intended cases.
- Run full suite (`pytest tests/`), native shim tests unaffected (no C++
  change expected).

### Phase 7 — in-game verification (manual, via run-eu4.sh/Irony)
- Country-select / releasable-nations screen lists new tags.
- LIM test case at 1444: release Limburg → dynamic name "Duchy of Limburg",
  EU5-rendered flag in diplomacy view and map.
- Spot-check one tier-1 (identity bound), one tier-2 unbound (HET flag),
  and confirm vanilla tags unchanged (PLC/Kiev case as regression probe).

### Phase 8 — commits and rollback
- One commit per phase (merge, bindings+porter, flags, goldens), pushed
  after each green test run. Rollback at any point: the merge is additive —
  deleting the copied `common/country_tags/zzz_…`, `common/countries/…`,
  `history/…` additions and reverting porter/tag_index/golden commits
  restores today's mod exactly.

## Open decisions for the user

1. Merged into DTi vs separate companion mod loaded before DTi?
2. Flag art policy for bound tags: EU5 porter renders override HET TGAs?
3. SXN: exclude from merge (recommended) or include as unbound?
4. GTY/VBO (no flag art anywhere): author TGAs, or drop the tags?
5. ARS/BRL/OCC history authoring in Phase 5 — worth it, or leave unbound
   flag-only?
