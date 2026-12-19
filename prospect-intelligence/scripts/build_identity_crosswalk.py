#!/usr/bin/env python3
"""Build a conservative, auditable identity crosswalk from local public datasets.

Important: nflverse cfb_player_id/cfb_id are slug-style identifiers, NOT the
numeric CFBD API playerId/id. They must never be joined directly.
"""
from __future__ import annotations
import argparse, csv, json, re
from collections import defaultdict
from pathlib import Path

def norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())

def read_csv(path: Path):
    if not path.is_file():
        raise FileNotFoundError(f"Required local input is missing: {path}")
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def build(data_dir: Path, output_dir: Path, start_year: int = 2015, end_year: int = 2025):
    drafts = [r for r in read_csv(data_dir/"draft_picks.csv")
              if r.get("season","").isdigit() and start_year <= int(r["season"]) <= end_year]
    combine = read_csv(data_dir/"combine.csv")
    nfl_rows = []
    for p in sorted(data_dir.glob("stats_player_reg_*.csv")):
        nfl_rows.extend(read_csv(p))
    stints = read_csv(data_dir.parent/"normalized"/"player_team_stints.csv")

    # NFL season stats are keyed by GSIS ID; aggregate seasons/teams only for presence.
    nfl_ids = defaultdict(set)
    for r in nfl_rows:
        pid = (r.get("player_id") or "").strip()
        if pid:
            nfl_ids[pid].add(r.get("season",""))

    # Combine/draft relationship uses PFR ID. cfb_id and cfb_player_id are
    # slug aliases within nflverse, not numeric CFBD API identifiers.
    combine_by_pfr = defaultdict(list)
    for r in combine:
        key = norm(r.get("pfr_id",""))
        if key: combine_by_pfr[key].append(r)

    # Candidate CFBD matches require exact normalized player name AND school,
    # within the four seasons preceding the NFL draft. No fuzzy auto-merges.
    cfbd_index = defaultdict(list)
    for r in stints:
        name, school = norm(r.get("player_name","")), norm(r.get("team",""))
        season = r.get("season","")
        if name and school and season.isdigit():
            cfbd_index[(name, school)].append(r)

    master, matches, unmatched = [], [], []
    cfbd_id_to_draft = defaultdict(set)
    draft_id_to_cfbd = defaultdict(set)
    status_counts = defaultdict(int)
    for d in drafts:
        year = int(d["season"])
        name = d.get("pfr_player_name","")
        school = d.get("college","")
        pfr = d.get("pfr_player_id","")
        gsis = d.get("gsis_id","")
        cfb_slug = d.get("cfb_player_id","")
        combine_rows = combine_by_pfr.get(norm(pfr), []) if pfr else []
        # Deduplicate identical combine rows; preserve multiple event rows.
        cfbd_candidates = []
        for season in range(year-4, year):
            for s in cfbd_index.get((norm(name), norm(school)), []):
                if int(s["season"]) == season:
                    cfbd_candidates.append(s)
        unique = {(x["player_id"],x["season"],x["team"]):x for x in cfbd_candidates}
        candidate_ids = sorted({x["player_id"] for x in unique.values()})
        if len(candidate_ids) == 1:
            cfbd_status, cfbd_id = "unique_exact_name_school_candidate", candidate_ids[0]
        elif len(candidate_ids) > 1:
            cfbd_status, cfbd_id = "ambiguous_multiple_cfbd_ids", ""
        else:
            cfbd_status, cfbd_id = "unmatched", ""
        if cfbd_id:
            cfbd_id_to_draft[cfbd_id].add(f"{year}:{d.get('pick','')}:{name}")
            draft_id_to_cfbd[f"{year}:{d.get('pick','')}:{name}"].add(cfbd_id)
        nfl_status = "matched_gsis_id" if gsis and gsis in nfl_ids else "no_nfl_stats_match"
        combine_status = "matched_pfr_id" if combine_rows else "no_combine_match"
        key = f"{year}:{d.get('pick','')}:{name}"
        master.append({
            "draft_key":key, "player_name":name, "position":d.get("position",""),
            "draft_year":year, "draft_round":d.get("round",""),
            "overall_pick":d.get("pick",""), "draft_team":d.get("team",""),
            "college":school, "nfl_gsis_id":gsis, "nfl_pfr_id":pfr,
            "nflverse_cfb_slug":cfb_slug, "cfbd_player_id":cfbd_id,
            "cfbd_match_status":cfbd_status, "combine_record_count":len(combine_rows),
            "combine_match_status":combine_status, "nfl_stats_seasons":len(nfl_ids.get(gsis,set())),
            "nfl_stats_match_status":nfl_status,
        })
        status_counts[cfbd_status]+=1
        matches.append({"draft_key":key,"source":"draft_picks","source_id":pfr,
                        "target_system":"nflverse_pfr","target_id":pfr,
                        "match_method":"same_record_pfr_player_id","status":"exact_source_id" if pfr else "missing_id"})
        if cfb_slug:
            matches.append({"draft_key":key,"source":"draft_picks","source_id":cfb_slug,
                            "target_system":"nflverse_cfb_slug","target_id":cfb_slug,
                            "match_method":"slug_alias_only_not_cfbd_api_id","status":"source_alias"})
        if cfbd_id:
            matches.append({"draft_key":key,"source":"cfbd_player_team_stints","source_id":cfbd_id,
                            "target_system":"cfbd_api","target_id":cfbd_id,
                            "match_method":"exact_normalized_name_and_school_within_four_pre_draft_seasons",
                            "status":"candidate_requires_review"})
        else:
            unmatched.append({"draft_key":key,"player_name":name,"college":school,
                              "draft_year":year,"source":"cfbd_player_team_stints",
                              "status":cfbd_status,"candidate_count":len(candidate_ids)})
        if nfl_status != "matched_gsis_id":
            unmatched.append({"draft_key":key,"player_name":name,"college":school,
                              "draft_year":year,"source":"nflverse_player_stats",
                              "status":nfl_status,"candidate_count":0})
        if combine_status != "matched_pfr_id":
            unmatched.append({"draft_key":key,"player_name":name,"college":school,
                              "draft_year":year,"source":"nflverse_combine",
                              "status":combine_status,"candidate_count":0})

    collisions = {pid:sorted(keys) for pid,keys in cfbd_id_to_draft.items() if len(keys)>1}
    audit = {
        "draftClassRange":[start_year,end_year],
        "draftedPlayers":len(master),
        "cfbdCandidateStatuses":dict(sorted(status_counts.items())),
        "playersWithGsisIds":sum(bool(r.get("nfl_gsis_id")) for r in master),
        "playersWithNflStatsMatch":sum(r["nfl_stats_match_status"]=="matched_gsis_id" for r in master),
        "playersWithCombineMatch":sum(r["combine_match_status"]=="matched_pfr_id" for r in master),
        "cfbdIdCollisionsAcrossDraftedPlayers":collisions,
        "warning":"CFBD candidate matches are review candidates, not verified identity links. nflverse cfb slug IDs are not numeric CFBD API IDs.",
        "outputs":["player_identity_master.csv","player_identity_matches.csv","player_identity_unmatched.csv","identity_audit.json"]
    }
    output_dir.mkdir(parents=True,exist_ok=True)
    def write(name,rows,fields):
        with (output_dir/name).open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
    write("player_identity_master.csv",master,list(master[0]) if master else ["draft_key"])
    write("player_identity_matches.csv",matches,["draft_key","source","source_id","target_system","target_id","match_method","status"])
    write("player_identity_unmatched.csv",unmatched,["draft_key","player_name","college","draft_year","source","status","candidate_count"])
    (output_dir/"identity_audit.json").write_text(json.dumps(audit,indent=2)+"\n",encoding="utf-8")
    return audit

def main():
    p=argparse.ArgumentParser(description=__doc__)
    root=Path(__file__).resolve().parents[1]/"private-data"
    p.add_argument("--data-dir",type=Path,default=root/"nflverse")
    p.add_argument("--output-dir",type=Path,default=root/"identity")
    p.add_argument("--start-year",type=int,default=2015)
    p.add_argument("--end-year",type=int,default=2025)
    a=p.parse_args()
    print(json.dumps(build(a.data_dir,a.output_dir,a.start_year,a.end_year),indent=2))
if __name__=="__main__": main()
