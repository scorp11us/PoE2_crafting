# Crafting costs and exchange history

Reviewed on 2026-12-21. The local modifier export has no confirmed patch identifier. The exchange data uses UTC hours and exact league names.

## Sources

The optional [PoE2 Scout public API](https://api.poe2scout.com/swagger/index.html) was checked on 2026-12-21 against Standard. A single manual category request asks for Exalted Orb prices. The importer checks that Exalted is priced at one, matches currency metadata IDs, and keeps each league separate. Its six-hour reuse window is a local choice. [Scout's guidance](https://github.com/poe2scout/poe2scout#api) asks sustained users to include a contact. No recurring polling is configured.

Scout snapshots store the retrieval time in UTC. The cost calculator uses `CurrentPrice`. The most recent valid historical point is displayed separately because its time and price can differ. The exact observation time of the current quote is unknown. A missing quote stays unavailable even if a historical point exists. With Scout, `--hour` filters by the UTC hour of retrieval.

The [GGG Currency Exchange reference](https://www.pathofexile.com/developer/docs/reference) describes completed hourly market aggregates for the PoE2 realm. The downloader follows the [GGG identification guidelines](https://www.pathofexile.com/developer/docs). It requests a single hour, checks the next timestamp, caches successful responses and makes no automatic retries. A response at the end of the stream supplies no new rates. The client has been tested with simulated HTTP responses only.

At review time GGG reported that new application registrations could not be processed. The public exchange endpoint lists no OAuth scope. GGG still specifies an application identifier and contact in its general User-Agent guidelines. The client leaves both unset by default. Local calculations and file imports require neither field.

Currency identifiers were checked on PoE2DB for [Exalted](https://poe2db.tw/us/Exalted_Orb), [Divine](https://poe2db.tw/us/Divine_Orb), [Chaos](https://poe2db.tw/us/Chaos_Orb), [Regal](https://poe2db.tw/us/Regal_Orb), [Transmutation](https://poe2db.tw/us/Orb_of_Transmutation) and [Augmentation](https://poe2db.tw/us/Orb_of_Augmentation).

The effective price is the volume of Exalted Orbs traded divided by the counterpart volume in a direct pair. This is a historical aggregate. It does not guarantee a current executable price. SQLite stores both volumes. Conversions use one digest and never silently fill gaps from another hour, league or source. Unknown input prices stop calculations. Missing Divine quotes leave Exalted-only estimates available. Local assumptions do not enter history.

## Model

An attempt begins with an equivalent fresh item. The plan stops at the first new target, when no roll is available, or after the final step. The simulator follows the fixed plan even if a different tier has already blocked the target. It does not recover the value of missed items or include selling time, fees, trading friction or changing prices.

Let p be the probability of hitting the target in one attempt. The mean attempt cost is the starting item plus each step price multiplied by the probability of reaching that step. Independent restarts imply an expected 1/p attempts and a mean total cost of mean attempt cost divided by p. No sampled hits leaves repeat costs and budget probabilities unknown.

For a hit on step i, let hᵢ be its unconditional first-hit probability and cᵢ the cumulative cost through that step, including the base. With budget B and a constant failed attempt cost F, the number of affordable positions for that hit is nᵢ = max(0, 1 + floor((B − cᵢ) / F)). Summing hᵢ × (1 − (1 − p)ⁿⁱ) / p over steps gives the chance of success within budget. The complementary risk is the probability that a first success would require more money.

If some failed attempts stall early, the calculation uses the most and least expensive observed failures for lower and upper success bounds. These are bounds under the simulated distribution, independent of sampling error. They do not measure statistical confidence. Prices are held as fractions for budget boundaries. The displayed probabilities are floating-point estimates.
