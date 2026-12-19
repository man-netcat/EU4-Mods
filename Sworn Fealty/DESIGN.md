# Sworn Fealty — design

A tier-1 monarchy government reform for playing through a swarm of vassals.
The crown gives up most of its own army. Your vassals become loyal,
take no diplomatic slots, and fight your wars for you.

Status: **v1 implemented, not yet tested in game.** Target: EU4 1.37.5.
Every vanilla value below was checked against
`~/workspace/eu4-ck3-reference/eu4` (1.37.5.0).

---

## 1. Goals

1. **The player has almost no army of their own.** Force limit is cut hard.
   Wars are fought by vassals.
2. **No force-limit compensation from vassals.** Vassals do not add to the
   player's force limit. They field their own armies instead.
3. **Near-limitless vassals.** Diplomatic relations and relative power stop
   limiting the swarm.
4. **Much lower liberty desire** than any vanilla tier-1 option.
5. **No cheap exploits.** Don't let a player swarm, then annex everything at
   zero liberty desire, then leave the reform at no cost.

---

## 2. What limits a vassal swarm in vanilla

### 2.1 Diplomatic relations (the soft "vassal limit")

- There is **no hard vassal cap**. Each vassal uses one diplomatic relation
  (`takes_diplo_slot = yes`, set on `default` and inherited by `vassal`).
- Each relation over the limit costs **1 diplomatic power per month**
  (`HINT_DIPUPKEEP_TEXT`). For example, 40 vassals with 6 slots costs 34
  diplomatic power a month.
- Vanilla subject types that use no slot (`takes_diplo_slot = no`): daimyo,
  eyalet, tributary, trade protectorate, pronoia and others.

### 2.2 Liberty desire from relative power

- `LIBERTY_DESIRE_RELATIVE_POWER = 75` (defines.lua).
- `vassal` has `relative_power_class = 2`: all vassals **add their power
  together** with anyone supporting their independence, and compare the total
  with the overlord.
- `relative_power_class = 1`: each subject compares only itself (used by
  daimyo).
- `relative_power_class = 0`: **relative power is not considered at all**
  (used by `colony`).
- **Why this matters for this reform:** a crown with no army would give its
  vassals maximum liberty desire from relative power. So Sworn Vassals must
  use class 0. Otherwise cutting the player's force limit pushes every
  vassal into revolt.

### 2.3 How vassals add to the overlord's force limit in vanilla

| Source | Effect | In this design |
|---|---|---|
| `vassal_subject` static modifier (via `modifier_overlord`) | +1 land force limit per vassal | **Removed** for sworn vassals |
| `forcelimit_to_overlord = 0.1` | 10% of the vassal's force limit goes to the overlord | **Set to 0** |
| `vassal_forcelimit_bonus` (overlord modifier) | scales the 10% | Not used |

### 2.4 Other liberty desire sources (unchanged)

| Source | Vanilla value |
|---|---|
| Development ratio (`liberty_desire_development_ratio`, vassal) | 0.25 |
| Same dynasty | −5 |
| Diplomatic reputation | −3 per point |
| Trust | −0.4 per point |
| Positive / negative opinion | −0.1 / +0.2 per point |
| Overlord war exhaustion | +1 per point |
| Historical friend / rival | −50 / +50 |
| Vassal over 300 development | +50 |
| Diplomatic annexation blocked at | ≥ 50 liberty desire |

### 2.5 Hooks vanilla already gives us

- **Custom subject types** with `copy_from = vassal` and `count = vassal`, so
  old vassal triggers still count them. Precedents: `daimyo_vassal`,
  `incorporated_vassal`, pronoia, and your own `eu5_fiefdom`.
- **Reform-gated subject types and conversion back.** `promote_vassal_to_eyalet`
  checks `has_government_attribute = has_eyalets`. When the reform is lost,
  `convert_special_subject_to_vassal` turns eyalets back into vassals. Both use
  `create_subject` with `keep_liberty_desire = yes`.
- **Reform `effect` and `removed_effect`** (e.g. `kalmar_union`).
- **`on_create_vassal`** on_action (ROOT = new vassal, FROM = overlord).
- **`military_focus`** on subject types tells AI subjects how much to spend
  on army and forts. Vassal is 1.0, march is 1.5.

---

## 3. The design

### 3.1 Overview

| Piece | What it does |
|---|---|
| **Reform: Sworn Fealty** | Tier 1 (`feudalism_vs_autocracy`), monarchies only. Crown force limit cut heavily; vassals much more loyal. |
| **Subject type: Sworn Vassal** | Copy of `vassal`: no diplomatic slot, ignores relative power, lower base liberty desire, no force limit to the overlord, builds bigger armies. |
| **Auto-conversion** | Every vassal the overlord gains becomes a Sworn Vassal. Existing vassals convert when the reform is taken. |
| **Broken Oaths** | Leaving the reform turns them back into vassals with a temporary liberty-desire penalty. |

