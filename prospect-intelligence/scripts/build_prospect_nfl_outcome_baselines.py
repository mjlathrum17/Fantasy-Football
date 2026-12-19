#!/usr/bin/env python3
"""Build chronological position/round baseline rates for NFL prospect outcomes.

The output is a local/private descriptive benchmark. It is not a trained model.
Only complete, evaluable outcome labels are included.
"""
from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

THRESHOLDS = {
    "QB": (12, 24),
    "RB": (12, 24, 36, 48),
    "WR": (12, 24, 36, 48),
    "TE": (12, 24),
}
COHORTS = {
    "training": (2015, 2019, "Initial baseline training cohort"),
    "validation": (2020, 2021, "Chronological validation cohort"),
    "holdout": (2022, 2023, "Final holdout; three-year outcomes only"),
}
OUTPUT_FIELDS = [
    "window_seasons", "cohort", "cohort_purpose", "cohort_draft_year_start",
    "cohort_draft_year_end", "observed_draft_year_start", "observed_draft_year_end",
    "fantasy_position", "draft_round", "outcome_threshold",
    "eligible_prospects", "successful_prospects", "hit_rate",
    "ci95_lower", "ci95_upper", "confidence_interval_method",
]


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Return the two-sided 95% Wilson score interval as proportions."""
    if total <= 0:
        raise ValueError("Wilson interval requires a positive denominator.")
    p = successes / total
    z2 = z * z
    denominator = 1 + z2 / total
    center = (p + z2 / (2 * total)) / denominator
    margin = z * math.sqrt((p * (1 - p) / total) + (z2 / (4 * total * total))) / denominator
    return max(0.0, center - margin), min(1.0, center + margin)


def fmt_rate(value: float) -> str:
    return f"{value:.6f}"


def load_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"Required NFL career outcomes file is missing: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"draft_year", "draft_round", "fantasy_position"}
        for window in (3, 5):
            required.add(f"nfl_first_{window}_seasons_evaluable")
            for position_tiers in THRESHOLDS.values():
                for tier in position_tiers:
                    required.add(f"nfl_first_{window}_seasons_top_{tier}_hit")
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"NFL career outcomes file is missing columns: {sorted(missing)}")
        return list(reader)


def build_baselines(input_path: Path) -> list[dict[str, Any]]:
    prospects = load_rows(input_path)
    output: list[dict[str, Any]] = []

    for window in (3, 5):
        eval_field = f"nfl_first_{window}_seasons_evaluable"
        for cohort, (cohort_start, cohort_end, purpose) in COHORTS.items():
            # The 2022-2023 holdout is intentionally only defined for 3-year outcomes.
            if cohort == "holdout" and window == 5:
                continue

            cohort_rows = []
            for row in prospects:
                try:
                    year = int(row["draft_year"])
                except (TypeError, ValueError):
                    continue
                if cohort_start <= year <= cohort_end and row.get(eval_field) == "1":
                    cohort_rows.append((row, year))

            for position, tiers in THRESHOLDS.items():
                position_rows = [(row, year) for row, year in cohort_rows
                                 if row.get("fantasy_position") == position]
                # ALL provides the position-level benchmark; numbered rounds provide
                # the position-by-draft-round benchmark.
                round_groups: list[tuple[str, list[tuple[dict[str, str], int]]]] = [
                    ("ALL", position_rows)
                ]
                round_groups.extend(
                    (str(draft_round), [(row, year) for row, year in position_rows
                                        if row.get("draft_round") == str(draft_round)])
                    for draft_round in range(1, 8)
                )

                for draft_round, group in round_groups:
                    for tier in tiers:
                        hit_field = f"nfl_first_{window}_seasons_top_{tier}_hit"
                        eligible = [(row, year) for row, year in group
                                    if row.get(hit_field) in ("0", "1")]
                        if not eligible:
                            continue
                        successes = sum(row[hit_field] == "1" for row, _ in eligible)
                        total = len(eligible)
                        lower, upper = wilson_interval(successes, total)
                        years = [year for _, year in eligible]
                        output.append({
                            "window_seasons": window,
                            "cohort": cohort,
                            "cohort_purpose": purpose,
                            "cohort_draft_year_start": cohort_start,
                            "cohort_draft_year_end": cohort_end,
                            "observed_draft_year_start": min(years),
                            "observed_draft_year_end": max(years),
                            "fantasy_position": position,
                            "draft_round": draft_round,
                            "outcome_threshold": tier,
                            "eligible_prospects": total,
                            "successful_prospects": successes,
                            "hit_rate": fmt_rate(successes / total),
                            "ci95_lower": fmt_rate(lower),
                            "ci95_upper": fmt_rate(upper),
                            "confidence_interval_method": "Wilson score, 95%",
                        })

    return output


def write_baselines(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    root = Path(__file__).resolve().parents[1] / "private-data" / "features"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=root / "prospect_nfl_career_outcomes.csv")
    parser.add_argument("--output", type=Path, default=root / "prospect_nfl_outcome_baselines.csv")
    args = parser.parse_args()
    rows = build_baselines(args.input)
    write_baselines(args.output, rows)
    print(f"Baseline rows written: {len(rows)}")
    print(f"Output: {args.output}")
    print("Cohorts: training 2015-2019; validation 2020-2021; holdout 2022-2023 (3-year only)")
    print("Confidence intervals: 95% Wilson score")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
