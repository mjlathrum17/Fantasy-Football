#!/usr/bin/env python3
"""Build auditable NFL regular-season outcome labels for drafted prospects.

Joins nflverse player statistics to the prospect index by exact GSIS ID.
Outputs are local/private. No name-based fallback is permitted.
"""
from __future__ import annotations
import argparse, csv, json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ADDITIVE_STATS = [
    "games", "completions", "attempts", "passing_yards", "passing_tds",
    "passing_interceptions", "sacks_suffered", "sack_yards_lost",
    "carries", "rushing_yards", "rushing_tds", "receptions", "targets",
    "receiving_yards", "receiving_tds", "special_teams_tds",
    "fumbles_total", "fumbles_lost_total",
]
INDEX_FIELDS = [
    "draft_key", "player_name", "position", "fantasy_position", "draft_year",
    "draft_round", "overall_pick", "draft_team", "college", "nfl_gsis_id", "nfl_pfr_id",
]
PRODUCTIVE_PPR_THRESHOLD = {"QB": 200.0, "RB": 150.0, "WR": 150.0, "TE": 150.0}
POSITION_FINISH_THRESHOLD = {"QB": 12, "RB": 24, "WR": 24, "TE": 12}
FANTASY_POSITION_MAP = {"QB": "QB", "RB": "RB", "FB": "RB", "WR": "WR", "TE": "TE"}
POSITION_OUTCOME_THRESHOLDS = {"QB": (12, 24), "RB": (12, 24, 36, 48), "WR": (12, 24, 36, 48), "TE": (12, 24)}


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Required local input is missing: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def csv_columns(path: Path) -> list[str]:
    """Read a CSV header even when the file contains no data rows."""
    if not path.is_file():
        raise FileNotFoundError(f"Required local input is missing: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        return next(reader, [])


def number(value: Any) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def fmt(value: float | int | None) -> str:
    if value is None:
        return ""
    value = float(value)
    return str(int(value)) if value.is_integer() else f"{value:.6f}".rstrip("0").rstrip(".")


def sum_values(rows: list[dict[str, str]], field: str) -> float | None:
    values = [number(row.get(field)) for row in rows]
    present = [value for value in values if value is not None]
    return sum(present) if present else None


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build(index_path: Path, stats_paths: list[Path], output_dir: Path,
          through_year: int = 2025) -> dict[str, Any]:
    if not stats_paths:
        raise ValueError("At least one NFL regular-season stats file is required.")
    prospects = read_csv(index_path)
    prospect_by_key: dict[str, dict[str, str]] = {}
    gsis_to_prospect: dict[str, str] = {}
    for prospect in prospects:
        key = (prospect.get("draft_key") or "").strip()
        if not key:
            raise ValueError("Prospect index contains a blank draft_key")
        if key in prospect_by_key:
            raise ValueError(f"Duplicate prospect draft_key: {key}")
        position = (prospect.get("fantasy_position") or "").upper()
        if position not in PRODUCTIVE_PPR_THRESHOLD:
            raise ValueError(f"Unsupported fantasy position for {key}: {position}")
        draft_year = number(prospect.get("draft_year"))
        if draft_year is None or not draft_year.is_integer():
            raise ValueError(f"Invalid draft year for {key}")
        prospect_by_key[key] = prospect
        gsis = (prospect.get("nfl_gsis_id") or "").strip()
        if gsis:
            if gsis in gsis_to_prospect:
                raise ValueError(f"GSIS ID maps to multiple prospects: {gsis}")
            gsis_to_prospect[gsis] = key

    required = {"player_id", "season", "season_type", "games",
                "fantasy_points", "fantasy_points_ppr"}
    player_seasons: dict[tuple[str, int], list[dict[str, str]]] = defaultdict(list)
    all_player_seasons: dict[tuple[str, int], list[dict[str, str]]] = defaultdict(list)
    source_files, source_row_count = [], 0
    ignored_non_regular = ignored_after_cutoff = 0
    min_season = None
    for path in stats_paths:
        rows = read_csv(path)
        columns = csv_columns(path)
        if not columns:
            raise ValueError(f"NFL stats file has no header: {path}")
        missing = required - set(columns)
        if missing:
            raise ValueError(f"{path.name} missing required columns: {sorted(missing)}")
        source_files.append(path.name)
        for row in rows:
            source_row_count += 1
            if (row.get("season_type") or "").strip().upper() != "REG":
                ignored_non_regular += 1
                continue
            player_id = (row.get("player_id") or "").strip()
            season_value = number(row.get("season"))
            if not player_id or season_value is None or not season_value.is_integer():
                continue
            season = int(season_value)
            if season > through_year:
                ignored_after_cutoff += 1
                continue
            min_season = season if min_season is None else min(min_season, season)
            all_player_seasons[(player_id, season)].append(row)
            if player_id not in gsis_to_prospect:
                continue
            prospect = prospect_by_key[gsis_to_prospect[player_id]]
            if season < int(prospect["draft_year"]):
                continue
            player_seasons[(player_id, season)].append(row)

    # Rank all NFL players at each fantasy position, not just drafted prospects.
    position_rank_lookup: dict[tuple[str, int], tuple[int, int]] = {}
    ranked_by_season_position: dict[tuple[int, str], list[tuple[str, float]]] = defaultdict(list)
    for (player_id, season), rows in all_player_seasons.items():
        positions = {FANTASY_POSITION_MAP.get((r.get("position") or "").strip().upper()) for r in rows}
        positions.discard(None)
        if len(positions) != 1:
            continue
        position = next(iter(positions))
        points = sum_values(rows, "fantasy_points_ppr")
        games_played = sum_values(rows, "games")
        if points is None or not games_played:
            continue
        ranked_by_season_position[(season, position)].append((player_id, points))
    for (season, position), players in ranked_by_season_position.items():
        players.sort(key=lambda item: item[1], reverse=True)
        previous_points = None
        previous_rank = 0
        for index, (player_id, points) in enumerate(players, start=1):
            rank = previous_rank if points == previous_points else index
            position_rank_lookup[(player_id, season)] = (rank, len(players))
            previous_points, previous_rank = points, rank

    season_output: list[dict[str, Any]] = []
    season_rows_by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for (gsis, season), rows in sorted(player_seasons.items(), key=lambda item: (item[0][0], item[0][1])):
        key = gsis_to_prospect[gsis]
        prospect = prospect_by_key[key]
        teams = sorted({(r.get("recent_team") or "").strip() for r in rows if (r.get("recent_team") or "").strip()})
        out: dict[str, Any] = {
            "draft_key": key, "player_name": prospect.get("player_name", ""),
            "fantasy_position": prospect.get("fantasy_position", ""),
            "draft_year": prospect.get("draft_year", ""), "nfl_gsis_id": gsis,
            "season": season, "years_from_draft": season - int(prospect["draft_year"]),
            "teams": "|".join(teams), "team_stint_row_count": len(rows),
        }
        for field in ADDITIVE_STATS + ["fantasy_points", "fantasy_points_ppr"]:
            out[field] = fmt(sum_values(rows, field))
        rank_info = position_rank_lookup.get((gsis, season))
        finish_threshold = POSITION_FINISH_THRESHOLD[prospect["fantasy_position"].upper()]
        out["nfl_position_ppr_rank"] = rank_info[0] if rank_info else ""
        out["nfl_position_ppr_player_count"] = rank_info[1] if rank_info else ""
        out["nfl_position_finish_threshold"] = finish_threshold
        out["nfl_positional_fantasy_hit"] = int(rank_info[0] <= finish_threshold) if rank_info else ""
        season_output.append(out)
        season_rows_by_key[key].append(out)

    career_output: list[dict[str, Any]] = []
    status_counts = Counter()
    for prospect in prospects:
        key = prospect["draft_key"]
        gsis = (prospect.get("nfl_gsis_id") or "").strip()
        rows = sorted(season_rows_by_key.get(key, []), key=lambda r: int(r["season"]))
        position = prospect["fantasy_position"].upper()
        threshold = PRODUCTIVE_PPR_THRESHOLD[position]
        status = ("no_gsis_id" if not gsis else
                  "matched_regular_season_stats" if rows else
                  "no_regular_season_stats_in_observation_window")
        ppr = [(int(r["season"]), number(r.get("fantasy_points_ppr"))) for r in rows
               if number(r.get("fantasy_points_ppr")) is not None]
        standard = [(int(r["season"]), number(r.get("fantasy_points"))) for r in rows
                    if number(r.get("fantasy_points")) is not None]
        peak_ppr = max(ppr, key=lambda x: (x[1], -x[0])) if ppr else None
        peak_standard = max(standard, key=lambda x: (x[1], -x[0])) if standard else None
        productive = [(year, points) for year, points in ppr if points >= threshold]
        ranked_rows = [(int(r["season"]), number(r.get("nfl_position_ppr_rank")))
                       for r in rows if number(r.get("nfl_position_ppr_rank")) is not None]
        hits = [(year, rank) for year, rank in ranked_rows
                if rank <= POSITION_FINISH_THRESHOLD[position]]

        def career_sum(field: str) -> str:
            return fmt(sum_values(rows, field))

        def career_sum_window(window_rows: list[dict[str, Any]], field: str) -> str:
            return fmt(sum_values(window_rows, field))

        games = career_sum("games")
        out: dict[str, Any] = {field: prospect.get(field, "") for field in INDEX_FIELDS}
        out.update({
            "nfl_outcome_status": status, "nfl_observation_through_season": through_year,
            "nfl_seasons_with_stats": len(rows),
            "nfl_first_season": rows[0]["season"] if rows else "",
            "nfl_latest_season": rows[-1]["season"] if rows else "",
            "nfl_career_span_years": int(rows[-1]["season"]) - int(rows[0]["season"]) + 1 if rows else "",
            "nfl_years_from_draft_to_first_season": int(rows[0]["season"]) - int(prospect["draft_year"]) if rows else "",
            "nfl_games_played": games,
            "nfl_career_fantasy_points_standard": career_sum("fantasy_points"),
            "nfl_career_fantasy_points_ppr": career_sum("fantasy_points_ppr"),
            "nfl_peak_fantasy_points_standard": fmt(peak_standard[1]) if peak_standard else "",
            "nfl_peak_fantasy_points_standard_season": peak_standard[0] if peak_standard else "",
            "nfl_peak_fantasy_points_ppr": fmt(peak_ppr[1]) if peak_ppr else "",
            "nfl_peak_fantasy_points_ppr_season": peak_ppr[0] if peak_ppr else "",
            "nfl_productive_season_ppr_threshold": fmt(threshold),
            "nfl_productive_seasons_count": len(productive),
            "nfl_first_productive_season": productive[0][0] if productive else "",
            "nfl_years_to_first_productive_season": productive[0][0] - int(prospect["draft_year"]) if productive else "",
        })
        out.update({
            "nfl_position_finish_threshold": POSITION_FINISH_THRESHOLD[position],
            "nfl_best_position_ppr_rank": min((rank for _, rank in ranked_rows), default=""),
            "nfl_positional_fantasy_hit": int(bool(hits)) if rows else "",
            "nfl_positional_fantasy_hit_seasons": len(hits),
            "nfl_first_positional_fantasy_hit_season": hits[0][0] if hits else "",
            "nfl_years_to_first_positional_fantasy_hit": hits[0][0] - int(prospect["draft_year"]) if hits else "",
        })
        for window in (3, 5):
            window_end = int(prospect["draft_year"]) + window - 1
            complete = through_year >= window_end
            window_rows = [r for r in rows if int(r["season"]) <= window_end]
            window_ranked_seasons = [(int(r["season"]), int(number(r.get("nfl_position_ppr_rank"))))
                                      for r in window_rows
                                      if number(r.get("nfl_position_ppr_rank")) is not None]
            window_hits = [(season, rank) for season, rank in window_ranked_seasons
                           if rank <= POSITION_FINISH_THRESHOLD[position]]
            prefix = f"nfl_first_{window}_seasons"
            evaluable = complete and bool(gsis)
            out[f"{prefix}_complete"] = int(complete)
            out[f"{prefix}_evaluable"] = int(evaluable)
            if evaluable:
                # A resolved prospect with no NFL stat rows in a fully observed
                # window receives zero production and a fantasy-hit miss.
                # Prospects without a GSIS ID remain unresolved (blank).
                out[f"{prefix}_ppr_points"] = career_sum_window(window_rows, "fantasy_points_ppr") if window_rows else "0"
                out[f"{prefix}_standard_points"] = career_sum_window(window_rows, "fantasy_points") if window_rows else "0"
                out[f"{prefix}_games"] = career_sum_window(window_rows, "games") if window_rows else "0"
                out[f"{prefix}_seasons_with_stats"] = len(window_rows)
                # Best finish is retained even when the player never reaches the
                # legacy positional hit threshold; tier labels use the same ranks.
                out[f"{prefix}_best_ppr_position_rank"] = min((rank for _, rank in window_ranked_seasons), default="")
                out[f"{prefix}_position_hit"] = int(bool(window_hits))
                out[f"{prefix}_position_hit_seasons"] = len(window_hits)
                for outcome_threshold in POSITION_OUTCOME_THRESHOLDS[position]:
                    tier_hits = [(season, rank) for season, rank in window_ranked_seasons
                                 if rank <= outcome_threshold]
                    out[f"{prefix}_top_{outcome_threshold}_hit"] = int(bool(tier_hits))
                    out[f"{prefix}_top_{outcome_threshold}_hit_seasons"] = len(tier_hits)
            else:
                for suffix in ("ppr_points", "standard_points", "games", "seasons_with_stats",
                               "best_ppr_position_rank", "position_hit", "position_hit_seasons"):
                    out[f"{prefix}_{suffix}"] = ""
                for outcome_threshold in (12, 24, 36, 48):
                    if outcome_threshold in POSITION_OUTCOME_THRESHOLDS[position]:
                        out[f"{prefix}_top_{outcome_threshold}_hit"] = ""
                        out[f"{prefix}_top_{outcome_threshold}_hit_seasons"] = ""
                    else:
                        out[f"{prefix}_top_{outcome_threshold}_hit"] = ""
                        out[f"{prefix}_top_{outcome_threshold}_hit_seasons"] = ""
        for field in ADDITIVE_STATS:
            out[f"nfl_career_{field}"] = career_sum(field)
        career_output.append(out)
        status_counts[status] += 1

    season_fields = [
        "draft_key", "player_name", "fantasy_position", "draft_year", "nfl_gsis_id",
        "season", "years_from_draft", "teams", "team_stint_row_count",
        "nfl_position_ppr_rank", "nfl_position_ppr_player_count",
        "nfl_position_finish_threshold", "nfl_positional_fantasy_hit",
        *ADDITIVE_STATS, "fantasy_points", "fantasy_points_ppr",
    ]
    career_fields = INDEX_FIELDS + [
        "nfl_outcome_status", "nfl_observation_through_season", "nfl_seasons_with_stats",
        "nfl_first_season", "nfl_latest_season", "nfl_career_span_years",
        "nfl_years_from_draft_to_first_season", "nfl_games_played",
        "nfl_career_fantasy_points_standard", "nfl_career_fantasy_points_ppr",
        "nfl_peak_fantasy_points_standard", "nfl_peak_fantasy_points_standard_season",
        "nfl_peak_fantasy_points_ppr", "nfl_peak_fantasy_points_ppr_season",
        "nfl_productive_season_ppr_threshold", "nfl_productive_seasons_count",
        "nfl_first_productive_season", "nfl_years_to_first_productive_season",
        "nfl_position_finish_threshold", "nfl_best_position_ppr_rank",
        "nfl_positional_fantasy_hit", "nfl_positional_fantasy_hit_seasons",
        "nfl_first_positional_fantasy_hit_season", "nfl_years_to_first_positional_fantasy_hit",
        *[f"nfl_first_{window}_seasons_{suffix}" for window in (3, 5) for suffix in (
            "complete", "evaluable", "ppr_points", "standard_points", "games", "seasons_with_stats",
            "best_ppr_position_rank", "position_hit", "position_hit_seasons")],
        *[f"nfl_first_{window}_seasons_top_{threshold}_{suffix}" for window in (3, 5)
          for threshold in (12, 24, 36, 48)
          for suffix in ("hit", "hit_seasons")],
        *[f"nfl_career_{field}" for field in ADDITIVE_STATS],
    ]
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "prospect_nfl_season_outcomes.csv", season_output, season_fields)
    write_csv(output_dir / "prospect_nfl_career_outcomes.csv", career_output, career_fields)
    audit = {
        "prospects": len(prospects), "prospectsWithGsisId": len(gsis_to_prospect),
        "prospectsWithMatchedRegularSeasonStats": status_counts["matched_regular_season_stats"],
        "prospectsWithoutGsisId": status_counts["no_gsis_id"],
        "prospectsWithoutStatsInObservationWindow": status_counts["no_regular_season_stats_in_observation_window"],
        "nflPlayerSeasonRows": len(season_output), "sourceRowsRead": source_row_count,
        "nonRegularSeasonRowsIgnored": ignored_non_regular,
        "rowsAfterObservationCutoffIgnored": ignored_after_cutoff,
        "sourceFiles": source_files, "sourceSeasonRange": [min_season, through_year],
        "fantasyScoringFields": {
            "standard": "nflverse fantasy_points", "ppr": "nflverse fantasy_points_ppr",
            "productiveSeasonThresholdsPpr": PRODUCTIVE_PPR_THRESHOLD,
            "positionFinishThresholds": POSITION_FINISH_THRESHOLD,
            "positionOutcomeThresholds": POSITION_OUTCOME_THRESHOLDS,
            "positionRanks": "PPR rank among all nflverse players at the same fantasy position; FB grouped with RB; ties share competition rank.",
        },
        "identityPolicy": "Exact nfl_gsis_id to nflverse player_id match only; no name fallback.",
        "teamAggregationPolicy": "Additive player-team rows summed to one player-season; team names and source row count retained.",
        "positionRankPolicy": "Seasonal PPR ranks use all NFL players with games at the same fantasy position, not only drafted prospects; FB is grouped with RB; ties share competition rank.",
        "windowPolicy": "First three/five NFL seasons mean draft year through draft year +2/+4. Complete means the calendar window is observable through the configured cutoff. Evaluable additionally requires a GSIS ID; resolved prospects with no stat rows in a complete window receive zero production and a miss, while prospects without a GSIS ID remain blank/unresolved.",
        "seasonPolicy": "Regular season only; seasons before draft year excluded; observation cutoff explicit.",
        "missingnessPolicy": "No matching row is not asserted to be a verified zero-stat NFL career.",
        "limitations": [
            "Selected stats_player files do not contain games_started; starts are not inferred.",
            "A missing stats row does not prove a player never appeared in the NFL.",
            "Regular-season outcomes only; postseason excluded.",
            "Fantasy scoring follows nflverse fields, not customized league scoring.",
        ],
        "outputs": ["prospect_nfl_season_outcomes.csv", "prospect_nfl_career_outcomes.csv"],
    }
    (output_dir / "prospect_nfl_outcome_audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    return audit


def main() -> int:
    root = Path(__file__).resolve().parents[1] / "private-data"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=root / "features" / "prospect_index.csv")
    parser.add_argument("--stats-dir", type=Path, default=root / "nflverse")
    parser.add_argument("--output-dir", type=Path, default=root / "features")
    parser.add_argument("--through-year", type=int, default=2025)
    args = parser.parse_args()
    paths = sorted(args.stats_dir.glob("stats_player_reg_*.csv"))
    if not paths:
        raise FileNotFoundError(f"No stats_player_reg_*.csv files found in {args.stats_dir}")
    print(json.dumps(build(args.index, paths, args.output_dir, args.through_year), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
