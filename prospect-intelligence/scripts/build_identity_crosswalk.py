#!/usr/bin/env python3
"""Build an auditable college-to-NFL identity crosswalk from local public datasets.

nflverse cfb_player_id/cfb_id are slug-style aliases, not numeric CFBD API IDs.
All CFBD links remain candidates requiring review; this script never verifies identity.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path


OFFENSIVE_POSITIONS = {"QB", "RB", "FB", "WR", "TE"}
UNKNOWN_POSITIONS = {"", "?", "UNKNOWN", "N/A", "NA"}

# Conservative aliases observed in the local draft/CFBD comparison.
# Miami (OH) intentionally remains distinct from Miami (FL)/Miami.
SCHOOL_ALIAS_GROUPS = [
    ("ohio state", ["ohio st.", "ohio st", "ohio state"]),
    ("penn state", ["penn st.", "penn st", "penn state"]),
    ("miami", ["miami (fl)", "miami fl", "miami"]),
    ("florida state", ["florida st.", "florida st", "florida state"]),
    ("ole miss", ["mississippi", "ole miss"]),
    ("mississippi state", ["mississippi st.", "mississippi st", "mississippi state"]),
    ("nc state", ["north carolina st.", "north carolina st", "nc state"]),
    ("michigan state", ["michigan st.", "michigan st", "michigan state"]),
    ("boston college", ["boston col.", "boston col", "boston college"]),
    ("kansas state", ["kansas st.", "kansas st", "kansas state"]),
    ("oklahoma state", ["oklahoma st.", "oklahoma st", "oklahoma state"]),
    ("arizona state", ["arizona st.", "arizona st", "arizona state"]),
    ("oregon state", ["oregon st.", "oregon st", "oregon state"]),
    ("ucf", ["central florida", "ucf"]),
    ("boise state", ["boise st.", "boise st", "boise state"]),
    ("washington state", ["washington st.", "washington st", "washington state"]),
    ("iowa state", ["iowa st.", "iowa st", "iowa state"]),
    ("san diego state", ["san diego st.", "san diego st", "san diego state"]),
    ("colorado state", ["colorado st.", "colorado st", "colorado state"]),
    ("uconn", ["connecticut", "uconn"]),
    ("fresno state", ["fresno st.", "fresno st", "fresno state"]),
    ("south dakota state", ["south dakota st.", "south dakota st", "south dakota state"]),
    ("app state", ["appalachian st.", "appalachian st", "app state"]),
    ("uab", ["ala-birmingham", "alabama-birmingham", "uab"]),
    ("san jose state", ["san jose st.", "san jose st", "san jose state"]),
    ("grambling", ["grambling st.", "grambling st", "grambling"]),
    ("utah state", ["utah st.", "utah st", "utah state"]),
    ("north dakota state", ["north dakota st.", "north dakota st", "north dakota state"]),
    ("utsa", ["texas-san antonio", "utsa"]),
    ("utep", ["texas-el paso", "utep"]),
    ("youngstown state", ["youngstown st.", "youngstown st", "youngstown state"]),
    ("montana state", ["montana st.", "montana st", "montana state"]),
    ("texas state", ["texas st.", "texas st", "texas state"]),
    ("illinois state", ["illinois st.", "illinois st", "illinois state"]),
    ("middle tennessee", ["middle tenn. st.", "middle tenn st", "middle tennessee"]),
    ("ul monroe", ["la-monroe", "ul monroe"]),
    ("sam houston", ["sam houston st.", "sam houston st", "sam houston"]),
    ("georgia state", ["georgia st.", "georgia st", "georgia state"]),
    ("new mexico state", ["new mexico st.", "new mexico st", "new mexico state"]),
    ("southeast missouri state", ["se missouri st.", "se missouri st", "southeast missouri state"]),
    ("ball state", ["ball st.", "ball st", "ball state"]),
    ("sacramento state", ["sacramento st.", "sacramento st", "sacramento state"]),
]


def norm(value: str) -> str:
    """General punctuation-insensitive normalization."""
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]", "", value.lower())


def norm_name(value: str) -> str:
    """Normalize names and remove common generational suffixes."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()
    parts = cleaned.split()
    while parts and parts[-1] in {"jr", "sr", "ii", "iii", "iv", "v"}:
        parts.pop()
    return "".join(parts)


