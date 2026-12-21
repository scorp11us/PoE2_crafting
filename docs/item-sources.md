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
