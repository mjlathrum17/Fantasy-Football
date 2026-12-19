/**
 * Canonical prospect input shape.
 * Keep source facts separate from derived evaluations so every metric can
 * retain provenance and be independently audited.
 */
export function normalizeProspect(row) {
  const name = String(row.player ?? row.name ?? "").trim();
  const position = String(row.pos ?? row.position ?? "").trim().toUpperCase();
  const projectedPick = Number(row.proj_pick ?? row.projectedPick);
  const sourceDate = String(row.source_date ?? row.sourceDate ?? "").trim();

  if (!name) throw new Error("Prospect name is required");
  if (!["QB", "RB", "WR", "TE"].includes(position)) {
    throw new Error(`Unsupported fantasy position for ${name}: ${position}`);
  }
  if (!Number.isInteger(projectedPick) || projectedPick < 1) {
    throw new Error(`Projected pick must be a positive integer for ${name}`);
  }
  if (sourceDate && !/^\d{4}-\d{2}-\d{2}$/.test(sourceDate)) {
    throw new Error(`Source date must use YYYY-MM-DD for ${name}`);
  }

  return Object.freeze({
    id: normalizeProspectId(name),
    name,
    position,
    projectedPick,
    sourceDate: sourceDate || null,
    inputs: Object.freeze({
      projectedDraftCapital: Object.freeze({
        value: projectedPick,
        unit: "overall_pick",
        sourceDate: sourceDate || null,
        status: "provisional"
      })
    })
  });
}

export function normalizeProspectId(name) {
  return String(name).toLowerCase()
    .replace(/\b(jr|sr|ii|iii|iv|v)\b/g, "")
    .replace(/[^a-z0-9]+/g, "")
    .trim();
}
