#!/usr/bin/env python3
"""Audit college prospect feature quality, missingness, and temporal safety.

Reads only local/private feature CSVs. Produces JSON summary and a long-form
position/feature coverage CSV. This is a diagnostic audit, not an identity
verification process or a model-training approval.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

POSITIONS = ("QB", "RB", "WR", "TE")
COUNTING_METRICS = (
    "passing_attempts", "passing_completions", "passing_yards",
    "passing_touchdowns", "passing_interceptions", "rushing_attempts",
    "rushing_yards", "rushing_touchdowns", "receptions", "receiving_yards",
    "receiving_touchdowns", "fumbles", "fumbles_lost", "fumbles_recovered",
)
USAGE_METRICS = (
    "usage_firstDown", "usage_overall", "usage_pass", "usage_passingDowns",
    "usage_rush", "usage_secondDown", "usage_standardDowns", "usage_thirdDown",
)
CORE_METRICS = {
    "QB": ("passing_attempts", "passing_yards", "passing_touchdowns",
           "passing_interceptions", "rushing_attempts", "rushing_yards",
           "rushing_touchdowns"),
    "RB": ("rushing_attempts", "rushing_yards", "rushing_touchdowns",
           "receptions", "receiving_yards", "receiving_touchdowns"),
    "WR": ("receptions", "receiving_yards", "receiving_touchdowns",
           "rushing_attempts", "rushing_yards", "rushing_touchdowns"),
    "TE": ("receptions", "receiving_yards", "receiving_touchdowns",
           "rushing_attempts", "rushing_yards", "rushing_touchdowns"),
}
RATE_FIELDS = (
    "career_passing_completion_pct", "career_passing_yards_per_attempt",
    "career_passing_td_rate", "career_passing_interception_rate",
    "career_rushing_yards_per_attempt", "career_receiving_yards_per_reception",
)
COMBINE_FIELDS = (
    "combine_height_inches", "combine_weight_lbs", "combine_forty",
    "combine_bench", "combine_vertical", "combine_broad_jump",
    "combine_cone", "combine_shuttle",
)
BOOL_TRUE = {"1", "true", "yes", "y"}


def read_csv(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Required input is missing: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader), list(reader.fieldnames or [])


def present(value: Any) -> bool:
    return value is not None and str(value).strip() != ""


def numeric(value: Any) -> float | None:
    if not present(value):
        return None
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def is_true(value: Any) -> bool:
    return str(value or "").strip().lower() in BOOL_TRUE


def coverage(rows: list[dict[str, str]], field: str) -> dict[str, Any]:
    values = [row.get(field, "") for row in rows]
    populated = sum(present(value) for value in values)
    zeros = sum(numeric(value) == 0 for value in values if present(value))
    invalid_numeric = sum(
        present(value) and numeric(value) is None for value in values
    )
    return {
        "rows": len(rows),
        "populated": populated,
        "missing": len(rows) - populated,
        "coverage_pct": round(populated / len(rows) * 100, 2) if rows else None,
        "observed_zero": zeros,
        "non_numeric_populated": invalid_numeric,
    }


def build(index_path: Path, seasons_path: Path, career_path: Path,
          outcomes_path: Path, output_dir: Path) -> dict[str, Any]:
    index, index_fields = read_csv(index_path)
    seasons, season_fields = read_csv(seasons_path)
    career, career_fields = read_csv(career_path)
    outcomes, outcome_fields = read_csv(outcomes_path)

    errors: list[str] = []
    warnings: list[str] = []
    keys = [row.get("draft_key", "").strip() for row in index]
    if any(not key for key in keys):
        errors.append("Prospect index contains blank draft_key values.")
    if len(keys) != len(set(keys)):
        errors.append("Prospect index contains duplicate draft_key values.")
    index_by_key = {row.get("draft_key", "").strip(): row for row in index}
    career_by_key = {row.get("draft_key", "").strip(): row for row in career}
    if set(index_by_key) != set(career_by_key):
        errors.append("Career feature prospect keys do not exactly match prospect index.")
    if len(career) != len(career_by_key):
        errors.append("Career feature dataset contains duplicate draft_key values.")

    season_pairs: set[tuple[str, int]] = set()
    season_rows_by_key: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in seasons:
        key = row.get("draft_key", "").strip()
        prospect = index_by_key.get(key)
        if prospect is None:
            errors.append(f"Season row references unknown draft_key: {key}")
            continue
        try:
            season = int(row.get("season", ""))
            draft_year = int(prospect.get("draft_year", ""))
        except (TypeError, ValueError):
            errors.append(f"Invalid season/draft year for {key}.")
            continue
        if season >= draft_year:
            errors.append(f"Post-draft college season found: {key} {season} (draft {draft_year}).")
        if season < max(2011, draft_year - 4):
            errors.append(f"College season outside configured four-year window: {key} {season}.")
        pair = (key, season)
        if pair in season_pairs:
            errors.append(f"Duplicate prospect-season row: {key} {season}.")
        season_pairs.add(pair)
        season_rows_by_key[key].append(row)

    # Reconcile season provenance flags and inferred-zero semantics.
    inferred_zero_rows = 0
    inferred_zero_violations = 0
    for row in seasons:
        inferred = is_true(row.get("rushing_stats_inferred_zero"))
        if inferred:
            inferred_zero_rows += 1
            valid_context = (
                row.get("fantasy_position", "").upper() in {"WR", "TE"}
                and is_true(row.get("has_stats_data"))
                and not is_true(row.get("has_rushing_stats"))
            )
            all_zero = all(numeric(row.get(field)) == 0 for field in (
                "rushing_attempts", "rushing_yards", "rushing_touchdowns"
            ))
            if not valid_context or not all_zero:
                inferred_zero_violations += 1
        if is_true(row.get("has_stats_data")) is False and any(
            present(row.get(field)) for field in COUNTING_METRICS
        ):
            # Inferred WR/TE rushing zeros are the sole documented exception.
            non_inferred_values = [
                field for field in COUNTING_METRICS
                if present(row.get(field))
                and not (is_true(row.get("rushing_stats_inferred_zero"))
                         and field in {"rushing_attempts", "rushing_yards", "rushing_touchdowns"})
            ]
            if non_inferred_values:
                inferred_zero_violations += 1
    if inferred_zero_violations:
        errors.append(f"Found {inferred_zero_violations} inconsistent stats/inferred-zero season rows.")

    position_counts = Counter(row.get("fantasy_position", "").upper() for row in index)
    if set(position_counts) - set(POSITIONS):
        errors.append(f"Unexpected fantasy positions: {sorted(set(position_counts) - set(POSITIONS))}")

    coverage_rows: list[dict[str, Any]] = []
    feature_groups: dict[str, tuple[str, ...]] = {
        "career_counting": tuple(f"career_{field}" for field in COUNTING_METRICS),
        "career_rates": RATE_FIELDS,
        "usage_average": tuple(f"usage_avg_{field}" for field in USAGE_METRICS),
        "combine": COMBINE_FIELDS,
    }
    for position in POSITIONS:
        group = [row for row in career if row.get("fantasy_position", "").upper() == position]
        for group_name, fields in feature_groups.items():
            for field in fields:
                stats = coverage(group, field)
                coverage_rows.append({
                    "fantasy_position": position,
                    "feature_group": group_name,
                    "feature": field,
                    **stats,
                })

    core_availability: dict[str, Any] = {}
    for position in POSITIONS:
        group = [row for row in career if row.get("fantasy_position", "").upper() == position]
        counts = Counter(str(row.get("position_core_metrics_available", "")) for row in group)
        core_availability[position] = {
            "prospects": len(group),
            "required_core_metrics": len(CORE_METRICS[position]),
            "availability_distribution": dict(sorted(counts.items())),
            "all_core_metrics_available": sum(
                numeric(row.get("position_core_metrics_available")) == len(CORE_METRICS[position])
                for row in group
            ),
            "at_least_half_core_metrics_available": sum(
                (numeric(row.get("position_core_metrics_available")) or 0)
                >= (len(CORE_METRICS[position]) / 2)
                for row in group
            ),
        }

    draft_year_counts = Counter(str(row.get("draft_year", "")) for row in index)
    linkage_counts = Counter(row.get("cfbd_feature_link_status", "blank") or "blank" for row in index)
    season_counts_by_position = Counter(row.get("fantasy_position", "").upper() for row in seasons)
    season_stats_by_position = Counter(
        row.get("fantasy_position", "").upper()
        for row in seasons if is_true(row.get("has_stats_data"))
    )
    no_stats_with_roster = sum(
        not is_true(row.get("has_stats_data")) and is_true(row.get("has_roster_data"))
        for row in seasons
    )

    # Outcomes are labels and must remain physically separate from the feature table.
    label_columns = [
        field for field in outcome_fields
        if field.startswith("nfl_") and field not in {"nfl_gsis_id", "nfl_pfr_id"}
    ]
    leaked_label_columns = sorted(set(label_columns) & set(career_fields))
    if leaked_label_columns:
        errors.append(f"NFL outcome label columns appear in career features: {leaked_label_columns}")
    if any(field.startswith("nfl_") for field in season_fields):
        errors.append("NFL outcome-style columns appear in college season features.")

    # The draft index must have a draft year for every prospect; outcomes must
    # correspond to the same prospect population, but their label values remain separate.
    outcome_keys = [row.get("draft_key", "").strip() for row in outcomes]
    if len(outcome_keys) != len(set(outcome_keys)):
        errors.append("NFL career outcome dataset contains duplicate draft_key values.")
    if set(outcome_keys) != set(keys):
        warnings.append("NFL career outcome prospect population differs from prospect index; inspect label eligibility/unresolved players.")

    # Identity is a gating issue, not a numeric missingness issue.
    unverified_link_count = sum(
        bool(season_rows_by_key.get(key))
        and not present(index_by_key[key].get("cfbd_verified_player_id"))
        for key in index_by_key
    )
    if unverified_link_count:
        warnings.append(
            f"{unverified_link_count} prospects have college feature rows without a verified CFBD identity; do not treat their metrics as confirmed player history."
        )

    # Report season coverage by draft year to identify source-era comparability risks.
    season_rows_by_draft_year = Counter(str(row.get("draft_year", "")) for row in seasons)
    stats_rows_by_draft_year = Counter(
        str(row.get("draft_year", "")) for row in seasons if is_true(row.get("has_stats_data"))
    )
    usage_rows_by_draft_year = Counter(
        str(row.get("draft_year", "")) for row in seasons if is_true(row.get("has_usage_data"))
    )
    draft_year_coverage = {}
    for year in sorted(draft_year_counts, key=lambda value: int(value) if value.isdigit() else 9999):
        draft_year_coverage[year] = {
            "prospects": draft_year_counts[year],
            "college_season_rows": season_rows_by_draft_year[year],
            "stats_season_rows": stats_rows_by_draft_year[year],
            "usage_season_rows": usage_rows_by_draft_year[year],
        }

    summary = {
        "prospects": len(index),
        "career_feature_rows": len(career),
        "college_season_rows": len(seasons),
        "nfl_career_outcome_rows": len(outcomes),
        "prospects_by_position": dict(sorted(position_counts.items())),
        "season_rows_by_position": dict(sorted(season_counts_by_position.items())),
        "stats_season_rows_by_position": dict(sorted(season_stats_by_position.items())),
        "prospects_by_draft_year": dict(sorted(draft_year_counts.items())),
        "draft_year_college_coverage": draft_year_coverage,
        "cfbd_feature_link_statuses": dict(sorted(linkage_counts.items())),
        "prospects_with_unverified_college_feature_rows": unverified_link_count,
        "season_rows_without_stats_but_with_roster": no_stats_with_roster,
        "inferred_rushing_zero_season_rows": inferred_zero_rows,
        "inferred_rushing_zero_violations": inferred_zero_violations,
        "core_metric_availability_by_position": core_availability,
        "coverage_by_position": coverage_rows,
        "temporal_safety": {
            "post_draft_college_season_rows": sum(
                "Post-draft college season found" in error for error in errors
            ),
            "outcome_labels_present_in_career_features": leaked_label_columns,
            "college_season_window": "draft_year - 4 through draft_year - 1",
            "nfl_outcomes_kept_in_separate_label_table": not bool(leaked_label_columns),
            "warning": "College identity is unverified; NFL labels are for evaluation only and must never be included as model inputs.",
        },
        "errors": errors,
        "warnings": warnings,
        "status": "FAIL" if errors else "PASS_WITH_WARNINGS" if warnings else "PASS",
        "interpretation": [
            "Blank values mean unavailable or unobserved data, not zero production.",
            "Only explicitly inferred WR/TE rushing zeros are treated as zeros, with provenance retained.",
            "Feature coverage is descriptive; sparse fields should be excluded or handled deliberately rather than imputed blindly.",
            "CFBD candidate links remain unverified and require identity review before model training.",
            "Draft-year cohort coverage differences may reflect source availability and should be considered in temporal validation.",
        ],
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "prospect_feature_quality_audit.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    coverage_path = output_dir / "prospect_feature_coverage_by_position.csv"
    with coverage_path.open("w", encoding="utf-8", newline="") as handle:
        fields = ["fantasy_position", "feature_group", "feature", "rows",
                  "populated", "missing", "coverage_pct", "observed_zero",
                  "non_numeric_populated"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(coverage_rows)
    return summary


def main() -> int:
    root = Path(__file__).resolve().parents[1] / "private-data" / "features"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, default=root / "prospect_index.csv")
    parser.add_argument("--seasons", type=Path, default=root / "prospect_season_features.csv")
    parser.add_argument("--career", type=Path, default=root / "prospect_career_features.csv")
    parser.add_argument("--outcomes", type=Path, default=root / "prospect_nfl_career_outcomes.csv")
    parser.add_argument("--output-dir", type=Path, default=root)
    args = parser.parse_args()
    result = build(args.index, args.seasons, args.career, args.outcomes, args.output_dir)
    print(json.dumps({key: value for key, value in result.items()
                      if key not in {"coverage_by_position"}}, indent=2))
    print(f"Coverage detail: {args.output_dir / 'prospect_feature_coverage_by_position.csv'}")
    return 1 if result["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
