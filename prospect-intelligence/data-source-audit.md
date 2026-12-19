# Prospect Intelligence: data-source audit

**Reviewed:** 2026-12-19  
**Target historical draft classes:** 2015–2026  
**Status:** Source research, schema, and local ingestion adapters implemented. No third-party player data has been ingested or committed.

## Executive recommendation

Use the CollegeFootballData (CFBD) API for college production, player usage, roster/biographical context, and recruiting context. Use individually license-checked nflverse releases for draft capital, combine measurements, player identifiers, and NFL outcomes.

Do not put an API key in this repository or call CFBD from browser code. The first production ingestion should be a server-side or local-only script that reads `CFBD_API_KEY` from the environment, stores raw responses outside the public web root, and emits only normalized records and permitted product outputs. Do not commit credentials or raw API dumps.

## Source audit

| Source / dataset | Intended use | Documented coverage | License / rights position | Decision |
|---|---|---|---|---|
| CFBD player season stats | Passing, rushing, receiving production | 2004–present | Current API terms effective 2026-08-12 permit commercial applications, private caching, historical analysis, feature engineering, model training, and commercializing independently created derived outputs. Raw bulk redistribution and substitute feeds are prohibited. | Primary |
| CFBD player usage | Usage / opportunity context | 2013–present | Same API terms; fields depend on qualifying attributed plays and may be null. | Primary, with missingness flags |
| CFBD rosters | Player bio, school, position, listed height/weight | 2004–present | Same API terms; biographical completeness varies. | Primary, validate field coverage |
| CFBD recruiting | Recruiting rank/rating context | 2000–current recruiting cycle | Same API terms; recruiting class year is not college season year. | Optional feature |
| nflverse draft picks | Draft year, round, pick, team, player identifiers, some career summary fields | 1980–present | Pinned `draft_picks` release, updated 2026-12-16; release credits Pro Football Reference. nflverse license overview says most non-FTN releases are CC BY 4.0; retain nflverse + PFR attribution. | Pinned for local prototype |
| nflverse combine | Height, weight, 40, jumps, bench, agility tests | 2000–present | Pinned `combine` release, updated 2026-12-16; release credits Pro Football Reference. nflverse license overview says most non-FTN releases are CC BY 4.0; retain nflverse + PFR attribution. | Pinned for local prototype |
| nflverse player stats | NFL regular-season production for outcome labels | Release family begins in 1999; pinned annual regular-season CSVs for 2015–2025 | Use current `stats_player` release (updated 2026-12-19). Legacy `player_stats` release is deprecated. Most non-FTN nflverse data is CC BY 4.0; exclude FTN charting (CC BY-SA 4.0). | Pinned for local prototype |
| Putting Up Numbers | Possible supplemental college stats | Dataset-specific | Previously identified as CC BY 4.0, but this audit has not verified a specific file's current license/provenance. | Research only |
| SportsDataIO | Paid fallback for missing fields | Contract-dependent | Commercial contract and field-level rights review required. | Research only |

### Current source references

- CFBD getting started: https://api.collegefootballdata.com/getting-started
- CFBD data availability: https://api.collegefootballdata.com/data-availability
- CFBD terms: https://collegefootballdata.com/terms
- nflverse license overview: https://github.com/nflverse
- nflverse draft picks documentation: https://nflreadr.nflverse.com/reference/load_draft_picks.html
- nflverse combine documentation: https://nflreadr.nflverse.com/reference/load_combine.html
- nflverse draft picks release: https://github.com/nflverse/nflverse-data/releases/tag/draft_picks\n- nflverse combine release: https://github.com/nflverse/nflverse-data/releases/tag/combine\n- nflverse current player stats release: https://github.com/nflverse/nflverse-data/releases/tag/stats_player\n- nflverse license overview: https://github.com/nflverse

## Coverage assessment for 2015–2026 draft classes

A 2015–2026 NFL draft cohort requires college seasons before the draft year. For a full four-year player history, the earliest college season could be 2011 for the 2015 draft class. CFBD's documented player season-stat and roster coverage begins in 2004, so the nominal historical window is sufficient. CFBD's separate draft-pick endpoint omits 1988 and 1996; the pinned nflverse draft-pick release is a distinct source and should be checked independently.

This is a range-level assessment, not a completeness guarantee. The actual audit must measure, by draft year and position:

1. Number of drafted prospects with a stable source identity.
2. Number with at least one college season record.
3. Number with up to four college seasons available.
4. Presence and null rates for passing, rushing, receiving, and usage fields as applicable by position.
5. Combine participation and individual test availability.
6. Draft-pick join rate using stable IDs.
7. NFL outcome coverage by seasons since draft (rookie year, years 1–3, years 1–5).
8. Duplicate identity candidates and unresolved joins.

A missing season row is not a zero-stat season. A null usage or testing field is not a zero. Report both record coverage and field-level completeness.

## Identity matching policy

Use stable IDs first:
- CFBD player ID for college-side records.
- nflverse / GSIS / PFR / CFB identifiers for NFL-side records where present.
- Explicit crosswalk records when a source supplies a documented mapping.

Names, school, position, and season can generate candidate matches, but must not silently produce authoritative joins. Store match method and confidence. Keep low-confidence candidates out of model training until manually resolved.

## Recommended historical data model

Use separate logical tables (or collections) rather than one denormalized spreadsheet:

- `prospects`: one row per prospect; internal ID, display name, fantasy position, draft year, school at draft.
- `identity_links`: one row per prospect/source-system ID; match method and confidence.
- `college_season_stats`: one row per prospect-season; school, games, passing/rushing/receiving production, source refs.
- `college_usage`: one row per prospect-season; usage metrics and qualifying-play / availability flags.
- `athletic_testing`: one row per prospect-event; event type (combine/pro day/other), measurements, source refs.
- `draft_results`: one row per prospect; draft year, round, overall pick, team, undrafted flag.
- `nfl_season_outcomes`: one row per prospect-season; games, starts, passing/rushing/receiving production, source refs.
- `source_registry`: source metadata, coverage, terms URL, license status, attribution, review date.
- `derived_metrics`: metric value, definition version, input references, calculation timestamp.

The JSON contract in `model/historical-prospect.schema.json` defines the first normalized prospect-level envelope. It is not a substitute for the source-specific field dictionaries.

## Model / feature cautions

- Do not claim true yards per route run unless a source provides routes run and receiving production with compatible definitions.
- Do not infer breakout age without a reliable birth date and season-level production. Store the exact age calculation convention.
- College dominator / market share requires team totals and consistent team/player stat definitions; document numerator and denominator.
- Separate combine results from pro-day results; do not merge them into one unlabeled athletic profile.
- Normalize height and weight units explicitly.
- Draft capital is an input / NFL investment signal, not college production.
- Fantasy outcomes must be calculated using an explicitly versioned scoring format (e.g. PPR) and a defined regular-season/postseason policy.
- Prevent leakage: a model evaluating a pre-draft prospect may only use information available by the selected evaluation date. Use time-based holdouts by draft class.

## Next implementation gates

1. Confirm CFBD API key access and quota in the user's own account; do not place the key in GitHub.
2. Confirm selected nflverse release files and licenses, excluding restricted or share-alike datasets unless deliberately approved.
3. Build server-side/local ingestion adapters with request caching, rate limiting, retries, and source snapshots outside the public app.
4. Run coverage and identity-match reports before calculating any grades.
5. Resolve join exceptions and publish a versioned data dictionary.
6. Only then develop position-specific scores and historical validation.

## Important boundary

This project is designed around independently sourced college and NFL data. Do not import PFF data, PFF-derived grades, PFF-trained outputs, or other restricted datasets into this public repository or public product without explicit rights covering that use.
\n\n## Implemented adapter status\n\n- `scripts/ingest_cfbd.py` fetches season player stats, player usage, and rosters using a server/local environment variable. It retries transient failures and writes raw snapshots plus checksums to the git-ignored `private-data` directory. Default seasons are 2011–2025.\n- `scripts/download_nflverse_assets.py` downloads pinned draft, combine, and 2015–2025 regular-season player-stat CSVs to git-ignored local storage and writes SHA-256 receipts.\n- `scripts/audit_nflverse_inputs.py` inspects local CSV headers and sample rows only after exact release/license metadata is supplied. It rejects CC BY-SA data by default.\n- `tests/test_ingestion_adapters.py` covers bearer authentication, missing-key behavior, CSV intake metadata, and default share-alike exclusion.\n- These scripts are not yet a normalized historical player database. The next phase is identity resolution and normalization after source files exist.\n