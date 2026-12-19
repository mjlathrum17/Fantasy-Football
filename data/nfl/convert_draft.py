from __future__ import annotations

import json
import re
from pathlib import Path
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent

FANTASY_POSITIONS = {"QB", "RB", "WR", "TE"}

CANONICAL_COLUMNS = [
    "season",
    "round",
    "nfl_draft_pick",
    "team",
    "player",
    "player_key",
    "pos",
    "draft_age",
    "college",
    "source",
]


def normalize_player_key(name: object) -> str:
    if not isinstance(name, str):
        return ""
    cleaned = name.lower().strip()
    cleaned = re.sub(r"\b(jr\.?|sr\.?|ii|iii|iv|v)\b", "", cleaned)
    cleaned = re.sub(r"[^a-z0-9]+", "", cleaned)
    return cleaned


def _pick_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    lower_map = {col.lower().strip(): col for col in df.columns}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None


def load_and_normalize_csv(path: Path, default_source: str) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=CANONICAL_COLUMNS)

    df = pd.read_csv(path)
    if df.empty:
        return pd.DataFrame(columns=CANONICAL_COLUMNS)

    col_season = _pick_column(df, ["season", "year", "draft_year"])
    col_round = _pick_column(df, ["round", "rnd"])
    col_pick = _pick_column(df, ["nfl_draft_pick", "pick", "overall", "ovr"])
    col_team = _pick_column(df, ["team", "tm", "nfl_team"])
    col_player = _pick_column(df, ["player", "name", "player_name"])
    col_pos = _pick_column(df, ["pos", "position"])
    col_age = _pick_column(df, ["draft_age", "age"])
    col_college = _pick_column(df, ["college", "college/univ", "school"])
    col_source = _pick_column(df, ["source"])

    out = pd.DataFrame()
    out["season"] = pd.to_numeric(df[col_season], errors="coerce") if col_season else pd.NA
    out["round"] = pd.to_numeric(df[col_round], errors="coerce") if col_round else pd.NA
    out["nfl_draft_pick"] = pd.to_numeric(df[col_pick], errors="coerce") if col_pick else pd.NA
    out["team"] = df[col_team].astype(str).str.strip() if col_team else ""
    out["player"] = df[col_player].astype(str).str.strip() if col_player else ""
    out["pos"] = df[col_pos].astype(str).str.strip().str.upper() if col_pos else ""
    out["draft_age"] = pd.to_numeric(df[col_age], errors="coerce") if col_age else pd.NA
    out["college"] = df[col_college].astype(str).str.strip() if col_college else ""
    out["source"] = df[col_source].astype(str).str.strip() if col_source else default_source

    # Infer season from filename if missing
    if out["season"].isna().all():
        match = re.search(r"(20\d{2})", path.name)
        if match:
            out["season"] = int(match.group(1))

    out["player_key"] = out["player"].map(normalize_player_key)
    out = out[out["pos"].isin(FANTASY_POSITIONS)].copy()
    out = out[out["player_key"] != ""].copy()

    out["season"] = out["season"].astype("Int64")
    out["round"] = out["round"].astype("Int64")
    out["nfl_draft_pick"] = out["nfl_draft_pick"].astype("Int64")

    return out[CANONICAL_COLUMNS]


def merge_draft_sources() -> pd.DataFrame:
    sources = [
        (DATA_DIR / "draft_picks.csv", "legacy_draft_picks"),
        (DATA_DIR / "nfl_draft_picks_2025_2026.csv", "pfr_2025_2026_draft"),
    ]

    frames = [load_and_normalize_csv(path, src) for path, src in sources]
    combined = pd.concat(frames, ignore_index=True)

    # Prefer newer/explicit 2025-2026 file on (season, nfl_draft_pick) collisions
    combined["_priority"] = combined["source"].map(
        lambda s: 2 if "2025_2026" in str(s) else 1
    )
    combined = combined.sort_values(
        ["season", "nfl_draft_pick", "_priority"],
        ascending=[True, True, False],
        na_position="last",
    )

    has_pick = combined["nfl_draft_pick"].notna()
    with_pick = combined[has_pick].drop_duplicates(
        subset=["season", "nfl_draft_pick"], keep="first"
    )
    without_pick = combined[~has_pick].drop_duplicates(
        subset=["season", "player_key"], keep="first"
    )

    unified = pd.concat([with_pick, without_pick], ignore_index=True)
    unified = unified.sort_values(
        ["season", "nfl_draft_pick", "player"],
        ascending=[True, True, True],
        na_position="last",
    ).drop(columns=["_priority"], errors="ignore")

    # Attach outcomes if draft_and_outcomes.csv exists
    outcomes_path = DATA_DIR / "draft_and_outcomes.csv"
    if outcomes_path.exists():
        outcomes = pd.read_csv(outcomes_path)
        col_p = _pick_column(outcomes, ["player", "name", "player_name"])
        col_s = _pick_column(outcomes, ["season", "year", "draft_year"])
        if col_p:
            outcomes = outcomes.copy()
            outcomes["player_key"] = outcomes[col_p].map(normalize_player_key)
            join_keys = ["player_key"]
            if col_s:
                outcomes["season"] = pd.to_numeric(outcomes[col_s], errors="coerce").astype("Int64")
                join_keys = ["season", "player_key"]
            keep_cols = [
                c for c in outcomes.columns
                if c not in {"player", "name", "player_name", "pos", "position", "college", "team", "round", "pick", "nfl_draft_pick", "source"}
            ]
            outcomes_slim = outcomes[keep_cols].drop_duplicates(subset=join_keys, keep="first")
            unified = unified.merge(outcomes_slim, on=join_keys, how="left")

    return unified.reset_index(drop=True)


def write_outputs(unified: pd.DataFrame) -> None:
    unified_csv = DATA_DIR / "draft_picks_unified.csv"
    unified.to_csv(unified_csv, index=False)

    manifest = {
        "updated_from": [
            "draft_picks.csv",
            "nfl_draft_picks_2025_2026.csv",
            "draft_and_outcomes.csv",
        ],
        "output": "draft_picks_unified.csv",
        "total_rows": int(len(unified)),
        "seasons": sorted(
            [int(s) for s in unified["season"].dropna().unique().tolist()]
        ),
        "positions": sorted(FANTASY_POSITIONS),
    }
    (DATA_DIR / "draft_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    unified = merge_draft_sources()
    write_outputs(unified)
    print(f"Wrote {len(unified)} rows to data/nfl/draft_picks_unified.csv")


if __name__ == "__main__":
    main()
