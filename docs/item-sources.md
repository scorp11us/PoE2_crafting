# Equipment analysis source notes

Reviewed on 2026-12-21. The [PoE2DB index](https://poe2db.tw/us/) listed the 1.0 release series. Individual pages and the local export lack a common confirmed patch identifier. Keep the catalog unverified.

| Evidence | Implemented scope |
| --- | --- |
| [PoE2DB item rarity](https://poe2db.tw/us/Item_Rarity) | Ordinary Magic and Rare equipment has base limits of one and three per side respectively. Apply explicitly reported changes to the corresponding side. |
| [PoE2DB currency](https://poe2db.tw/us/Currency) | Preview one ordinary modifier from Transmutation on Normal, Augmentation on Magic, Regal on Magic and Exalted on Rare. Apply the resulting rarity's limits. Greater and Perfect variants are excluded. |
| [PoE2DB corruption](https://poe2db.tw/us/Corrupted) | Suppress regular crafting suggestions on corrupted items. Special exceptions are outside this preview. |
| [PoE2DB Flexed Crossbow](https://poe2db.tw/us/Flexed_Crossbow) | Checked the base identifier and the implicit bolt speed range. Explicit tiers and weights in the example are local test data. |
| [Public advanced clipboard example](https://github.com/Kvan7/Exiled-Exchange-2/issues/856) | Format evidence only. A Gemini Crossbow example had six explicit headers and five compatible matches in the local export. The mana leech modifier was shown as T1 in the copy and T2 in the export. Neither version is promoted to verified. |

Suppression for other flags, ambiguous groups and unsupported classes is a conservative application choice. An empty preview does not establish that crafting is impossible. No Craft of Exile values were used.

## Weight evidence and limits

Reviewed on 2026-12-21. The game patch shared by the export and these pages remains unknown.

- [PoE2DB Weightings](https://poe2db.tw/weightings) describes community estimates from recombination and, for some classes, trade listings. Numeric weights can have measurement error.
- The [PoE2DB Crossbows table](https://poe2db.tw/Crossbows) and the local export differ. For example, the indexed Flaring physical damage ranges were 34–51 and 58–86, while the local file gave 37–55 and 63–94. Both showed level 75 and weight 100. Keep the local snapshot intact and treat its tier numbering, pool and weights as provisional.
- [Currency](https://poe2db.tw/us/Currency) and [Item Rarity](https://poe2db.tw/us/Item_Rarity) describe the ordinary operations and limits. [Exalted Orb](https://poe2db.tw/us/Exalted_Orb) also lists omens that can change the number or side of added modifiers. The model assumes no active omen.
- The pooled draw, family exclusions and repeated draws after updating slots are modeling assumptions. The pages reviewed do not establish the game's exact selection algorithm. Simulation tests measure consistency with this model. They cannot establish its accuracy in the live game.

## Displayed weapon properties

Reviewed on 2026-12-21. The [PoE2DB Quality entry](https://poe2db.tw/us/Quality) describes 1% more physical damage per quality point for martial weapons and a default cap of 20%. For ordinary weapons with explicit current quality Q from 0 to 20, the comparison estimate scales current physical DPS by 120 / (100 + Q). Rounded clipboard values can produce a slightly different result from the game. The estimate is omitted for unknown or higher quality, unique or flagged items and modifiers mentioning quality. It is never added to current DPS or applied to elemental or chaos damage.

The [Gemini Crossbow copy](https://github.com/Kvan7/Exiled-Exchange-2/issues/856) and [Exiled Exchange 2 test fixtures](https://github.com/Kvan7/Exiled-Exchange-2/tree/a025aebee21c7cda8076186806df482bba791204/renderer/specs) provide clipboard format examples only. Each valid damage range contributes its midpoint times displayed attacks per second. Total DPS here sums those displayed components before reload. It is a comparison metric. Exact Trade rounding and quality normalization are unverified. Missing damage lines cannot always be detected from truncated text.
