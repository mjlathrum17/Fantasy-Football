const test = require("node:test");
const assert = require("node:assert/strict");

test("prospect input schema", async (t) => {
  const { normalizeProspect, normalizeProspectId } = await import("../prospect-intelligence/model/schema.js");
  await t.test("normalizes a projected draft capital record", () => {
    const p = normalizeProspect({ player: "Trey'Dez Green", pos: "TE", proj_pick: "25", source_date: "2026-12-18" });
    assert.equal(p.id, "treydezgreen");
    assert.equal(p.position, "TE");
    assert.equal(p.projectedPick, 25);
    assert.equal(p.inputs.projectedDraftCapital.status, "provisional");
  });
  await t.test("rejects unsupported positions", () => assert.throws(() => normalizeProspect({ player: "Example Player", pos: "K", proj_pick: "90" }), /Unsupported fantasy position/));
  await t.test("rejects invalid projected picks", () => assert.throws(() => normalizeProspect({ player: "Example Player", pos: "WR", proj_pick: "0" }), /positive integer/));
  await t.test("normalizes player identifiers", () => assert.equal(normalizeProspectId("John Smith Jr."), "johnsmith"));
});
