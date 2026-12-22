# Bow workshop

This first desktop workbench uses Python's optional Tk module. On Windows include Tcl/Tk when installing Python. Import the reference data as described in the README. Run from the directory containing the catalog.

1. Run `python -m poe2craft desktop`. Paste one complete English bow with advanced modifier descriptions. Alternatively choose a base and item level, click **Create** and edit the text. A blank base is a hypothetical Normal item. The level is a modeling input. It does not prove that the base drops at that level.
2. Select a modifier, the worst acceptable tier and a priority. Click **Add** for each goal. T2 includes T1. At least one goal must be required. Required goals determine success. Preferred and optional outcomes break probability ties, in that order. The plan stops when all required goals are met.
3. Leave [Adaptive plan](adaptive.md) enabled to choose the next action according to the observed roll. Clear it to display fixed routes. Enter prices in Exalted Orbs. Base means the entire starting bow including existing modifiers. Zero assumes free replacements. Enter rates per orb and a budget if known. Missing rates disable affected cost estimates. **Preview** does not save the item.
4. **Start session** saves the current item, goals, rates and catalog snapshot in the local SQLite database. Changes to the editor only affect previews and new sessions. Use **Resume** to recover a saved session. Older catalog snapshots remain accessible via the CLI.
5. After one operation replace the editor contents, select the currency and click **Record result**. Leave **Infer** selected for an unconfirmed guess. Alternatively enable clipboard monitoring, copy the same bow after each operation, then select the currency and click **Confirm last** before the next change. Monitoring reads clipboard text every 850 ms while enabled in an active session. It can save the entire accepted bow description, including notes, in plain text. Use a dedicated clipboard and disable monitoring before unrelated work. The app cannot verify item identity. It never clicks, sends keys or accesses game memory.
6. **History** shows UTC events, modifier changes and known spend. Unconfirmed or unpriced changes suppress the remaining balance. After a change the price of an equivalent replacement is unknown. The advisor only compares affordable remaining routes on the current bow when the balance is known. A paused recommendation means no fully priced complete route fits. Other listed routes are hypothetical.

## Command line

```powershell
python -m poe2craft advise examples/bow.txt examples/bow.json --summary
python -m poe2craft advise examples/bow.txt examples/bow.json --start --summary
python -m poe2craft observe 1 next-bow.txt --confirm exalt
python -m poe2craft history 1
```

Replace 1 with the printed session ID. Omit the summary flag on advise for per-step probabilities. Use an exact mod_id or unambiguous group_id from pool. A goal can include an alternatives array of IDs. A matching tier of any listed ID satisfies that goal. Goals must have disjoint IDs. The editor supports one ID per goal. The CLI supports alternatives.

## Scope and model

See [currency coverage and the bow audit](bow-audit.md) for graded currency comparisons, single-action previews, material expenses and source conflicts.