def canonical_school(value: str) -> str:
    key = norm(value)
    for canonical, aliases in SCHOOL_ALIAS_GROUPS:
        if key == norm(canonical) or key in {norm(alias) for alias in aliases}:
            return norm(canonical)
    return key


def fantasy_position(value: str) -> str:
    position = (value or "").strip().upper()
    return "RB" if position == "FB" else position


def position_compatibility(draft_position: str, cfbd_position: str) -> str:
    """Return compatible, unknown, or incompatible."""
    cfbd = (cfbd_position or "").strip().upper()
    if cfbd in UNKNOWN_POSITIONS:
        return "unknown"
    if cfbd not in OFFENSIVE_POSITIONS:
        return "incompatible"
    return "compatible" if fantasy_position(draft_position) == fantasy_position(cfbd) else "incompatible"


def candidate_evidence(rows, draft_school_key: str, draft_position: str):
    """Summarize evidence per candidate without treating it as identity verification."""
    grouped = defaultdict(list)
    for item in rows:
        row = item[0] if isinstance(item, tuple) else item
        grouped[row["player_id"]].append(row)

    evidence = {}
    for player_id, records in grouped.items():
        unique = {
            (r.get("season", ""), r.get("team", "")): r
            for r in records
        }
        values = list(unique.values())
        seasons = {r.get("season", "") for r in values if r.get("season", "")}
        school_seasons = {
            r.get("season", "") for r in values
            if r.get("season", "") and canonical_school(r.get("team", "")) == draft_school_key
        }
        stats_seasons = {
            r.get("season", "") for r in values
            if str(r.get("has_stats_record", "")).strip().lower() in {"true", "1", "yes"}
        }
        usage_seasons = {
            r.get("season", "") for r in values
            if str(r.get("has_usage_record", "")).strip().lower() in {"true", "1", "yes"}
        }
        roster_seasons = {
            r.get("season", "") for r in values
            if str(r.get("has_roster_record", "")).strip().lower() in {"true", "1", "yes"}
        }
        positions = sorted({
            (r.get("position") or "").strip().upper() or "UNKNOWN"
            for r in values
        })
        compatible_seasons = {
            r.get("season", "") for r in values
            if r.get("season", "")
            and position_compatibility(draft_position, r.get("position", "")) != "incompatible"
        }
        evidence[player_id] = {
            "candidate_seasons": len(seasons),
            "school_match_seasons": len(school_seasons),
            "stats_seasons": len(stats_seasons),
            "usage_seasons": len(usage_seasons),
            "roster_seasons": len(roster_seasons),
            "compatible_position_seasons": len(compatible_seasons),
            "position_values": "|".join(positions),
        }
    return evidence


def preferred_candidate(evidence):
    """Return a uniquely strongest candidate; ties intentionally remain unresolved."""
    if not evidence:
        return "", "no_candidate", "No CFBD candidate records were found."

    def score(item):
        values = item[1]
        return (
            values["school_match_seasons"],
            values["compatible_position_seasons"],
            values["stats_seasons"],
            values["usage_seasons"],
            values["roster_seasons"],
            values["candidate_seasons"],
        )

    ranked = sorted(evidence.items(), key=score, reverse=True)
    if len(ranked) == 1:
        candidate_id, values = ranked[0]
        if values["compatible_position_seasons"] == 0 and values["candidate_seasons"] > 0:
            return (
                candidate_id,
                "single_candidate_position_conflict",
                "Only one candidate ID was found, but its known college position conflicts with the NFL fantasy position.",
            )
        return candidate_id, "single_candidate", "Only one candidate ID was found."
    best_score = score(ranked[0])
    tied = [item for item in ranked if score(item) == best_score]
    if len(tied) > 1:
        return "", "no_unique_preference", "Top candidates have identical evidence scores."
    return (
        ranked[0][0],
        "preferred_by_evidence",
        "Highest evidence score: school coverage, position compatibility, stats, usage, roster, then seasons.",
    )