### 3.2 Reform: `sworn_fealty_reform`

- Tier: `feudalism_vs_autocracy` (tier 1, monarchy).
- `allow_normal_conversion = yes`, `legacy_equivalent = feudal_monarchy`,
  `valid_for_nation_designer = yes`, `nation_designer_cost = 20`.
- `custom_attributes = { sworn_fealty = yes }`.

**Bonuses**

| Modifier | Value | Why |
|---|---|---|
| `reduced_liberty_desire` | **20** | Large; matches the strongest common vanilla sources. |
| `liberty_desire_from_subject_development` | **−0.33** | The standard large vanilla value. Lets big vassals stay loyal. |
| `vassal_income` | **+0.25** | Same as Feudalism. Vassal money pays for the war effort you no longer fight yourself. |
| `nobles_influence_modifier` | **+0.05** | Same as Feudalism. |

**Penalties (the crown has no army)**

| Modifier | Value | Why |
|---|---|---|
| `land_forcelimit_modifier` | **−0.75** | The core nerf. A royal guard remains; anything bigger runs over the force limit. |
| `governing_capacity_modifier` | **−0.15** | A small royal domain. Rule through vassals instead of conquering directly. |
| `diplomatic_annexation_cost` | **+0.50** | Anti-exploit. Low liberty desire would otherwise make the swarm a cheap annex queue. |
| `max_absolutism` | **−10** | A feudal crown is bound by its oaths. |

Not touched: land maintenance, manpower, naval force limit. The army you are
still allowed costs the normal amount.

**Force-limit example (land):** percentage modifiers **add together**
before they multiply the base, so the cut has to be large to survive late
bonuses. A 300-development monarchy with ~25 base land force limit:

| Other force-limit bonuses | Without reform | With −75% |
|---|---|---|
| none (early game) | 25 | ~6 |
| +50% (ideas, policies, etc.) | 38 | ~19 |
| +100% (heavily stacked) | 50 | ~31 |

That's a royal guard early and a modest army late, never a main army. The
value is the main tuning knob. −0.60 is gentler, and −0.90 makes the crown
nearly armyless all game.

### 3.3 Subject type: `sworn_vassal`

```
sworn_vassal = {
    copy_from = vassal
    count = vassal                       # old vassal triggers still count it
    is_potential_overlord = { has_government_attribute = sworn_fealty }

    takes_diplo_slot = no                # unlimited vassals
    relative_power_class = 0             # ignores relative power (as colonies do)
    base_liberty_desire = -10.0          # the oath
    forcelimit_to_overlord = 0.0         # no force limit to the overlord
    military_focus = 1.5                 # AI vassals spend more on armies (march level)
    annex_cost_per_development = 10.0    # vassal 8
    max_government_rank = 1

    modifier_overlord = clear            # drops vassal_subject (+1 overlord force limit)
    modifier_subject = clear
    modifier_subject = { modifier = vassal_nation }        # keep vanilla +50% dev cost
    modifier_subject = { modifier = sworn_vassal_levies }  # see below
    # (vanilla's conditional modifier_subject blocks for subject_tax_modifier_25,
    #  same_religion_subject_bonus and the GER customs union are re-added as-is)

    overlord_opinion_modifier = is_vassal
    subject_opinion_modifier  = is_vassal
}
```

**`sworn_vassal_levies`** (on each sworn vassal):

| Modifier | Value | Why |
|---|---|---|
| `land_forcelimit_modifier` | **+0.25** | The vassals are the army now. They field bigger hosts than normal vassals. |

Inherited from `vassal`: income (`pays_overlord = 1.0`), joining the
overlord's wars, scutage and the other interactions, the restoration CB and
the sprites.

### 3.4 How a vassal becomes sworn

1. **When the reform is taken** (`effect`): every `vassal` becomes
   `sworn_vassal` (`keep_liberty_desire = yes`). Marches, unions and other
   subject types are left alone.
2. **On every new vassal**: hidden event `sworn_fealty.1` (mean time to
   happen 1 day, so it fires within about a month) converts any plain vassal
   of an overlord with `sworn_fealty`. This covers peace-deal
   vassalisation, diplomatic vassalisation, releasing a nation as a vassal,
   and transfers. It replaces an `on_create_vassal` hook, because vanilla and
   Historical European Tags both define that on_action and a third copy could
   override one of them.
3. **Diplomatic action "Bind by Oath"**: visible when the actor has
   `sworn_fealty` and FROM is its `vassal`. Allowed below 50 liberty desire,
   free, no acceptance needed.

