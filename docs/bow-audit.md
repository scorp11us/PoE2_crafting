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

The index uses 165 distinct English names from the Currency category of [Exiled Exchange 2 a025aeb](https://github.com/Kvan7/Exiled-Exchange-2/blob/a025aeb/dataParser/output/en/items.ndjson), excluding internal and Vaal-prefixed entries. It merges duplicate names and adds 28 omens and 6 bow alloys from the reference extras. Omen of Corruption is excluded. See [source notices](source-notices.txt). Some entries apply to other equipment or have disabled mechanics. Inclusion does not establish current drop availability.

| Mode | Coverage |
|---|---|
| Advisor and preview | Transmutation, Augmentation, Regal and Exalted, each in three grades, plus [up to 21 optional essences](restart.md) |
| Recovery and preview | Annulment and three grades of Chaos |
| Single currency preview | Alchemy and Fracturing |
| Value ranges | Divine, without a probability assumption for numeric rolls |
| Effect inspection | 31 bow essence names and six alloys from optional extras.json, including separate prefix and suffix records for Essence of the Abyss |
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
