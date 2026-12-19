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
- Productive-season thresholds are initial descriptive labels, not final model
  targets: 200 PPR points for QB and 150 PPR points for RB/WR/TE.
- The observation window defaults through the 2025 regular season.

## Missingness and limitations

The career output distinguishes missing GSIS IDs from players with no matching
regular-season stats in the observation window. A missing stats row is not
silently converted to a zero-stat career and does not prove the player never
appeared in the NFL.

The selected stats_player_reg schema does not contain games_started, so starts
are not inferred. NFL fantasy points are the nflverse-provided scoring fields,
not customized league scoring. These are regular-season outcomes only.

The outcome tables are labels, not prospect inputs. Keep them separate from
pre-draft features and use temporal draft-year splits when evaluating models.
