import csv
import importlib.util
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


def fixture(tmp_path, draft, stints, overrides=None):
    root = tmp_path / "private-data"
    nfl = root / "nflverse"
    normalized = root / "normalized"
    output = root / "identity"

    write_csv(nfl / "draft_picks.csv", [draft])
    write_csv(nfl / "combine.csv", [{
        "pfr_id": draft.get("pfr_player_id", ""),
        "cfb_id": draft.get("cfb_player_id", ""),
        "player_name": draft["pfr_player_name"],
        "school": draft["college"],
    }])
    write_csv(nfl / "stats_player_reg_2025.csv", [{
        "player_id": draft.get("gsis_id", ""),
        "season": "2025",
    }])
    write_csv(normalized / "player_team_stints.csv", stints)
    override_path = root / "overrides.csv"
    if overrides:
        write_csv(override_path, overrides)
    MODULE.build(
        nfl, output, int(draft["season"]), int(draft["season"]),
        identity_overrides_path=override_path,
    )

    with (output / "player_identity_master.csv").open(encoding="utf-8", newline="") as handle:
        master = next(csv.DictReader(handle))
    with (output / "player_identity_matches.csv").open(encoding="utf-8", newline="") as handle:
        matches = list(csv.DictReader(handle))
    return master, matches


class IdentityCrosswalkTest(unittest.TestCase):
    def base_draft(self, **overrides):
        row = {
            "season": "2025", "round": "1", "pick": "10", "team": "ABC",
            "gsis_id": "00-0012345", "pfr_player_id": "TestPl00",
            "cfb_player_id": "test-player-1", "pfr_player_name": "Test Player",
            "position": "WR", "college": "Alabama",
        }
        row.update(overrides)
        return row

    def stint(self, **overrides):
        row = {
            "player_id": "123456", "season": "2023", "team": "Alabama",
            "player_name": "Test Player", "position": "WR",
        }
        row.update(overrides)
        return row

    def test_manual_multi_id_override_is_audited_and_remains_review_only(self):
        with tempfile.TemporaryDirectory() as temp:
            draft = self.base_draft(pfr_player_name="Alias Player")
            stints = [
                self.stint(
                    player_id="123", player_name="Alias Player", team="Alabama",
                    has_roster_record="True", has_stats_record="False",
                    has_usage_record="False",
                ),
                self.stint(
                    player_id="456", player_name="Different College Name",
                    team="Alabama", has_roster_record="True",
                    has_stats_record="True", has_usage_record="True",
                ),
            ]
            override = [{
                "draft_key": "2025:10:Alias Player",
                "cfbd_player_ids": "456|123",
                "evidence": "Reviewed source-ID alias evidence.",
                "status": "manual_review_required",
            }]
            master, matches = fixture(Path(temp), draft, stints, override)
            self.assertEqual(master["cfbd_player_id"], "456")
            self.assertEqual(master["cfbd_linked_player_ids"], "456|123")
            self.assertEqual(
                master["cfbd_match_status"],
                "manual_identity_override_requires_review",
            )
            self.assertEqual(master["cfbd_verified_player_id"], "")
            self.assertEqual(
                {m["target_id"] for m in matches if m.get("target_system") == "cfbd_api"},
                {"123", "456"},
            )

    def test_normalizes_names_and_suffixes(self):
        self.assertEqual(MODULE.norm("A.J. Brown"), "ajbrown")
        self.assertEqual(MODULE.norm_name("Todd Gurley II"), "toddgurley")
        self.assertEqual(MODULE.norm_name("Todd Gurley"), "toddgurley")

    def test_exact_school_candidate_is_review_only_and_slug_is_not_cfbd_id(self):
        with tempfile.TemporaryDirectory() as temp:
            master, matches = fixture(
                Path(temp), self.base_draft(),
                [self.stint()],
            )
            self.assertEqual(master["cfbd_player_id"], "123456")
            self.assertEqual(master["nflverse_cfb_slug"], "test-player-1")
            self.assertEqual(master["cfbd_match_status"], "unique_exact_name_school_candidate")
            self.assertTrue(any(m["target_id"] == "123456" and m["status"] == "candidate_requires_review" for m in matches))

    def test_school_alias_and_unknown_position_are_explicit(self):
        with tempfile.TemporaryDirectory() as temp:
            draft = self.base_draft(college="Ohio St.", pfr_player_name="Alias Player")
            stint = self.stint(player_name="Alias Player", team="Ohio State", position="?")
            master, _ = fixture(Path(temp), draft, [stint])
            self.assertEqual(master["cfbd_player_id"], "123456")
            self.assertEqual(master["cfbd_match_status"], "unique_school_candidate_position_unknown")

    def test_fullback_maps_to_running_back_for_candidate_compatibility(self):
        with tempfile.TemporaryDirectory() as temp:
            draft = self.base_draft(position="FB", pfr_player_name="Fullback Player")
            stint = self.stint(player_name="Fullback Player", position="RB")
            master, _ = fixture(Path(temp), draft, [stint])
            self.assertEqual(master["fantasy_position"], "RB")
            self.assertEqual(master["cfbd_match_status"], "unique_exact_name_school_candidate")

    def test_different_school_candidate_is_flagged_but_not_linked(self):
        with tempfile.TemporaryDirectory() as temp:
            draft = self.base_draft(pfr_player_name="Transfer Player", college="Kentucky")
            stint = self.stint(player_name="Transfer Player", team="Vanderbilt")
            master, matches = fixture(Path(temp), draft, [stint])
            self.assertEqual(master["cfbd_player_id"], "")
            self.assertEqual(master["cfbd_match_status"], "different_school_review")
            self.assertTrue(any(m["target_id"] == "123456" and m["status"] == "manual_review_not_linked" for m in matches))

    def test_accent_and_grambling_school_aliases(self):
        self.assertEqual(MODULE.canonical_school("San José State"), MODULE.canonical_school("San Jose St."))
        self.assertEqual(MODULE.canonical_school("Grambling"), MODULE.canonical_school("Grambling St."))

    def test_same_school_offensive_position_conflict_is_reviewed_not_discarded(self):
        with tempfile.TemporaryDirectory() as temp:
            draft = self.base_draft(
                position="RB", pfr_player_name="Dual Role Player", college="Memphis"
            )
            stint = self.stint(
                player_name="Dual Role Player", team="Memphis", position="WR"
            )
            master, matches = fixture(Path(temp), draft, [stint])
            self.assertEqual(master["cfbd_player_id"], "")
            self.assertEqual(master["cfbd_match_status"], "position_conflict_review")
            self.assertTrue(any(
                m["target_id"] == "123456" and m["status"] == "manual_review_not_linked"
                for m in matches
            ))

    def test_ambiguous_candidates_get_unique_evidence_preference_without_verification(self):
        with tempfile.TemporaryDirectory() as temp:
            draft = self.base_draft(
                pfr_player_name="Evidence Player", college="Utah", position="RB"
            )
            sparse = self.stint(
                player_id="111", player_name="Evidence Player", team="Utah",
                position="RB", season="2022", has_roster_record="True",
                has_stats_record="False", has_usage_record="False",
            )
            strong_2022 = self.stint(
                player_id="222", player_name="Evidence Player", team="Utah",
                position="RB", season="2022", has_roster_record="True",
                has_stats_record="True", has_usage_record="True",
            )
            strong_2023 = self.stint(
                player_id="222", player_name="Evidence Player", team="Utah",
                position="RB", season="2023", has_roster_record="True",
                has_stats_record="True", has_usage_record="True",
            )
            master, matches = fixture(
                Path(temp), draft, [sparse, strong_2022, strong_2023]
            )
            self.assertEqual(master["cfbd_match_status"], "ambiguous_multiple_cfbd_ids")
            self.assertEqual(master["cfbd_player_id"], "")
            self.assertEqual(master["cfbd_preferred_candidate_id"], "222")
            self.assertEqual(master["cfbd_preferred_candidate_status"], "preferred_by_evidence")
            self.assertEqual(master["cfbd_verified_player_id"], "")
            preferred = [
                m for m in matches
                if m.get("target_system") == "cfbd_api"
                and m.get("is_preferred_candidate") == "True"
            ]
            self.assertEqual([m["target_id"] for m in preferred], ["222"])
            self.assertEqual(preferred[0]["stats_seasons"], "2")
            self.assertEqual(preferred[0]["usage_seasons"], "2")

    def test_ambiguous_candidates_with_tied_evidence_remain_without_preference(self):
        with tempfile.TemporaryDirectory() as temp:
            draft = self.base_draft(
                pfr_player_name="Tie Player", college="Utah", position="RB"
            )
            stints = [
                self.stint(
                    player_id=player_id, player_name="Tie Player", team="Utah",
                    position="RB", season=season, has_roster_record="True",
                    has_stats_record="False", has_usage_record="False",
                )
                for player_id in ("111", "222")
                for season in ("2022", "2023")
            ]
            master, matches = fixture(Path(temp), draft, stints)
            self.assertEqual(master["cfbd_match_status"], "ambiguous_multiple_cfbd_ids")
            self.assertEqual(master["cfbd_preferred_candidate_id"], "")
            self.assertEqual(master["cfbd_preferred_candidate_status"], "no_unique_preference")
            self.assertFalse(any(
                m.get("target_system") == "cfbd_api"
                and m.get("is_preferred_candidate") == "True"
                for m in matches
            ))


    def test_single_candidate_with_position_conflict_is_explicitly_flagged(self):
        with tempfile.TemporaryDirectory() as temp:
            draft = self.base_draft(
                pfr_player_name="Position Switch Player", college="Memphis", position="RB"
            )
            stint = self.stint(
                player_name="Position Switch Player", team="Memphis", position="WR"
            )
            master, matches = fixture(Path(temp), draft, [stint])
            self.assertEqual(master["cfbd_match_status"], "position_conflict_review")
            self.assertEqual(master["cfbd_preferred_candidate_id"], "123456")
            self.assertEqual(
                master["cfbd_preferred_candidate_status"],
                "single_candidate_position_conflict",
            )
            self.assertEqual(master["cfbd_verified_player_id"], "")
            candidate = next(
                m for m in matches
                if m.get("target_system") == "cfbd_api"
            )
            self.assertEqual(candidate["preference_status"], "single_candidate_position_conflict")

    def test_known_incompatible_position_is_not_candidate(self):
        with tempfile.TemporaryDirectory() as temp:
            draft = self.base_draft(pfr_player_name="Christian Watson", college="North Dakota State")
            stint = self.stint(
                player_name="Christian Watson", team="North Dakota State", position="DB"
            )
            master, _ = fixture(Path(temp), draft, [stint])
            self.assertEqual(master["cfbd_player_id"], "")
            self.assertEqual(master["cfbd_match_status"], "unmatched")

    def test_defensive_draft_positions_are_out_of_scope_for_cfbd_matching(self):
        with tempfile.TemporaryDirectory() as temp:
            draft = self.base_draft(position="CB")
            master, _ = fixture(Path(temp), draft, [self.stint()])
            self.assertEqual(master["cfbd_match_status"], "not_in_scope")
            self.assertEqual(master["cfbd_candidate_count"], "0")


if __name__ == "__main__":
    unittest.main()
