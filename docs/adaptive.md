# Adaptive bow crafting

**Adaptive plan** is on by default for a new desktop workshop. Choose a bow, goals, available essences, directional omens and prices as in the [workshop guide](bow-advisor.md). Click **Preview** or **Start session**. Turn off the checkbox before previewing to see the full fixed-plan comparison. Saved sessions keep their original setting. Older configurations and command-line plans default to fixed mode unless they include `"adaptive": true`.

The advisor chooses the next action by comparing the chance of meeting every required goal under the same spending limit. It can add modifiers, repair a Rare bow, or start over once. Each branch selects its own continuation. The planner stops when all requirements are met or no supported path can finish.

## Continue, repair or start over

Enter the unit prices of Orb of Annulment and any available Chaos grades under **Other rates**. This enables those repair actions for adaptive planning, including after a future unsuccessful addition. Leave a repair rate blank to exclude that action. Set **Fresh** (`fresh_base_cost`) to the price of an ordinary Normal replacement of the same base ID and item level. A blank field excludes replacement. Zero explicitly models a free base. The starting bow price in **Base** has already been paid.

Try this [synthetic example](../examples/bow-rescue.json) using the 1.0 profile. The fictional 3 Ex budget includes at most two repairs of the current bow and one replacement.

```powershell
python -m poe2craft advise examples/bow-blocked.txt examples/bow-rescue.json --summary
```

This example requires T1 attack speed and T1 projectile skill level. The existing physical damage prefix is expendable. The lower projectile tier blocks the target. The best first action in the model is Orb of Annulment for 0.5 Ex. It has a 1/3 risk of removing the required attack speed modifier. The estimated overall completion chance is 0.139819%. Starting on a new bow immediately gives 0.006817% under the same assumptions.

| Removed by the first Annulment | Next decision | Conditional chance to finish |
|---|---|---:|
| Physical damage | Use a second Orb of Annulment | 0.10719% |
| Attack speed | Start on a fresh Normal bow | 0.00593% |
| Projectile skill level | Use an Exalted Orb | 0.30634% |

Each row occurs with probability 1/3. The conditional chances include all subsequent modeled decisions. The probability of buying a replacement includes paths that take later actions first. It is separate from the chance to complete the craft.

To record a purchase, paste a Normal bow of the same base and item level, select **restart** and click **Record result**. For a clipboard observation, choose **restart** and **Confirm last**. In the CLI use `python -m poe2craft observe 1 fresh-bow.txt --confirm restart` with the actual session ID and file. This records the purchase once in the existing session. A change of rarity alone never charges the price. Confirmed spending and the remaining omen allowance carry over. The replacement starts without explicit modifiers or slot changes and permits additions only. The session accepts one replacement even when it is free.

## Reproduce the addition example

Import the [1.0 bow profile](alternative-sources.md) with extras.json. Substitute the printed snapshot ID if it is not the latest import.

```powershell
python -m poe2craft advise examples/bow-magic.txt examples/bow-adaptive.json --summary
```

The [synthetic Magic bow](../examples/bow-magic.txt) already has an attack speed suffix. The [example configuration](../examples/bow-adaptive.json) asks for added physical damage T3 or better and accuracy T4 or better. The fictional budget is 2.1 Ex. Use Orb of Augmentation for 0.1 Ex. It must add a prefix because the Magic suffix slot is occupied.

| Augmentation outcome | Chance | Next decision | Chance to finish from there |
|---|---:|---|---:|
| Accuracy T1–T4 | 2.68126% | Greater Essence of Abrasion for 2 Ex | 100% |
| Added physical damage T1–T3 | 1.56407% | Greater Essence of Battle for 2 Ex | 100% |
| A lower tier of either target | 22.79075% | Stop adding mods because the family is occupied | 0% |
| Any other eligible prefix | 72.96391% | Regal Orb for 0.5 Ex, then Exalted Orb for 1 Ex only if Regal hits a target | 0.02173% on average |

