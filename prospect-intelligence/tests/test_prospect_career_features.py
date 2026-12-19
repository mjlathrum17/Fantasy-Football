import csv
import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_prospect_career_features.py"
SPEC = importlib.util.spec_from_file_location("prospect_career_features", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_csv(path, rows, fields=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        fields = list(rows[0]) if rows else ["draft_key"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class ProspectCareerFeatureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.index = self.root / "prospect_index.csv"
        self.seasons = self.root / "prospect_season_features.csv"
        self.output = self.root / "out"

    def tearDown(self):
        self.temp.cleanup()

    def prospect(self, **overrides):
        row = {
            "draft_key": "2025:10:Test Player",
            "player_name": "Test Player",
            "position": "WR",
            "fantasy_position": "WR",
            "draft_year": "2025",
            "draft_round": "1",
            "overall_pick": "10",
            "college": "Alabama",
            "cfbd_player_id": "123",
            "cfbd_feature_link_status": "candidate_linked_requires_review",
            "cfbd_match_status": "unique_exact_name_school_candidate",
            "combine_feature_status": "matched_unique_draft_year_record",
            "combine_forty": "4.45",
            "combine_vertical": "36",
        }
        row.update(overrides)
        return row

    def season(self, season, **overrides):
        row = {
            "draft_key": "2025:10:Test Player",
            "season": str(season),
            "has_stats_data": "True",
            "has_usage_data": "True",
            "has_roster_data": "True",
            "height_inches": "74",
            "weight_lbs": "205",
            "passing_attempts": "",
            "passing_completions": "",
            "passing_yards": "",
            "passing_touchdowns": "",
            "passing_interceptions": "",
            "rushing_attempts": "10",
            "rushing_yards": "80",
            "rushing_touchdowns": "1",
            "receptions": "40",
            "receiving_yards": "500",
            "receiving_touchdowns": "5",
            "fumbles": "",
            "fumbles_lost": "",
            "fumbles_recovered": "",
            "usage_overall": "20",
        }
        row.update(overrides)
        return row

    def build(self, prospects, seasons):
        write_csv(self.index, prospects)
        write_csv(self.seasons, seasons)
        return MODULE.build(self.index, self.seasons, self.output)

    def test_aggregates_career_rates_from_totals_and_selects_peak_and_final(self):
        seasons = [
            self.season(2022, receptions="20", receiving_yards="200",
                        rushing_attempts="5", rushing_yards="25",
                        usage_overall="10"),
            self.season(2023, receptions="80", receiving_yards="1200",
                        rushing_attempts="15", rushing_yards="75",
                        usage_overall="30"),
            self.season(2024, receptions="50", receiving_yards="600",
                        rushing_attempts="0", rushing_yards="0",
                        usage_overall=""),
        ]
        audit = self.build([self.prospect()], seasons)
        row = read_csv(self.output / "prospect_career_features.csv")[0]

        self.assertEqual(row["career_receptions"], "150")
        self.assertEqual(row["career_receiving_yards"], "2000")
        self.assertEqual(row["career_receiving_yards_per_reception"], "13.333333")
        self.assertEqual(row["peak_receiving_yards"], "1200")
        self.assertEqual(row["peak_receiving_yards_season"], "2023")
        self.assertEqual(row["final_receiving_yards"], "600")
        self.assertEqual(row["last_college_season"], "2024")
        self.assertEqual(row["usage_avg_usage_overall"], "20")
        self.assertEqual(row["usage_max_usage_overall"], "30")
        self.assertEqual(row["usage_final_usage_overall"], "")
        self.assertEqual(row["combine_forty"], "4.45")
        self.assertEqual(audit["prospects"], 1)

    def test_retains_prospects_without_season_rows_and_missing_totals(self):
        linked = self.prospect()
        unlinked = self.prospect(
            draft_key="2025:11:No Seasons",
            player_name="No Seasons",
            cfbd_player_id="",
            cfbd_feature_link_status="no_unique_school_candidate_not_linked",
        )
        self.build([linked, unlinked], [
            self.season(2024, receptions="", receiving_yards="",
                        rushing_attempts="", rushing_yards="",
                        usage_overall=""),
        ])
        rows = read_csv(self.output / "prospect_career_features.csv")
        self.assertEqual(len(rows), 2)
        empty = next(row for row in rows if row["player_name"] == "No Seasons")
        self.assertEqual(empty["college_season_count"], "0")
        self.assertEqual(empty["career_receiving_yards"], "")
        self.assertEqual(empty["cfbd_linkage_disclaimer"], "")

    def test_inferred_rushing_zeros_flow_into_career_totals_with_provenance(self):
        self.build([self.prospect()], [
            self.season(2023, rushing_attempts="0", rushing_yards="0",
                        rushing_touchdowns="0",
                        rushing_stats_inferred_zero="true"),
            self.season(2024, rushing_attempts="10", rushing_yards="50",
                        rushing_touchdowns="1",
                        rushing_stats_inferred_zero="false"),
        ])
        row = read_csv(self.output / "prospect_career_features.csv")[0]
        self.assertEqual(row["career_rushing_attempts"], "10")
        self.assertEqual(row["career_rushing_yards"], "50")
        self.assertEqual(row["career_rushing_touchdowns"], "1")
        self.assertEqual(row["rushing_stats_inferred_zero_season_count"], "1")

    def test_explicit_zero_is_not_treated_as_missing(self):
        self.build([self.prospect()], [
            self.season(2024, rushing_attempts="0", rushing_yards="0",
                        receptions="0", receiving_yards="0"),
        ])
        row = read_csv(self.output / "prospect_career_features.csv")[0]
        self.assertEqual(row["career_rushing_attempts"], "0")
        self.assertEqual(row["career_rushing_yards"], "0")
        self.assertEqual(row["career_rushing_yards_per_attempt"], "")
        self.assertEqual(row["career_receptions"], "0")
        self.assertEqual(row["career_receiving_yards"], "0")

    def test_quarterback_and_fullback_fantasy_position_feature_sets(self):
        qb = self.prospect(
            draft_key="2025:1:QB", player_name="QB", position="QB",
            fantasy_position="QB",
        )
        fb = self.prospect(
            draft_key="2025:2:FB", player_name="FB", position="FB",
            fantasy_position="RB",
        )
        qb_season = self.season(
            2024, draft_key=qb["draft_key"], passing_attempts="100",
            passing_completions="60", passing_yards="900",
            passing_touchdowns="8", passing_interceptions="3",
        )
        fb_season = self.season(
            2024, draft_key=fb["draft_key"], rushing_attempts="50",
            rushing_yards="200", receptions="10", receiving_yards="80",
        )
        self.build([qb, fb], [qb_season, fb_season])
        rows = {row["player_name"]: row for row in read_csv(
            self.output / "prospect_career_features.csv"
        )}
        self.assertEqual(rows["QB"]["career_passing_completion_pct"], "60")
        self.assertEqual(rows["QB"]["career_passing_yards_per_attempt"], "9")
        self.assertEqual(rows["FB"]["fantasy_position"], "RB")
        self.assertEqual(rows["FB"]["career_position_total_yards"], "280")

    def test_rejects_duplicate_or_post_draft_season_rows(self):
        with self.assertRaisesRegex(ValueError, "Duplicate prospect-season"):
            self.build([self.prospect()], [self.season(2024), self.season(2024)])
        with self.assertRaisesRegex(ValueError, "outside pre-draft window"):
            self.build([self.prospect()], [self.season(2025)])


if __name__ == "__main__":
    unittest.main()
