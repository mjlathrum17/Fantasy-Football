# Player identity crosswalk

Run after downloading nflverse assets and normalizing local CFBD snapshots:

```sh
python prospect-intelligence/scripts/build_identity_crosswalk.py
```

Inputs are read only from git-ignored local folders:
- `private-data/nflverse/draft_picks.csv`
- `private-data/nflverse/combine.csv`
- `private-data/nflverse/stats_player_reg_<season>.csv`
- `private-data/normalized/player_team_stints.csv`

Outputs are written to git-ignored `private-data/identity/`.

## Identity safeguards

**Do not join nflverse `cfb_player_id` / `cfb_id` directly to CFBD API `playerId` / `id`.** The nflverse fields are slug-style identifiers; CFBD API identifiers are numeric/source-specific IDs. The script preserves the slug as an nflverse alias and creates only *candidate* CFBD matches using exact normalized player name + exact normalized school + one of the four seasons before the draft. Even a unique candidate is marked `candidate_requires_review`, not a verified identity link.

NFL regular-season stats are associated through the draft record's GSIS ID to nflverse `player_id`. Combine records are associated through PFR ID. Missing identifiers and unmatched records are reported, never guessed. The output covers drafted players only; undrafted college players remain in the separate CFBD population.

All inputs/outputs remain local. Do not commit raw or normalized player-level data.
