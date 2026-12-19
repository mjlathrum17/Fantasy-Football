const test = require('node:test');
const assert = require('node:assert/strict');
const V = require('../js/valuation.js');

test('values use supplied data, rookie rank and explicit estimates', () => {
  assert.deepEqual(V.playerValue({pos: 'WR', ktc: 7000}, true), {value: 7000, estimated: false});
  assert.equal(V.playerValue({pos: 'WR', rookieRank: 1}, false).value, 6500);
  assert.ok(V.playerValue({pos: 'RB', age: 32}, true).value < V.playerValue({pos: 'RB'}, true).value);
  assert.ok(V.playerValue({pos: 'RB'}, false).value < V.playerValue({pos: 'RB'}, true).value);
});

test('pick value respects slot and year', () => {
  assert.ok(V.pickValue(2027, 1, 1) > V.pickValue(2027, 1, 12));
  assert.ok(V.pickValue(2027, 2) > V.pickValue(2028, 2));
  assert.equal(V.pickValue(2027, 4), 0);
});

test('team summaries deduplicate players and report missing data', () => {
  const data = {a: {pos: 'WR', ktc: 5000, age: 24}, b: {pos: 'RB', ktc: 3000, age: 28}};
  const t = V.summarizeTeam({roster_id: 1, name: 'A', players: ['a', 'b', 'x']},
    {starters: ['a'], reserve: [], taxi: []}, ['a'], id => data[id], [{year: 2027, round: 1}]);
  assert.equal(t.starterValue, 5000);
  assert.equal(t.depthValue, 3000);
  assert.equal(t.unresolved, 1);
  assert.equal(t.weightedAge, 25.5);
  assert.equal(t.totalValue, 14500);
});

test('rank ties share rank and all positional ranks are present', () => {
  const base = {starterValue: 10, depthValue: 4, pickCapital: 5, totalValue: 19,
    positional: {QB: 2, RB: 3, WR: 4, TE: 1}, weightedAge: null};
  const ranked = V.rankTeams([{...base, id: 2}, {...base, id: 1}]);
  assert.deepEqual(ranked.map(t => t.rank), [1, 1]);
  assert.equal(ranked[0].positionRanks.QB, 1);
});

test('BPA preserves custom board and need mode selects from the remaining pool', () => {
  const prospects = [{rank: 1, pos: 'WR'}, {rank: 2, pos: 'RB'}, {rank: 3, pos: 'QB'}];
  const picks = [{currentOwnerId: 1}, {currentOwnerId: 1}, {currentOwnerId: 2}];
  const teams = [{id: 1, positional: {QB: 0, RB: 0, WR: 100, TE: 0}},
    {id: 2, positional: {QB: 100, RB: 100, WR: 0, TE: 100}}];
  assert.deepEqual(V.simulateDraft(prospects, picks, teams).map(p => p.prospect.rank), [1, 2, 3]);
  const result = V.simulateDraft(prospects, picks, teams, 'need', () => 0.5);
  assert.equal(new Set(result.map(p => p.prospect.rank)).size, 3);
  assert.equal(teams[0].positional.RB, 0);
  assert.equal(prospects.length, 3);
});

test('player ranks are league-wide by position, with shared ranks for ties', () => {
  const rosters = [
    {id: 1, players: [{id: 'a', name: 'A', pos: 'WR', value: 5000}, {id: 'b', name: 'B', pos: 'QB', value: 6000}]},
    {id: 2, players: [{id: 'c', name: 'C', pos: 'WR', value: 5000}, {id: 'd', name: 'D', pos: 'WR', value: 3000}]}
  ];
  const ranked = V.rankRosterPlayers(rosters);
  assert.equal(ranked[0].players.find(p => p.id === 'a').positionRank, 1);
  assert.equal(ranked[1].players.find(p => p.id === 'c').positionRank, 1);
  assert.equal(ranked[1].players.find(p => p.id === 'd').positionRank, 3);
  assert.equal(ranked[0].players.find(p => p.id === 'b').positionRank, 1);
  assert.equal(rosters[0].players[0].positionRank, undefined);
});
