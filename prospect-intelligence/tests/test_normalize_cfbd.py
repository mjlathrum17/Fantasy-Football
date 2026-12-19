import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "normalize_cfbd.py"
spec = importlib.util.spec_from_file_location("normalize_cfbd", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class NormalizeCfbdTests(unittest.TestCase):
    def test_aggregates_counting_stats_and_preserves_team_stints(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "output"
            source.mkdir()
            (source / "player_season_stats_2024.json").write_text(json.dumps([
                {"playerId": "10", "player": "Test Player", "position": "WR",
                 "team": "School A", "category": "receiving", "statType": "REC", "stat": "40"},
                {"playerId": "10", "player": "Test Player", "position": "WR",
                 "team": "School A", "category": "receiving", "statType": "YDS", "stat": "500"},
                {"playerId": "10", "player": "Test Player", "position": "WR",
                 "team": "School B", "category": "receiving", "statType": "REC", "stat": "10"},
                {"playerId": "10", "player": "Test Player", "position": "WR",
                 "team": "School B", "category": "receiving", "statType": "YDS", "stat": "100"},
                {"playerId": "10", "player": "Test Player", "position": "WR",
                 "team": "School A", "category": "fumbles", "statType": "REC", "stat": "2"}
            ]))
            (source / "rosters_2024.json").write_text(json.dumps([
                {"id": 10, "firstName": "Test", "lastName": "Player", "team": "School A",
                 "position": "WR", "year": 4, "height": 72, "weight": 190},
                {"id": 10, "firstName": "Test", "lastName": "Player", "team": "School B",
                 "position": "WR", "year": 4, "height": 72, "weight": 190}
            ]))
            (source / "player_usage_2024.json").write_text("[]")

            player_count, stint_count = module.normalize(source, output, 2024, 2024)
            self.assertEqual(player_count, 1)
            self.assertEqual(stint_count, 2)

            with (output / "player_season_features.csv").open() as handle:
                import csv
                row = next(csv.DictReader(handle))
            self.assertEqual(row["receptions"], "50")
            self.assertEqual(row["receiving_yards"], "600")
            self.assertEqual(row["fumbles_recovered"], "2")
            self.assertEqual(row["teams"], "School A|School B")
            self.assertEqual(row["season"], "2024")
            self.assertEqual(row["class_year_values"], "4")
            self.assertEqual(row["passing_yards"], "")
            self.assertEqual(row["has_receiving_stats"], "True")

            manifest = json.loads((output / "normalization_manifest.json").read_text())
            self.assertEqual(manifest["sourceRecordCountsBySeason"]["2024"], {
                "player_season_stats": 5,
                "player_usage": 0,
                "rosters": 2,
            })
            self.assertEqual(manifest["playerSeasonRows"], 1)
            self.assertEqual(manifest["playerTeamStintRows"], 2)

            with (output / "player_team_stints.csv").open() as handle:
                stints = list(csv.DictReader(handle))
            self.assertEqual(len(stints), 2)
            self.assertTrue(all(row["has_roster_record"] == "True" for row in stints))
            self.assertTrue(all(row["has_stats_record"] == "True" for row in stints))

    def test_missing_snapshot_fails_instead_of_becoming_empty_data(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source"
            output = Path(temp) / "output"
            source.mkdir()
            (source / "player_season_stats_2024.json").write_text("[]")
            (source / "player_usage_2024.json").write_text("[]")
            with self.assertRaises(FileNotFoundError):
                module.normalize(source, output, 2024, 2024)

    def test_usage_unavailable_is_not_fabricated_as_zero(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "output"
            source.mkdir()
            (source / "player_usage_2011.json").write_text("[]")
            (source / "player_season_stats_2011.json").write_text(json.dumps([
                {"playerId": 7, "player": "Old Player", "position": "RB",
                 "team": "School", "category": "rushing", "statType": "CAR", "stat": 5}
            ]))
            (source / "rosters_2011.json").write_text("[]")
            module.normalize(source, output, 2011, 2011)
            with (output / "player_season_features.csv").open() as handle:
                import csv
                row = next(csv.DictReader(handle))
            self.assertEqual(row["has_usage_data"], "False")
            self.assertEqual(row["rushing_attempts"], "5")
            self.assertEqual(row["receptions"], "")


if __name__ == "__main__":
    unittest.main()
