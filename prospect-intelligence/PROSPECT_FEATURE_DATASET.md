# Prospect Feature Dataset

This phase builds a **local, private, auditable** feature dataset from the existing
CFBD normalization, NFL identity crosswalk, and nflverse combine files.

## Build locally

After the CFBD normalization and identity crosswalk scripts have been run, execute:

```bash
python3 prospect-intelligence/scripts/build_prospect_feature_dataset.py
```

Defaults read from `prospect-intelligence/private-data/` and write to:

- `private-data/features/prospect_index.csv`
- `private-data/features/prospect_season_features.csv`
- `private-data/features/feature_dataset_audit.json`

No raw, normalized, or player-level private data is added to Git.

## Output grain

### `prospect_index.csv`

One row for every drafted offensive prospect in the selected draft-year range.
The initial cohort is 2015–2025 and includes QB, RB, WR, and TE. NFL fullbacks
are mapped to fantasy RB by the identity crosswalk.

The index preserves every prospect, including players without a usable CFBD
candidate. It includes draft capital, source identifiers, identity/candidate
statuses, and combine measurements where a unique PFR-ID + draft-year record
exists.

Combine height is converted from feet-inches to total inches. Weight is pounds.
Combine numeric values are preserved in their source units (for example,
40-yard dash seconds, vertical/broad jump inches, bench reps, cone/shuttle
seconds). Missing and ambiguous measurements remain blank.

### `prospect_season_features.csv`

One row per candidate-linked prospect per CFBD college season, restricted to
the four seasons before the NFL draft year (draft year minus four through draft
year minus one). Multi-school CFBD player-season records are already aggregated
by CFBD player ID in the normalized source; the source team list is preserved.

The dataset includes source counting statistics, availability flags, CFBD
usage metrics, roster measurements, and derived rates:

- Passing completion percentage
- Passing yards per attempt
- Passing touchdown rate and interception rate per attempt
- Rushing yards per attempt
- Receiving yards per reception

Rates are blank when the numerator/denominator is missing or the denominator is
zero. Usage fields remain source percentages/rates; they are not summed across
seasons. No career totals, best-season summaries, or NFL outcome labels are
calculated in this phase.

## Identity and data-quality rules

**No CFBD identity is verified yet.** The crosswalk's
`cfbd_player_id` is normally a unique name/school candidate pointer, or the
primary ID from an explicitly documented multi-ID override. Neither is proof
that the CFBD record belongs to the drafted NFL player. Every resulting college
season row is explicitly marked as unverified and requires review.

The builder never uses `cfbd_preferred_candidate_id` as an implicit join
key. A separate, tracked, auditable override manifest at
`prospect-intelligence/identity/cfbd_identity_overrides.csv` can explicitly
reconcile multiple CFBD API IDs for one drafted player. Each override records
the draft key, ordered source IDs, supporting evidence, and a
`manual_review_required` status. These links remain unverified and must not be
treated as confirmed training identities.

When multiple IDs are listed, the first is the primary source ID. For each
prospect-season, the builder selects one source row (preferring available stats,
then usage, then roster data, with manifest order breaking ties) so the same
season is never counted twice. The season output records both the linked ID set
and the source ID selected for that season. Prospects without a unique
name/school candidate or explicit override remain in the index without
college-season rows.

The crosswalk's NFL fantasy position is retained separately from CFBD's college
position. The model cohort is limited to QB/RB/WR/TE, with FB mapped to RB for
fantasy purposes.

Blank source values are missing or unavailable, not zero. In particular:

- CFBD usage is unavailable for 2011–2012.
- CFBD fumbles data is not available in the source categories before 2016.
- Not every player has every statistical category or roster record.
- The presence of a season row does not imply that all categories were recorded.

The NFL draft year is excluded from the college-season window to prevent
post-draft college/NFL data leakage. NFL outcomes will be added separately in
a later phase and will be joined using NFL identifiers, not college candidate
IDs.

## Audit output

The JSON audit reports cohort size, unique-candidate linkage counts, unlinked
crosswalk statuses, combine match statuses, season-row counts, output window,
and explicit linkage/missingness policies.

## Current limitations / next phase

1. Independently verify manual CFBD ID reconciliations and other candidate identities before model training.
2. Add recruiting data only after its source, schema, and licensing are audited.
3. Build prospect-level career/development aggregates from the season table.
4. Add NFL outcomes using the GSIS identity mapping and pinned regular-season
   nflverse files; keep labels separate from pre-draft features.
5. Evaluate with draft-year temporal splits and leakage checks.


## Prospect-level career features

After building the prospect index and season table, run:

```bash
python3 prospect-intelligence/scripts/build_prospect_career_features.py
```

This creates two additional local, git-ignored outputs:

- `private-data/features/prospect_career_features.csv`
- `private-data/features/prospect_career_feature_audit.json`

The career file has exactly one row per prospect in the index, including prospects
with no linked college seasons. It carries forward draft/identity metadata and
combine measurements, then adds career totals, final-season values, peak-season
values and seasons, counts of populated seasons, and latest-versus-previous
observed production changes. It also includes latest available college roster
height/weight.

Career rates are recalculated from career numerators and denominators (for
example, total passing completions divided by total passing attempts). Season
rates are never averaged to create career rates. Counting statistics sum only
nonblank source values; an all-blank career metric remains blank, while an
explicit source zero remains zero. Peak values use the maximum observed value;
ties resolve to the earliest season. Development comparisons use the latest
two nonblank observations and include the season gap.

Usage features are summarized as average, maximum, and latest-season available
values; they are never summed. Position-specific core metrics follow the
fantasy position (QB, RB, WR, TE), so fullbacks already mapped to RB use the RB
feature set. A position-total yardage/TD summary combines the relevant passing
and rushing totals for QBs, and rushing and receiving totals for RB/WR/TE.

The builder validates unique prospect keys and prospect-season keys, rejects
unknown prospects and seasons outside the pre-draft four-season window, and
does not read NFL outcome data. CFBD candidate links remain unverified and are
clearly marked; this output is not ready to treat as verified model training
data until identities are independently reviewed.
