#!/usr/bin/env python3
"""Build private, auditable college feature datasets for offensive NFL prospects.

The crosswalk's CFBD identity pointer and any explicitly audited multi-ID
overrides are used to attach college seasons. Preferred candidates are never
implicit join keys. Every attached CFBD identity remains review-only.
Raw and normalized player-level data stay local and git-ignored.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

FANTASY_POSITIONS = {"QB", "RB", "WR", "TE"}
COLLEGE_METRICS = [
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
AVAILABILITY_FIELDS = [
    "has_stats_data", "has_passing_stats", "has_rushing_stats",
    "has_receiving_stats", "has_fumbles_stats", "has_usage_data",
    "has_roster_data",
]
COMBINE_SOURCE_FIELDS = [
    "forty", "bench", "vertical", "broad_jump", "cone", "shuttle",
]
PROSPECT_FIELDS = [
    "draft_key", "player_name", "position", "fantasy_position", "draft_year",
    "draft_round", "overall_pick", "draft_team", "college", "nfl_gsis_id",
    "nfl_pfr_id", "nflverse_cfb_slug", "cfbd_player_id",
    "cfbd_linked_player_ids", "cfbd_identity_override_status", "cfbd_match_status",
    "cfbd_match_method", "cfbd_candidate_count",
    "cfbd_preferred_candidate_id", "cfbd_preferred_candidate_status",
    "cfbd_preferred_candidate_reason", "cfbd_verified_player_id",
    "cfbd_feature_link_status", "combine_record_count", "combine_match_status",
    "combine_feature_status", "combine_height_inches", "combine_weight_lbs",
    *[f"combine_{field}" for field in COMBINE_SOURCE_FIELDS],
]
SEASON_FIELDS = [
    "draft_key", "player_name", "fantasy_position", "draft_year",
    "draft_round", "overall_pick", "college", "cfbd_player_id",
    "cfbd_linked_player_ids", "cfbd_source_player_id",
    "cfbd_identity_override_status", "cfbd_match_status", "cfbd_match_method",
    "cfbd_preferred_candidate_id", "cfbd_preferred_candidate_status",
    "cfbd_linkage_disclaimer", "season", "college_player_name",
    "college_position", "college_teams", "class_year_values",
    "height_inches", "weight_lbs", *AVAILABILITY_FIELDS,
    "rushing_stats_inferred_zero", *COLLEGE_METRICS, *USAGE_METRICS,
    "passing_completion_pct", "passing_yards_per_attempt",
    "passing_td_rate", "passing_interception_rate",
    "rushing_yards_per_attempt", "receiving_yards_per_reception",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Required local input is missing: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def numeric(value: Any) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def clean_number(value: float | None) -> str:
    if value is None:
        return ""
    return str(int(value)) if value.is_integer() else str(value)


def safe_ratio(numerator: Any, denominator: Any, scale: float = 1.0) -> str:
    top, bottom = numeric(numerator), numeric(denominator)
    if top is None or bottom is None or bottom == 0:
        return ""
    return clean_number(top / bottom * scale)


def height_to_inches(value: Any) -> str:
    """Convert combine height strings such as 6-4 to inches."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    if "-" not in raw:
        return clean_number(numeric(raw))
    try:
        feet, inches = raw.split("-", 1)
        return str(int(feet) * 12 + int(inches))
    except (TypeError, ValueError):
        return ""


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build(
    data_dir: Path,
    normalized_dir: Path,
    identity_dir: Path,
    output_dir: Path,
    start_year: int = 2015,
    end_year: int = 2025,
) -> dict[str, Any]:
    if end_year < start_year:
        raise ValueError("end_year must be greater than or equal to start_year")

    master = read_csv(identity_dir / "player_identity_master.csv")
    college_rows = read_csv(normalized_dir / "player_season_features.csv")
    combine_rows = read_csv(data_dir / "combine.csv")

    prospects = [
        row for row in master
        if row.get("fantasy_position", "").strip().upper() in FANTASY_POSITIONS
        and row.get("draft_year", "").isdigit()
        and start_year <= int(row["draft_year"]) <= end_year
    ]

    combine_by_pfr: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in combine_rows:
        key = (row.get("pfr_id") or "").strip().lower()
        if key:
            combine_by_pfr[key].append(row)

    prospect_index: list[dict[str, Any]] = []
    season_output: list[dict[str, Any]] = []
    college_by_id_season = defaultdict(list)
    for source_row in college_rows:
        source_id = (source_row.get("player_id") or "").strip()
        source_season = (source_row.get("season") or "").strip()
        if source_id and source_season.isdigit():
            college_by_id_season[(source_id, source_season)].append(source_row)
    linked_prospect_count = 0
    unlinked_statuses = Counter()
    combine_statuses = Counter()
    season_rows_by_position = Counter()
    season_rows_by_draft_year = Counter()

    for prospect in prospects:
        draft_year = int(prospect["draft_year"])
        pfr_id = (prospect.get("nfl_pfr_id") or "").strip().lower()
        combine_candidates = combine_by_pfr.get(pfr_id, []) if pfr_id else []
        exact_combine = [
            row for row in combine_candidates
            if row.get("season", "").isdigit()
            and int(row["season"]) == draft_year
        ]

        if len(exact_combine) == 1:
            combine = exact_combine[0]
            combine_status = "matched_unique_draft_year_record"
        elif len(exact_combine) > 1:
            combine = {}
            combine_status = "ambiguous_multiple_draft_year_records"
        elif combine_candidates:
            combine = {}
            combine_status = "no_draft_year_match"
        else:
            combine = {}
            combine_status = "no_combine_match"
        combine_statuses[combine_status] += 1

        cfbd_id = (prospect.get("cfbd_player_id") or "").strip()
        linked_cfbd_ids = [
            value.strip()
            for value in (prospect.get("cfbd_linked_player_ids") or cfbd_id).split("|")
            if value.strip()
        ]
        if cfbd_id and cfbd_id not in linked_cfbd_ids:
            linked_cfbd_ids.insert(0, cfbd_id)
        feature_link_status = (
            "candidate_linked_requires_review" if cfbd_id
            else "no_unique_school_candidate_not_linked"
        )
        if not cfbd_id:
            unlinked_statuses[prospect.get("cfbd_match_status", "unknown")] += 1
        else:
            linked_prospect_count += 1

        index_row = {
            **{field: prospect.get(field, "") for field in PROSPECT_FIELDS},
            "cfbd_feature_link_status": feature_link_status,
            "combine_feature_status": combine_status,
            "combine_height_inches": height_to_inches(combine.get("ht", "")),
            "combine_weight_lbs": clean_number(numeric(combine.get("wt", ""))),
        }
        for field in COMBINE_SOURCE_FIELDS:
            index_row[f"combine_{field}"] = clean_number(numeric(combine.get(field, "")))
        prospect_index.append(index_row)

        # The preferred-candidate field is intentionally NOT a join key.
        # Only cfbd_player_id (the unique name/school candidate pointer) is used.
        if not cfbd_id:
            continue

        duplicate_source_seasons_resolved = 0
        for season in range(max(2011, draft_year - 4), draft_year):
            candidates = []
            for source_rank, source_id in enumerate(linked_cfbd_ids):
                candidates.extend(
                    (source_rank, source_id, source_row)
                    for source_row in college_by_id_season.get((source_id, str(season)), [])
                )
            if not candidates:
                continue
            candidates.sort(
                key=lambda item: (
                    str(item[2].get("has_stats_data", "")).lower() == "true",
                    str(item[2].get("has_usage_data", "")).lower() == "true",
                    str(item[2].get("has_roster_data", "")).lower() == "true",
                    -item[0],
                ),
                reverse=True,
            )
            _, selected_source_id, college = candidates[0]
            if len(candidates) > 1:
                duplicate_source_seasons_resolved += 1
            row: dict[str, Any] = {
                "draft_key": prospect.get("draft_key", ""),
                "player_name": prospect.get("player_name", ""),
                "fantasy_position": prospect.get("fantasy_position", ""),
                "draft_year": draft_year,
                "draft_round": prospect.get("draft_round", ""),
                "overall_pick": prospect.get("overall_pick", ""),
                "college": prospect.get("college", ""),
                "cfbd_player_id": cfbd_id,
                "cfbd_linked_player_ids": "|".join(linked_cfbd_ids),
                "cfbd_source_player_id": selected_source_id,
                "cfbd_identity_override_status": prospect.get("cfbd_identity_override_status", ""),
                "cfbd_match_status": prospect.get("cfbd_match_status", ""),
                "cfbd_match_method": prospect.get("cfbd_match_method", ""),
                "cfbd_preferred_candidate_id": prospect.get("cfbd_preferred_candidate_id", ""),
                "cfbd_preferred_candidate_status": prospect.get("cfbd_preferred_candidate_status", ""),
                "cfbd_linkage_disclaimer": (
                    "Unverified name/school candidate; college features require identity review."
                ),
                "season": season,
                "college_player_name": college.get("player_name", ""),
                "college_position": college.get("position", ""),
                "college_teams": college.get("teams", ""),
                "class_year_values": college.get("class_year_values", ""),
                "height_inches": college.get("height_inches", ""),
                "weight_lbs": college.get("weight_lbs", ""),
            }
            for field in AVAILABILITY_FIELDS + COLLEGE_METRICS + USAGE_METRICS:
                row[field] = college.get(field, "")

            # CFBD emits no rushing category record when a player-season has
            # no recorded rushing production. For WR/TE seasons with other
            # statistical records, represent that absence as inferred zeros;
            # retain the source availability flag and an explicit indicator.
            inferred_rushing_zero = (
                str(prospect.get("fantasy_position", "")).upper() in {"WR", "TE"}
                and str(college.get("has_stats_data", "")).lower() == "true"
                and str(college.get("has_rushing_stats", "")).lower() == "false"
            )
            row["rushing_stats_inferred_zero"] = str(inferred_rushing_zero).lower()
            if inferred_rushing_zero:
                for field in ("rushing_attempts", "rushing_yards", "rushing_touchdowns"):
                    if numeric(row.get(field)) is None:
                        row[field] = "0"

            row["passing_completion_pct"] = safe_ratio(
                college.get("passing_completions"), college.get("passing_attempts"), 100
            )
            row["passing_yards_per_attempt"] = safe_ratio(
                college.get("passing_yards"), college.get("passing_attempts")
            )
            row["passing_td_rate"] = safe_ratio(
                college.get("passing_touchdowns"), college.get("passing_attempts"), 100
            )
            row["passing_interception_rate"] = safe_ratio(
                college.get("passing_interceptions"), college.get("passing_attempts"), 100
            )
            row["rushing_yards_per_attempt"] = safe_ratio(
                college.get("rushing_yards"), college.get("rushing_attempts")
            )
            row["receiving_yards_per_reception"] = safe_ratio(
                college.get("receiving_yards"), college.get("receptions")
            )
            season_output.append(row)
            season_rows_by_position[prospect.get("fantasy_position", "")] += 1
            season_rows_by_draft_year[str(draft_year)] += 1

    prospect_index.sort(key=lambda r: (
        int(r["draft_year"]), int(r["overall_pick"] or 9999), r["player_name"]
    ))
    season_output.sort(key=lambda r: (
        int(r["draft_year"]), int(r["overall_pick"] or 9999),
        int(r["season"]), r["player_name"]
    ))

    write_csv(output_dir / "prospect_index.csv", prospect_index, PROSPECT_FIELDS)
    write_csv(
        output_dir / "prospect_season_features.csv", season_output, SEASON_FIELDS
    )

    audit = {
        "draftClassRange": [start_year, end_year],
        "offensiveProspects": len(prospect_index),
        "prospectsWithCfbdIdentityPointer": linked_prospect_count,
        "prospectsWithoutCfbdIdentityPointer": len(prospect_index) - linked_prospect_count,
        "prospectsWithMultiIdIdentityOverrides": sum(
            len([v for v in (p.get("cfbd_linked_player_ids") or "").split("|") if v]) > 1
            for p in prospects
        ),
        "unlinkedProspectStatuses": dict(sorted(unlinked_statuses.items())),
        "combineFeatureStatuses": dict(sorted(combine_statuses.items())),
        "prospectSeasonFeatureRows": len(season_output),
        "seasonFeatureRowsByFantasyPosition": dict(sorted(season_rows_by_position.items())),
        "seasonFeatureRowsByDraftYear": dict(sorted(season_rows_by_draft_year.items())),
        "collegeSeasonWindow": "draft_year - 4 through draft_year - 1",
        "collegeJoinPolicy": (
            "Use cfbd_linked_player_ids when present; otherwise use cfbd_player_id. "
            "For multiple source IDs, select one record per prospect-season by "
            "stats, usage, roster availability, then manifest ID priority. "
            "cfbd_preferred_candidate_id is never an implicit join key."
        ),
        "identityWarning": (
            "All CFBD links are unverified candidates. Unique name/school matching "
            "does not establish identity; review before treating college features "
            "as confirmed or using them for model training."
        ),
        "missingDataPolicy": (
            "Source values remain unchanged in normalized inputs. In prospect-season "
            "features, WR/TE rushing attempts, yards, and touchdowns are set to "
            "inferred zero only when has_stats_data is true and has_rushing_stats "
            "is false; the source flag is retained and rushing_stats_inferred_zero "
            "identifies the inference. Seasons without any stats record remain blank. "
            "Other missing categories and unavailable usage years remain blank."
        ),
        "combinePolicy": (
            "Combine features are populated only when exactly one record matches "
            "the PFR ID and draft year. Ambiguous or non-draft-year records remain blank."
        ),
        "outputs": ["prospect_index.csv", "prospect_season_features.csv"],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "feature_dataset_audit.json").write_text(
        json.dumps(audit, indent=2) + "\n", encoding="utf-8"
    )
    return audit


def main() -> int:
    root = Path(__file__).resolve().parents[1] / "private-data"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=root / "nflverse")
    parser.add_argument("--normalized-dir", type=Path, default=root / "normalized")
    parser.add_argument("--identity-dir", type=Path, default=root / "identity")
    parser.add_argument("--output-dir", type=Path, default=root / "features")
    parser.add_argument("--start-year", type=int, default=2015)
    parser.add_argument("--end-year", type=int, default=2025)
    args = parser.parse_args()
    audit = build(
        args.data_dir, args.normalized_dir, args.identity_dir, args.output_dir,
        args.start_year, args.end_year,
    )
    print(json.dumps(audit, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
