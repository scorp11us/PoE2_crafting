# PoE2 Crafting Analyzer

The offline Python analyzer reads copied equipment text, matches ordinary affixes against a local SQLite catalog and previews four basic currencies. The desktop UI, probabilistic simulation and market integrations are future milestones.

## Run locally

Use Python 3.11+ with SQLite 3.38+ and JSON support. The catalog uses the standard library only. Run the following in the project root. On Windows, `py -3` can replace `python` if you use the Python launcher.

```powershell
python -m poe2craft init
python -m poe2craft import-reference "reference/PoE-Craft-main/PoE-Craft-main/scraper/out"
python -m poe2craft info
python -m poe2craft pool "Flexed Crossbow" --ilvl 82
python -m poe2craft pool "Flexed Crossbow" --ilvl 82 --block LocalPhysicalDamagePercent
python -m poe2craft analyze examples/flexed-crossbow.txt --summary
```

The example path matches the local archive layout. Point it at the directory containing `bases.json` and `mods.json` from the [PoE-Craft reference](https://github.com/YacineBedd/PoE-Craft). The import reads existing files offline. The reference download and local database stay outside Git. A new clone needs the JSON files to reproduce the catalog. No source files are required for the synthetic tests.

By default the database is `poe2.sqlite3` in the working directory. Supply `--db PATH` before the command to use another file. Import creates the schema automatically. Use `--snapshot ID` with `analyze` to select an older import.

## Inspect a copied item

Copy one English equipment description from the game, preferably with advanced modifier descriptions. Keep the separators and the Item Level line. Save it as a UTF-8 text file and pass the path to `analyze`, or pipe it from PowerShell. Use this clipboard command only while the intended item is on the clipboard.

```powershell
Get-Clipboard -Raw | python -m poe2craft analyze --summary
```

Omit `--summary` for JSON. The parser reads the provided text in memory. It does not control the game, modify items or save the input. The [example](examples/flexed-crossbow.txt) is synthetic and uses the downloaded catalog's values.

- `header_counts` counts explicit prefix/suffix headers in the copied text. `matched_counts` counts single catalog matches. A hybrid grouped under one header counts once. Implicits, runes and enchants stay separate. A fractured explicit still occupies a slot.
- A mismatch between a copied tier and an otherwise matching catalog record is shown in `tier_conflicts`. Unknown, ambiguous or conflicting modifiers suspend the preview. Plain text can merge several effects into one line, so even a unique match is provisional.
- `operation_preview` filters by target rarity, available side and all matched modifier families. Candidate counts describe distinct tiers. No probabilities are calculated. The preview excludes special currencies, omens, special pools and flagged items. Unique items and charms have no standard slot preview. The parser does not cover every game-specific exception.
- See [the source notes](docs/item-sources.md) for what was checked.

## Data and limits

- Each import stores the source identifier, import time in UTC, both file hashes and importer version. The game version is unknown in this export. The source files remain separate. Keep them to reproduce a snapshot.
- Identical input returns its existing snapshot ID. Changed content creates a separate snapshot. A failed import rolls back. By default queries use the latest **created** snapshot. Pass `--snapshot ID` to `pool` or `info` to select an earlier one.
- Base metadata identifies a base even when names repeat. A name with multiple matches produces a list of IDs to choose from. Equipment requirements are stored separately from the item level supplied to the query.
- Filters cover class, required defence, minimum item level and any supplied family exclusions. Repeat `--block` for multiple family IDs. A class override takes precedence over the tier default. Zero excludes a tier. A missing numeric weight (`null`) is reported as unknown.
- The `pool` command lists **unverified candidates** without the current item's slot restrictions. It counts modifier tiers separately. No probability or sale value is inferred.

## Tests

```powershell
python -m unittest discover -v
```

To include the optional offline integration test, set the path in the current PowerShell session before running the suite.

```powershell
$env:POE_CRAFT_OUT = "reference/PoE-Craft-main/PoE-Craft-main/scraper/out"
python -m unittest discover -v
```

The integration test compares the Flexed Crossbow query with the source JSON at four item levels. This verifies import fidelity. Agreement with the current game still requires independent checks.
