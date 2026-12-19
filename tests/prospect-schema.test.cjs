const test = require("node:test");
const assert = require("node:assert/strict");
const { normalizeProspect, normalizeProspectId } = await import("../prospect-intelligence/model/schema.js");

test("normalizes a projected draft capital record", () => {
  const prospect = normalizeProspect({
    player: "Trey'Dez Green",
    pos: "TE",
    proj_pick: "25",
    source_date: "2026-12-18"
  });
  assert.equal(prospect.id, "treydezgreen");
  assert.equal(prospect.name, "Trey'Dez Green");
  assert.equal(prospect.position, "TE");
  assert.equal(prospect.projectedPick, 25);
  assert.equal(prospect.inputs.projectedDraftCapital.status, "provisional");
});

test("rejects unsupported positions", () => {
  assert.throws(() => normalizeProspect({
    player: "Example Player", pos: "K", proj_pick: "90"
  }), /Unsupported fantasy position/);
});

test("rejects invalid projected picks", () => {
  assert.throws(() => normalizeProspect({
    player: "Example Player", pos: "WR", proj_pick: "0"
  }), /positive integer/);
});

test("normalizes player identifiers consistently", () => {
  assert.equal(normalizeProspectId("John Smith Jr."), "johnsmith");
});
