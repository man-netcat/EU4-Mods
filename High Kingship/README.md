# High Kingship - adding an "international organisation" to EU4 1.37.5

A port of EU5's `high_kingship` international organisation to EU4, and the
notes on why it had to be built the way it was.

## 1. The short answer

EU5's international organisations are data. EU4's are not. EU4 has exactly
three hardcoded organisations (the Holy Roman Empire, the Papacy and the
Mandate of Heaven) and no framework for a fourth, so an *extra* organisation
cannot be declared into existence the way it can in EU5. What a mod can do is
build one out of the systems EU4 does expose: diplomatic actions, decisions,
country modifiers, scripted elections, custom CBs and events. That is what
this mod is.

## 2. The evidence (checked against this install, 1.37.5)

EU5 - `.../Europa Universalis V/game/in_game/common/international_organizations/high_kingship.txt`
plus `readme.txt` in the same folder, which documents ~50 attributes
(`has_target`, `leader_change_trigger_type`, `leadership_election_resolution`,
`land_ownership_rule`, `variables`, `on_joined`, ...) and the sibling folders
`international_organization_special_statuses/`, `..._payments/`,
`..._land_ownership_rules/`. One file = one new organisation.

EU4:

| System | File | Verdict |
| --- | --- | --- |
| Empire reforms | `common/imperial_reforms/` | Only `empire = hre` or `empire = celestial_empire` appear anywhere in `common/`. No third key exists. |
| Imperial incidents | `common/imperial_incidents/` | HRE only, same key. |
| IO windows | `interface/hre.gui`, `papacy.gui`, `celestialempireview.gui` | One window per hardcoded IO; no generic panel. |
| Diplomatic actions | `common/new_diplomatic_actions/` | New action *names* cannot be added (`00_diplomatic_actions.txt` only registers icons for `static_actions`), but extra action definitions are loaded from mods - see the local `EU5 Interactions` mod. |
| Subject types | `common/subject_types/00_subject_types.txt` | Header: "Full modding not supported... Custom ones CAN be created... although this is not currently very functional." |
| Custom GUI | `common/custom_gui/example.txt` | Scripted buttons/text/icons/windows, but only inside existing windows (`hre_window`, `countrygovernmentview`, ...). |
| On actions | `common/on_actions/00_on_actions.txt` | `on_yearly_pulse_2..5` are empty hooks meant for mods. `on_monarch_death` is not (see 5). |

The practical consequence: `empire = hre` cannot be duplicated, so the only
faithful option is to emulate the organisation's *behaviour* and hang it on
EU4's real UI surfaces.

## 3. What this mod implements

| EU5 concept | EU4 implementation |
| --- | --- |
| `high_kingship` organisation | Global flag `high_kingship_founded`; the sitting High King is the country with the `ard_ri` flag. |
| Membership, `can_join_trigger`, `on_joined` | `high_kingship_invite` / `high_kingship_join` / `high_kingship_leave` diplomatic actions plus the `high_kingship_member` flag and permanent country modifier. |
| `leader_title_key`, `override_ruler_title` | Not scriptable in EU4; the title is carried by the `Ard Ri of Ireland` modifier and the decisions/events text. |
| `leader_change_trigger_type = rulerchange`, `vote` | A Feis every 12 years (plus whenever the title falls vacant): every member may press a claim, claims are ranked by development/prestige, the assembly picks among the strongest. |
| `laws` / `policies` | Three decisions (Brehon Law, Law of Hosting, Right of Coinage) that apply a permanent modifier to every member, including future joiners. |
| `high_kingship_reclamation` CB | `cb_high_kingship_reclamation` with a custom wargoal restricted to the four Irish areas. |
| `auto_leave_trigger` (capital leaves Ireland) | Yearly upkeep event `high_kingship.20`. |
| `auto_disband_trigger` | Dissolve effect when no claimant comes forward, or from the "Let the High Kingship Lapse" decision. |

Founding: `Proclaim the High Kingship` needs an Irish capital, a Christian
monarchy or tribe, peace, 25 prestige, and either Meath (373, the Hill of
Tara) or 60 development.

## 4. Files

```
common/event_modifiers/high_kingship_modifiers.txt      modifiers for king/members/laws
common/opinion_modifiers/high_kingship_opinions.txt     sworn/oath-breaker opinions
common/scripted_triggers/high_kingship_triggers.txt     Ireland, title, eligibility
common/scripted_effects/high_kingship_effects.txt       join, leave, crown, dissolve, Feis
common/new_diplomatic_actions/high_kingship_actions.txt invite / petition / renounce
common/cb_types/high_kingship_cb.txt                    reclamation CB
common/wargoal_types/high_kingship_wargoals.txt         Irish provinces only
common/on_actions/high_kingship_on_actions.txt          yearly upkeep on the _3 hook
decisions/high_kingship_decisions.txt                   found, Feis, 3 laws, dissolve
events/high_kingship_events.txt                         proclamation, Feis, upkeep
localisation/english/high_kingship_l_english.yml
```

No vanilla file is overridden, so the mod is compatible with other mods
(including `Pirate Federations`, which uses the `_2` pulse hook).

## 5. Known limits

* **No IO panel.** EU4 has no generic organisation window. The mod's face is
  the decisions list, the diplomacy screen actions and the country modifiers.
* **Elections are timed, not on ruler death.** EU5 re-elects when the leader
  dies; EU4 only exposes that through `on_monarch_death`, which is a populated
  vanilla on_action. Overriding it (`common/on_actions/zz_high_kingship.txt`
  with `on_monarch_death = { on_monarch_death_effect = yes
  high_kingship_on_monarch_death_effect = yes }`) would fight every other mod
  that does the same, so this mod uses a 12-year Feis instead. If the High
  King is annexed the title re-opens within a year.
* **The ruler's displayed title does not change.** Only the modifier name and
  the event text call him Ard Ri.
* **Internal war is not blocked**, matching EU5 (`can_declare_war = always =
  yes` there): members can still fight each other.
