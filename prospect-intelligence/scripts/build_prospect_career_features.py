#!/usr/bin/env python3
"""Aggregate private college season rows into one auditable prospect feature row.

The output is pre-draft only. It retains every prospect in prospect_index.csv,
including prospects without a candidate-linked college season. CFBD candidate
identities remain unverified; this script does not verify or alter identities.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from typing import Any

METRICS = [
    "passing_attempts", "passing_completions", "passing_yards",
    "passing_touchdowns", "passing_interceptions", "rushing_attempts",
    "rushing_yards", "rushing_touchdowns", "receptions",
    "receiving_yards", "receiving_touchdowns", "fumbles", "fumbles_lost",
    "fumbles_recovered",
]
USAGE_METRICS = [
    "usage_firstDown", "usage_overall", "usage_pass", "usage_passingDowns",
    "usage_rush", "usage_secondDown", "usage_standardDowns", "usage_thirdDown",
]
POSITION_METRICS = {
    "QB": [
        "passing_attempts", "passing_yards", "passing_touchdowns",
        "passing_interceptions", "rushing_attempts", "rushing_yards",
        "rushing_touchdowns",
    ],
    "RB": [
        "rushing_attempts", "rushing_yards", "rushing_touchdowns",
        "receptions", "receiving_yards", "receiving_touchdowns",
    ],
    "WR": [
        "receptions", "receiving_yards", "receiving_touchdowns",
        "rushing_attempts", "rushing_yards", "rushing_touchdowns",
    ],
    "TE": [
        "receptions", "receiving_yards", "receiving_touchdowns",
        "rushing_attempts", "rushing_yards", "rushing_touchdowns",
    ],
}
RATE_FIELDS = [
    "career_passing_completion_pct", "career_passing_yards_per_attempt",
    "career_passing_td_rate", "career_passing_interception_rate",
    "career_rushing_yards_per_attempt", "career_receiving_yards_per_reception",
]
INDEX_PASSTHROUGH = [
    "draft_key", "player_name", "position", "fantasy_position", "draft_year",
    "draft_round", "overall_pick", "draft_team", "college", "nfl_gsis_id",
    "nfl_pfr_id", "nflverse_cfb_slug", "cfbd_player_id",
    "cfbd_linked_player_ids", "cfbd_identity_override_status", "cfbd_match_status",
    "cfbd_match_method", "cfbd_candidate_count", "cfbd_preferred_candidate_id",
    "cfbd_preferred_candidate_status", "cfbd_preferred_candidate_reason",
    "cfbd_verified_player_id", "cfbd_feature_link_status",
    "combine_feature_status", "combine_height_inches", "combine_weight_lbs",
    "combine_forty", "combine_bench", "combine_vertical", "combine_broad_jump",
    "combine_cone", "combine_shuttle",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Required local input is missing: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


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
    if value.is_integer():
        return str(int(value))
    return f"{value:.6f}".rstrip("0").rstrip(".")


def ratio(numerator: float | None, denominator: float | None,
          scale: float = 1.0) -> str:
    if numerator is None or denominator is None or denominator == 0:
        return ""
    return fmt(numerator / denominator * scale)


def total(rows: list[dict[str, str]], field: str) -> float | None:
    values = [number(row.get(field)) for row in rows]
    present = [value for value in values if value is not None]
    return sum(present) if present else None


def metric_latest(rows: list[dict[str, str]], field: str) -> float | None:
    for row in reversed(rows):
        value = number(row.get(field))
        if value is not None:
            return value
    return None


def build(index_path: Path, seasons_path: Path, output_dir: Path) -> dict[str, Any]:
    prospects = read_csv(index_path)
    seasons = read_csv(seasons_path)

    prospect_by_key: dict[str, dict[str, str]] = {}
    for prospect in prospects:
        key = (prospect.get("draft_key") or "").strip()
        if not key:
            raise ValueError("Prospect index contains a blank draft_key")
        if key in prospect_by_key:
            raise ValueError(f"Duplicate prospect draft_key: {key}")
        prospect_by_key[key] = prospect

    seasons_by_key: dict[str, list[dict[str, str]]] = defaultdict(list)
    seen_season_keys: set[tuple[str, int]] = set()
    for row in seasons:
        key = (row.get("draft_key") or "").strip()
        if key not in prospect_by_key:
            raise ValueError(f"Season row references unknown draft_key: {key}")
        season_value = number(row.get("season"))
        if season_value is None or not season_value.is_integer():
            raise ValueError(f"Invalid season for {key}: {row.get('season')}")
        season = int(season_value)
        pair = (key, season)
        if pair in seen_season_keys:
            raise ValueError(f"Duplicate prospect-season row: {key}, {season}")
        seen_season_keys.add(pair)
        draft_year = int(prospect_by_key[key]["draft_year"])
        if season >= draft_year or season < max(2011, draft_year - 4):
            raise ValueError(f"Season outside pre-draft window for {key}: {season}")
        seasons_by_key[key].append(row)

    output: list[dict[str, Any]] = []
    position_counts = Counter()
    linkage_counts = Counter()
    total_rows_by_position = Counter()

    for prospect in prospects:
        key = prospect["draft_key"]
        position = (prospect.get("fantasy_position") or "").upper()
        if position not in POSITION_METRICS:
            raise ValueError(f"Unsupported fantasy position for {key}: {position}")
        rows = sorted(seasons_by_key.get(key, []), key=lambda row: int(row["season"]))
        draft_year = int(prospect["draft_year"])
        final_row = rows[-1] if rows else None
        row: dict[str, Any] = {field: prospect.get(field, "") for field in INDEX_PASSTHROUGH}
        row.update({
            "college_season_count": len(rows),
            "college_stats_season_count": sum(
                str(item.get("has_stats_data", "")).lower() == "true" for item in rows
            ),
            "college_usage_season_count": sum(
                str(item.get("has_usage_data", "")).lower() == "true" for item in rows
            ),
            "rushing_stats_inferred_zero_season_count": sum(
                str(item.get("rushing_stats_inferred_zero", "")).lower() == "true"
                for item in rows
            ),
            "college_roster_season_count": sum(
                str(item.get("has_roster_data", "")).lower() == "true" for item in rows
            ),
            "first_college_season": rows[0]["season"] if rows else "",
            "last_college_season": final_row["season"] if final_row else "",
            "years_from_draft_last_college_season": (
                draft_year - int(final_row["season"]) if final_row else ""
            ),
            "college_height_inches_latest": metric_latest(rows, "height_inches") if rows else None,
            "college_weight_lbs_latest": metric_latest(rows, "weight_lbs") if rows else None,
            "cfbd_linkage_disclaimer": (
                "Unverified CFBD candidate identity; college features require independent review."
                if rows else ""
            ),
        })
        row["college_height_inches_latest"] = fmt(number(row["college_height_inches_latest"]))
        row["college_weight_lbs_latest"] = fmt(number(row["college_weight_lbs_latest"]))

        for field in METRICS:
            career_value = total(rows, field)
            row[f"career_{field}"] = fmt(career_value)
            row[f"final_{field}"] = (
                fmt(number(final_row.get(field))) if final_row else ""
            )
            row[f"{field}_seasons_populated"] = sum(
                number(item.get(field)) is not None for item in rows
            )
            candidates = [
                (int(item["season"]), number(item.get(field)))
                for item in rows if number(item.get(field)) is not None
            ]
            if candidates:
                peak_season, peak_value = max(candidates, key=lambda pair: pair[1])
                row[f"peak_{field}"] = fmt(peak_value)
                row[f"peak_{field}_season"] = str(peak_season)
            else:
                row[f"peak_{field}"] = ""
                row[f"peak_{field}_season"] = ""

            observed = [
                (int(item["season"]), number(item.get(field)))
                for item in rows if number(item.get(field)) is not None
            ]
            if len(observed) >= 2:
                previous_season, previous_value = observed[-2]
                latest_season, latest_value = observed[-1]
                row[f"latest_vs_previous_{field}_change"] = fmt(latest_value - previous_value)
                row[f"latest_vs_previous_{field}_season_gap"] = latest_season - previous_season
                row[f"latest_vs_previous_{field}_pct_change"] = (
                    ratio(latest_value - previous_value, abs(previous_value), 100)
                    if previous_value != 0 else ""
                )
            else:
                row[f"latest_vs_previous_{field}_change"] = ""
                row[f"latest_vs_previous_{field}_season_gap"] = ""
                row[f"latest_vs_previous_{field}_pct_change"] = ""

        for field in USAGE_METRICS:
            values = [number(item.get(field)) for item in rows]
            present = [value for value in values if value is not None]
            row[f"usage_avg_{field}"] = fmt(sum(present) / len(present)) if present else ""
            row[f"usage_max_{field}"] = fmt(max(present)) if present else ""
            row[f"usage_final_{field}"] = (
                fmt(number(final_row.get(field))) if final_row else ""
            )
            row[f"usage_{field}_seasons_populated"] = len(present)

        # Career rates are weighted by their underlying volume, never averaged
        # from season-level rates.
        sums = {field: total(rows, field) for field in METRICS}
        row["career_passing_completion_pct"] = ratio(
            sums["passing_completions"], sums["passing_attempts"], 100
        )
        row["career_passing_yards_per_attempt"] = ratio(
            sums["passing_yards"], sums["passing_attempts"]
        )
        row["career_passing_td_rate"] = ratio(
            sums["passing_touchdowns"], sums["passing_attempts"], 100
        )
        row["career_passing_interception_rate"] = ratio(
            sums["passing_interceptions"], sums["passing_attempts"], 100
        )
        row["career_rushing_yards_per_attempt"] = ratio(
            sums["rushing_yards"], sums["rushing_attempts"]
        )
        row["career_receiving_yards_per_reception"] = ratio(
            sums["receiving_yards"], sums["receptions"]
        )

        position_fields = POSITION_METRICS[position]
        row["position_core_metric_count"] = len(position_fields)
        row["position_core_metrics_available"] = sum(
            sums[field] is not None for field in position_fields
        )
        if position == "QB":
            total_yards = sum(
                value for value in (sums["passing_yards"], sums["rushing_yards"])
                if value is not None
            ) if any(sums[field] is not None for field in ("passing_yards", "rushing_yards")) else None
            total_tds = sum(
                value for value in (sums["passing_touchdowns"], sums["rushing_touchdowns"])
                if value is not None
            ) if any(sums[field] is not None for field in ("passing_touchdowns", "rushing_touchdowns")) else None
        else:
            total_yards = sum(
                value for value in (sums["rushing_yards"], sums["receiving_yards"])
                if value is not None
            ) if any(sums[field] is not None for field in ("rushing_yards", "receiving_yards")) else None
            total_tds = sum(
                value for value in (sums["rushing_touchdowns"], sums["receiving_touchdowns"])
                if value is not None
            ) if any(sums[field] is not None for field in ("rushing_touchdowns", "receiving_touchdowns")) else None
        row["career_position_total_yards"] = fmt(total_yards)
        row["career_position_total_touchdowns"] = fmt(total_tds)

        output.append(row)
        position_counts[position] += 1
        total_rows_by_position[position] += len(rows)
        linkage_counts[prospect.get("cfbd_feature_link_status", "unknown")] += 1

    # Explicit, deterministic schema: all expected feature columns are present
    # even when a cohort has no populated values for a particular feature.
    fields = list(INDEX_PASSTHROUGH) + [
        "college_season_count", "college_stats_season_count",
        "college_usage_season_count", "college_roster_season_count",
        "rushing_stats_inferred_zero_season_count",
        "first_college_season", "last_college_season",
        "years_from_draft_last_college_season",
        "college_height_inches_latest", "college_weight_lbs_latest",
        "cfbd_linkage_disclaimer",
    ]
    for metric in METRICS:
        fields += [
            f"career_{metric}", f"final_{metric}",
            f"{metric}_seasons_populated", f"peak_{metric}",
            f"peak_{metric}_season",
            f"latest_vs_previous_{metric}_change",
            f"latest_vs_previous_{metric}_season_gap",
            f"latest_vs_previous_{metric}_pct_change",
        ]
    for usage in USAGE_METRICS:
        fields += [
            f"usage_avg_{usage}", f"usage_max_{usage}",
            f"usage_final_{usage}", f"usage_{usage}_seasons_populated",
        ]
    fields += RATE_FIELDS + [
        "position_core_metric_count", "position_core_metrics_available",
        "career_position_total_yards", "career_position_total_touchdowns",
    ]

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "prospect_career_features.csv"
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(output)

    audit = {
        "prospects": len(output),
        "prospectsWithCollegeSeasons": sum(bool(seasons_by_key.get(p["draft_key"])) for p in prospects),
        "prospectsWithoutCollegeSeasons": sum(not seasons_by_key.get(p["draft_key"]) for p in prospects),
        "collegeSeasonRowsConsumed": len(seasons),
        "prospectsByFantasyPosition": dict(sorted(position_counts.items())),
        "collegeSeasonRowsByFantasyPosition": dict(sorted(total_rows_by_position.items())),
        "cfbdFeatureLinkStatuses": dict(sorted(linkage_counts.items())),
        "aggregationPolicies": {
            "countingStats": "Sum nonblank season values; all-blank remains blank; explicit zero is retained.",
            "inferredRushingZeros": "Inferred WR/TE rushing-zero seasons flow into career totals as numeric zeros; their season count is retained separately for provenance.",
            "peakStats": "Maximum observed single-season value; ties resolve to the earliest season.",
            "finalStats": "Value from the latest available college season row; missing stays blank.",
            "development": "Latest two nonblank observations; season gap is recorded and percent change is blank when prior value is zero.",
            "usage": "Average and maximum across nonblank season values; never summed.",
            "careerRates": "Recomputed from aggregate numerators and denominators, not averages of season rates.",
            "identity": "CFBD candidate linkage remains unverified; no identity joins or corrections are performed.",
            "leakage": "Only pre-draft college seasons from the season-level input are accepted.",
        },
        "output": output_path.name,
    }
    (output_dir / "prospect_career_feature_audit.json").write_text(
        json.dumps(audit, indent=2) + "\n", encoding="utf-8"
    )
    return audit


def main() -> int:
    root = Path(__file__).resolve().parents[1] / "private-data" / "features"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=root / "prospect_index.csv")
    parser.add_argument("--seasons", type=Path, default=root / "prospect_season_features.csv")
    parser.add_argument("--output-dir", type=Path, default=root)
    args = parser.parse_args()
    print(json.dumps(build(args.index, args.seasons, args.output_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
