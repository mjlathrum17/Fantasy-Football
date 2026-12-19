import pandas as pd

df = pd.read_csv("draft_picks.csv")

# Optional: keep recent draft classes (e.g., 2008+ or 2020+)
df = df[df["season"] >= 2008].copy()

# Normalize position and keep offensive skill positions
df["pos"] = df["position"].replace({"HB": "RB"})
df = df[df["pos"].isin(["QB", "RB", "WR", "TE"])].copy()

# Map to your loader's expected schema
out = pd.DataFrame({
    "player": df["pfr_name"].fillna("").str.strip(),
    "pos": df["pos"],
    "season": df["season"],
    "nfl_draft_pick": df["pick"],
    "nfl_round": df["round"],
    "team": df["team"],
    "outcome_notes": "nflverse_draft_picks",
})

# Deduplicate on normalized player + pos (keep most recent draft entry)
out["_key"] = (
    out["player"]
    .str.lower()
    .str.replace(r"[^a-z0-9 ]", "", regex=True)
    .str.replace(r"\s+", " ", regex=True)
    .str.strip()
    + "::"
    + out["pos"]
)
out = out.sort_values("season").drop_duplicates(subset=["_key"], keep="last").drop(columns=["_key"])

out.to_csv("draft_and_outcomes.csv", index=False)
print(f"Wrote {len(out)} rows")