Only ordinary, non-unique Bows are enabled. The model enumerates legal prefixes of plans using Transmutation, Augmentation, Regal and Exalted Orbs. These add one affix each. The model preserves existing affixes. Optional grades, directional omens and [bow essence upgrades](restart.md#optional-magic-to-rare-upgrades) extend these plans. Final DPS targets and numeric rolls within tiers are outside the model. The minimum item level tests family and slot compatibility of the required goals on a fresh base with the same slot adjustments.

Each transition uses the eligible tier weight divided by the total eligible weight. States with the same prefix count, blocked families and completed goals share future transitions at a given step. The calculation propagates floating-point probability mass without sampling. It stops on success, lack of rolls, an unreachable required goal or plan exhaustion. Fixed mode compares predetermined routes. Adaptive mode selects a continuation at every possible result before choosing the first roll. Both modes replan after each observation. It cannot certify global optimality over other mechanics.

The highest single-attempt probability is distinct from the lowest expected repeat cost or fewest expected operations. Repeat estimates assume independent identical replacements and no resale. See [budget bounds](economy.md). The budget ranking uses the lower bound. The next-action suggestion prioritizes single-attempt probability among fully affordable priced routes when a budget is known.

The example uses synthetic item text and fictional prices. On 2026-12-21 the [Bows](https://poe2db.tw/us/Bows) and [Dualstring Bow](https://poe2db.tw/us/Dualstring_Bow) pages returned HTTP 403. No bow-specific field was verified against the live game. The reference export at b8aecd3 has no known game patch. See [issue log](../log_error.txt).

## Directional omens in plans

In **Advisor omens** select the omens available to you. Set their individual prices under **Other rates** in Exalted Orbs. **Preview omen** only affects the separate single-currency inspection. To compare in the CLI use the [synthetic example](../examples/bow-omens.json).

```powershell
python -m poe2craft advise examples/bow.txt examples/bow-omens.json --summary
python -m poe2craft observe 1 next-bow.txt --confirm exalt+dextral_exaltation
```

Replace the example session ID and file with your saved session and next observation. In the desktop recording dropdown select the combination before recording or confirming the last inferred addition. Confirmation checks the side and eligible tier. It cannot prove the omen was used. The history counts the orb and omen separately. Avoid recording the same omen as a manual expense. Missing prices leave the remaining balance unknown.

| Config key | Orb family | Side |
|---|---|---|
| sinistral_coronation | Regal | Prefix |
| dextral_coronation | Regal | Suffix |
| sinistral_exaltation | Exalted | Prefix |
| dextral_exaltation | Exalted | Suffix |

By default the planner compares each original plan with every placement of one enabled omen across the selected grades. An omen filters only the affected draw and adds its price only when that step is used. A branch without eligible tiers stops before spending that step. This is a fixed-plan model. Each new observation starts a fresh comparison. Omen selections express availability for planning, not an inventory count. Repeated attempts assume equivalent supplies.

The first-roll comparison sums chances of hitting any missing required goal on that roll among displayed routes. Overall success requires all required goals. Equal success and preference scores at 12 significant digits favor fewer omens before comparing expected operations. A directional roll can accelerate an early hit without improving the final success probability.

Source checked 2026-12-21 — [PoE-Craft extras.json b8aecd3](https://github.com/YacineBedd/PoE-Craft/blob/b8aecd3/scraper/out/extras.json), fields forces, reqids and poe2dbDisabled. The live patch is unknown. The four combinations and three orb grades were checked against the existing single-roll preview. The estimates remain unverified in game.

## Two omens on separate rolls

Enable **Allow two omens on separate rolls** under **Advisor omens** or set `"omen_limit": 2` alongside `omens` in the plan JSON. This setting applies to add-only plans, two-step repairs and each fresh attempt. Each roll may use one compatible omen. Repeating an omen assumes two copies are available and charges both if both rolls take place. Existing sessions default to one. Fixed comparisons and repairs use the same per-plan limit on each observation. Adaptive additions subtract previously confirmed omen uses from the session allowance. Check remaining supplies yourself.

Try the [example](../examples/bow-two-omens.json) with the 1.0 bow profile and extras.json.

```powershell
python -m poe2craft advise examples/bow-magic.txt examples/bow-two-omens.json --summary
```

The Magic bow has T1 attack speed. The other targets are flat physical damage T3 or better, Dexterity T4 or better and Critical Damage Bonus T4 or better. The fictional budget is 4.4 Ex. The best affordable modeled route starts with Greater Essence of Abrasion for 2 Ex. Each subsequent Exalted Orb uses its own Omen of Dextral Exaltation, for 1.2 Ex per roll.

- The first suffix roll has a 7.63723% chance of meeting the Dexterity target and 3.57995% for Critical Damage Bonus. It must hit one of the two targets to continue.
- Only 11.2172% of attempts reach the second suffix roll. At that step the displayed odds average over both possible first hits. Copy the actual result to see the odds for the remaining target.
- Overall completion is about 0.617954% per attempt. With one omen allowed, the best fully affordable route in this example gives about 0.356329%. These estimates depend on the imported pool and assumed prices.

In each JSON strategy, `steps[].reach` is the probability of using that action. The `goal_odds` array follows the goals in input order and gives each goal's chance of being newly met conditional on using the action. `first_success` is the unconditional probability of first completing all required goals there. The step cost includes any omen. The calculation reuses shared draw sequences only when available slots, family exclusions, goal possibilities and remaining plan length permit the same transitions. It evaluates prices separately.

## Recovery of blocked rare bows

With **Adaptive plan** enabled, the advisor can combine additions with two priced repairs and one replacement. See [how to record a replacement](adaptive.md#continue-repair-or-start-over). The following standalone estimates are available with **Adaptive plan** cleared.

When the remaining required goals cannot fit because of slots or modifier families, the advisor checks one Orb of Annulment or Chaos Orb operation. Chaos follows the selected grade. Compare includes all three grades. In **Advisor omens** select Sinistral (prefix) or Dextral (suffix) Annulment or Erasure to compare side-restricted removal. Erasure restricts removal only. Chaos replacement uses all eligible sides and may roll the removed family again.

```powershell
python -m poe2craft advise examples/bow-blocked.txt examples/bow-recovery.json --summary
```

The example prices are fictional. The wrong projectile skill tier blocks T1. Removing one of three unfractured modifiers uniformly gives a 1/3 chance of freeing that family. Restricting removal to the two suffixes gives 1/2, with a 1/2 chance of losing the required attack speed modifier.

- **Finish** means every required goal is met immediately.
- **Open** means unfinished with compatible slots and families at the item's level. It assumes ordinary additions are available. It does not guarantee success, affordability or availability at a particular grade.
- **Still blocked** is the remaining probability. These three outcomes are mutually exclusive.
- **Removal risk** overlaps those outcomes. It counts removal of any currently met required modifier even if the replacement restores it. Fractured modifiers are excluded.

The list omits actions with no path to open or complete, empty eligible pools or missing replacement weights. Known over-budget choices appear last. Within each group the order favors lower removal risk, then immediate completion, then opening a path. Costs cover only this operation. Unknown prices are shown explicitly. A known budget enables a separate two-operation comparison. Enter **Fresh** to also compare the expected cost of starting again with a Normal bow. See [repair and replacement assumptions](restart.md).

Use **Record result** with the orb and optional omen or **Confirm last** after a clipboard change. Confirmation checks the transition against eligible removals and replacements. An identical item copy cannot establish consumption. A copy without any explicit mods on a rare bow still fails ordinary item validation.

If the entire bow text stayed identical after Chaos, select the exact orb and optional omen and click **Same Chaos roll** once. In the CLI use `python -m poe2craft observe 1 next-bow.txt --confirm chaos --unchanged-chaos`. The app checks whether at least one eligible modifier can return at its original tier. Only the player can confirm that the roll happened. History marks it with `unchanged_chaos` and leaves the removed modifier unspecified.

Source scope — [PoE-Craft extras.json b8aecd3](https://github.com/YacineBedd/PoE-Craft/blob/b8aecd3/scraper/out/extras.json), forces and reqids for Annulment and Erasure reviewed 2026-12-22. No new game patch verification. Uniform selection and replacement weights remain model assumptions.
