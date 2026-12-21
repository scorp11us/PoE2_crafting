# PoE2 Crafting Analyzer

The first milestone is an offline SQLite catalog with a Python command-line interface. It reads a local PoE-Craft export and lists candidate tiers from the ordinary modifier pool. The desktop UI, item parser, crafting operations, simulations and market integrations are future milestones.

## Run locally

Use Python 3.11+ with SQLite 3.38+ and JSON support. The catalog uses the standard library only. Run the following in the project root. On Windows, `py -3` can replace `python` if you use the Python launcher.

```powershell
python -m poe2craft init
python -m poe2craft import-reference "reference/PoE-Craft-main/PoE-Craft-main/scraper/out"
python -m poe2craft info
python -m poe2craft pool "Flexed Crossbow" --ilvl 82
python -m poe2craft pool "Flexed Crossbow" --ilvl 82 --block LocalPhysicalDamagePercent
```

The example path matches the local archive layout. Point it at the directory containing `bases.json` and `mods.json` from the [PoE-Craft reference](https://github.com/YacineBedd/PoE-Craft). The import reads existing files offline. The reference download and local database stay outside Git. A new clone needs the JSON files to reproduce the catalog. No source files are required for the synthetic tests.

By default the database is `poe2.sqlite3` in the working directory. Supply `--db PATH` before the command to use another file. Import creates the schema automatically. The CLI outputs JSON for `info`, `import-reference` and `pool`.

## Data and limits

- Each import stores the source identifier, import time in UTC, both file hashes and importer version. The game version is unknown in this export. The source files remain separate. Keep them to reproduce a snapshot.
- Identical input returns its existing snapshot ID. Changed content creates a separate snapshot. A failed import rolls back. By default queries use the latest **created** snapshot. Pass `--snapshot ID` to `pool` or `info` to select an earlier one.
- Base metadata identifies a base even when names repeat. A name with multiple matches produces a list of IDs to choose from. Equipment requirements are stored separately from the item level supplied to the query.
- Filters cover class, required defence, minimum item level and any supplied family exclusions. Repeat `--block` for multiple family IDs. A class override takes precedence over the tier default. Zero excludes a tier. A missing numeric weight (`null`) is reported as unknown.
- The result is a list of **unverified candidates**. It counts modifier tiers separately. It omits special pools, item-state restrictions such as occupied slots, and currency-specific rules. No probability or sale value is inferred.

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
