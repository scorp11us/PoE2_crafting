# Adaptive crafting on one bow

**Adaptive plan** is on by default for a new desktop workshop. Choose a bow, goals, available essences, directional omens and prices as in the [workshop guide](bow-advisor.md). Click **Preview** or **Start session**. Turn off the checkbox before previewing to see the full fixed-plan comparison. Saved sessions keep their original setting. Older configurations and command-line plans default to fixed mode unless they include `"adaptive": true`.

The adaptive planner chooses one action now and considers a different continuation after each possible roll. The objective is to complete every required goal on this bow before the available slots or budget run out. It stops on success or when no supported addition can finish the job. A stopped branch may still be a candidate for the separate [Rare bow repair comparison](restart.md) after the next observation.

## Reproduce the example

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

- The solver evaluates the whole remaining add-only path using dynamic programming. Each draw consumes a slot, so the search has a finite end. It considers eligible Transmutation, Augmentation, Regal, Exalted, enabled [essence upgrades](restart.md#optional-magic-to-rare-upgrades) and directional omens. In Compare mode the adaptive planner may mix orb grades. The fixed comparison uses one grade per route, so the difference in that mode may also reflect mixed grades.
- Each state tracks rarity, occupied slots, blocked families, satisfied goals, remaining directional omen allowance and available funds. The solver takes the weighted mean of the best continuation probabilities over eligible outcomes. All outcomes contribute to the denominator, including failed attempts. It compares probabilities to 12 significant digits. Ties favor more preferred and then optional goals on successful paths, lower known mean spend, fewer mean rolls and finally an unassisted action.
- With a budget, every contemplated action needs a known rate and must fit the remaining funds on that branch. Rates are converted to common integer units for budget checks. Prior spending and the base cost reduce funds only once. Without a budget, unpriced actions are allowed. Unknown prices suppress the corresponding expected spend. The displayed averages include early stops and exclude past spend, replacement bases and retries.
- The adaptive allowance defaults to one directional omen. With `omen_limit` set to 2, the solver can use two on separate rolls. Confirmed orb and omen combinations already recorded in the session reduce the allowance for subsequent adaptive additions. Manual expenses reduce funds only. No inventory is read. The separate repair and fixed modes retain their per-plan limits.
- With no summary flag the JSON includes the fixed strategies and the `adaptive` object. Each first-roll branch lists matching modifier IDs, tiers, individual and combined probabilities, the next action, its price and the conditional finish probability. Branch probabilities sum to one. The summary combines branches with the same goal and response using weighted averages. The best fixed comparison uses the same remaining funds and omen allowance.
- The solver does not interleave removals, fresh starts or rerolls with additions. It optimizes tier goals under the catalog model, with no numerical roll or final DPS target. Comparing many currencies, grades and budgets on a blank bow can take longer than a fixed preview.
