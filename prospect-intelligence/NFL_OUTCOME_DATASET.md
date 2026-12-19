# NFL Outcome Dataset

This phase creates separate, local/private NFL outcome labels for drafted offensive
prospects. It joins the prospect index to nflverse regular-season statistics by
exact GSIS ID. There is no name-based fallback and no use of college candidate IDs.

## Build locally

After downloading the pinned nflverse stats_player_reg_2015.csv through
stats_player_reg_2025.csv files and building prospect_index.csv, run:

~~~bash
python3 prospect-intelligence/scripts/build_prospect_nfl_outcomes.py
~~~

Outputs are written to the git-ignored private-data/features directory:

- prospect_nfl_season_outcomes.csv — one row per matched prospect NFL regular season.
- prospect_nfl_career_outcomes.csv — one row per drafted prospect, including those with no matching stats.
- prospect_nfl_outcome_audit.json — coverage, source, scoring, and missingness audit.

## Outcome definitions

- NFL seasons begin with the player's draft year; earlier seasons are excluded.
- Only season_type=REG rows are used. Postseason is excluded.
- Multiple player-team rows for the same GSIS ID and season are summed into one
  player-season. Team names and source row count are retained for audit.
- Games, passing/rushing/receiving production, touchdowns, turnovers, and
  nflverse standard/PPR fantasy points are aggregated from source values.
- Peak fantasy season is the highest single-season fantasy point total; ties
  resolve to the earliest season.
- Each prospect NFL season receives a PPR position rank against **all NFL players**
  at that fantasy position in that season, not merely the drafted-prospect sample.
  RB ranks combine RB and FB; ties share competition rank.
- Positional fantasy-hit thresholds are QB top 12, RB top 24, WR top 24, and
  TE top 12. These reflect a 12-team, 1QB format and remain explicit, editable
  outcome definitions rather than claims that every league has identical value.
- Career output includes best positional finish, whether/when a prospect first
  reached the positional threshold, and the number of hit seasons.
- First-three-season and first-five-season totals include PPR/standard points,
  games, seasons with stats, best positional finish, and position-specific tier
  labels. A tier hit means at least one season in the window finished at or
  better than that positional PPR rank: QB top 12/top 24; RB and WR top
  12/top 24/top 36/top 48; TE top 12/top 24. Each tier also records the number
  of seasons meeting it. Thresholds are cumulative by definition. The legacy
  `position_hit` field remains QB top 12, RB top 24, WR top 24, and TE top 12.
  The best-rank field records the actual best observed rank even when no tier
  threshold is reached.
  Windows mean draft year through draft year +2/+4. `complete` means the full
  calendar window is observable through the configured cutoff; `evaluable`
  additionally requires a GSIS ID. A resolved prospect with no NFL stat rows
  during a complete window receives zero production and a fantasy-hit miss.
  Prospects without a GSIS ID remain blank/unresolved. Incomplete windows remain
  blank.
- Existing PPR point thresholds (200 QB; 150 RB/WR/TE) are retained as separate
  descriptive labels, not used as the positional hit definition.
- The observation window defaults through the 2025 regular season.

## Missingness and limitations

The career output distinguishes missing GSIS IDs from players with no matching
regular-season stats in the observation window. Career totals remain blank when
there are no matched rows. For fixed-window labels only, a prospect with a GSIS
ID and a fully observable window is assigned zero production and a hit miss
when no stat rows exist in that window. A missing stats row does not prove the
player never appeared in the NFL; this is an operational outcome-label policy
for the defined observation window.

The selected stats_player_reg schema does not contain games_started, so starts
are not inferred. NFL fantasy points are the nflverse-provided scoring fields,
not customized league scoring. These are regular-season outcomes only.

The outcome tables are labels, not prospect inputs. Keep them separate from
pre-draft features and use temporal draft-year splits when evaluating models.
Seasonal position ranks are calculated from the complete NFL player-season
population in the supplied nflverse files. Players without a fantasy position
mapping or without games are excluded from that season-position ranking.


## Historical outcome baselines

Build chronological position and draft-round benchmarks after generating the NFL
career outcome file:

~~~bash
python3 prospect-intelligence/scripts/build_prospect_nfl_outcome_baselines.py
~~~

The builder writes the local/private
`prospect_nfl_outcome_baselines.csv` file. Each row represents one evaluation
window, chronological cohort, fantasy position, draft-round grouping, and
applicable positional outcome tier. Draft round `ALL` is the position-level
benchmark; rounds `1` through `7` provide position-by-round benchmarks.

The baseline includes eligible and successful prospect counts, the observed hit
rate, and a 95% Wilson score confidence interval. Only complete, evaluable
outcomes with a binary tier label are included. Non-applicable position tiers
are not emitted.

Cohorts are fixed chronologically: training (2015-2019), validation (2020-2021),
and holdout (2022-2023). The holdout is emitted only for three-year outcomes;
five-year outcomes are not yet fully observable for those classes. These are
descriptive benchmarks, not individualized predictions or a trained model.
Keep the cohorts separate when evaluating predictive models to avoid temporal
information leakage.