### 3.5 Leaving the reform: Broken Oaths

`removed_effect` (with hidden event `sworn_fealty.2` as a safety net)
turns every `sworn_vassal` back into `vassal`, keeping
liberty desire, and gives each one a 10-year `sworn_fealty_oaths_broken`
modifier with `liberty_desire = +15`. Leaving also brings back the full
diplomatic-relations cost and relative power, so a big swarm will be in
trouble. Leaving is meant to be a serious decision.

### 3.6 AI

`ai = { factor = 0 }`. The AI never picks it. An AI with no army and an
unlimited swarm would warp campaigns and would also handle it badly.

---

## 4. Worked example

Overlord: 300 development, 6 diplomatic relations. Swarm: 40 vassals of
20 development each.

| | Normal vassals (Feudalism) | Sworn vassals |
|---|---|---|
| Diplomatic relations over limit | 34 → **−34 dip/month** | 0 |
| Relative power | all 40 summed → near the 75 cap | **not counted** |
| Development (0.25 × 20/300 × 100 ≈ 1.7) | +1.7 | +1.1 (×0.67) |
| Flat | 0 | −10 base −20 reform = **−30** |
| Result | Most vassals over 50 liberty desire | ~0; only opinion, war exhaustion and rivals matter |
| Overlord land force limit | full, plus +40 and 10% of vassal force limits | **−75%**, nothing from vassals |
| Who fights | You | Your vassals, each with +25% force limit and high military focus |

**What still keeps the swarm in check:**
- **Opinion.** +0.2 liberty desire per point of negative opinion.
- **War exhaustion.** +1 liberty desire per point. Long wars still hurt.
- **Vassals over 300 development.** The flat +50 still applies.
- **You can't enforce anything yourself.** With a tiny army you can't put
  down a rebellious vassal without the others' help, so diplomacy matters.

**Known trade-off:** with relative power ignored, a rival supporting a
vassal's independence no longer raises its liberty desire through power. It
can still back the vassal in an independence war, and opinion effects still
apply.

---

## 5. Optional extras (not in v1 unless you want them)

| # | Idea | Effect | Recommendation |
|---|---|---|---|
| A | Liege-lord **vassal wars** (`allow_vassal_war = yes`) | Sworn vassals can fight each other, like daimyo. | Fun but chaotic. **No** for v1. |
| B | **Royal Guard** tweak | Instead of −75% force limit, cut force limit to a fixed small number. | EU4 has no clean "fixed force limit". Percent is the reliable lever. **No.** |
| C | **Succession oath event** | When the ruler dies, low-opinion sworn vassals get a temporary +10 liberty desire unless you pay. | Worth it after v1 is playtested. |
| D | **Raise the Levies** decision | Every sworn vassal gets +25% morale for 2 years at the cost of +10 liberty desire on each. | Strengthens vassals, not you. Fits the theme. **Maybe** later. |

---

## 6. Risks to check in game (must test before release)

1. **Auto-conversion.** Release a vassal and confirm it becomes a Sworn
   Vassal within about a month (`sworn_fealty.1`). "Bind by Oath" does the
   same thing at once.
2. **`relative_power_class = 0` on a vassal-like type.** Confirm the
   relative-power line disappears from the liberty-desire tooltip.
3. **`modifier_overlord = clear`.** Confirm the overlord's force-limit
   breakdown shows no vassal entries.
4. **`count = vassal`.** Check the HRE, `vassal = X` triggers and the
   annexation UI. Vanilla's `is_subject_of_type = vassal` **will not** match
   sworn vassals (the same as daimyo).
5. **Overriding `common/governments/00_governments.txt`.** It's the only way
   to add a reform to the tier list. Conflicts with Charlemagne's Legacy and
   750BC Greek Colonisation.
6. **AI vassal behaviour in wars.** Check that AI vassals actually join and
   push sieges when the overlord has almost no army.

---

## 7. File plan

```
Sworn Fealty/
  descriptor.mod                                   (new_mod.py)
  common/governments/00_governments.txt            vanilla copy + 1 line in feudalism_vs_autocracy
  common/government_reforms/sworn_fealty_reform.txt
  common/subject_types/sworn_fealty_subject_types.txt
  common/event_modifiers/sworn_fealty_modifiers.txt  sworn_vassal_levies, sworn_fealty_oaths_broken
  common/new_diplomatic_actions/sworn_fealty_actions.txt   bind_by_oath
  events/sworn_fealty_events.txt                     hidden sweeps: convert new vassals; revert if the reform is lost
  common/scripted_effects/sworn_fealty_effects.txt   convert all / revert all
  localisation/sworn_fealty_l_english.yml            (UTF-8 with BOM)
```

Icons reuse vanilla sprites. No new graphics are needed for v1.
