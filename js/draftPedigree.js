const NORM_SUFFIX_RE = /\b(jr|sr|ii|iii|iv|v)\b/g;

export function normalizePlayerKey(name = "") {
  return String(name)
    .toLowerCase()
    .replace(NORM_SUFFIX_RE, "")
    .replace(/[^a-z0-9]+/g, "")
    .trim();
}

function parseCsvRows(csvText) {
  const lines = csvText.trim().split(/\r?\n/);
  if (lines.length < 2) return [];
  const headers = splitCsvLine(lines[0]);
  return lines.slice(1).map((line) => {
    const vals = splitCsvLine(line);
    const row = {};
    headers.forEach((h, i) => {
      row[h.trim()] = (vals[i] ?? "").trim();
    });
    return row;
  });
}

function splitCsvLine(line) {
  const out = [];
  let cur = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        cur += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === "," && !inQuotes) {
      out.push(cur);
      cur = "";
    } else {
      cur += ch;
    }
  }
  out.push(cur);
  return out;
}

export async function loadDraftPedigreeMap(csvPath = "./data/nfl/draft_picks_unified.csv") {
  const res = await fetch(csvPath, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Failed to load draft pedigree CSV (${res.status}): ${csvPath}`);
  }
  const text = await res.text();
  const rows = parseCsvRows(text);

  const bySeasonAndKey = new Map();
  const latestByKey = new Map();

  for (const r of rows) {
    const key = r.player_key || normalizePlayerKey(r.player);
    if (!key) continue;
    const season = Number(r.season) || null;
    const record = {
      player: r.player,
      pos: r.pos,
      season,
      round: r.round ? Number(r.round) : null,
      pick: r.nfl_draft_pick ? Number(r.nfl_draft_pick) : null,
      team: r.team || "",
      draftAge: r.draft_age ? Number(r.draft_age) : null,
      college: r.college || "",
      source: r.source || "",
    };

    if (season !== null) {
      bySeasonAndKey.set(`${season}:${key}`, record);
    }
    const prev = latestByKey.get(key);
    if (!prev || (season ?? 0) >= (prev.season ?? 0)) {
      latestByKey.set(key, record);
    }
  }

  return {
    getDraftPick(playerName, season = null) {
      const key = normalizePlayerKey(playerName);
      if (!key) return null;
      if (season !== null && bySeasonAndKey.has(`${season}:${key}`)) {
        return bySeasonAndKey.get(`${season}:${key}`);
      }
      return latestByKey.get(key) ?? null;
    },
    size: latestByKey.size,
  };
}
