# PoE2 Crafting Analyzer

© 2026 scorp11us, twórca programu PoE2 Crafting Analyzer. Wszelkie prawa zastrzeżone.

Prawa do materiałów i komponentów osób trzecich pozostają przy ich właścicielach.

The Python analyzer reads copied equipment text, matches ordinary affixes against a local SQLite catalog and models ordinary crafting plus graded bow currencies. It calculates single-roll estimates, simulates repeated plans and estimates costs. The CLI runs offline except for requested price downloads. The Windows overlay fetches Scout prices automatically unless set to Manual. A first desktop workbench is available for non-unique bows.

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

## Bow crafting advisor

The optional [1.0 bow comparison profile](docs/alternative-sources.md) checks RePoE and Craft of Exile data and includes 144 ordinary tiers. Use `--bow-profile 1.0` on import and `--snapshot ID` to choose a saved catalog in desktop or advise. All weights remain estimates.

**Reimport after updating** to create a v4 snapshot. Include the optional extras.json beside bases.json and mods.json for bow essence and alloy effects. Existing sessions keep their original snapshot. The [bow and currency audit](docs/bow-audit.md) explains the 36 variants, supported operations and data conflicts.

After importing the catalog, launch the [bow workshop](docs/bow-advisor.md) or compare the synthetic example offline.

