# PoE2 equipment pricing feasibility

Reviewed on 2026-12-21. The service documentation is independent of the local item catalog patch.

## What PoE Overlay II exposes

The [price checker description](https://www.poeoverlay.com/features/price-checker) separates predictions learned from past sales from searches for active listings. The provider excludes third-party access to its prediction service, training data and model. The [release notes](https://www.poeoverlay.com/changelog/poe-overlay-ii/1.75.0) and [Sync extension](https://addons.mozilla.org/en-US/firefox/addon/poe-overlay-ii-sync/) describe linking a website session. These descriptions do not establish which requests return listings or whether another application may use them.

## Data available to this project

- The [GGG API reference](https://www.pathofexile.com/developer/docs/reference) lists public stashes for PoE1 only. Its PoE2 Currency Exchange resource reports completed hours of aggregated currency trades. There is no documented PoE2 equipment search or completed equipment sales feed in this reference.
- [GGG developer guidelines](https://www.pathofexile.com/developer/docs) limit supported resources to documented APIs and exports. The local comparison command uses no website automation, internal endpoints or session credentials.
- [PoE2DB's 0.5.0 notes](https://poe2db.tw/us/Version_0.5.0) describe the game's Shift + Alt + click item search. Players can compare active offers in game or use [the official Trade page](https://pathofexile2.com/trade/search/poe2). The command prints a generic link and separate suggestions. The browser does not receive item data.

## Interpreting a comparison

Compare similar rolls within one league and currency. Separate asking prices from completed sales. Record sample size, observation time, price spread and the filters used before treating any estimate as comparable. A model trained on asking prices would estimate listing prices and would need separate validation against confirmed sales.

## Manual asking-price samples

Use one JSON file per observation time, league, currency and filter set. The user selects comparable items and records the actual filters applied. The program cannot verify comparability or detect mislabeled observations. Use local listing IDs and pseudonymous seller labels. Listing IDs must be unique. Seller labels are counted after trimming and case folding. Different labels need not represent independent people.

Each listing has equal weight, so one seller can influence the median several times. Inclusive quartiles linearly interpolate sorted prices at zero-based positions (n − 1) × 0.25 and (n − 1) × 0.75. One offer provides only a median. An empty sample provides no prices. Confidence in market representativeness is low for any nonempty manual sample and unavailable otherwise. This label is qualitative. No sale price is inferred.
