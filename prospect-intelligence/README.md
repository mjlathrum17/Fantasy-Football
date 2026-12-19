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

## Data design principles

1. Store source facts separately from model outputs.
2. Attach source/date metadata to every metric.
3. Keep missing values missing; do not silently impute.
4. Build position-specific models only after input coverage and definitions are documented.
5. Validate against historical outcomes using time-aware splits before presenting scores as predictive.
6. Keep any future third-party restricted data out of this repository and out of public builds.

## Planned next layers

- Prospect profile records and source registry.
- College production and athletic inputs with coverage/missingness reporting.
- Position-specific scoring and transparent tiers.
- Historical class/outcome database and validation reports.
- Dynasty rookie value integration.
