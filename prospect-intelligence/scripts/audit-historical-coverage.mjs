#!/usr/bin/env node
/**
 * Audit normalized historical prospect records without requiring third-party
 * packages. This validates cohort/position coverage and provenance readiness;
 * it does not download or redistribute source data.
 *
 * Usage:
 *   node prospect-intelligence/scripts/audit-historical-coverage.mjs path/to/records.json
 *
 * Input: JSON array of records using the envelope in
 * model/historical-prospect.schema.json.
 */
import { readFile } from "node:fs/promises";

const [inputPath] = process.argv.slice(2);
if (!inputPath) {
  console.error("Usage: node prospect-intelligence/scripts/audit-historical-coverage.mjs <records.json>");
  process.exit(2);
}

const records = JSON.parse(await readFile(inputPath, "utf8"));
if (!Array.isArray(records)) {
  throw new Error("Input must be a JSON array of historical prospect records");
}

const positions = ["QB", "RB", "WR", "TE"];
const report = {
  recordCount: records.length,
  duplicateProspectIds: [],
  invalidRecords: [],
  cohorts: {},
  positions: {},
  sourceIds: {},
  coverage: {
    withCollegeSeasons: 0,
    withFourOrMoreCollegeSeasons: 0,
    withAthleticTesting: 0,
    withDraftResult: 0,
    withNflOutcomes: 0,
    withStableIdentityLink: 0
  }
};

const seen = new Set();
for (const [index, record] of records.entries()) {
  const errors = [];
  if (!record || typeof record !== "object") {
    report.invalidRecords.push({ index, errors: ["Record must be an object"] });
    continue;
  }
  if (!record.prospectId) errors.push("Missing prospectId");
  if (!record.displayName) errors.push("Missing displayName");
  if (!positions.includes(record.position)) errors.push("Invalid position");
  if (!Number.isInteger(record.draftYear)) errors.push("Missing/invalid draftYear");
  if (!Array.isArray(record.sources) || record.sources.length === 0) errors.push("Missing source provenance");
  if (errors.length) report.invalidRecords.push({ index, prospectId: record.prospectId ?? null, errors });

  if (record.prospectId) {
    if (seen.has(record.prospectId)) report.duplicateProspectIds.push(record.prospectId);
    seen.add(record.prospectId);
  }

  const cohort = String(record.draftYear ?? "unknown");
  const position = record.position ?? "UNKNOWN";
  report.cohorts[cohort] ??= { total: 0, QB: 0, RB: 0, WR: 0, TE: 0 };
  report.positions[position] ??= { total: 0, withCollegeSeasons: 0, withTesting: 0, withNflOutcomes: 0 };
  report.cohorts[cohort].total++;
  if (positions.includes(position)) report.cohorts[cohort][position]++;
  report.positions[position].total++;

  const college = Array.isArray(record.collegeSeasons) ? record.collegeSeasons : [];
  const testing = Array.isArray(record.athleticTesting) ? record.athleticTesting : [];
  const nfl = Array.isArray(record.nflSeasons) ? record.nflSeasons : [];
  const links = Array.isArray(record.identityLinks) ? record.identityLinks : [];

  if (college.length) {
    report.coverage.withCollegeSeasons++;
    report.positions[position].withCollegeSeasons++;
  }
  if (college.length >= 4) report.coverage.withFourOrMoreCollegeSeasons++;
  if (testing.length) {
    report.coverage.withAthleticTesting++;
    report.positions[position].withTesting++;
  }
  if (record.draft) report.coverage.withDraftResult++;
  if (nfl.length) {
    report.coverage.withNflOutcomes++;
    report.positions[position].withNflOutcomes++;
  }
  if (links.some(link => ["EXACT_SOURCE_ID", "CROSSWALK", "MANUAL_VERIFIED"].includes(link.matchMethod))) {
    report.coverage.withStableIdentityLink++;
  }

  for (const source of Array.isArray(record.sources) ? record.sources : []) {
    if (!source?.sourceId) continue;
    report.sourceIds[source.sourceId] = (report.sourceIds[source.sourceId] ?? 0) + 1;
  }
}

const pct = (n, d) => d ? Number((100 * n / d).toFixed(1)) : null;
report.coveragePercent = Object.fromEntries(
  Object.entries(report.coverage).map(([key, value]) => [key, pct(value, records.length)])
);
report.cohortRange = records.length
  ? { min: Math.min(...records.map(r => r.draftYear).filter(Number.isFinite)), max: Math.max(...records.map(r => r.draftYear).filter(Number.isFinite)) }
  : null;

console.log(JSON.stringify(report, null, 2));
if (report.invalidRecords.length || report.duplicateProspectIds.length) process.exitCode = 1;
