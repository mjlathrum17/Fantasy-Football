/* Shared, browser-ready dynasty valuation and draft helpers. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.FFValuation = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const POSITIONS = ['QB', 'RB', 'WR', 'TE'];
  const BASE = { QB: 4200, RB: 4800, WR: 4900, TE: 3600 };
  const PICK_BASE = { 1: 6500, 2: 3200, 3: 1600 };
  const clamp = (n, min, max) => Math.max(min, Math.min(max, n));
  const number = n => Number.isFinite(Number(n)) ? Number(n) : 0;

  function playerValue(player, starter) {
    if (!POSITIONS.includes(player.pos)) return { value: 0, estimated: true };
    const supplied = number(player.ktc);
    if (supplied > 0) return { value: supplied, estimated: false };
    if (number(player.rookieRank) > 0) {
      return { value: Math.max(1000, 6500 - (number(player.rookieRank) - 1) * 130), estimated: true };
    }
    // A coarse fallback until a league-specific value is supplied.
    const age = number(player.age);
    const ageFactor = age > 0 ? clamp(1 - Math.max(0, age - 26) * 0.055, 0.55, 1) : 1;
    return { value: Math.round(BASE[player.pos] * (starter ? 1 : 0.42) * ageFactor), estimated: true };
  }

  function pickValue(year, round, slot, baseYear = 2027) {
    const base = PICK_BASE[round] || 0;
    const slotFactor = slot >= 1 && slot <= 12 ? 1.18 - (slot - 1) * 0.36 / 11 : 1;
    return Math.round(base * slotFactor * Math.pow(0.85, Math.max(0, year - baseYear)));
  }

  function summarizeTeam(team, state, extras, lookup, picks) {
    const starters = new Set((state.starters || []).filter(Boolean).map(String));
    const ids = new Set([...(team.players || []), ...starters, ...(state.reserve || []),
      ...(state.taxi || []), ...(extras || [])].filter(Boolean).map(String));
    const positional = Object.fromEntries(POSITIONS.map(p => [p, 0]));
    const starterPositional = Object.fromEntries(POSITIONS.map(p => [p, 0]));
    let starterValue = 0, depthValue = 0, estimated = 0, unresolved = 0;
    let ageSum = 0, ageWeight = 0;
    for (const id of ids) {
      const player = lookup(id) || {};
      if (!POSITIONS.includes(player.pos)) { unresolved++; continue; }
      const result = playerValue(player, starters.has(id));
      if (result.estimated) estimated++;
      positional[player.pos] += result.value;
      if (starters.has(id)) { starterValue += result.value; starterPositional[player.pos] += result.value; }
      else depthValue += result.value;
      if (number(player.age) > 0) { ageSum += number(player.age) * result.value; ageWeight += result.value; }
    }
    const pickCapital = (picks || []).reduce((sum, p) => sum + pickValue(p.year, p.round, p.slot), 0);
    return { id: team.roster_id, name: team.name, starterValue, depthValue, pickCapital,
      totalValue: starterValue + depthValue + pickCapital, positional, starterPositional, estimated, unresolved,
      weightedAge: ageWeight ? ageSum / ageWeight : null };
  }

  function rankTeams(teams, basis = 'totalValue') {
    const rank = (items, value) => {
      const sorted = [...items].sort((a, b) => value(b) - value(a));
      const result = new Map();
      let previous, current = 0;
      sorted.forEach((t, i) => {
        if (i === 0 || value(t) !== previous) current = i + 1;
        previous = value(t); result.set(t.id, current);
      });
      return result;
    };
    const starters = rank(teams, t => t.starterValue);
    const depth = rank(teams, t => t.depthValue);
    const picks = rank(teams, t => t.pickCapital);
    const metric = ['totalValue', 'starterValue', 'depthValue', 'pickCapital'].includes(basis) ? basis : 'totalValue';
    const overall = rank(teams, t => t[metric]);
    const positionValue = (t, p) => basis === 'starterValue' ? (t.starterPositional || t.positional)[p] : t.positional[p];
    const positions = Object.fromEntries(POSITIONS.map(p => [p, rank(teams, t => positionValue(t, p))]));
    const n = teams.length;
    return teams.map(t => {
      const s = starters.get(t.id), d = depth.get(t.id), p = picks.get(t.id);
      const young = t.weightedAge !== null && t.weightedAge <= 26;
      let tier = 'Purgatory';
      if (s <= 3 && (d <= 4 || (p <= 3 && young))) tier = 'Juggernaut';
      else if (s <= 4 && (p > n - 4 || (t.weightedAge !== null && t.weightedAge >= 28))) tier = 'All-In';
      else if (s <= 4 && d <= Math.ceil(n / 2) && p <= Math.ceil(n / 2)) tier = 'Strong Contender';
      else if (s > n - 5 && p <= 3 && young) tier = 'Strong Rebuilder';
      else if (s > n - 3 && p > Math.ceil(n / 2)) tier = 'Pip-Squeak';
      return { ...t, rank: overall.get(t.id), starterRank: s, depthRank: d, pickRank: p, tier,
        positionRanks: Object.fromEntries(POSITIONS.map(pos => [pos, positions[pos].get(t.id)])) };
    }).sort((a, b) => a.rank - b.rank || a.id - b.id);
  }

  // Rank each distinct player against the league using the same values as team totals.
  function rankRosterPlayers(rosters) {
    const unique = new Map();
    for (const roster of rosters) for (const player of roster.players) {
      if (!POSITIONS.includes(player.pos)) continue;
      const prior = unique.get(player.id);
      if (!prior || player.value > prior.value) unique.set(player.id, player);
    }
    const all = [...unique.values()].sort((a, b) => b.value - a.value);
    const byPosition = Object.fromEntries(POSITIONS.map(p => [p, all.filter(x => x.pos === p)]));
    const rankAt = (list, value) => 1 + list.filter(p => p.value > value).length;
    return rosters.map(roster => ({ ...roster, players: roster.players.map(player => ({ ...player,
      positionRank: POSITIONS.includes(player.pos) ? rankAt(byPosition[player.pos], player.value) : null,
      overallRank: POSITIONS.includes(player.pos) ? rankAt(all, player.value) : null
    })).sort((a, b) => b.value - a.value || String(a.name).localeCompare(String(b.name))) }));
  }

  function simulateDraft(prospects, picks, teamSummaries, mode = 'bpa', random = Math.random) {
    const pool = [...prospects].sort((a, b) => a.rank - b.rank);
    const teams = teamSummaries.map(t => ({ id: t.id, positional: { ...t.positional } }));
    return picks.map(pick => {
      if (!pool.length) return { ...pick, prospect: null };
      let best = 0;
      if (mode === 'need') {
        const team = teams.find(t => t.id === pick.currentOwnerId);
        const scores = pool.map(p => {
          const pos = p.pos;
          const value = team?.positional[pos] ?? 0;
          const ahead = teams.filter(t => t.positional[pos] > value).length;
          const need = team && ahead >= Math.max(0, teams.length - 2);
          const base = Math.max(10, 100 - (p.rank - 1) * 1.8);
          // Combined need and random adjustment never exceeds 10% of the base score.
          const adjustment = (need ? 0.08 : 0) + (random() * 0.04 - 0.02);
          return base * (1 + clamp(adjustment, -0.10, 0.10));
        });
        for (let i = 1; i < scores.length; i++) if (scores[i] > scores[best]) best = i;
      }
      const prospect = pool.splice(best, 1)[0];
      const owner = teams.find(t => t.id === pick.currentOwnerId);
      if (owner && POSITIONS.includes(prospect.pos)) {
        owner.positional[prospect.pos] += Math.max(1000, 6500 - (prospect.rank - 1) * 130);
      }
      return { ...pick, prospect };
    });
  }
  return { POSITIONS, playerValue, pickValue, summarizeTeam, rankTeams, rankRosterPlayers, simulateDraft };
});
