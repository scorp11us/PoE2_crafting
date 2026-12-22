# Bow repair, replacement and essence upgrades

The examples use synthetic bow text and fictional Exalted Orb prices. Run them after importing a [bow catalog](../README.md#bow-crafting-advisor). For essences include extras.json in the import.

```powershell
python -m poe2craft advise examples/bow-blocked.txt examples/bow-recovery.json --summary
python -m poe2craft advise examples/bow-blocked.txt examples/bow-restart.json --summary
python -m poe2craft advise examples/bow-magic.txt examples/bow-essences.json --summary
```

## Highest chance within the remaining budget

When slots or modifier families block required goals on a Rare bow, the advisor checks [one-step recovery options](bow-advisor.md#recovery-of-blocked-rare-bows). If prices and a budget are available, it also compares the probability of meeting **all required goals** on that same bow in at most two operations.

1. Begin with a priced Annulment or Chaos option that can open a path or complete the bow in one step. The ordinary one-step table still shows unpriced alternatives.
2. For each possible removal and replacement, stop on success. Otherwise evaluate one priced Exalted or Chaos roll using the new pool, occupied families, available slots and fractured modifiers. Compare mode allows different grades across the two repair steps. At most one enabled directional omen may be used across both.
3. For each first result, select the highest conditional chance affordable after the first spend. Stop if none can finish. Weight those chances by the probabilities of the first results. Select the first action with the highest combined chance, favoring the lower maximum spend on a tie.

The **share of outcomes by next action** describes how often each response would be chosen. Only the **Goals met** share is an immediate success. For example, on a toy pool where Annulment clears the right family half the time and the following Exalted roll succeeds one third of the time, the finish chance is 1/6. With prices 0.25 and 1 Ex, this requires a budget of 1.25 Ex even though the average spend is 0.75 Ex.

The JSON output contains `repair_curves` with total spend thresholds and `best_repair` for the known remaining balance. A null pick means no priced finish fits. A pending observation or unpriced expense hides the balance and the pick. Copy the bow after each operation. Each observation starts a new calculation with a new horizon. There is no automatic currency use or inventory tracking.

## Lowest expected future cost

Enter **Fresh** (`fresh_base_cost`) to enable a separate comparison. **Base** (`base_cost`) is the initial bow already charged to the session. **Fresh** is what you would pay for each new Normal bow of the same base ID and item level. A blank field disables this comparison. Zero explicitly assumes free fresh bases.

The advisor chooses the lowest expected cost among fully priced add-only plans starting from fresh. Each failed attempt gets an independent replacement, with no resale proceeds. Expected cost from fresh is mean spend per attempt divided by success probability. After each possible first repair result, the advisor compares restarting immediately with one more operation. It chooses the action with the largest positive expected saving, calculated as its conditional completion chance times the fresh expected cost minus the action cost.

Expected future cost equals mean repair spend plus the probability of unfinished repairs times the fresh expected cost. The original bow and prior expenses reduce the available budget but are excluded from future cost. This comparison assumes unlimited funding. Its recommendation can exceed the remaining balance. Missing prices can change the ranking, and no priced fresh plan means the comparison is unavailable. The budget calculation above works independently.

The search covers the listed repair actions and fixed fresh plans. It excludes longer recovery chains and any resale of failed items. Uniform removal, tier weights and repeat independence are assumptions. There is no measured live-game error bound.

## Optional Magic to Rare upgrades

Select **Advisor essences**, set individual prices in **Other rates**, or use the following IDs in the JSON `essences` array and `rates` object. The advisor considers these alternatives at the Regal step. No directional omen applies to the essence itself. A modeled guarantee covers the listed prefix tier only. Numerical rolls within that tier vary.

| ID | Prefix | Ordinary mod level | Assumed minimum item level |
|---|---|---:|---:|
| lesser_battle | +61–84 Accuracy Rating | 18 | 20 |
| battle | +124–167 Accuracy Rating | 36 | 40 |
| greater_battle | +237–346 Accuracy Rating | 58 | 60 |
| lesser_electricity | Adds 1 to 13–19 Lightning Damage | 8 | 12 |

The imported effect must match one eligible ordinary tier by group, level, template and ranges. Fixed lightning damage may be encoded as a constant or a 1–1 range. The bow needs a free Rare prefix and a compatible family. On the example Magic bow, Greater Essence of Battle meets the T4 accuracy goal in one modeled action. Use **Record result** or **Confirm last** to identify the essence. A copied upgrade alone can look like a Regal Orb.

### Evidence checked 2026-12-22

- [PoE-Craft b8aecd3](https://github.com/YacineBedd/PoE-Craft/blob/b8aecd3/scraper/out/extras.json) supplies the bow effects.
- [RePoE 6e752dd](https://github.com/repoe-fork/poe2/tree/6e752dd/data) describes the Magic to Rare upgrade and guaranteed modifier in base_items.json and the corresponding stats in mods.json. The export identifies client 1.0.0.5.3.
- [Path of Building PoE2 4ca8cb2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/4ca8cb2/src/Data/Essence.lua) links the bow effects to ordinary modifiers. The implementation uses tierLevel as a conservative eligibility gate. The true in-game item level restriction remains unverified.

Direct checks of PoE2DB returned HTTP 403 in this environment. Conflicting effects such as Greater Essence of Haste remain outside the planner. Verify the current game tooltip before spending. See [alternative sources](alternative-sources.md) and [issue log](../log_error.txt).