def read_csv(path: Path):
    if not path.is_file():
        raise FileNotFoundError(f"Required local input is missing: {path}")
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def build(
    data_dir: Path,
    output_dir: Path,
    start_year: int = 2015,
    end_year: int = 2025,
    identity_overrides_path: Path | None = None,
):
    drafts = [
        r for r in read_csv(data_dir / "draft_picks.csv")
        if r.get("season", "").isdigit() and start_year <= int(r["season"]) <= end_year
    ]
    combine = read_csv(data_dir / "combine.csv")
    nfl_rows = []
    for path in sorted(data_dir.glob("stats_player_reg_*.csv")):
        nfl_rows.extend(read_csv(path))
    stints = read_csv(data_dir.parent / "normalized" / "player_team_stints.csv")
    if identity_overrides_path is None:
        identity_overrides_path = (
            Path(__file__).resolve().parents[1]
            / "identity"
            / "cfbd_identity_overrides.csv"
        )
    overrides = {
        row["draft_key"]: row
        for row in read_csv(identity_overrides_path)
        if row.get("draft_key")
    } if identity_overrides_path.is_file() else {}

    # NFL regular-season statistics use GSIS IDs; keep presence/seasons separate
    # from college identity matching.
    nfl_ids = defaultdict(set)
    for row in nfl_rows:
        player_id = (row.get("player_id") or "").strip()
        if player_id:
            nfl_ids[player_id].add(row.get("season", ""))

    combine_by_pfr = defaultdict(list)
    for row in combine:
        pfr_key = norm(row.get("pfr_id", ""))
        if pfr_key:
            combine_by_pfr[pfr_key].append(row)

    # Index all CFBD stints by normalized name and season. School and position
    # evidence are evaluated separately so transfer candidates can be surfaced
    # for manual review without being silently accepted.
    cfbd_by_name = defaultdict(set)
    cfbd_by_id = defaultdict(list)
    for row in stints:
        name = norm_name(row.get("player_name", ""))
        season = row.get("season", "")
        player_id = (row.get("player_id") or "").strip()
        if player_id and season.isdigit():
            cfbd_by_id[player_id].append(row)
            if name:
                cfbd_by_name[name].add(player_id)

    master, matches, unmatched = [], [], []
    cfbd_id_to_draft = defaultdict(set)
    status_counts = defaultdict(int)
    offensive_count = 0
    review_candidate_players = 0

    for draft in drafts:
        year = int(draft["season"])
        name = draft.get("pfr_player_name", "")
        school = draft.get("college", "")
        draft_position = (draft.get("position") or "").strip().upper()
        pfr = draft.get("pfr_player_id", "")
        gsis = draft.get("gsis_id", "")
        cfb_slug = draft.get("cfb_player_id", "")

        combine_rows = combine_by_pfr.get(norm(pfr), []) if pfr else []
        nfl_seasons = nfl_ids.get(gsis, set()) if gsis else set()
        nfl_status = "matched_gsis_id" if nfl_seasons else "no_nfl_stats_match"
        combine_status = "matched_pfr_id" if combine_rows else "no_combine_match"

        cfbd_status = "not_in_scope"
        cfbd_id = ""
        cfbd_candidate_count = 0
        cfbd_match_method = "not_applicable"
        eligible_rows = []
        candidate_rows_for_evidence = []
        cfbd_preferred_candidate_id = ""
        cfbd_preferred_candidate_status = "no_candidate"
        cfbd_preferred_candidate_reason = "No CFBD candidate records were found."
        candidate_evidence_by_id = {}

        if draft_position in OFFENSIVE_POSITIONS:
            offensive_count += 1
            eligible_rows = []
            position_conflict_rows = []

            # nflverse's CFB slug can preserve a commonly used name that differs
            # from the draft/PFR display name (for example, Mitch vs Mitchell
            # Trubisky). Use both independently sourced name keys to discover
            # candidate CFBD IDs, then evaluate every pre-draft stint for those
            # IDs. This avoids dropping a player's statistical seasons merely
            # because CFBD changed the display name between seasons.
            name_keys = {norm_name(name)}
            slug_name = re.sub(r"-\\d+$", "", (cfb_slug or "").strip().lower())
            slug_key = norm_name(slug_name.replace("-", " "))
            if slug_key:
                name_keys.add(slug_key)
            candidate_ids = set()
            for name_key in name_keys:
                candidate_ids.update(cfbd_by_name.get(name_key, set()))

            for candidate_id in candidate_ids:
                for row in cfbd_by_id.get(candidate_id, []):
                    season = row.get("season", "")
                    if not season.isdigit() or not (year - 4 <= int(season) < year):
                        continue
                    compatibility = position_compatibility(draft_position, row.get("position", ""))
                    if compatibility != "incompatible":
                        eligible_rows.append((row, compatibility))
                    elif (row.get("position", "").strip().upper() in OFFENSIVE_POSITIONS
                          and fantasy_position(row.get("position", "")) != fantasy_position(draft_position)):
                        position_conflict_rows.append(row)

            # Deduplicate repeated records for the same CFBD player/team/season.
            unique_rows = {}
            for row, compatibility in eligible_rows:
                key = (row["player_id"], row.get("season", ""), row.get("team", ""))
                unique_rows[key] = (row, compatibility)
            eligible_rows = list(unique_rows.values())

            draft_school_key = canonical_school(school)
            school_rows = [
                (row, compatibility) for row, compatibility in eligible_rows
                if canonical_school(row.get("team", "")) == draft_school_key
            ]
            school_ids = sorted({row["player_id"] for row, _ in school_rows})
            known_compatible_ids = {
                row["player_id"] for row, compatibility in school_rows
                if compatibility == "compatible"
            }
            unknown_position_ids = {
                row["player_id"] for row, compatibility in school_rows
                if compatibility == "unknown"
            } - known_compatible_ids
            alias_used = any(
                norm(row.get("team", "")) != norm(school)
                for row, _ in school_rows
            )

            if len(school_ids) == 1:
                cfbd_id = school_ids[0]
                if cfbd_id in unknown_position_ids:
                    cfbd_status = "unique_school_candidate_position_unknown"
                    cfbd_match_method = "name_school_alias_or_exact_position_unknown"
                elif alias_used:
                    cfbd_status = "unique_school_alias_candidate"
                    cfbd_match_method = "name_and_canonical_school_alias"
                else:
                    cfbd_status = "unique_exact_name_school_candidate"
                    cfbd_match_method = "exact_name_and_school"
                cfbd_candidate_count = 1
                cfbd_id_to_draft[cfbd_id].add(
                    f"{year}:{draft.get('pick', '')}:{name}"
                )
            elif len(school_ids) > 1:
                cfbd_status = "ambiguous_multiple_cfbd_ids"
                cfbd_candidate_count = len(school_ids)
                cfbd_match_method = "multiple_name_school_candidates"
            elif not school_ids and position_conflict_rows:
                conflict_school_rows = [
                    row for row in position_conflict_rows
                    if canonical_school(row.get("team", "")) == draft_school_key
                ]
                if conflict_school_rows:
                    conflict_ids = sorted({row["player_id"] for row in conflict_school_rows})
                    cfbd_candidate_count = len(conflict_ids)
                    cfbd_status = "position_conflict_review"
                    cfbd_match_method = "same_name_school_offensive_position_conflict"
                    review_candidate_players += 1
                else:
                    other_school_ids = sorted({row["player_id"] for row, _ in eligible_rows})
                    cfbd_candidate_count = len(other_school_ids)
                    if len(other_school_ids) == 1:
                        cfbd_status = "different_school_review"
                        cfbd_match_method = "same_name_compatible_position_different_school"
                        review_candidate_players += 1
                    elif len(other_school_ids) > 1:
                        cfbd_status = "ambiguous_different_school_review"
                        cfbd_match_method = "multiple_same_name_position_candidates_different_schools"
                        review_candidate_players += 1
                    else:
                        cfbd_status = "unmatched"
                        cfbd_match_method = "no_eligible_candidate"
            else:
                other_school_ids = sorted({
                    row["player_id"] for row, _ in eligible_rows
                })
                cfbd_candidate_count = len(other_school_ids)
                if len(other_school_ids) == 1:
                    cfbd_status = "different_school_review"
                    cfbd_match_method = "same_name_compatible_position_different_school"
                    review_candidate_players += 1
                elif len(other_school_ids) > 1:
                    cfbd_status = "ambiguous_different_school_review"
                    cfbd_match_method = "multiple_same_name_position_candidates_different_schools"
                    review_candidate_players += 1
                else:
                    cfbd_status = "unmatched"
                    cfbd_match_method = "no_eligible_candidate"

            if cfbd_id:
                candidate_rows_for_evidence = school_rows
            elif cfbd_status == "position_conflict_review":
                candidate_rows_for_evidence = [
                    (row, "position_conflict") for row in position_conflict_rows
                    if canonical_school(row.get("team", "")) == draft_school_key
                ]
            else:
                candidate_rows_for_evidence = eligible_rows

            candidate_evidence_by_id = candidate_evidence(
                candidate_rows_for_evidence, draft_school_key, draft_position
            )
            (
                cfbd_preferred_candidate_id,
                cfbd_preferred_candidate_status,
                cfbd_preferred_candidate_reason,
            ) = preferred_candidate(candidate_evidence_by_id)

        key = f"{year}:{draft.get('pick', '')}:{name}"
        linked_cfbd_ids = [cfbd_id] if cfbd_id else []
        override = overrides.get(key)
        if override:
            override_ids = [
                value.strip()
                for value in (override.get("cfbd_player_ids") or "").split("|")
                if value.strip()
            ]
            if not override_ids or len(set(override_ids)) != len(override_ids):
                raise ValueError(f"Invalid CFBD identity override IDs for {key}")
            eligible_override_ids = {
                row["player_id"] for row in stints
                if row.get("player_id") in set(override_ids)
                and row.get("season", "").isdigit()
                and year - 4 <= int(row["season"]) < year
            }
            missing_ids = sorted(set(override_ids) - eligible_override_ids)
            if missing_ids:
                raise ValueError(
                    f"CFBD identity override IDs missing eligible season rows for {key}: "
                    + ", ".join(missing_ids)
                )
            linked_cfbd_ids = override_ids
            cfbd_id = override_ids[0]
            cfbd_status = "manual_identity_override_requires_review"
            cfbd_match_method = "audited_manual_multi_id_identity_override"
            cfbd_candidate_count = len(override_ids)
            cfbd_preferred_candidate_id = cfbd_id
            cfbd_preferred_candidate_status = "manual_override_primary_candidate"
            cfbd_preferred_candidate_reason = (
                override.get("evidence", "").strip()
                or "Explicitly reviewed source-ID reconciliation; still requires independent verification."
            )
            override_rows = [
                (row, position_compatibility(draft_position, row.get("position", "")))
                for row in stints
                if row.get("player_id") in set(override_ids)
                and row.get("season", "").isdigit()
                and year - 4 <= int(row["season"]) < year
            ]
            candidate_evidence_by_id = candidate_evidence(
                override_rows, canonical_school(school), draft_position
            )
            for override_id in override_ids:
                cfbd_id_to_draft[override_id].add(key)

        master.append({
            "draft_key": key,
            "player_name": name,
            "position": draft_position,
            "fantasy_position": fantasy_position(draft_position),
            "draft_year": year,
            "draft_round": draft.get("round", ""),
            "overall_pick": draft.get("pick", ""),
            "draft_team": draft.get("team", ""),
            "college": school,
            "nfl_gsis_id": gsis,
            "nfl_pfr_id": pfr,
            "nflverse_cfb_slug": cfb_slug,
            "cfbd_player_id": cfbd_id,
            "cfbd_linked_player_ids": "|".join(linked_cfbd_ids),
            "cfbd_identity_override_status": (
                "manual_review_required" if override else ""
            ),
            "cfbd_match_status": cfbd_status,
            "cfbd_match_method": cfbd_match_method,
            "cfbd_candidate_count": cfbd_candidate_count,
            "cfbd_preferred_candidate_id": cfbd_preferred_candidate_id,
            "cfbd_preferred_candidate_status": cfbd_preferred_candidate_status,
            "cfbd_preferred_candidate_reason": cfbd_preferred_candidate_reason,
            "cfbd_verified_player_id": "",
            "combine_record_count": len(combine_rows),
            "combine_match_status": combine_status,
            "nfl_stats_seasons": len(nfl_seasons),
            "nfl_stats_match_status": nfl_status,
        })
        status_counts[cfbd_status] += 1

        matches.append({
            "draft_key": key, "source": "draft_picks", "source_id": pfr,
            "target_system": "nflverse_pfr", "target_id": pfr,
            "match_method": "same_record_pfr_player_id",
            "status": "exact_source_id" if pfr else "missing_id",
        })
        if cfb_slug:
            matches.append({
                "draft_key": key, "source": "draft_picks", "source_id": cfb_slug,
                "target_system": "nflverse_cfb_slug", "target_id": cfb_slug,
                "match_method": "slug_alias_only_not_cfbd_api_id", "status": "source_alias",
            })

        if linked_cfbd_ids:
            for linked_id in linked_cfbd_ids:
                evidence = candidate_evidence_by_id.get(linked_id, {})
                matches.append({
                    "draft_key": key, "source": "cfbd_player_team_stints",
                    "source_id": linked_id, "target_system": "cfbd_api",
                    "target_id": linked_id, "match_method": cfbd_match_method,
                    "status": (
                        "manual_override_requires_review" if override
                        else "candidate_requires_review"
                    ),
                    **evidence,
                    "is_preferred_candidate": cfbd_preferred_candidate_id == linked_id,
                    "preference_status": cfbd_preferred_candidate_status,
                })
        elif draft_position in OFFENSIVE_POSITIONS:
            # Keep different-school candidates visible without assigning them
            # to the master identity record.
            candidate_rows = eligible_rows
            if cfbd_status == "position_conflict_review":
                candidate_rows = [
                    (row, "position_conflict") for row in position_conflict_rows
                    if canonical_school(row.get("team", "")) == canonical_school(school)
                ]
            candidate_ids = sorted({
                row["player_id"]
                for row, compatibility in candidate_rows
            })
            for candidate_id in candidate_ids:
                evidence = candidate_evidence_by_id.get(candidate_id, {})
                matches.append({
                    "draft_key": key, "source": "cfbd_player_team_stints",
                    "source_id": candidate_id, "target_system": "cfbd_api",
                    "target_id": candidate_id, "match_method": cfbd_match_method,
                    "status": "manual_review_not_linked",
                    **evidence,
                    "is_preferred_candidate": cfbd_preferred_candidate_id == candidate_id,
                    "preference_status": cfbd_preferred_candidate_status,
                })
            unmatched.append({
                "draft_key": key, "player_name": name, "college": school,
                "draft_year": year, "source": "cfbd_player_team_stints",
                "status": cfbd_status, "candidate_count": cfbd_candidate_count,
            })

        if nfl_status != "matched_gsis_id":
            unmatched.append({
                "draft_key": key, "player_name": name, "college": school,
                "draft_year": year, "source": "nflverse_player_stats",
                "status": nfl_status, "candidate_count": 0,
            })
        if combine_status != "matched_pfr_id":
            unmatched.append({
                "draft_key": key, "player_name": name, "college": school,
                "draft_year": year, "source": "nflverse_combine",
                "status": combine_status, "candidate_count": 0,
            })

    collisions = {
        player_id: sorted(keys)
        for player_id, keys in cfbd_id_to_draft.items()
        if len(keys) > 1
    }
    audit = {
        "draftClassRange": [start_year, end_year],
        "draftedPlayers": len(master),
        "offensiveDraftedPlayers": offensive_count,
        "cfbdCandidateStatuses": dict(sorted(status_counts.items())),
        "playersWithGsisIds": sum(bool(row.get("nfl_gsis_id")) for row in master),
        "playersWithNflStatsMatch": sum(
            row["nfl_stats_match_status"] == "matched_gsis_id" for row in master
        ),
        "playersWithCombineMatch": sum(
            row["combine_match_status"] == "matched_pfr_id" for row in master
        ),
        "differentSchoolReviewPlayers": review_candidate_players,
        "cfbdIdCollisionsAcrossDraftedPlayers": collisions,
        "playersWithPreferredCfbdCandidate": sum(
            bool(row["cfbd_preferred_candidate_id"]) for row in master
        ),
        "playersWithoutUniquePreferredCfbdCandidate": sum(
            row["cfbd_preferred_candidate_status"] == "no_unique_preference"
            for row in master
        ),
        "playersWithVerifiedCfbdIdentity": sum(
            bool(row["cfbd_verified_player_id"]) for row in master
        ),
        "playersWithManualIdentityOverrides": sum(
            row.get("cfbd_identity_override_status") == "manual_review_required"
            for row in master
        ),
        "warning": (
            "CFBD links are review candidates, never verified identity links. "
            "Different-school candidates are reported for manual review and are "
            "not assigned to cfbd_player_id. nflverse CFB slug IDs are not numeric "
            "CFBD API IDs. Defensive draft positions are outside CFBD matching scope."
        ),
        "outputs": [
            "player_identity_master.csv",
            "player_identity_matches.csv",
            "player_identity_unmatched.csv",
            "identity_audit.json",
        ],
    }

    output_dir.mkdir(parents=True, exist_ok=True)

    def write_csv(filename, rows, fields):
        with (output_dir / filename).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    write_csv("player_identity_master.csv", master, list(master[0]) if master else ["draft_key"])
    write_csv(
        "player_identity_matches.csv", matches,
        [
            "draft_key", "source", "source_id", "target_system", "target_id",
            "match_method", "status", "candidate_seasons", "school_match_seasons",
            "compatible_position_seasons", "stats_seasons", "usage_seasons",
            "roster_seasons", "position_values", "is_preferred_candidate",
            "preference_status",
        ],
    )
    write_csv(
        "player_identity_unmatched.csv", unmatched,
        ["draft_key", "player_name", "college", "draft_year", "source", "status", "candidate_count"],
    )
    (output_dir / "identity_audit.json").write_text(
        json.dumps(audit, indent=2) + "\n", encoding="utf-8"
    )
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[1] / "private-data"
    parser.add_argument("--data-dir", type=Path, default=root / "nflverse")
    parser.add_argument("--output-dir", type=Path, default=root / "identity")
    parser.add_argument("--start-year", type=int, default=2015)
    parser.add_argument("--end-year", type=int, default=2025)
    args = parser.parse_args()
    print(json.dumps(build(args.data_dir, args.output_dir, args.start_year, args.end_year), indent=2))


if __name__ == "__main__":
    main()
