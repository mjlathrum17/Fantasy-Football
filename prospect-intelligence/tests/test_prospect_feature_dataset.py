import csv
import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_prospect_feature_dataset.py"
SPEC = importlib.util.spec_from_file_location("prospect_features", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        fieldnames = list(rows[0]) if rows else [
            "season", "pfr_id", "ht", "wt", "forty", "bench",
            "vertical", "broad_jump", "cone", "shuttle",
        ]
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class ProspectFeatureDatasetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.data = self.root / "nflverse"
        self.normalized = self.root / "normalized"
        self.identity = self.root / "identity"
        self.output = self.root / "features"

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
            "draft_team": "ABC",
            "college": "Alabama",
            "nfl_gsis_id": "00-0012345",
            "nfl_pfr_id": "TestPl00",
            "nflverse_cfb_slug": "test-player-1",
            "cfbd_player_id": "123",
            "cfbd_match_status": "unique_exact_name_school_candidate",
            "cfbd_match_method": "exact_name_and_school",
            "cfbd_candidate_count": "1",
            "cfbd_preferred_candidate_id": "123",
            "cfbd_preferred_candidate_status": "single_candidate",
            "cfbd_preferred_candidate_reason": "Only one candidate ID was found.",
            "cfbd_verified_player_id": "",
            "combine_record_count": "1",
            "combine_match_status": "matched_pfr_id",
            "nfl_stats_seasons": "0",
            "nfl_stats_match_status": "no_nfl_stats_match",
        }
        row.update(overrides)
        return row

    def college_season(self, **overrides):
        row = {
            "player_id": "123",
            "season": "2024",
            "player_name": "Test Player",
            "position": "WR",
            "teams": "Alabama",
            "class_year_values": "4",
            "height_inches": "74",
            "weight_lbs": "205",
            "has_stats_data": "True",
            "has_passing_stats": "False",
            "has_rushing_stats": "True",
            "has_receiving_stats": "True",
            "has_fumbles_stats": "False",
            "has_usage_data": "False",
            "has_roster_data": "True",
            "passing_attempts": "",
            "passing_completions": "",
            "passing_yards": "",
            "passing_touchdowns": "",
            "passing_interceptions": "",
            "rushing_attempts": "10",
            "rushing_yards": "80",
            "rushing_touchdowns": "1",
            "receptions": "60",
            "receiving_yards": "900",
            "receiving_touchdowns": "8",
            "fumbles": "",
            "fumbles_lost": "",
            "fumbles_recovered": "",
            "usage_firstDown": "",
            "usage_overall": "",
            "usage_pass": "",
            "usage_passingDowns": "",
            "usage_rush": "",
            "usage_secondDown": "",
            "usage_standardDowns": "",
            "usage_thirdDown": "",
        }
        row.update(overrides)
        return row

    def build(self, prospects, seasons, combine):
        write_csv(self.identity / "player_identity_master.csv", prospects)
        write_csv(self.normalized / "player_season_features.csv", seasons)
        write_csv(self.data / "combine.csv", combine)
        return MODULE.build(
            self.data, self.normalized, self.identity, self.output, 2015, 2025
        )

    def test_builds_prospect_index_and_candidate_linked_seasons(self):
        audit = self.build(
            [self.prospect()],
            [self.college_season()],
            [{
                "season": "2025", "pfr_id": "TestPl00", "ht": "6-2",
                "wt": "205", "forty": "4.45", "bench": "12",
                "vertical": "36", "broad_jump": "120", "cone": "7.1",
                "shuttle": "4.2",
            }],
        )
        index = read_csv(self.output / "prospect_index.csv")
        seasons = read_csv(self.output / "prospect_season_features.csv")

        self.assertEqual(len(index), 1)
        self.assertEqual(index[0]["combine_height_inches"], "74")
        self.assertEqual(index[0]["combine_weight_lbs"], "205")
        self.assertEqual(index[0]["combine_forty"], "4.45")
        self.assertEqual(index[0]["combine_feature_status"], "matched_unique_draft_year_record")

        self.assertEqual(len(seasons), 1)
        self.assertEqual(seasons[0]["season"], "2024")
        self.assertEqual(seasons[0]["rushing_yards_per_attempt"], "8")
        self.assertEqual(seasons[0]["receiving_yards_per_reception"], "15")
        self.assertEqual(seasons[0]["passing_completion_pct"], "")
        self.assertIn("unverified", seasons[0]["cfbd_linkage_disclaimer"].lower())
        self.assertEqual(audit["offensiveProspects"], 1)
        self.assertEqual(audit["prospectSeasonFeatureRows"], 1)

    def test_multi_id_override_selects_one_best_record_per_season(self):
        prospect = self.prospect(
            cfbd_linked_player_ids="123|456",
            cfbd_identity_override_status="manual_review_required",
        )
        primary = self.college_season(
            has_stats_data="False", has_usage_data="False",
            rushing_yards="", receiving_yards="",
        )
        alternate = self.college_season(
            player_id="456", player_name="Nathan Test Player",
            rushing_yards="80", receiving_yards="900",
        )
        self.build([prospect], [primary, alternate], [])
        index = read_csv(self.output / "prospect_index.csv")
        seasons = read_csv(self.output / "prospect_season_features.csv")

        self.assertEqual(index[0]["cfbd_linked_player_ids"], "123|456")
        self.assertEqual(len(seasons), 1)
        self.assertEqual(seasons[0]["cfbd_source_player_id"], "456")
        self.assertEqual(seasons[0]["rushing_yards"], "80")
        self.assertEqual(seasons[0]["receiving_yards"], "900")

    def test_infers_zero_rushing_for_wr_and_te_with_other_stats(self):
        wr = self.prospect()
        te = self.prospect(
            draft_key="2025:11:Test Tight End",
            player_name="Test Tight End",
            position="TE",
            fantasy_position="TE",
        )
        no_stats = self.prospect(
            draft_key="2025:12:No Stats",
            player_name="No Stats",
            cfbd_player_id="789",
        )
        wr_season = self.college_season(
            has_rushing_stats="False",
            rushing_attempts="", rushing_yards="", rushing_touchdowns="",
        )
        te_season = self.college_season(
            player_id="456",
            has_rushing_stats="False",
            rushing_attempts="", rushing_yards="", rushing_touchdowns="",
        )
        no_stats_season = self.college_season(
            player_id="789",
            has_stats_data="False",
            has_rushing_stats="False",
            has_receiving_stats="False",
            rushing_attempts="", rushing_yards="", rushing_touchdowns="",
        )
        self.build([wr, te, no_stats], [wr_season, te_season, no_stats_season], [])
        rows = {row["player_name"]: row for row in read_csv(
            self.output / "prospect_season_features.csv"
        )}

        for name in ("Test Player", "Test Tight End"):
            self.assertEqual(rows[name]["rushing_attempts"], "0")
            self.assertEqual(rows[name]["rushing_yards"], "0")
            self.assertEqual(rows[name]["rushing_touchdowns"], "0")
            self.assertEqual(rows[name]["has_rushing_stats"], "False")
            self.assertEqual(rows[name]["rushing_stats_inferred_zero"], "true")

        self.assertEqual(rows["No Stats"]["rushing_attempts"], "")
        self.assertEqual(rows["No Stats"]["rushing_yards"], "")
        self.assertEqual(rows["No Stats"]["rushing_touchdowns"], "")
        self.assertEqual(rows["No Stats"]["rushing_stats_inferred_zero"], "false")

    def test_preferred_candidate_is_never_used_as_join_key(self):
        prospect = self.prospect(
            cfbd_player_id="",
            cfbd_match_status="ambiguous_multiple_cfbd_ids",
            cfbd_preferred_candidate_id="123",
            cfbd_preferred_candidate_status="preferred_by_evidence",
        )
        audit = self.build([prospect], [self.college_season()], [])
        index = read_csv(self.output / "prospect_index.csv")
        seasons = read_csv(self.output / "prospect_season_features.csv")

        self.assertEqual(len(index), 1)
        self.assertEqual(index[0]["cfbd_feature_link_status"], "no_unique_school_candidate_not_linked")
        self.assertEqual(seasons, [])
        self.assertEqual(audit["prospectSeasonFeatureRows"], 0)

    def test_unmatched_prospects_remain_in_index(self):
        linked = self.prospect()
        unlinked = self.prospect(
            draft_key="2025:11:Unmatched Player",
            player_name="Unmatched Player",
            cfbd_player_id="",
            cfbd_match_status="unmatched",
            cfbd_preferred_candidate_id="",
            cfbd_preferred_candidate_status="no_candidate",
        )
        self.build([linked, unlinked], [self.college_season()], [])
        index = read_csv(self.output / "prospect_index.csv")
        seasons = read_csv(self.output / "prospect_season_features.csv")

        self.assertEqual(len(index), 2)
        self.assertEqual(len(seasons), 1)
        self.assertIn("Unmatched Player", {row["player_name"] for row in index})

    def test_only_pre_draft_four_season_window_is_included(self):
        seasons = [
            self.college_season(season="2020"),
            self.college_season(season="2021"),
            self.college_season(season="2024"),
            self.college_season(season="2025"),
        ]
        self.build([self.prospect()], seasons, [])
        output = read_csv(self.output / "prospect_season_features.csv")
        self.assertEqual([row["season"] for row in output], ["2021", "2024"])

    def test_missing_denominators_do_not_create_rates(self):
        college = self.college_season(
            rushing_attempts="0", rushing_yards="10",
            receptions="", receiving_yards="100",
        )
        self.build([self.prospect()], [college], [])
        row = read_csv(self.output / "prospect_season_features.csv")[0]
        self.assertEqual(row["rushing_yards_per_attempt"], "")
        self.assertEqual(row["receiving_yards_per_reception"], "")

    def test_ambiguous_combine_records_are_not_arbitrarily_selected(self):
        combine = [
            {"season": "2025", "pfr_id": "TestPl00", "ht": "6-2", "wt": "205"},
            {"season": "2025", "pfr_id": "TestPl00", "ht": "6-3", "wt": "210"},
        ]
        self.build([self.prospect()], [self.college_season()], combine)
        row = read_csv(self.output / "prospect_index.csv")[0]
        self.assertEqual(row["combine_feature_status"], "ambiguous_multiple_draft_year_records")
        self.assertEqual(row["combine_height_inches"], "")
        self.assertEqual(row["combine_weight_lbs"], "")


if __name__ == "__main__":
    unittest.main()
