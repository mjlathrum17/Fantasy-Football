const test = require("node:test");
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { writeFileSync, mkdtempSync, rmSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");

test("coverage audit reports cohorts, position coverage, and provenance", () => {
  const dir = mkdtempSync(join(tmpdir(), "prospect-audit-"));
  const input = join(dir, "records.json");
  const rows = [{
    prospectId: "cfbd-123",
    displayName: "Example Receiver",
    position: "WR",
    draftYear: 2025,
    draft: { round: 1, overallPick: 12, team: "Example", isUndrafted: false },
    collegeSeasons: [{ season: 2024, school: "Example U", sourceRefs: ["cfbd_api:player-season:123:2024"] }],
    athleticTesting: [],
    nflSeasons: [{ season: 2025, games: 10, sourceRefs: ["nflverse:player-stats:123:2025"] }],
    identityLinks: [{ system: "CFBD", id: "123", matchMethod: "EXACT_SOURCE_ID", confidence: "HIGH" }],
    sources: [{ sourceId: "cfbd_api", retrievedAt: "2026-12-19T00:00:00Z", recordLocator: "player-season/123/2024" }]
  }];
  writeFileSync(input, JSON.stringify(rows));
  const result = spawnSync(process.execPath, [
    join(__dirname, "../scripts/audit-historical-coverage.mjs"),
    input
  ], { encoding: "utf8" });
  rmSync(dir, { recursive: true, force: true });
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(result.stdout);
  assert.equal(report.recordCount, 1);
  assert.equal(report.cohorts["2025"].WR, 1);
  assert.equal(report.coverage.withCollegeSeasons, 1);
  assert.equal(report.coverage.withNflOutcomes, 1);
  assert.equal(report.coverage.withStableIdentityLink, 1);
});

test("coverage audit flags missing provenance and duplicate IDs", () => {
  const dir = mkdtempSync(join(tmpdir(), "prospect-audit-"));
  const input = join(dir, "records.json");
  const row = { prospectId: "dup", displayName: "Duplicate", position: "RB", draftYear: 2024, sources: [] };
  writeFileSync(input, JSON.stringify([row, row]));
  const result = spawnSync(process.execPath, [
    join(__dirname, "../scripts/audit-historical-coverage.mjs"),
    input
  ], { encoding: "utf8" });
  rmSync(dir, { recursive: true, force: true });
  assert.equal(result.status, 1);
  const report = JSON.parse(result.stdout);
  assert.equal(report.invalidRecords.length, 2);
  assert.deepEqual(report.duplicateProspectIds, ["dup"]);
});
