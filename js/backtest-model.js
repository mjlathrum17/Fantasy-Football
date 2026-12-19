(function () {
  function normKey(s) {
    return String(s || '')
      .toLowerCase()
      .replace(/\b(jr|sr|ii|iii|iv|v)\b/g, '')
      .replace(/[^a-z0-9]/g, '');
  }

  function extractGrade(record) {
    const m = record?.metrics || {};
    const grade = Number(
      m.grades_offense ?? m.grades_pass ?? m.grades_recv ?? m.grades_run ?? m.grade ?? NaN
    );
    return Number.isFinite(grade) ? grade : null;
  }

  function meetsMinSample(record, pos) {
    const m = record?.metrics || {};
    const routes = Number(m.routes ?? 0);
    const targets = Number(m.targets ?? 0);
    const attempts = Number(m.attempts ?? 0);

    // Only enforce if the sample column is actually present on the record
    if (pos === 'WR' || pos === 'TE') {
      if (m.routes !== undefined && m.routes !== '') return routes >= 50 || targets >= 15;
      if (m.targets !== undefined && m.targets !== '') return targets >= 15;
      return true;
    }
    if (pos === 'RB') {
      if (m.attempts !== undefined && m.attempts !== '') return attempts >= 25;
      return true;
    }
    if (pos === 'QB') {
      if (m.attempts !== undefined && m.attempts !== '') return attempts >= 75;
      return true;
    }
    return true;
  }

  function fitLogPickModel(rows) {
    const n = rows.length;
    const xs = rows.map(r => r.grade);
    const ys = rows.map(r => Math.log(r.pick));
    const meanX = xs.reduce((a, b) => a + b, 0) / n;
    const meanY = ys.reduce((a, b) => a + b, 0) / n;

    let num = 0;
    let denX = 0;
    let denY = 0;
    for (let i = 0; i < n; i++) {
      const dx = xs[i] - meanX;
      const dy = ys[i] - meanY;
      num += dx * dy;
      denX += dx * dx;
      denY += dy * dy;
    }

    const slope = denX ? num / denX : 0;
    const intercept = meanY - slope * meanX;
    // Negative raw r means higher grade -> earlier (lower) pick number
    const rawPearsonR = denX && denY ? num / Math.sqrt(denX * denY) : 0;

    return { n, slope, intercept, pearsonR: rawPearsonR };
  }

  function clampPick(val) {
    return Math.max(1, Math.min(260, Math.round(val)));
  }

  function runDraftBacktest() {
    const nflMap = window.__FF_CAPITAL_OVERRIDES__?.nflDraft || new Map();
    const records = window.__FF_PFF_MERGED__?.records || [];
    if (!nflMap.size || !records.length) return null;

    const fastNfl = new Map();
    for (const [k, v] of nflMap.entries()) {
      const [rawName, pos] = k.split('::');
      fastNfl.set(`${normKey(rawName)}::${pos || ''}`, v);
    }

    const byPlayer = new Map();
    for (const r of records) {
      const pos = String(r.position || '').toUpperCase().replace(/^HB$/, 'RB');
      if (!['QB', 'RB', 'WR', 'TE'].includes(pos)) continue;

      if (!meetsMinSample(r, pos)) continue;

      const rawKey = `${String(r.player || '').toLowerCase().replace(/[^a-z0-9]/g, '')}::${pos}`;
      const norm = `${normKey(r.player)}::${pos}`;
      const draft = nflMap.get(rawKey) || fastNfl.get(norm);
      if (!draft) continue;

      const pick = Number(draft.nfl_draft_pick);
      if (!Number.isFinite(pick) || pick <= 0) continue;

      const grade = extractGrade(r);
      if (grade === null) continue;

      const existing = byPlayer.get(norm);
      if (!existing || grade > existing.grade) {
        byPlayer.set(norm, {
          player: r.player,
          pos,
          season: Number(r.season),
          draftYear: Number(draft.season),
          pick,
          round: Number(draft.nfl_round),
          team: draft.team,
          grade
        });
      }
    }

    const rows = [...byPlayer.values()];
    if (rows.length < 10) return null;

    const overallFit = fitLogPickModel(rows);
    const byPosModels = {};
    for (const pos of ['QB', 'RB', 'WR', 'TE']) {
      const posRows = rows.filter(r => r.pos === pos);
      if (posRows.length >= 8) {
        byPosModels[pos] = fitLogPickModel(posRows);
      }
    }

    const evaluated = rows.map(r => {
      const model = byPosModels[r.pos] || overallFit;
      const impliedPick = clampPick(Math.exp(model.intercept + model.slope * r.grade));
      const impliedRound = Math.ceil(impliedPick / 32);
      return {
        ...r,
        impliedPick,
        impliedRound,
        absErr: Math.abs(impliedPick - r.pick)
      };
    });

    const maePicks = Number(
      (evaluated.reduce((sum, r) => sum + r.absErr, 0) / evaluated.length).toFixed(1)
    );

    const result = {
      n: evaluated.length,
      pearsonR: Number(overallFit.pearsonR.toFixed(3)),
      maePicks,
      slope: overallFit.slope,
      intercept: overallFit.intercept,
      byPosModels,
      rows: evaluated.sort((a, b) => a.pick - b.pick),
      predictPick(grade, pos) {
        const g = Number(grade);
        if (!Number.isFinite(g)) return null;
        const model = (pos && byPosModels[String(pos).toUpperCase()]) || overallFit;
        return clampPick(Math.exp(model.intercept + model.slope * g));
      }
    };

    window.__FF_BACKTEST__ = result;
    return result;
  }

  function renderBacktestSummary(containerId = 'ff-backtest-summary') {
    const el = document.getElementById(containerId);
    const bt = window.__FF_BACKTEST__ || runDraftBacktest();
    if (!el || !bt) return;

    const fmtR = (val) => (val <= 0 ? `+${Math.abs(val).toFixed(2)}` : `-${val.toFixed(2)}`);

    const posBadges = ['QB', 'RB', 'WR', 'TE']
      .filter(p => bt.byPosModels?.[p])
      .map(p => `${p}: r=${fmtR(bt.byPosModels[p].pearsonR)}`)
      .join(' · ');

    el.innerHTML = `
      <div class="text-xs text-slate-300 bg-slate-900/70 border border-slate-700 rounded px-3 py-2 flex flex-wrap items-center gap-3">
        <span><strong>Backtest N:</strong> ${bt.n}</span>
        <span><strong>Signal (r):</strong> ${fmtR(bt.pearsonR)} <span class="text-slate-400">(higher grade → earlier pick)</span></span>
        <span><strong>MAE:</strong> ${bt.maePicks} picks</span>
        ${posBadges ? `<span class="text-slate-400">${posBadges}</span>` : ''}
      </div>
    `;
  }

  window.FFBacktest = { runDraftBacktest, renderBacktestSummary, normKey };

  window.addEventListener('DOMContentLoaded', () => {
    setTimeout(() => {
      runDraftBacktest();
      renderBacktestSummary();
    }, 800);
  });
})();
