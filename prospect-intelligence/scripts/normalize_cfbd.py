#!/usr/bin/env python3
"""Normalize local CFBD snapshots into player-season and player-team CSVs.

Raw snapshots remain private and git-ignored. The API request season in each
filename is authoritative; roster.year is preserved only as class_year_raw.
Counting stats are summed across team stints. Rates/averages are deliberately
not summed or synthesized. Missing metrics remain blank, not zero.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

METRICS = {
    ("passing", "ATT"): "passing_attempts",
    ("passing", "COMPLETIONS"): "passing_completions",
    ("passing", "YDS"): "passing_yards",
    ("passing", "TD"): "passing_touchdowns",
    ("passing", "INT"): "passing_interceptions",
    ("rushing", "CAR"): "rushing_attempts",
    ("rushing", "YDS"): "rushing_yards",
    ("rushing", "TD"): "rushing_touchdowns",
    ("receiving", "REC"): "receptions",
    ("receiving", "YDS"): "receiving_yards",
    ("receiving", "TD"): "receiving_touchdowns",
    ("fumbles", "FUM"): "fumbles",
    ("fumbles", "LOST"): "fumbles_lost",
    ("fumbles", "REC"): "fumbles_recovered",
}
METRIC_NAMES = list(dict.fromkeys(METRICS.values()))
TEAM_STINT_FIELDS = [
    "player_id", "season", "team", "player_name", "position",
    "has_roster_record", "has_stats_record", "has_usage_record",
]


def player_id(value: Any) -> str | None:
    if value is None or str(value).strip() == "":
        return None
    return str(value).strip()


def read_json(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON array: {path}")
    return [row for row in data if isinstance(row, dict)]


def number(value: Any) -> float | int | None:
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return int(parsed) if parsed.is_integer() else parsed


def add_name(target: dict[str, Any], value: Any) -> None:
    if value and not target.get("player_name"):
        target["player_name"] = str(value).strip()


def add_team_stint(stints: dict, pid: str, season: int, team: Any,
                   source: str, name: Any = None, position: Any = None) -> None:
    if not team:
        return
    key = (pid, season, str(team).strip())
    row = stints.setdefault(key, {
        "player_id": pid, "season": season, "team": str(team).strip(),
        "player_name": "", "position": "",
        "has_roster_record": False, "has_stats_record": False,
        "has_usage_record": False,
    })
    row[f"has_{source}_record"] = True
    if name and not row["player_name"]:
        row["player_name"] = str(name).strip()
    if position and not row["position"]:
        row["position"] = str(position).strip().upper()


def normalize(input_dir: Path, output_dir: Path, start: int, end: int) -> tuple[int, int]:
    players: dict[tuple[str, int], dict[str, Any]] = {}
    stints: dict[tuple[str, int, str], dict[str, Any]] = {}
    source_record_counts_by_season: dict[str, dict[str, int]] = {}

    def get_player(pid: str, season: int) -> dict[str, Any]:
        key = (pid, season)
        return players.setdefault(key, {
            "player_id": pid, "season": season, "player_name": "",
            "position": "", "teams": set(), "class_year_values": set(),
            "height_inches": None, "weight_lbs": None,
            "has_stats_data": False, "has_usage_data": False,
            "has_roster_data": False,
            **{metric: None for metric in METRIC_NAMES},
            **{f"has_{category}_stats": False for category in
               ("passing", "rushing", "receiving", "fumbles")},
        })

    for season in range(start, end + 1):
        source_paths = [input_dir / f"player_season_stats_{season}.json", input_dir / f"player_usage_{season}.json", input_dir / f"rosters_{season}.json"]
        missing = [str(path) for path in source_paths if not path.is_file()]
        if missing:
            raise FileNotFoundError(f"Missing required CFBD snapshot(s) for {season}: {missing}")
        stats_rows = read_json(source_paths[0])
        usage_rows = read_json(source_paths[1])
        roster_rows = read_json(source_paths[2])
        source_record_counts_by_season[str(season)] = {
            "player_season_stats": len(stats_rows),
            "player_usage": len(usage_rows),
            "rosters": len(roster_rows),
        }

        for row in stats_rows:
            pid = player_id(row.get("playerId"))
            if not pid:
                continue
            item = get_player(pid, season)
            item["has_stats_data"] = True
            add_name(item, row.get("player"))
            if row.get("position") and not item["position"]:
                item["position"] = str(row["position"]).strip().upper()
            team = row.get("team")
            if team:
                item["teams"].add(str(team).strip())
                add_team_stint(stints, pid, season, team, "stats",
                               row.get("player"), row.get("position"))
            category = str(row.get("category") or "").strip().lower()
            stat_type = re.sub(r"\s+", " ", str(row.get("statType") or "").strip().upper())
            metric = METRICS.get((category, stat_type))
            if metric:
                value = number(row.get("stat"))
                if value is not None:
                    item[metric] = (item[metric] or 0) + value
                    item[f"has_{category}_stats"] = True

        for row in roster_rows:
            pid = player_id(row.get("id"))
            if not pid:
                continue
            item = get_player(pid, season)
            item["has_roster_data"] = True
            add_name(item, " ".join(filter(None, [row.get("firstName"), row.get("lastName")])))
            if row.get("position") and not item["position"]:
                item["position"] = str(row["position"]).strip().upper()
            if row.get("height") is not None and item["height_inches"] is None:
                item["height_inches"] = number(row.get("height"))
            if row.get("weight") is not None and item["weight_lbs"] is None:
                item["weight_lbs"] = number(row.get("weight"))
            class_year = row.get("year")
            if class_year is not None:
                item["class_year_values"].add(str(class_year))
            team = row.get("team")
            if team:
                item["teams"].add(str(team).strip())
                add_team_stint(stints, pid, season, team, "roster",
                               item["player_name"], row.get("position"))

        for row in usage_rows:
            pid = player_id(row.get("id"))
            if not pid:
                continue
            item = get_player(pid, season)
            item["has_usage_data"] = True
            add_name(item, row.get("name"))
            if row.get("position") and not item["position"]:
                item["position"] = str(row["position"]).strip().upper()
            team = row.get("team")
            if team:
                item["teams"].add(str(team).strip())
                add_team_stint(stints, pid, season, team, "usage",
                               row.get("name"), row.get("position"))
            usage = row.get("usage")
            if isinstance(usage, dict):
                for key, value in usage.items():
                    numeric = number(value)
                    if numeric is not None:
                        item[f"usage_{key}"] = numeric

    output_dir.mkdir(parents=True, exist_ok=True)
    feature_fields = [
        "player_id", "season", "player_name", "position", "teams",
        "class_year_values", "height_inches", "weight_lbs",
        "has_stats_data", "has_passing_stats", "has_rushing_stats",
        "has_receiving_stats", "has_fumbles_stats", "has_usage_data",
        "has_roster_data", *METRIC_NAMES,
    ]
    usage_fields = sorted({key for row in players.values() for key in row
                           if key.startswith("usage_")})
    feature_fields.extend(usage_fields)
    feature_path = output_dir / "player_season_features.csv"
    with feature_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=feature_fields, extrasaction="ignore")
        writer.writeheader()
        for key in sorted(players, key=lambda x: (x[1], x[0])):
            row = dict(players[key])
            row["teams"] = "|".join(sorted(row["teams"]))
            row["class_year_values"] = "|".join(sorted(row["class_year_values"]))
            writer.writerow(row)

    stint_path = output_dir / "player_team_stints.csv"
    with stint_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=TEAM_STINT_FIELDS)
        writer.writeheader()
        for key in sorted(stints, key=lambda x: (x[1], x[0], x[2])):
            writer.writerow(stints[key])

    manifest = {
        "source": "local CFBD snapshots",
        "seasonRange": [start, end],
        "playerSeasonRows": len(players),
        "playerTeamStintRows": len(stints),
        "sourceRecordCountsBySeason": source_record_counts_by_season,
        "outputs": [feature_path.name, stint_path.name],
        "rules": [
            "Season comes from the snapshot filename/API request, not roster.year.",
            "Roster year values are retained as class_year_values without interpretation.",
            "Counting statistics are summed across player-team records.",
            "Rate/average statistics are not summed or synthesized.",
            "Missing metric values remain blank; they are not converted to zero.",
            "Raw source snapshots remain separate and unchanged.",
        ],
    }
    (output_dir / "normalization_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return len(players), len(stints)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    default_input = Path(__file__).resolve().parents[1] / "private-data" / "cfbd"
    default_output = Path(__file__).resolve().parents[1] / "private-data" / "normalized"
    parser.add_argument("--input-dir", type=Path, default=default_input)
    parser.add_argument("--output-dir", type=Path, default=default_output)
    parser.add_argument("--start-season", type=int, default=2011)
    parser.add_argument("--end-season", type=int, default=2025)
    args = parser.parse_args()
    if args.end_season < args.start_season:
        parser.error("--end-season must be >= --start-season")
    player_rows, stint_rows = normalize(
        args.input_dir, args.output_dir, args.start_season, args.end_season)
    print(f"Created {player_rows:,} player-season rows and {stint_rows:,} player-team stints.")
    print(f"Outputs: {args.output_dir}")
    print("Review normalization_manifest.json; blank metrics are not assumed to be zero.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
