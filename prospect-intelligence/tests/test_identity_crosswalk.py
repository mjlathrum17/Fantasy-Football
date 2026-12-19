import csv
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_identity_crosswalk.py"
SPEC = importlib.util.spec_from_file_location("identity_crosswalk", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class IdentityCrosswalkTest(unittest.TestCase):
    def test_normalizes_names(self):
        self.assertEqual(MODULE.norm("A.J. Brown"), "ajbrown")
        self.assertEqual(MODULE.norm("Boston Col."), "bostoncol")

    def test_builds_review_candidate_without_joining_slug_to_cfbd_id(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "private-data"
            nfl = root / "nflverse"
            normalized = root / "normalized"
            output = root / "identity"
            write_csv(nfl / "draft_picks.csv", [{
                "season": "2025", "round": "1", "pick": "10", "team": "ABC",
                "gsis_id": "00-0012345", "pfr_player_id": "TestPl00",
                "cfb_player_id": "test-player-1", "pfr_player_name": "Test Player",
                "position": "WR", "college": "Alabama"
            }])
            write_csv(nfl / "combine.csv", [{
                "pfr_id": "TestPl00", "cfb_id": "test-player-1",
                "player_name": "Test Player", "school": "Alabama"
            }])
            write_csv(nfl / "stats_player_reg_2025.csv", [{
                "player_id": "00-0012345", "season": "2025"
            }])
            write_csv(normalized / "player_team_stints.csv", [{
                "player_id": "123456", "season": "2023", "team": "Alabama",
                "player_name": "Test Player", "position": "WR"
            }])

            audit = MODULE.build(nfl, output, 2025, 2025)
            with (output / "player_identity_master.csv").open(encoding="utf-8", newline="") as f:
                master = next(csv.DictReader(f))
            self.assertEqual(master["cfbd_player_id"], "123456")
            self.assertEqual(master["nflverse_cfb_slug"], "test-player-1")
            self.assertEqual(master["cfbd_match_status"], "unique_exact_name_school_candidate")
            self.assertEqual(master["nfl_stats_match_status"], "matched_gsis_id")
            self.assertEqual(master["combine_match_status"], "matched_pfr_id")
            self.assertEqual(audit["draftedPlayers"], 1)
            self.assertTrue((output / "identity_audit.json").is_file())


if __name__ == "__main__":
    unittest.main()
