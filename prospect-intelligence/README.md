# Prospect Intelligence

A standalone product surface for prospect research. This foundation is intentionally separate from the existing dynasty/league app so the new evaluation system can evolve without destabilizing roster, valuation, or mock-draft functionality.

## Current scope

- Reads the existing `data/college/mock_capital_2027.csv` input.
- Normalizes prospect name, fantasy position, projected overall pick, and source date.
- Supports search, position filtering, and sorting.
- Labels draft capital as provisional input rather than a prospect grade.
- Contains no PFF data, PFF loader, or PFF-derived scoring.

## Preview

From the repository root, run:

```sh
python -m http.server 8000
```

Open `http://localhost:8000/prospect-intelligence/`.

## Historical data pipeline

The first historical cohort is NFL draft classes 2015–2026. To provide a four-season college lead-in for the 2015 class, the CFBD collection window begins in 2011. CFBD documents player season statistics and rosters from 2004 onward, player usage from 2013 onward, and NFL draft picks from 1967 onward. These are source-level ranges, not guarantees of complete player/field coverage.

### 1. CFBD college data

The local adapter uses the CFBD REST API for:
- `/stats/player/season`
- `/player/usage`
- `/roster`

It retrieves 2011–2025 by default. Python 3.10+ and an API key are required.

Set the key in your local shell (never in a source file):

```sh
export CFBD_API_KEY="your-key"
python prospect-intelligence/scripts/ingest_cfbd.py
```

To run a smaller test window:

```sh
python prospect-intelligence/scripts/ingest_cfbd.py --start-season 2023 --end-season 2025
```

Raw responses and the retrieval manifest are saved under `prospect-intelligence/private-data/cfbd/`, which is git-ignored. The script does not send data to the browser app or commit it. Keep the API key private and do not provide it in chat. CFBD permits commercial use and private caching under its current API terms, but prohibits redistribution of raw data as a bulk dataset, raw feed, database mirror, or substitute API. Review current terms before launch.

### 2. nflverse datasets

I pinned the currently documented release assets in `data/nflverse-approved-assets.json`:
- Draft picks (1980 onward), courtesy of Pro Football Reference.
- Combine measurements (2000 onward), courtesy of Pro Football Reference.
- Regular-season NFL player statistics for 2015–2025 from the current `stats_player` release. The old `player_stats` release is deprecated and should not be used for new ingestion.

The current nflverse organization license overview says most released datasets are CC BY 4.0, excluding FTN charting data, which is CC BY-SA 4.0. The pinned manifest records the exact release pages and attribution notes. Review those pages and the license again before production use; upstream rights and player likeness/trademark rights are separate considerations.

Download the pinned assets locally:

```sh
python prospect-intelligence/scripts/download_nflverse_assets.py
```

The CSVs and checksum receipt are written to the git-ignored `prospect-intelligence/private-data/nflverse/` directory. The downloader only accepts HTTPS assets from the pinned nflverse release host and a CC BY 4.0 manifest. It intentionally excludes FTN/share-alike assets. For any newly selected asset, verify its exact release and license before adding it to the manifest.

To inspect the downloaded CSV columns and sample rows, use `scripts/audit_nflverse_inputs.py` with the matching release metadata. The audit utility inspects file headers and a small sample only; it does not prove completeness or legal rights.


### 3. Normalize CFBD player-season records

After collecting the raw CFBD snapshots, run:

```sh
python prospect-intelligence/scripts/normalize_cfbd.py
```

The normalizer writes two private local CSVs under
`prospect-intelligence/private-data/normalized/`:

- `player_season_features.csv`: one row per CFBD player ID and requested season.
- `player_team_stints.csv`: one row per player, season, and school association.

The normalizer uses the season in each input filename as the authoritative season.
It preserves raw roster class-year values without assuming their historical
meaning, keeps transfer/team associations, and sums counting statistics across
team stints. It does not sum averages or rates. Missing metrics remain blank;
availability flags distinguish missing source coverage from observed records.
The raw CFBD snapshots are not modified, uploaded, or committed.

Run the focused tests with:

```sh
python -m unittest prospect-intelligence/tests/test_normalize_cfbd.py
```
