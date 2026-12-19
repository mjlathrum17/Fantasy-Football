# Player identity crosswalk

Run after downloading nflverse assets and normalizing local CFBD snapshots:

```sh
python3 prospect-intelligence/scripts/build_identity_crosswalk.py
```

Inputs are read only from git-ignored local folders:
- `private-data/nflverse/draft_picks.csv`
- `private-data/nflverse/combine.csv`
- `private-data/nflverse/stats_player_reg_<season>.csv`
- `private-data/normalized/player_team_stints.csv`

Outputs are written to git-ignored `private-data/identity/`:
- `player_identity_master.csv`
- `player_identity_matches.csv`
- `player_identity_unmatched.csv`
- `identity_audit.json`

## Scope

The crosswalk retains the full draft-pick population for reference, but CFBD prospect matching is limited to fantasy-relevant offensive draft positions: QB, RB, FB, WR, and TE. The `fantasy_position` output maps FB to RB. Defensive draft positions are marked `not_in_scope` for CFBD matching rather than counted as missing offensive prospects.

## CFBD identity safeguards

**Do not join nflverse `cfb_player_id` / `cfb_id` directly to CFBD API `playerId` / `id`.** The nflverse fields are slug-style identifiers; CFBD API identifiers are numeric/source-specific IDs. The script preserves the slug as an nflverse alias.

Candidate matching:
- Normalizes punctuation and common name suffixes (Jr., Sr., II, III, IV, V).
- Uses a conservative school-alias dictionary for well-established abbreviations and naming differences, including accent-insensitive school normalization.
- Checks the four seasons before the NFL draft.
- Requires compatible offensive positions when CFBD has a known position. FB and RB are treated as fantasy-equivalent; blank or unknown CFBD positions remain explicitly flagged for review.
- Does not automatically link same-name players found only at a different school. Those candidates are written to the matches audit with `manual_review_not_linked` and remain unassigned in the master file.
- Does not accept known incompatible positions (for example, a CFBD DB record as an NFL WR prospect). When the school and name align but both records have known offensive positions that differ, the candidate is retained as `position_conflict_review` and is not linked automatically.

Even a unique name-and-school candidate is marked as requiring review, not as a verified identity. School aliases and position compatibility improve candidate discovery but do not establish identity by themselves.

## Candidate, preferred, and verified identity layers

The master output keeps three concepts separate:

- `cfbd_player_id`: the existing unique name/school candidate pointer. It remains review-only and is not a verified identity.
- `cfbd_preferred_candidate_id`: the strongest candidate when the evidence ranking produces one unique winner. This is a research prioritization field, not an identity link.
- `cfbd_verified_player_id`: reserved for independently confirmed identities. The current pipeline intentionally leaves this blank.

For ambiguous and manual-review cases, the matches output retains each candidate and adds evidence fields:
- distinct candidate seasons;
- seasons at the drafted college (using canonical school aliases);
- seasons with compatible/unknown college position;
- seasons with stats, usage, and roster records;
- observed CFBD position values;
- whether the candidate is the preferred candidate.

Preference ranking is deterministic and lexicographic: school-match seasons, position-compatible seasons, stats seasons, usage seasons, roster seasons, then total candidate seasons. A preference is emitted only when one candidate has a uniquely highest evidence score. Ties remain `no_unique_preference`. A sole candidate whose known college positions all conflict with the NFL fantasy position is labeled `single_candidate_position_conflict`, rather than the ordinary `single_candidate`; it remains a review candidate, not a resolved identity. The ranking never promotes a candidate to verified status and does not overwrite `cfbd_player_id`.

The audit JSON reports how many players have a preferred candidate, how many have no unique preference, and how many have a verified identity. This pipeline currently verifies none.

NFL regular-season stats are associated through the draft record's GSIS ID to nflverse `player_id`. Combine records are associated through PFR ID. Missing identifiers and unmatched records are reported separately; a missing NFL stats or combine record does not invalidate a college identity candidate.

All inputs/outputs remain local. Do not commit raw or normalized player-level data, identity outputs, or API credentials.