The modeled chance of finishing in this attempt is **4.261194%**. The highest fully affordable fixed plan yields **2.681265%**. The extra chance comes from reacting to both possible target hits and preserving a small chance after an unrelated first prefix. The displayed 100% assumes the corresponding essence grants the modeled tier. The range within the tier is variable. All estimates depend on [unverified data and assumptions](restart.md#evidence-checked-2026-12-22). This example provides no estimate of the error relative to live rolls.

Copy the bow again after one action. Use **Record result** or **Confirm last** to identify the actual currency. In a budgeted session the adaptive recommendation pauses while the remaining balance is unknown. A pending observation may be confirmed. A missing price in a saved configuration requires a new session with corrected rates and the remaining budget. The app does not interact with the game.

## Model and boundaries

- The solver uses dynamic programming. Additions consume slots. Up to two repairs using Annulment, Chaos, Perfect Essences or Alloys can interrupt additions on the original Rare bow. Each confirmed use reduces the remaining repair count. Starting over consumes the single replacement allowance and ends repair eligibility. It considers eligible Transmutation, Augmentation, Regal, Exalted, enabled [essence upgrades](restart.md#optional-magic-to-rare-upgrades) and directional omens. In Compare mode the adaptive planner may mix orb grades. The fixed comparison uses one grade per route, so the difference in that mode may also reflect mixed grades.
- Each state tracks rarity, occupied slots, blocked families, satisfied goals, remaining directional omen allowance and available funds. The solver takes the weighted mean of the best continuation probabilities over eligible outcomes. All outcomes contribute to the denominator, including failed attempts. It compares probabilities to 12 significant digits. Ties favor more preferred and then optional goals on successful paths, lower known mean spend, fewer mean rolls and finally an unassisted action.
- With a budget, every contemplated action needs a known rate and must fit the remaining funds on that branch. Rates are converted to common integer units for budget checks. Prior spending and the base cost reduce funds only once. Without a budget, unpriced additions are allowed. Repairs still require a rate and a replacement requires an explicit price. Unknown prices suppress the corresponding expected spend. The displayed averages include early stops and the probability-weighted future cost of a replacement. They exclude past spend and independent retries. Buying the replacement does not count as a roll.
- The adaptive allowance defaults to one directional omen. With `omen_limit` set to 2, the solver can use two on separate rolls. Confirmed orb and omen combinations already recorded in the session reduce the allowance for subsequent adaptive additions. Manual expenses reduce funds only. No inventory is read. The separate fixed mode retains its per-plan limits.
- With no summary flag the JSON includes the fixed strategies and the `adaptive` object. Each first-roll branch lists matching modifier IDs, tiers, individual and combined probabilities, the next action, its price and the conditional finish probability. Branch probabilities sum to one. The summary combines branches with the same goal and response using weighted averages. The best fixed comparison uses the same remaining funds and omen allowance.
- The JSON `status` describes add-only feasibility. Even when it is `blocked`, consult `adaptive` for repair and replacement decisions. The separate [two-roll comparison](restart.md) still measures completion without a replacement. The adaptive ranking includes future additions, repair and replacement and uses the remaining budget.
- Annulment and Chaos choose uniformly among eligible unfractured modifiers. A directional omen filters the removed side. Chaos then recomputes the entire replacement pool, including the removed family, subject to grade and slot limits. Removal risk counts loss of a required modifier before any replacement. The solver excludes Annulment of the last Rare modifier because a Rare copy without explicit modifiers fails validation. An identical Chaos outcome cannot be detected from item text alone. Use **Same Chaos roll** to count one manually confirmed use against the repair allowance, omen limit and budget.
- Checked 2026-12-22 against [RePoE 6e752dd base_items.json](https://github.com/repoe-fork/poe2/blob/6e752dd/data/base_items.json), client export 1.0.0.5.3. The descriptions support random removal, Chaos replacement and suffix targeting by Dextral Annulment and Erasure. They give no numerical frequencies. Direct access to [Orb of Annulment](https://poe2db.tw/us/Orb_of_Annulment) and [Chaos Orb](https://poe2db.tw/us/Chaos_Orb) was blocked by the proxy with HTTP 403.
- The solver assumes the configured rates and pool weights. It optimizes tier goals under the catalog model, with no numerical roll or final DPS target. Comparing many currencies, grades and budgets on a blank bow can take longer than a fixed preview.

## CPU use during a session

The desktop process reuses up to 20,000 decisions for bows with at most three explicit modifiers from the most recent model. It still enumerates every first action and reports the actual tiers on the current bow. The cache distinguishes prices, goal flags, pools, fractures, slot limits, available moves, funds and remaining allowances. It holds no copied text. A new CLI process starts cold. A new model or an uncached branch still requires computation.

## Perfect Essences and Alloys

Use bow profile 1.0 with extras.json. Enable **Adaptive plan**. Choose a guaranteed effect by currency name in the goal selector. Enter its price under **Other rates → Rare replacements**. Prices enable these actions, including when planning without a budget. A single guaranteed tier uses T1 in the model. Numeric values within its range are not guaranteed. The separate fixed comparison covers ordinary additions.

```powershell
python -m poe2craft advise examples/bow.txt examples/bow-perfect.json --summary
python -m poe2craft currency examples/bow.txt --action perfect_flames+sinistral_crystallisation
```

The example targets extra fire damage while retaining T1 attack speed. The Rare bow has one prefix and one suffix. With uniform removal, the essence alone keeps attack speed half the time. Sinistral Crystallisation removes only the prefix, so the modeled success chance becomes 100% within the example budget. Dextral Crystallisation would remove the suffix instead. Confirm the combination after copying the result to count both items and rerun the plan.

| Goal and rate ID | Minimum iLvl used | Guaranteed effect |
|---|---:|---|
| perfect_abrasion, perfect_electricity, perfect_flames, perfect_ice | 72 | Gain 15–20% of damage as extra physical, lightning, fire or cold respectively |
| perfect_battle | 72 | +2 to level of all attack skills |
| perfect_haste | 72 | 20–25% chance to gain Onslaught on killing hits with this weapon |
| protective_alloy | 25 | +51–74 maximum Runic Ward |
| prismatic_alloy | 45 | 20–30% increased ailment magnitude |
| celestial_alloy | 65 | +327–427 accuracy and 5–8% increased attack speed |
| sovereign_alloy | 65 | 20–30% increased effect of socketed augments |
| runebinders_alloy | 65 | 40–50% increased effect of mark skills |
| transcendent_alloy | 65 | 15–20% increased physical damage and +7–10 to all attributes |

These effects never appear in the ordinary random pool. Use advanced copy for multi-line effects. The planner excludes occupied families before the roll, including the shared family of the four extra damage effects. It assumes uniform removal among unfractured modifiers that satisfy the omen and leave space for the new modifier. For example, a full prefix side requires removing a prefix to add another. These eligibility assumptions, item-level gates and frequencies still need in-game checks. Each operation uses one of two repairs on the original bow.

[Path of Building 4ca8cb2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/4ca8cb2/src/Data/Essence.lua) supplies the six Bow mappings. [RePoE 6e752dd](https://github.com/repoe-fork/poe2/blob/6e752dd/data/mods.json) supplies tiers and families. PoE-Craft extras.json links effects to bows and supplies the English templates. Its merged ranges include other weapon types. The model uses bow-specific values.

## Current bow actions

Enable **Adaptive plan**, enter an Alchemy rate or select an omen marked **first action** and supply both rates. The planner considers Alchemy on Normal or unfractured Magic bows, Sinistral and Dextral Alchemy, both Homogenising omens, Greater Exaltation, Greater Annulment, Omen of Light and Whittling. Alchemy and its two omens are also considered immediately after buying a fresh Normal bow. Other first-action options apply to the current copy only. Copy again after each operation to reconsider these options.

```powershell
python -m poe2craft advise examples/bow-normal.txt examples/bow-alchemy.json --summary
python -m poe2craft advise examples/bow.txt examples/bow-alchemy-restart.json --summary
python -m poe2craft advise examples/fanatic-bow-normal.txt examples/bow-alchemy.json --summary
```

The restart example reserves 1 Ex for the new base and leaves 1.5 Ex for Alchemy with a directional omen. All prices are fictional. The [Fanatic Bow](https://poe2db.tw/us/Fanatic_Bow) fixture matches the FourBow7Endgame identifier and level 100 from the user's Craft of Exile link. The base stats remain disputed. No Craft of Exile weights were imported.

The example targets T1 additional arrows. The comparison uses full sets of four Alchemy draws or two Greater Exaltation draws, removing conflicting families and occupied slots between draws. Each set costs one orb and at most one omen. Alchemy discards existing explicit modifiers. Greater Annulment removes an unordered pair, uses one repair and must leave at least one modifier. The output groups results by matched goal indices and next decision. JSON indices start at zero. See [model assumptions](bow-audit.md#experimental-omen-previews) for the unverified rules.
