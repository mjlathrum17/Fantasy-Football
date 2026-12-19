(function () {
  const ERA_MULTIPLIERS = {
    passing: {
      2008: 0.96, 2009: 0.96, 2010: 0.97, 2011: 0.97, 2012: 0.98, 2013: 0.98,
      2014: 0.99, 2015: 0.99, 2016: 1.00, 2017: 1.00, 2018: 1.00, 2019: 1.00,
      2020: 1.00, 2021: 1.00, 2022: 1.00, 2023: 1.00, 2024: 1.00, 2025: 1.00, 2026: 1.00
    },
    receiving: {
      2008: 0.95, 2009: 0.95, 2010: 0.96, 2011: 0.97, 2012: 0.97, 2013: 0.98,
      2014: 0.99, 2015: 0.99, 2016: 1.00, 2017: 1.00, 2018: 1.00, 2019: 1.00,
      2020: 1.00, 2021: 1.00, 2022: 1.00, 2023: 1.00, 2024: 1.00, 2025: 1.00, 2026: 1.00
    },
    rushing: {
      2008: 0.98, 2009: 0.98, 2010: 0.98, 2011: 0.99, 2012: 0.99, 2013: 0.99,
      2014: 1.00, 2015: 1.00, 2016: 1.00, 2017: 1.00, 2018: 1.00, 2019: 1.00,
      2020: 1.00, 2021: 1.00, 2022: 1.00, 2023: 1.00, 2024: 1.00, 2025: 1.00, 2026: 1.00
    }
  };

  function normName(s) {
    return String(s || '')
      .toLowerCase()
      .replace(/\b(jr|sr|ii|iii|iv|v)\.?$/g, '')
      .replace(/[^a-z0-9]/g, '')
      .trim();
  }

  function splitCsvLine(line) {
    const out = [];
    let cur = '';
    let inQuotes = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (ch === '"') {
        if (inQuotes && line[i + 1] === '"') {
          cur += '"';
          i++;
        } else {
          inQuotes = !inQuotes;
        }
      } else if (ch === ',' && !inQuotes) {
        out.push(cur.trim());
        cur = '';
      } else {
        cur += ch;
      }
    }
    out.push(cur.trim());
    return out;
  }

  function parseSimpleCsv(text) {
    const lines = String(text || '')
      .split(/\r?\n/)
      .filter((l) => l.trim().length > 0);
    if (lines.length < 2) return [];
    const headers = splitCsvLine(lines[0]).map((h) => h.replace(/^"|"$/g, '').trim());
    return lines.slice(1).map((line) => {
      const vals = splitCsvLine(line);
      const row = {};
      headers.forEach((h, idx) => {
        row[h] = (vals[idx] ?? '').replace(/^"|"$/g, '').trim();
      });
      return row;
    });
  }

  function detectFacetFromPath(path, fallback = 'receiving') {
    const p = String(path || '').toLowerCase();
    if (p.includes('passing') || p.includes('pass')) return 'passing';
    if (p.includes('rushing') || p.includes('rush')) return 'rushing';
    if (p.includes('receiving') || p.includes('rec') || p.includes('yprr') || p.includes('drop')) return 'receiving';
    return fallback;
  }

  function detectSeasonFromPath(path, fallback = '2026') {
    const m = String(path || '').match(/\b(200[8-9]|201[0-9]|202[0-9])\b/);
    return m ? m[1] : String(fallback);
  }

  function normalizePath(path) {
    if (!path) return '';
    if (path.startsWith('./') || path.startsWith('data/') || path.startsWith('http')) return path;
    return `./data/pff/${path.replace(/^\/+/, '')}`;
  }

  function getEraMultiplier(facet, season) {
    const yr = Number(season);
    const map = ERA_MULTIPLIERS[facet] || ERA_MULTIPLIERS.receiving;
    if (map[yr] != null) return map[yr];
    if (yr < 2008) return 0.95;
    return 1.0;
  }

  function mergeRecord(storeMap, row, facet, season, sourceLabel) {
    const player = String(row.player || row.player_name || '').trim();
    if (!player) return;
    const rowSeason = String(row.season || season || '').trim();
    const pos = String(row.position || row.pos || '').trim();
    const key = `${facet}::${normName(player)}::${rowSeason}`;

    const existing = storeMap.get(key) || {
      facet,
      player,
      position: pos,
      season: rowSeason,
      metrics: {},
      sources: [],
      eraAdjusted: null
    };

    if (pos && !existing.position) existing.position = pos;
    if (!existing.sources.includes(sourceLabel)) existing.sources.push(sourceLabel);

    Object.entries(row).forEach(([k, v]) => {
      if (k === 'player' || k === 'player_name' || k === 'season') return;
      if (v !== '' && v !== null && v !== undefined) {
        existing.metrics[k] = v;
      }
    });

    const eraMult = getEraMultiplier(facet, rowSeason);
    existing.eraAdjusted = {
      multiplier: eraMult,
      season: rowSeason,
      facet
    };

    storeMap.set(key, existing);
  }

  async function loadCommittedPffData(manifestUrl = './data/pff/manifest.json') {
    const sourcesLoaded = [];
    const mergedMap = new Map();

    try {
      const res = await fetch(manifestUrl, { cache: 'no-store' });
      if (!res.ok) {
        return { records: [], sourcesLoaded, mergedAt: new Date().toISOString() };
      }
      const manifest = await res.json();
      const entries = Array.isArray(manifest)
        ? manifest
        : (Array.isArray(manifest?.files) ? manifest.files : []);

      await Promise.all(
        entries.map(async (entry) => {
          const rawPath = typeof entry === 'string' ? entry : entry?.path;
          if (!rawPath) return;
          const url = normalizePath(rawPath);
          const facet = (typeof entry === 'object' && entry?.facet)
            ? entry.facet
            : detectFacetFromPath(rawPath, 'receiving');
          const season = (typeof entry === 'object' && entry?.season)
            ? String(entry.season)
            : detectSeasonFromPath(rawPath, '2026');

          try {
            const csvRes = await fetch(url, { cache: 'no-store' });
            if (!csvRes.ok) return;
            const text = await csvRes.text();
            const rows = parseSimpleCsv(text);
            if (!rows.length) return;
            sourcesLoaded.push(rawPath);
            rows.forEach((r) => mergeRecord(mergedMap, r, facet, season, rawPath));
          } catch (err) {
            console.warn('PFF CSV fetch skipped:', rawPath, err);
          }
        })
      );
    } catch (err) {
      console.warn('PFF manifest load skipped:', err);
    }

    const records = [...mergedMap.values()];
    return {
      records,
      sourcesLoaded,
      mergedAt: new Date().toISOString()
    };
  }

  async function loadCapitalOverrides() {
    const result = { nflDraft: new Map(), mock2027: new Map() };

    try {
      const res = await fetch('./data/nfl/draft_and_outcomes.csv', { cache: 'no-store' });
      if (res.ok) {
        const rows = parseSimpleCsv(await res.text());
        rows.forEach((r) => {
          const pos = String(r.pos || r.position || '').toUpperCase().trim();
          const key = `${normName(r.player)}::${pos}`;
          if (r.player) result.nflDraft.set(key, r);
        });
      }
    } catch (err) {
      console.warn('draft_and_outcomes.csv not loaded:', err);
    }

    try {
      const res = await fetch('./data/college/mock_capital_2027.csv', { cache: 'no-store' });
      if (res.ok) {
        const rows = parseSimpleCsv(await res.text());
        rows.forEach((r) => {
          const pos = String(r.pos || r.position || '').toUpperCase().trim();
          const key = `${normName(r.player)}::${pos}`;
          if (r.player) result.mock2027.set(key, r);
        });
      }
    } catch (err) {
      console.warn('mock_capital_2027.csv not loaded:', err);
    }

    window.__FF_CAPITAL_OVERRIDES__ = result;
    return result;
  }

  window.PffLoader = {
    parseSimpleCsv,
    loadCommittedPffData,
    loadCapitalOverrides,
    getEraMultiplier,
    normName
  };
})();
