# Bow and currency coverage

Reviewed 2026-12-21. The game patch shared by the sources is unknown. All probabilities are provisional. The proxy returned HTTP 403 for [Bows](https://poe2db.tw/us/Bows), [Currency](https://poe2db.tw/us/Currency) and [Greater Exalted Orb](https://poe2db.tw/us/Greater_Exalted_Orb). No current game population or observed crafting results were available for calibration.

## Bases and accuracy

The [comparison table](bow-comparison.md) covers 36 non-unique IDs and 35 display names. [PoE-Craft b8aecd3](https://github.com/YacineBedd/PoE-Craft/tree/b8aecd3/scraper/out) has 33 non-unique bows. For that exact bases.json hash importer v3 adds Chieftain Bow, Warbow and the second Runeforged Shortbow from [Path of Building PoE2 4ca8cb2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/4ca8cb2/src/Data/Bases/bow.lua). The three additions are single-source. The reference file remains unchanged. Other file hashes are imported as supplied. The hidden unique Heartwood Shortbow is excluded from the workshop.

Use the level 38 or 55 entry for Runeforged Shortbow. These are equipment requirements. The Forking implicit identifies the second variant in a copy. Without that evidence an ambiguous name needs an explicit base ID. The workbench creates such a header automatically. Copying an incomplete item cannot establish identity.

Eight of 33 shared IDs differ in at least one base weapon property. Greatbow and Double Limb Bow also swap names by ID. The program retains the original export and warns about conflicts. Base DPS in the table is the midpoint of the listed damage range times attacks per second, before quality, implicit bonuses, conversions and skills. Runeforged Crude Bow lists chaos damage. These values cannot rank all builds. Within the ordinary pool used here, all 36 bows share 140 tiers at iLvl 82. Base implicits do not occupy ordinary slots.

The [PoB modifier check](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/blob/4ca8cb2/src/Data/ModItem.lua) reads Lua as text, uses the first matching generic bow tag and ignores entries with zero eligibility. For 140/140 exported rows there is a candidate with matching affix side, name and minimum item level. 130/140 also match the rendered stat text. The four AdditionalArrows ranges agree with the corresponding projectile wording. Both forms are accepted. Six critical tiers differ materially. The export uses flat critical chance, while PoB enables increased critical chance and gives the flat version zero weapon weight. No conversion between them is assumed. Matching names do not establish group equivalence, completeness or relative weights. PoB eligibility flags cannot validate the export's draw frequencies.

The automated test compares every ordinary, Greater and Perfect Transmutation candidate at iLvls 1, 44, 70 and 82 where the floor permits a draw. This gives 324 distributions and 17,604 individual probabilities. The largest absolute deviation from rational division of raw weights was about 2.02 × 10⁻¹⁷ in probability units. This measures arithmetic agreement within the same model. It does not measure live-game accuracy. Another test checks both orders of two Exalted Orb hits. No empirical confidence interval for the game is available.

To regenerate the table locally, import the reference and point the audit command at the PoB src/Data folder containing Bases/bow.lua and ModItem.lua.

```powershell
python -m poe2craft.audit_bows "reference/PathOfBuilding-PoE2/src/Data"
python -m poe2craft bows --ilvl 82
```

## Currency and materials

The index uses 165 distinct English names from the Currency category of [Exiled Exchange 2 a025aeb](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aeb/dataParser/output/en/items.ndjson), excluding internal and Vaal-prefixed entries. The 367 distinct names include those 165 currencies, 43 omens (excluding Omen of Corruption), 120 entries from the SoulCore category and 6 bow alloys. [RePoE 6e752dd](https://github.com/repoe-fork/poe2/blob/6e752dd/data/base_items.json) adds seven other alloys, Altered Collarbone and Omen of Chaotic Effectiveness to the manual ledger. The PoE-Craft socket pool supplies 24 additional names. The index uses the EE2 spelling Omen of Putrefaction. Old ledger entries keep their original names. See [source notices](source-notices.txt). Some entries apply to other equipment or have disabled mechanics. Inclusion does not establish current drop availability.

| Mode | Coverage |
|---|---|
| Advisor and preview | Transmutation, Augmentation, Regal and Exalted, each in three grades, plus [up to 21 optional essences](restart.md) |
| Recovery and preview | Annulment and three grades of Chaos |
| Single currency preview | Fracturing |
| Value ranges | Divine, without a probability assumption for numeric rolls |
| Effect inspection | 31 bow essence names and six alloys from optional extras.json, including separate prefix and suffix records for Essence of the Abyss |
| Adaptive repair and preview | [Six Perfect Essences and six Alloys](adaptive.md#perfect-essences-and-alloys) |
| Directional planner and preview | 10 omens for Regal, Exalted, Chaos, Annulment and Crystallisation |
| Experimental preview and recording | Alchemy and 8 [extra omens](#experimental-omen-previews) |
| Manual expenses | Every indexed name, including materials with no modeled effect |

Advisor grade defaults to standard. Compare evaluates three sets of same-grade add-only plans. The two-step recovery comparison can mix grades. Set grade to compare in the JSON file or select Advisor grade → Compare. Use Other rates for individual prices. A missing rate prevents a cost forecast for that route. The existing odds, simulate and cost commands remain standard-only.

The minimum modifier levels in currencies2.json are 44 and 70 for Greater and Perfect Transmutation and Augmentation, 35 and 50 for Regal, Exalted and Chaos. These floors filter the entire eligible tier pool before normalization. On the synthetic rare Dualstring Bow in examples/bow.txt the model gives the T1 projectile skill suffix a one-roll chance of 0.10946% with standard Exalted, 0.23978% with Greater and 0.37587% with Perfect. A higher chance alone does not establish cost efficiency.

Alchemy assumes replacement of unfractured Normal or Magic explicits by four sequential draws. Marginal inclusion probabilities sum to four. Annulment and Chaos assume uniform removal among eligible non-fractured mods. Chaos recomputes the pool after removal, allowing the same family to return. Its replacement probabilities are conditional on the selected branch. Fracture assumes one uniform choice among at least four explicit mods on an unfractured Rare bow. A directional omen in Preview omen restricts the added side for Regal and Exalted or the removed side for Annulment and Chaos. The bow advisor compares up to one directional omen by default. It can optionally use two on separate rolls. Directional Annulment and Erasure also appear in [recovery for blocked rare bows](restart.md). Other omens and special mechanics require further verification.

Choose a currency in the Record result row and use Preview selected currency. Manual confirmation checks the observed transition. Clipboard inference alone cannot identify grades. Use Log expense for additional costs only. It never changes item state. Avoid double counting a confirmed operation. Effects shows exported values and current group occupancy, without promising eligibility, replacement results or success probabilities.

```powershell
python -m poe2craft currencies
python -m poe2craft currency examples/bow.txt --action perfect_exalt --side suffix
python -m poe2craft currency examples/bow.txt --action greater_chaos
python -m poe2craft effects examples/bow.txt
python -m poe2craft spend 1 "Blacksmith's Whetstone" --quantity 3 --unit-exalt 0.1
```

Replace 1 with a saved session ID. The expense example uses an invented price.


## Experimental omen previews

Select a combination in the desktop recording dropdown and open the currency preview. Use **Record result** after the roll, or **Confirm last** after a clipboard change. The ledger counts both components. Adaptive planning compares these omens for the current bow when enabled and priced, except Omen of the Blessed, which changes implicit values only.

| Combination | Model assumption |
|---|---|
| Alchemy with Sinistral or Dextral Alchemy | Maximize prefixes or suffixes respectively, limiting the other side to the remaining slots. Four draws. |
| Exalted with Greater Exaltation | Two weighted draws without repeating a family. Requires two open slots. Individual inclusion probabilities sum to two. |
| Annulment with Greater Annulment | Uniform unordered pairs of removable modifiers. Recording still requires a valid resulting Rare bow. |
| Divine with Omen of the Blessed | Only a variable base implicit may change. The supplied export has 25–35% chance to Chain an additional time on Warden, Runeforged Warden, Protector and Guardian bows. No numeric distribution is assumed. |
| Chaos with Whittling | Remove the lowest minimum item level among unfractured explicit tiers. Assume uniform ties. The orb grade applies to replacement only. |
| Regal with Homogenising Coronation or Exalted with Homogenising Exaltation | Filter eligible tiers to those sharing at least one tag with any explicit modifier, counting each tier once. Apply ordinary tier weights. |

The [RePoE descriptions](https://github.com/repoe-fork/poe2/blob/6e752dd/data/base_items.json) specify effects but leave the exact distribution, tag rules and tie handling unverified. PoE-Craft marks several operations disabled in its calculator. Confirm availability in the game before relying on these previews.

```powershell
python -m poe2craft currency examples/bow-magic.txt --action alchemy+sinistral_alchemy
python -m poe2craft currency examples/bow.txt --action perfect_exalt+greater_exaltation
python -m poe2craft currency examples/bow.txt --action chaos+whittling
```

## Socket effects and Jawbones

Reimport the local reference export to create an importer v4 snapshot. Existing sessions retain their original snapshot. The additional pools are stored separately and never contribute to ordinary tier weights.

Use **Socket effects** or `python -m poe2craft bow-effects socketable` to inspect 56 bow entries. The reference export contains one selected grade for many rune families. Check socket availability and restrictions in the game. The list excludes Aldur's Legacy because its effect requires a Unique item.

After adding a rune or soul core, copy the updated bow and select **socket** with **Record result** or **Confirm last**. For the CLI use `python -m poe2craft observe 1 updated.txt --confirm socket`. The app checks for one new rune line or advanced rune block matching exactly one fixed effect in the export. Rarity, explicit modifiers and other effects must remain unchanged. The ledger records the matching name. Use that exact English name in rates or enter a price under **Other rates → Sockets**. Confirm only if the match is the augment actually used. Combined stats, replacements, upgrades and variable or unknown effects require manual review.

Use **Desecration candidates** or `python -m poe2craft bow-effects desecrated` to inspect 17 special entries. For a Rare bow, preview `gnawed_jawbone`, `preserved_jawbone` or `ancient_jawbone` in the currency selector. Gnawed limits modifier levels to 64 and Ancient sets a minimum of 40. These are export filters. Sinistral and Dextral Necromancy restrict the side. The Liege, the Sovereign and the Blackblooded filter special candidates by Amanamu, Ulaman and Kurgal tags respectively. The ordinary list is separate and precedes any guarantee. No special candidate survives the Gnawed filter in this export. The data do not establish reveal probabilities or complete in-game availability. Copy the Rare bow after choosing one revealed modifier. Select the Jawbone and optional omen, then use **Record result** or **Confirm last**. Enter prices under **Other rates → Abyss**. Confirm Abyssal Echoes only if you used the extra reveal. No offer or reroll can be inferred from the final copy alone.

Both the plain (desecrated) marker and advanced Desecrated Prefix or Suffix headers are supported. The parser accepts a single revealed ordinary or special modifier. It checks slot limits and modifier families, including both families of hybrid effects. Special tiers stay outside ordinary rolls. Use annul+light to target the marked modifier. RePoE 6e752dd confirms the 17 bow-specific families and ranges. Equal spawn weights do not establish the distribution of offers.

## Hinekora’s Lock

Open **Hinekora's Lock forecast** before copying a hypothetical outcome. Clipboard monitoring pauses. Choose the currency and edit the separate copy to match the result shown in game. The forecast checks the transition, projects costs and recalculates the remaining plan. It never saves the hypothetical bow. Record a consumed Lock separately with **Log expense**. Resume monitoring after restoring the real bow to the clipboard.

For the CLI use `python -m poe2craft observe 1 foreseen.txt --confirm exalt --forecast` with the correct session ID and file. Omit the forecast flag only when recording an actual roll.

## Quality and socket count

Select `whetstone` for Blacksmith's Whetstone or `artificer` for Artificer's Orb. Copy the bow before and after **one** use. For clipboard observations choose the matching action and **Confirm last**. Enter prices in **Other rates**. The ledger records the previous and new values and charges only confirmed uses. The separate `socket` action records an inserted augment.

The provisional model checks a one-point quality increase or one extra socket. It assumes a limit of 20% quality (40% for Warbow with its maximum-quality bonus) and two ordinary bow sockets. Verify limits in game. Missing lines remain unknown in the stored data. An initial increase to one assumes the omitted property was zero. Duplicate lines, combined changes and jumps over the expected value cannot confirm one use. For a batch, record the expense manually and start a session with the updated item.

The English clipboard format uses `Quality: +19% (augmented)` and `Sockets: S S` before Item Level. See the [EE2 fixtures](https://github.com/Kvan7/Exiled-Exchange-2/tree/a025aeb/renderer/specs) and [property sources](item-sources.md#displayed-weapon-properties). These actions update the session budget without consuming a modifier slot or a repair attempt.
