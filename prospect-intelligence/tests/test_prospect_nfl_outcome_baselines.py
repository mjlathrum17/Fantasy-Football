import csv
import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_prospect_nfl_outcome_baselines.py"
SPEC = importlib.util.spec_from_file_location("prospect_nfl_outcome_baselines", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_input(path, rows):
    fields = list(rows[0]) if rows else []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def prospect(year, position, draft_round, evaluable3="1", evaluable5="1", **hits):
    row = {
        "draft_year": str(year),
        "fantasy_position": position,
        "draft_round": str(draft_round),
        "nfl_first_3_seasons_evaluable": evaluable3,
        "nfl_first_5_seasons_evaluable": evaluable5,
    }
    # Match the complete production CSV schema: every position's tier
    # columns exist, while non-applicable tiers are blank for this prospect.
    for window in (3, 5):
        for tiers in MODULE.THRESHOLDS.values():
            for tier in tiers:
                row[f"nfl_first_{window}_seasons_top_{tier}_hit"] = ""
        for tier in MODULE.THRESHOLDS[position]:
            value = hits.get(f"{window}_{tier}", 0)
            row[f"nfl_first_{window}_seasons_top_{tier}_hit"] = (
                "" if value == "" else str(value)
            )
    return row


class OutcomeBaselineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "career.csv"

    def tearDown(self):
        self.temp.cleanup()

    def test_position_round_rates_and_position_all_rows(self):
        rows = [
            prospect(2015, "RB", 1, **{"3_12": 1, "3_24": 1, "5_12": 1, "5_24": 1}),
            prospect(2016, "RB", 1, **{"3_12": 0, "3_24": 1, "5_12": 0, "5_24": 1}),
            prospect(2017, "RB", 2, **{"3_12": 0, "3_24": 0, "5_12": 0, "5_24": 0}),
        ]
        write_input(self.path, rows)
        result = MODULE.build_baselines(self.path)
        train3 = [r for r in result if r["window_seasons"] == 3 and r["cohort"] == "training"]
        rb_top12_all = next(r for r in train3 if r["fantasy_position"] == "RB"
                            and r["draft_round"] == "ALL" and r["outcome_threshold"] == 12)
        rb_top12_round1 = next(r for r in train3 if r["fantasy_position"] == "RB"
                               and r["draft_round"] == "1" and r["outcome_threshold"] == 12)
        self.assertEqual(rb_top12_all["eligible_prospects"], 3)
        self.assertEqual(rb_top12_all["successful_prospects"], 1)
        self.assertAlmostEqual(float(rb_top12_all["hit_rate"]), 1 / 3, places=5)
        self.assertEqual(rb_top12_round1["eligible_prospects"], 2)
        self.assertEqual(rb_top12_round1["successful_prospects"], 1)
        self.assertLess(float(rb_top12_all["ci95_lower"]), float(rb_top12_all["hit_rate"]))
        self.assertGreater(float(rb_top12_all["ci95_upper"]), float(rb_top12_all["hit_rate"]))

    def test_chronological_cohorts_and_holdout_only_three_year(self):
        rows = [
            prospect(2018, "QB", 1),
            prospect(2020, "QB", 1),
            prospect(2022, "QB", 1, evaluable5="0"),
        ]
        write_input(self.path, rows)
        result = MODULE.build_baselines(self.path)
        cohorts3 = {r["cohort"] for r in result if r["window_seasons"] == 3}
        cohorts5 = {r["cohort"] for r in result if r["window_seasons"] == 5}
        self.assertEqual(cohorts3, {"training", "validation", "holdout"})
        self.assertEqual(cohorts5, {"training", "validation"})
        holdout = [r for r in result if r["cohort"] == "holdout"]
        self.assertTrue(all(r["window_seasons"] == 3 for r in holdout))

    def test_non_applicable_tiers_are_not_emitted(self):
        rows = [prospect(2015, "QB", 1)]
        write_input(self.path, rows)
        result = MODULE.build_baselines(self.path)
        qb_tiers = {r["outcome_threshold"] for r in result if r["fantasy_position"] == "QB"}
        self.assertEqual(qb_tiers, {12, 24})

    def test_incomplete_or_unevaluable_labels_are_excluded(self):
        rows = [
            prospect(2015, "WR", 1, evaluable3="1", **{"3_12": 1}),
            prospect(2016, "WR", 1, evaluable3="0", **{"3_12": 1}),
            prospect(2017, "WR", 1, evaluable3="1", **{"3_12": ""}),
        ]
        write_input(self.path, rows)
        result = MODULE.build_baselines(self.path)
        row = next(r for r in result if r["window_seasons"] == 3
                   and r["cohort"] == "training" and r["fantasy_position"] == "WR"
                   and r["draft_round"] == "ALL" and r["outcome_threshold"] == 12)
        self.assertEqual(row["eligible_prospects"], 1)
        self.assertEqual(row["successful_prospects"], 1)

    def test_wilson_interval_edge_cases(self):
        low, high = MODULE.wilson_interval(0, 10)
        self.assertEqual(low, 0.0)
        self.assertGreater(high, 0.0)
        low, high = MODULE.wilson_interval(10, 10)
        self.assertLess(low, 1.0)
        self.assertAlmostEqual(high, 1.0, places=14)

    def test_missing_required_columns_raise_clear_error(self):
        write_input(self.path, [{"draft_year": "2015"}])
        with self.assertRaisesRegex(ValueError, "missing columns"):
            MODULE.build_baselines(self.path)


if __name__ == "__main__":
    unittest.main()
