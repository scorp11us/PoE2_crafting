# Alternative sources for PoE2 bows

Checked 2026-12-21. Keep the game client version, source version and acquisition date separate. Only use PoE2 exports. The environment proxy denied direct access to PoE2DB, the official forum page, PoE2 Wiki, Craft of Exile and PoE2 Scout (HTTP 403 on CONNECT). These observations say nothing about public uptime. The following comparisons use pinned public GitHub files. No third-party program was executed.

| Source | Useful evidence | Limits |
|---|---|---|
| [RePoE PoE2 6e752dd](https://github.com/repoe-fork/poe2/tree/6e752dda80a771424015c815def302642758bf30/data) | exported-version.txt reports client 1.0.0.5.3. mods_by_base.json assigns ordinary modifiers to base IDs. mods.json supplies names, sides, levels, groups and stats. | Community export. Spawn weights on these rows are 0 or 1. They indicate eligibility here and cannot establish relative frequencies. |
| [Craft of Exile data via exile-mcp 191e946](https://github.com/grayslawson/exile-mcp/blob/191e946fc8149b8a2a9dd7d8ac62221717ce7adf/data/mod-pools-1.0.json.gz) | Metadata reports Craft of Exile 1.0.0.1 fetched 2026-12-16. Includes ordinal tiers, display ranges and community weights. | Indirect snapshot. No live verification or assurance of independent sampling from PoE2DB. Its version label is not a game client build. |
| [Path of Building PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/tree/4ca8cb2/src/Data) | Check displayed values, eligibility and weapon properties. See the [earlier audit](bow-audit.md). | Likely shares underlying client data with RePoE. Not an independent set of rolls. |
| [POE2_HTC 11df1a0](https://github.com/Dboire9/POE2_HTC/blob/11df1a0/data/patches/1.0.0/mods.json) | Its header documents RePoE client 1.0.0.2.8 structure and PoE2DB DropChance estimates. | Reuses existing sources. Do not count as another weight measurement. |
| [pyoe2-craftpath](https://github.com/WladHD/pyoe2-craftpath/tree/2afee3d) and [poe2-crafting-sim](https://github.com/shalashaskabob/poe2-crafting-sim/tree/17f52bd) | Useful leads to Craft of Exile and RePoE. | Their descriptions do not establish any additional independent measurements. |

For a new patch check [official patch notes](https://www.pathofexile.com/forum) and [PoE2DB](https://poe2db.tw/us/Bows) when available. Preserve existing snapshots if evidence conflicts. Do not pool duplicated estimates. The game version of the combined profile stays unknown. No sample of actual outcomes was used.

## Reproducible comparison

Use the audited [PoE-Craft export](https://github.com/YacineBedd/PoE-Craft/tree/b8aecd3/scraper/out) with unchanged file bytes. The optional profile checks both SHA-256 digests and rejects other exports. The first command preserves the original model. The second creates a separate snapshot with bow-only changes. Omit the optional extras.json only if bow effect inspection is unnecessary.

```powershell
python -m poe2craft import-reference reference/PoE-Craft/scraper/out
python -m poe2craft import-reference reference/PoE-Craft/scraper/out --bow-profile 1.0
python -m poe2craft desktop --snapshot 2
python -m poe2craft advise examples/bow.txt examples/bow.json --snapshot 2 --summary
python -m poe2craft.audit_sources reference/poe2/data reference/exile-mcp/data/mod-pools-1.0.json.gz --snapshot 2
```

Replace 2 with the printed ID. Without an explicit ID the latest created snapshot is used, including after a comparison import. Reimport of identical data reuses the original ID. Existing sessions retain their snapshot. The audit accepts decompressed JSON too. For integration tests set POE_CRAFT_OUT, REPOE_DATA and COE_POOLS to those three local paths.

RePoE and the Craft of Exile snapshot share 144 ordinary IDs on all 36 non-unique base IDs. Seventeen additional Craft of Exile entries are Abyss modifiers and stay outside the pool. The comparison joins those sources by ID and checks side, level, family and affix name. Local records are matched by those fields, then checked for tier, range arrays and weight. It does not validate item tags, text translations, conditional pools, base DPS or actual game probabilities.

The original 140 matched tiers have the same weight estimates. The alternative profile adds four suffix tiers at weight 500 each (extra Frenzy Charge, movement speed penalty reduction, two damaging ailment magnitude tiers). It uses six increased critical chance tiers instead of flat bonuses, and normalizes tier ordering and fixed values across Lightning Damage and Light Radius templates. Source files and other equipment classes remain unchanged.

At item level 82 the fresh pool weight changes from 99,030 to 101,030. On the [synthetic bow](../examples/bow.txt) the chance for the T1 projectile skill suffix changes from 100/91,355 to 100/93,355. The numerical difference measures sensitivity to pool composition. It is not a confidence interval. The automatic grade model and assumptions about selection remain unchanged. See [notices](source-notices.txt).
