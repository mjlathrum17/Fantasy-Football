import csv, importlib.util, tempfile, unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_prospect_nfl_outcomes.py"
SPEC = importlib.util.spec_from_file_location("prospect_nfl_outcomes", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(
        field for row in rows for field in row
    )) if rows else [
        "player_id", "season", "season_type", "games",
        "fantasy_points", "fantasy_points_ppr"
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class ProspectNflOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.index = self.root / "prospect_index.csv"
        self.stats = self.root / "stats_player_reg_2024.csv"
        self.output = self.root / "out"

    def tearDown(self):
        self.temp.cleanup()

    def prospect(self, **updates):
        row = {"draft_key": "2020:10:Test", "player_name": "Test",
               "position": "WR", "fantasy_position": "WR", "draft_year": "2020",
               "draft_round": "1", "overall_pick": "10", "college": "Alabama",
               "nfl_gsis_id": "00-0000001"}
        row.update(updates)
        return row

    def stat(self, **updates):
        row = {"player_id": "00-0000001", "season": "2021", "season_type": "REG",
               "recent_team": "AAA", "games": "10", "passing_yards": "0",
               "rushing_yards": "20", "receiving_yards": "500", "rushing_tds": "1",
               "receiving_tds": "4", "fantasy_points": "80", "fantasy_points_ppr": "120"}
        row.update(updates)
        return row

    def build(self, prospects, stats):
        write_csv(self.index, prospects)
        write_csv(self.stats, stats)
        return MODULE.build(self.index, [self.stats], self.output)

    def test_gsis_join_career_peak_and_productive_season(self):
        audit = self.build([self.prospect()], [
            self.stat(season="2021", games="10", fantasy_points="80", fantasy_points_ppr="120"),
            self.stat(season="2022", recent_team="BBB", games="7",
                      fantasy_points="100", fantasy_points_ppr="160"),
        ])
        career = read_csv(self.output / "prospect_nfl_career_outcomes.csv")[0]
        seasons = read_csv(self.output / "prospect_nfl_season_outcomes.csv")
        self.assertEqual(career["nfl_outcome_status"], "matched_regular_season_stats")
        self.assertEqual(career["nfl_seasons_with_stats"], "2")
        self.assertEqual(career["nfl_games_played"], "17")
        self.assertEqual(career["nfl_career_fantasy_points_ppr"], "280")
        self.assertEqual(career["nfl_peak_fantasy_points_ppr"], "160")
        self.assertEqual(career["nfl_peak_fantasy_points_ppr_season"], "2022")
        self.assertEqual(career["nfl_productive_seasons_count"], "1")
        self.assertEqual(career["nfl_years_to_first_productive_season"], "2")
        self.assertEqual(len(seasons), 2)
        self.assertEqual(audit["prospectsWithMatchedRegularSeasonStats"], 1)

    def test_multi_team_rows_are_summed(self):
        self.build([self.prospect()], [
            self.stat(recent_team="AAA", games="6", receiving_yards="200", fantasy_points_ppr="50"),
            self.stat(recent_team="BBB", games="5", receiving_yards="150", fantasy_points_ppr="40"),
        ])
        row = read_csv(self.output / "prospect_nfl_season_outcomes.csv")[0]
        self.assertEqual(row["games"], "11")
        self.assertEqual(row["receiving_yards"], "350")
        self.assertEqual(row["fantasy_points_ppr"], "90")
        self.assertEqual(row["teams"], "AAA|BBB")
        self.assertEqual(row["team_stint_row_count"], "2")

    def test_postseason_and_pre_draft_rows_excluded(self):
        self.build([self.prospect()], [
            self.stat(season="2019", fantasy_points_ppr="999"),
            self.stat(season="2021", season_type="POST", fantasy_points_ppr="999"),
            self.stat(season="2021", fantasy_points_ppr="100"),
        ])
        rows = read_csv(self.output / "prospect_nfl_season_outcomes.csv")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["fantasy_points_ppr"], "100")

    def test_no_gsis_and_no_stats_are_distinct(self):
        no_id = self.prospect(draft_key="2020:11:NoID", player_name="NoID", nfl_gsis_id="")
        no_stats = self.prospect(draft_key="2020:12:NoStats", player_name="NoStats", nfl_gsis_id="00-0000002")
        self.build([no_id, no_stats], [])
        rows = {r["player_name"]: r for r in read_csv(self.output / "prospect_nfl_career_outcomes.csv")}
        self.assertEqual(rows["NoID"]["nfl_outcome_status"], "no_gsis_id")
        self.assertEqual(rows["NoStats"]["nfl_outcome_status"], "no_regular_season_stats_in_observation_window")
        self.assertEqual(rows["NoStats"]["nfl_career_fantasy_points_ppr"], "")

    def test_resolved_no_stats_is_fixed_window_miss_but_no_gsis_is_unresolved(self):
        no_stats = self.prospect(draft_key="2020:12:NoStats", player_name="NoStats",
                                 nfl_gsis_id="00-0000002")
        no_id = self.prospect(draft_key="2020:13:NoID", player_name="NoID",
                              nfl_gsis_id="")
        self.build([no_stats, no_id], [])
        rows = {r["player_name"]: r for r in read_csv(self.output / "prospect_nfl_career_outcomes.csv")}

        self.assertEqual(rows["NoStats"]["nfl_first_3_seasons_complete"], "1")
        self.assertEqual(rows["NoStats"]["nfl_first_3_seasons_evaluable"], "1")
        self.assertEqual(rows["NoStats"]["nfl_first_3_seasons_ppr_points"], "0")
        self.assertEqual(rows["NoStats"]["nfl_first_3_seasons_position_hit"], "0")
        self.assertEqual(rows["NoID"]["nfl_first_3_seasons_complete"], "1")
        self.assertEqual(rows["NoID"]["nfl_first_3_seasons_evaluable"], "0")
        self.assertEqual(rows["NoID"]["nfl_first_3_seasons_ppr_points"], "")
        self.assertEqual(rows["NoID"]["nfl_first_3_seasons_position_hit"], "")

    def test_quarterback_productive_threshold(self):
        qb = self.prospect(draft_key="2020:1:QB", player_name="QB",
                           fantasy_position="QB", nfl_gsis_id="00-0000002")
        write_csv(self.index, [qb])
        write_csv(self.stats, [self.stat(player_id="00-0000002", fantasy_points_ppr="190")])
        MODULE.build(self.index, [self.stats], self.output)
        row = read_csv(self.output / "prospect_nfl_career_outcomes.csv")[0]
        self.assertEqual(row["nfl_productive_season_ppr_threshold"], "200")
        self.assertEqual(row["nfl_productive_seasons_count"], "0")


    def test_positional_rank_uses_all_nfl_players_and_fixed_windows(self):
        prospect = self.prospect()
        prospect_row = self.stat(season="2020", position="WR", games="10",
                                 fantasy_points_ppr="120", fantasy_points="80")
        later_row = self.stat(season="2021", position="WR", games="7",
                              fantasy_points_ppr="160", fantasy_points="100")
        other_player = self.stat(player_id="00-0000009", season="2020",
                                 player_name="Veteran", position="WR", games="16",
                                 fantasy_points_ppr="300", fantasy_points="200")
        audit = self.build([prospect], [prospect_row, later_row, other_player])
        seasons = {r["season"]: r for r in read_csv(self.output / "prospect_nfl_season_outcomes.csv")}
        career = read_csv(self.output / "prospect_nfl_career_outcomes.csv")[0]

        self.assertEqual(seasons["2020"]["nfl_position_ppr_rank"], "2")
        self.assertEqual(seasons["2020"]["nfl_position_ppr_player_count"], "2")
        self.assertEqual(seasons["2020"]["nfl_positional_fantasy_hit"], "1")
        self.assertEqual(career["nfl_first_3_seasons_ppr_points"], "280")
        self.assertEqual(career["nfl_first_3_seasons_games"], "17")
        self.assertEqual(career["nfl_first_3_seasons_position_hit"], "1")
        self.assertEqual(career["nfl_first_5_seasons_complete"], "1")
        self.assertEqual(audit["prospectsWithMatchedRegularSeasonStats"], 1)

    def test_position_specific_tier_labels_and_best_rank_beyond_legacy_hit(self):
        rb = self.prospect(draft_key="2020:10:RB", player_name="RB",
                           fantasy_position="RB", position="RB", nfl_gsis_id="00-0000010")
        stats = []
        for i in range(29):
            stats.append(self.stat(
                player_id=f"00-00001{i:02d}", season="2020", position="RB",
                games="16", fantasy_points_ppr=str(300 - i)
            ))
        stats.append(self.stat(
            player_id="00-0000010", season="2020", position="RB",
            games="16", fantasy_points_ppr="100"
        ))
        self.build([rb], stats)
        career = read_csv(self.output / "prospect_nfl_career_outcomes.csv")[0]

        self.assertEqual(career["nfl_first_3_seasons_best_ppr_position_rank"], "30")
        self.assertEqual(career["nfl_first_3_seasons_position_hit"], "0")
        self.assertEqual(career["nfl_first_3_seasons_top_12_hit"], "0")
        self.assertEqual(career["nfl_first_3_seasons_top_24_hit"], "0")
        self.assertEqual(career["nfl_first_3_seasons_top_36_hit"], "1")
        self.assertEqual(career["nfl_first_3_seasons_top_48_hit"], "1")
        self.assertEqual(career["nfl_first_3_seasons_top_36_hit_seasons"], "1")
        self.assertEqual(career["nfl_first_3_seasons_top_12_hit_seasons"], "0")

    def test_non_applicable_position_tier_columns_are_blank(self):
        qb = self.prospect(draft_key="2020:1:QB", player_name="QB",
                           fantasy_position="QB", nfl_gsis_id="00-0000002")
        self.build([qb], [self.stat(player_id="00-0000002", position="QB")])
        career = read_csv(self.output / "prospect_nfl_career_outcomes.csv")[0]
        self.assertEqual(career["nfl_first_3_seasons_top_12_hit"], "1")
        self.assertEqual(career["nfl_first_3_seasons_top_24_hit"], "1")
        self.assertEqual(career["nfl_first_3_seasons_top_36_hit"], "")
        self.assertEqual(career["nfl_first_3_seasons_top_48_hit"], "")

    def test_incomplete_fixed_window_is_blank(self):
        prospect = self.prospect(draft_year="2024")
        stat = self.stat(season="2025", position="WR", fantasy_points_ppr="100")
        self.build([prospect], [stat])
        career = read_csv(self.output / "prospect_nfl_career_outcomes.csv")[0]
        self.assertEqual(career["nfl_first_3_seasons_complete"], "0")
        self.assertEqual(career["nfl_first_3_seasons_ppr_points"], "")
        self.assertEqual(career["nfl_first_5_seasons_complete"], "0")
        self.assertEqual(career["nfl_first_5_seasons_position_hit"], "")

    def test_duplicate_gsis_across_prospects_rejected(self):
        duplicate = self.prospect(draft_key="2020:11:Duplicate", player_name="Duplicate")
        with self.assertRaisesRegex(ValueError, "GSIS ID maps to multiple prospects"):
            self.build([self.prospect(), duplicate], [self.stat()])


if __name__ == "__main__":
    unittest.main()
