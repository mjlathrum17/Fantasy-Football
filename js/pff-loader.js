/* js/pff-loader.js
 * Full standalone PFF manifest loader, merge engine, entity normalizer,
 * and within-(position x season) era-normalization utility.
 */
(function (global) {
  'use strict';

  const HEADER_ALIASES = {
    player: 'player',
    player_name: 'player',
    name: 'player',
    season: 'season',
    year: 'season',
    position: 'position',
    pos: 'position',
    team: 'team_name',
    team_name: 'team_name',
    yprr: 'yprr',
    yards_per_route_run: 'yprr',
    yprr_calc: 'yprr',
    drop_rate: 'drop_rate',
    drops_rate: 'drop_rate',
    drop_pct: 'drop_rate',
    grades_offense: 'grades_offense',
    offense_grade: 'grades_offense',
    grades_pass_route: 'grades_pass_route',
    route_grade: 'grades_pass_route',
    grades_run: 'grades_run',
    run_grade: 'grades_run',
    grades_pass: 'grades_pass',
    pass_grade: 'grades_pass',
    routes: 'routes',
    targets: 'targets',
    receptions: 'receptions',
    rec: 'receptions',
    attempts: 'attempts',
    att: 'attempts',
    yards: 'yards',
    yds: 'yards'
  };

  function normalizeHeader(rawHeader) {
    const cleaned = String(rawHeader || '')
      .trim()
      .toLowerCase()
      .replace(/^\uFEFF/, '')
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '');
    return HEADER_ALIASES[cleaned] || cleaned;
  }

  function normalizePlayerKey(name) {
    return String(name || '')
      .toLowerCase()
      .replace(/[^a-z0-9\s]/g, ' ')
      .replace(/\b(jr|sr|ii|iii|iv|v)\b/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function coerceValue(val) {
    const trimmed = String(val ?? '').trim();
    if (trimmed === '' || trimmed.toLowerCase() === 'na' || trimmed.toLowerCase() === 'null') {
      return null;
    }
    const num = Number(trimmed.replace(/,/g, ''));
    return Number.isFinite(num) ? num : trimmed;
  }

  function parseSimpleCsv(csvText) {
    const text = String(csvText || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n');
    const rows = [];
    let row = [];
    let field = '';
    let inQuotes = false;

    for (let i = 0; i < text.length; i += 1) {
      const ch = text[i];
      const next = text[i + 1];

      if (inQuotes) {
        if (ch === '"' && next === '"') {
          field += '"';
          i += 1;
        } else if (ch === '"') {
          inQuotes = false;
        } else {
          field += ch;
        }
      } else if (ch === '"') {
        inQuotes = true;
      } else if (ch === ',') {
        row.push(field);
        field = '';
      } else if (ch === '\n') {
        row.push(field);
        if (row.some((cell) => String(cell).trim() !== '')) {
          rows.push(row);
        }
        row = [];
        field = '';
      } else {
        field += ch;
      }
    }

    if (field.length > 0 || row.length > 0) {
      row.push(field);
      if (row.some((cell) => String(cell).trim() !== '')) {
        rows.push(row);
      }
    }

    if (rows.length < 2) return [];

    const headers = rows[0].map(normalizeHeader);
    const records = [];

    for (let r = 1; r < rows.length; r += 1) {
      const cells = rows[r];
      const obj = {};
      for (let c = 0; c < headers.length; c += 1) {
        const key = headers[c];
        if (!key) continue;
        const val = coerceValue(cells[c]);
        if (val !== null && (obj[key] === undefined || obj[key] === null)) {
          obj[key] = val;
        }
      }
      if (obj.player) {
        records.push(obj);
      }
    }

    return records;
  }

  function createPffStore() {
    return {
      recordsByKey: new Map(),
      sourcesLoaded: [],
      errors: []
    };
  }

  function mergePffRows(store, rows, meta) {
    const facet = String(meta.facet || 'unknown').toLowerCase();
    const source = String(meta.source || 'summary').toLowerCase();
    const seasonFallback = Number(meta.season) || null;

    rows.forEach((rawRow) => {
      const season = Number(rawRow.season) || seasonFallback;
      const normPlayer = normalizePlayerKey(rawRow.player);
      if (!normPlayer || !season) return;

      const compositeKey = `${normPlayer}::${season}::${facet}`;
      const existing = store.recordsByKey.get(compositeKey) || {
        key: compositeKey,
        normalized_player: normPlayer,
        player: rawRow.player,
        season,
        facet,
        position: rawRow.position || null,
        sources: [],
        metrics: {},
        provenance: {}
      };

      if (!existing.sources.includes(source)) {
        existing.sources.push(source);
      }
      if (rawRow.position && !existing.position) {
        existing.position = rawRow.position;
      }

      Object.entries(rawRow).forEach(([col, value]) => {
        if (value === null || value === undefined || col === 'player') return;
        if (col === 'season' || col === 'position') return;

        const isPrimarySummary = source === 'summary' || source === facet;
        const alreadyHasValue =
          existing.metrics[col] !== undefined && existing.metrics[col] !== null;

        if (!alreadyHasValue || isPrimarySummary || source === 'yprr' || source === 'drop_rate') {
          existing.metrics[col] = value;
          existing.provenance[col] = {
            source,
            season,
            facet,
            file: meta.path || null
          };
        }
      });

      store.recordsByKey.set(compositeKey, existing);
    });
  }

  function computeEraAdjustedMetrics(records, metricKeys) {
    const groups = new Map();

    records.forEach((rec) => {
      const pos = String(rec.position || 'UNK').toUpperCase();
      const groupKey = `${pos}::${rec.season}`;
      if (!groups.has(groupKey)) groups.set(groupKey, []);
      groups.get(groupKey).push(rec);
    });

    metricKeys.forEach((metric) => {
      groups.forEach((cohort) => {
        const valid = cohort
          .map((rec) => ({ rec, val: Number(rec.metrics[metric]) }))
          .filter((item) => Number.isFinite(item.val));

        if (valid.length === 0) return;

        const sorted = [...valid].sort((a, b) => a.val - b.val);
        const mean = valid.reduce((acc, item) => acc + item.val, 0) / valid.length;
        const variance =
          valid.reduce((acc, item) => acc + Math.pow(item.val - mean, 2), 0) / valid.length;
        const stdDev = Math.sqrt(variance);

        sorted.forEach((item, idx) => {
          const percentile = Math.round(((idx + 0.5) / sorted.length) * 1000) / 10;
          const zScore =
            stdDev > 0 ? Math.round(((item.val - mean) / stdDev) * 100) / 100 : 0;

          item.rec.eraAdjusted = item.rec.eraAdjusted || {};
          item.rec.eraAdjusted[metric] = {
            percentile,
            zScore,
            cohortSize: valid.length
          };
        });
      });
    });

    return records;
  }

  async function loadCommittedPffData(manifestUrl) {
    const store = createPffStore();
    const resolvedManifestUrl = manifestUrl || 'data/pff/manifest.json';

    const manifestResp = await fetch(resolvedManifestUrl, { cache: 'no-store' });
    if (!manifestResp.ok) {
      throw new Error(`Failed to fetch manifest (${manifestResp.status}): ${resolvedManifestUrl}`);
    }
    const manifest = await manifestResp.json();
    const entries = Array.isArray(manifest.files)
      ? manifest.files
      : Array.isArray(manifest)
        ? manifest
        : [];

    // Load summary files first, then specialized overlays (yprr, drop_rate, etc.)
    const ordered = [...entries].sort((a, b) => {
      const aSrc = String(a.source || 'summary');
      const bSrc = String(b.source || 'summary');
      const aPri = aSrc === 'summary' ? 0 : 1;
      const bPri = bSrc === 'summary' ? 0 : 1;
      return aPri - bPri;
    });

    for (const entry of ordered) {
      const path = entry.path || entry.file;
      if (!path) continue;
      try {
        const resp = await fetch(path, { cache: 'no-store' });
        if (!resp.ok) {
          store.errors.push({ path, status: resp.status });
          continue;
        }
        const csvText = await resp.text();
        const rows = parseSimpleCsv(csvText);
        mergePffRows(store, rows, entry);
        store.sourcesLoaded.push({
          path,
          facet: entry.facet || null,
          source: entry.source || 'summary',
          season: entry.season || null,
          rowCount: rows.length
        });
      } catch (err) {
        store.errors.push({ path, error: String(err) });
      }
    }

    const records = Array.from(store.recordsByKey.values());
    computeEraAdjustedMetrics(records, [
      'yprr',
      'drop_rate',
      'grades_offense',
      'grades_pass_route',
      'grades_run',
      'grades_pass'
    ]);

    return {
      store,
      records,
      sourcesLoaded: store.sourcesLoaded,
      errors: store.errors
    };
  }

  global.PffLoader = {
    normalizeHeader,
    normalizePlayerKey,
    parseSimpleCsv,
    createPffStore,
    mergePffRows,
    computeEraAdjustedMetrics,
    loadCommittedPffData
  };
})(window);
