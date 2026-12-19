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

Use the exact dataset release page and its own license details before downloading or ingesting any nflverse file. The majority of nflverse datasets are CC BY 4.0; FTN charting data is CC BY-SA 4.0 and is excluded by default because it would introduce share-alike obligations. Some datasets may carry specific upstream conditions.

After you download an approved CSV locally, record its exact release URL, license URL, license label, and attribution in a metadata JSON file based on `data/nflverse-intake.example.json`. Then inspect its columns:

```sh
python prospect-intelligence/scripts/audit_nflverse_inputs.py \
  --metadata path/to/your-release-metadata.json \
  --output prospect-intelligence/private-data/nflverse-audit.json \
  path/to/draft_picks.csv path/to/combine.csv path/to/player_stats.csv
```

Do not include FTN charting data or any file whose license has not been checked. The audit utility inspects file headers and a small sample only; it does not prove completeness or legal rights.

## Data design principles

1. Store source facts separately from model outputs.
2. Attach source/date metadata to every metric.
3. Keep missing values missing; do not silently impute.
4. Use stable source IDs and explicit crosswalks; names are candidate matches, not authoritative joins.
5. Build position-specific models only after input coverage and definitions are documented.
6. Validate against historical outcomes using time-aware splits before presenting scores as predictive.
7. Keep restricted third-party data out of this repository and public builds.

## Local validation

```sh
python -m unittest discover -s prospect-intelligence/tests -p 'test_*.py'
node --test prospect-intelligence/tests/historical-coverage.test.cjs
```