The desktop starts with [Adaptive plan](docs/adaptive.md) enabled. It compares continuing with additions, repairing a Rare bow and buying one replacement. Enter Annulment or Chaos prices to enable repairs and **Fresh** to enable replacement. See the [worked example](docs/adaptive.md#continue-repair-or-start-over). For the CLI add `"adaptive": true` to a plan. The adaptive example uses profile 1.0 and extras.json.

The [currency index](docs/bow-audit.md#currency-and-materials) covers 367 names. Ten omens participate throughout planning. [Eight more](docs/adaptive.md#current-bow-actions) can be compared on the current bow. Omen of the Blessed supports implicit previews and confirmation. Six more support [Jawbone confirmation](docs/bow-audit.md#socket-effects-and-jawbones). Use the Hinekora’s Lock forecast to evaluate a manually entered result without changing the saved session.

Use [Rare replacements](docs/adaptive.md#perfect-essences-and-alloys) to plan six Perfect Essences and six Alloys with optional Crystallisation omens. This requires bow profile 1.0 and extras.json.

If a Chaos Orb leaves exactly the same bow text, select the orb and any omen and click **Same Chaos roll** once. The clipboard monitor ignores duplicate copies.

```powershell
python -m poe2craft desktop
python -m poe2craft bows --ilvl 82
python -m poe2craft currencies
python -m poe2craft currencies --summary
python -m poe2craft currency examples/bow.txt --action divine+sanctification
python -m poe2craft bow-effects socketable
python -m poe2craft currency examples/bow.txt --action preserved_jawbone+the_liege
python -m poe2craft advise examples/bow.txt examples/bow.json --summary
python -m poe2craft advise examples/bow.txt examples/bow-omens.json --summary
python -m poe2craft advise examples/bow-blocked.txt examples/bow-recovery.json --summary
python -m poe2craft advise examples/bow-blocked.txt examples/bow-restart.json --summary
python -m poe2craft advise examples/bow-blocked.txt examples/bow-rescue.json --summary
python -m poe2craft advise examples/bow-magic.txt examples/bow-essences.json --summary
python -m poe2craft advise examples/bow-magic.txt examples/bow-two-omens.json --summary
python -m poe2craft advise examples/bow-magic.txt examples/bow-adaptive.json --summary
python -m poe2craft advise examples/bow.txt examples/bow-perfect.json --summary
```

See [bow repair and essence upgrades](docs/restart.md) for two-step completion chances within budget, the optional fresh-base comparison and experimental Magic to Rare upgrades. The last two examples require profile 1.0 and extras.json. This profile supports 21 bow essences. The reference profile supports four. Set `omen_limit` to 2 to compare up to two directional omens on separate rolls. The [example with two omens](docs/bow-advisor.md#two-omens-on-separate-rolls) explains conditional step probabilities.

The optional desktop smoke test requires Tk and a dedicated display. Set POE_TEST_TK=1 only on a test desktop because the test replaces clipboard contents. See the [issue log](log_error.txt) for known limitations.

## Inspect a copied item

Copy one English equipment description from the game, preferably with advanced modifier descriptions. Keep the separators and the Item Level line. Save it as a UTF-8 text file and pass the path to `analyze`, or pipe it from PowerShell. Use this clipboard command only while the intended item is on the clipboard.

```powershell
Get-Clipboard -Raw | python -m poe2craft analyze --summary
```

Omit `--summary` for JSON. The parser reads the provided text in memory. It does not control the game, modify items or save the input. The [example](examples/flexed-crossbow.txt) is synthetic and uses the downloaded catalog's values.

- `header_counts` counts explicit prefix/suffix headers in the copied text. `matched_counts` counts single catalog matches. A hybrid grouped under one header counts once. Implicits, runes and enchants stay separate. A fractured explicit still occupies a slot.
- A mismatch between a copied tier and an otherwise matching catalog record is shown in `tier_conflicts`. Unknown, ambiguous or conflicting modifiers suspend the preview. Plain text can merge several effects into one line, so even a unique match is provisional.
- `operation_preview` filters by target rarity, available side and all matched modifier families. Candidate counts describe distinct tiers. The preview excludes special currencies, omens, special pools and flagged items. Unique items and charms have no standard slot preview. The parser does not cover every game-specific exception.
- See [the source notes](docs/item-sources.md) for what was checked.

## Compare equipment on Trade

```powershell
python -m poe2craft analyze examples/weapon-crossbow.txt --summary
python -m poe2craft trade examples/weapon-crossbow.txt --league Standard --tolerance 10 --summary
python -m poe2craft trade examples/weapon-crossbow.txt --league Standard --weapon-mode upgrade --summary
python -m poe2craft trade examples/weapon-crossbow.txt --league Standard --profile base --summary
```

Replace Standard with the actual league. The command prints a link to [PoE2 Trade](https://pathofexile2.com/trade/search/poe2) and suggested comparison criteria. Select the league and enter the filters on the site. Alternatively, Shift + Alt + click an owned item in the game's market context to start a search. Review item level, rarity, open slots, fractured modifiers and flags before comparing listings.

The default 10% tolerance is a relative window around each single numeric roll. It says nothing about price uncertainty. Multiple explicit increased physical damage lines are added together. Multi-value lines stay intact. Check unknown stats by hand. The command does not log in, send queries, retrieve listings or calculate a sale price. See [market access notes](docs/trade-sources.md).

The default equipment profile uses current weapon values. Choose the most relevant criteria for your build. In `--weapon-mode upgrade`, weapon filters use minimum DPS, attack speed and critical chance, and maximum reload time. Optional affix comparisons keep their tolerance. The separate `--profile base` omits weapon criteria and optional affix rolls while retaining implicit effects, fractures, flags and available slots.

The [synthetic weapon example](examples/weapon-crossbow.txt) includes final properties before Item Level. Its physical DPS is (124 + 492) / 2 × 1.89 = 582.12. Displayed weapon DPS excludes reload downtime, critical damage and skill effects. Quality and local affixes are already reflected in those values. An estimate at 20% quality is shown separately where supported. The [short example](examples/flexed-crossbow.txt) deliberately omits weapon properties. Review `weapon.issues` in JSON for missing or inconsistent data. These warnings do not change the crafting pool.

## Summarize comparable listings offline

```powershell
python -m poe2craft listings examples/listings-demo.json --summary
```

Copy the [synthetic example](examples/listings-demo.json) and replace its data with offers you manually selected using the Trade criteria. Keep one league, currency, UTC observation time and set of filters per file. Use unique listing IDs, consistent seller aliases and positive numeric prices. Set `selection` to `cheapest` for the low end of sorted results or `manual` for other selections.

The command needs no catalog or network. Omit `--summary` for JSON. The [median and quartiles](docs/trade-sources.md#manual-asking-price-samples) describe asking prices only. The demo has four listings from three sellers and a median of 13 Exalted Orbs.

## Estimate odds and simulate a plan

The following examples target a new T1 projectile skill level suffix on the sample crossbow. **These are estimates from an unverified export and an assumed selection rule.** See [weight evidence and limits](docs/item-sources.md#weight-evidence-and-limits).

```powershell
python -m poe2craft odds examples/flexed-crossbow.txt --action exalt --summary
python -m poe2craft odds examples/flexed-crossbow.txt --action exalt --mod IncreaseSocketedGemLevel --tier 1 --summary
python -m poe2craft simulate examples/flexed-crossbow.txt --plan exalt exalt exalt --mod IncreaseSocketedGemLevel --tier 1 --trials 100000 --seed 42 --summary
```

- Use `transmute` for Normal to Magic, `augment` for Magic, `regal` for Magic to Rare and `exalt` for Rare. Each step adds one ordinary affix. Put the file before `--plan`, or pipe one item on stdin. Both commands accept `--snapshot ID`. Omit `--summary` for JSON.
- Run `odds` without a target to list the entire eligible pool. Use an exact `mod_id` or `group_id` as `--mod`. Quote IDs that contain special characters. Omit `--tier` to accept any tier. If a group has several templates, targeting one specific tier requires the individual modifier ID.
- The model pools the eligible prefix and suffix tiers. Each tier's chance equals its effective weight divided by the sum of all eligible weights. Filtering the report leaves the denominator intact. Missing weights in potentially available slots stop calculation. A blocked or absent target raises an error.
- Each Monte Carlo trial starts from the original item and stops on its first new target, an exhausted pool or the end of the plan. Slot limits and family exclusions are updated after every roll. A wrong tier can block the target. Stalled trials count as misses. `uses_by_step` counts currency applications across all trials. The default is 10,000 trials with seed 0.
- The estimates concern modifier tiers only. Stat rolls within a tier, prices, special currency variants and omens are outside this model.

## Estimate costs and budget risk

This example runs entirely offline after importing the item catalog. It assumes each starting crossbow costs 2 Exalted Orbs and the total budget is 100. The optional Divine rate is fictional.

```powershell
python -m poe2craft cost examples/weapon-crossbow.txt --league Demo --source local --rate divine=100 --plan exalt exalt exalt --mod IncreaseSocketedGemLevel --tier 1 --base-cost 2 --budget 100 --trials 100000 --seed 42 --summary
```

- Each plan attempt buys an equivalent copy of the input item, including the first one. Use the price of the complete starting item with its existing modifiers. Use zero only if every replacement is free. The first target ends the plan. Failures have no resale value in this model.
- `--unit exalt` is the default for both base cost and budget. Use `--unit divine` for Divine Orbs. Local `--rate` values always mean Exalted Orbs per unit, e.g. `--rate regal=0.25`. Repeat for other currencies. A plan using only Exalted Orbs needs no rate in local mode.
- A one-step plan uses weight ratios. Longer plans use the simulated first hits and step counts. The budget includes any affordable early hit on a final partial attempt. Results from unverified weights remain provisional. See [the calculation and source notes](docs/economy.md).

## Exchange history

### Occasional PoE2 Scout lookup

In the CLI, `scout-update` contacts [PoE2 Scout](https://api.poe2scout.com/swagger/index.html). It requests a single currency category in Exalted Orbs for the chosen league, with no login, email or API key. The next two commands work offline against the saved snapshot.

```powershell
python -m poe2craft scout-update --league Standard
python -m poe2craft rates --league Standard --source scout --limit 1
python -m poe2craft cost examples/weapon-crossbow.txt --league Standard --source scout --plan exalt exalt exalt --mod IncreaseSocketedGemLevel --tier 1 --base-cost 2 --budget 100 --trials 100000 --seed 42 --summary
```

Replace Standard with the exact league name. The example starting price and budget are assumptions. Repeat requests for a league reuse its local snapshot for six hours. The CLI has no timer, and `--refresh` is unavailable with Scout. For sustained use, [Scout requests contact details](https://github.com/poe2scout/poe2scout#api) in the User-Agent. The CLI workflow is for occasional manual checks.

### Official exchange and offline examples

Try a synthetic hourly response without connecting to GGG. File data stays separate from downloaded rates.

```powershell
python -m poe2craft exchange-update --file examples/exchange-demo.json --hour 2026-01-01T12:00Z
python -m poe2craft rates --league Demo --source file
python -m poe2craft cost examples/weapon-crossbow.txt --league Demo --source file --plan exalt --mod IncreaseSocketedGemLevel --tier 1 --base-cost 2 --budget 100 --summary
```

For optional public GGG downloads only, set `POE_CLIENT_ID` and `POE_CONTACT` in the local process environment using the application's identifier and public contact. The client sends both in its User-Agent. No token, password or browser session is used. Do not put credentials in the repository.

```powershell
python -m poe2craft exchange-update
python -m poe2craft rates --league Standard --limit 24
python -m poe2craft cost examples/weapon-crossbow.txt --league Standard --refresh --plan exalt --mod IncreaseSocketedGemLevel --tier 1 --base-cost 2 --budget 100 --summary
```

Use the exact league name. The default source for `rates` and `cost` is stored GGG history. Without `--refresh` the commands read SQLite only. With `--refresh` they request the latest completed hour once if missing, then use that hour only. Use `--hour YYYY-MM-DDTHH:00Z` to select an earlier digest by UTC start. No background job runs. If the exchange has caught up, wait until the next UTC hour before requesting more data.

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

To include the optional offline integration tests, set the path in the current PowerShell session before running the suite.

```powershell
$env:POE_CRAFT_OUT = "reference/PoE-Craft-main/PoE-Craft-main/scraper/out"
python -m unittest discover -v
```

The integration tests compare the Flexed Crossbow query with source JSON at four item levels, analyze the sample and compare a seeded simulation with complete enumeration of three-roll paths in the export. Agreement with the current game still requires independent checks.

## Portable Windows build

Run `portable-out/PoE2-Bow.exe` by itself. The always-on-top panel previews copied English bows automatically. Pause clipboard reading with the Ctrl+C button. Choose a modifier and worst accepted tier, then click **Add / update**. Select a goal and click **Remove** to remove it. Choose English (default) or Polski in the top right. Goals and language persist in %LOCALAPPDATA%/PoE2Craft/goals.json and language.txt. Game text and modifier names stay in English. The standalone preview uses the default adaptive planner without exchange prices.

### Local copy history

While active, the overlay checks Windows clipboard changes every 80 ms. Each observed, recognized bow copy appends its full English item text (including any notes), parsed stats, goals, UTC time, catalog metadata and previous displayed guidance to `craft-history.jsonl` beside the executable. Use a writable folder and move the history file with the EXE to retain previous entries. Display events link recalculations, estimates and alternatives by copy_id. Recopying an identical bow counts as another observation. Startup and resume preview the existing clipboard without counting a copy. The top Ctrl+C button pauses reading and logging. The counter shows successful copies this run. Keep the file local and delete it with the app closed to clear history.

A copy is an observation. Neither a currency use nor continuity of item identity is confirmed. Copies overwritten between reads can be missed. For analysis, copy before starting and after each roll and check the counter before continuing. The full workshop remains available via the desktop command.

Build from PowerShell with Python 3.15 x64 including Tk, PyInstaller 6.22.3 and the reference archive above via `.\build-portable.ps1`. The build embeds a fresh catalog. Run the EXE with --self-test to test a simulated clipboard, goal selection and recalculation with temporary settings.

### Portable bow recommendations

The Windows build embeds the audited bow 1.0 comparison profile. With one outstanding goal, the overlay distinguishes the next roll from the full plan when a matching fixed first step exists. Eligible Magic upgrades include essences matching selected goals. For blocked Rare bows, unpriced one-step options include Chaos Orb, Orb of Annulment and supported Perfect Essences where useful. Goal means immediate completion. Opening a route means a subsequent addition could work. Loss risk refers only to already met required modifiers. These estimates use modeled removal weights and local eligibility gates. They do not rank market costs. Perfect Essence of Battle grants Attack Skills rather than Projectile Skills.

### Optional cost comparison in the overlay

The portable overlay defaults to Auto (current non-HC league reported by PoE2 Scout). Choose Auto HC, Standard, Hardcore or Manual in the bottom selector. Automatic mode requests public league, currency and essence data in the background. No clipboard contents, goals, history or account details are sent. Quotes are in Ex per unit, with Exalted fixed at 1. The timestamp is local retrieval time. Scout currency and essence prices refresh hourly while running or on launch if due. Failed core downloads keep the last snapshot for that mode and retry after 30 minutes. Missing optional rates are excluded. Check the displayed league and cached status before spending currency.

Copy a bow and choose goals. Automatic mode uses [POE2WAY](https://www.poe2way.com/market/bases) Normal base medians by league, bow type and iLvl band (<75, 75–79, 80, 81, 82, 83+). The overlay displays the band, Ex estimate and offer count. The public page is refreshed every three hours and covers 14 days. The value is an estimate across variants, not a quote for a specific roll, socket count or exact iLvl within a band. Require at least three offers and recent matching data. If unavailable, keep currency quotes and skip automatic comparison. The page format can change. In **Prices** enter a manual override (0 if free), or save a blank field to restore automatic valuation. Scout data and base prices per league, base ID and iLvl are kept in %LOCALAPPDATA%/PoE2Craft/scout.json. Manual mode retains its own rates and bases in prices.json, accepts decimal commas or points and does not start Scout requests. Disable a base comparison from the same dialog. The local history records the league, retrieval time and rates when calculating costs.

For unfinished Rare bows the overlay compares expected future spending among priced routes. It ignores money already spent, resale, implicit differences and trading time. A restart buys another identical-type Normal base on every attempt. The model picks a fixed add-only route (including matching priced Magic essences) or an optional single Alchemy per base. Expected restart spend is mean attempt spend divided by success probability. The current bow can use a fixed addition route or up to two repair moves (Chaos, Annulment or eligible priced Perfect Essence first, then Chaos, Exalted or restart depending on the outcome). The cost of either attempt includes the probability of failure multiplied by expected restart spend. A new copy recalculates from that state. The two-move horizon is per comparison. This is an estimate over the supported actions, not a budget cap. Each displayed decision logs the prices and compared costs in the local history.

### Bow currency coverage
The summary counts distinct catalog names across equipment types. Planner counts include opening moves and recovery. The desktop Finishing previews menu and CLI actions mirror, extraction and divine+sanctification show consequences and required materials from RePoE base_items (6e752dd). Record each expense manually. These actions cannot be confirmed from two ordinary bow copies.

### Additional bow materials
Special previews in the desktop workbench include wisdom, lesser_infinite, infinite, greater_infinite, essence_abyss and the three Jawbones with +putrefaction. These describe effects and costs only. RePoE 6e752dd supplies the omen description and PoE-Craft b8aecd3 supplies attribute ranges. Path of Building 4ca8cb2 ModRunes.lua supplies 39 additional fixed weapon effects. Confirm socket expenses by copying one new rune effect at a time. Bonded effects are separate and excluded from matching.

### SQLite currency registry (schema 8)
Opening a new or older catalog installs all 367 indexed names in currency_catalog, independently of reference imports. The workbench, manual expenses and the currencies command use this registry. Run `python -m poe2craft --db poe2.sqlite3 currencies --summary` to migrate and check counts. Back up the database before upgrading if you also use older builds.

The planner flag describes existing route support. The optional configuration column reserves a JSON object for future settings. Its status changes from pending to draft when populated. Drafts have no effect on odds or route selection. Future changes to bundled names or modes require a new migration preserving drafts.

### Searching currencies
In the desktop workbench, open **Currency index** and type any words from a name in any order. Filter by planner support, additional features or manual expenses. With an active session, select a row and press Enter to prefill the expense form. Only Save expense records a cost.

The CLI supports the same filters. Summary counts reflect the filtered list.

```sh
python -m poe2craft currencies --search "iron rune" --support additional --summary
python -m poe2craft currencies --support manual --status pending
```

Pending means there is no draft configuration in SQLite. Built-in planner support is independent of draft settings.

### Orb grades in the overlay
QuickBow compares Standard, Greater and Perfect automatically. In the session overlay select Advisor grade → compare and enable adaptive planning. For a graded Transmutation, Augmentation, Regal, Exalted or Chaos recommendation the three percentages estimate the next roll against any missing required goal, including its tier threshold. Changes in percentage points (pp) use Standard as the baseline. A dash means no usable estimate. Chaos can also remove an existing goal. The full plan probability is separate. A priced route may differ from the probability recommendation because the cost comparison uses only priced actions.
