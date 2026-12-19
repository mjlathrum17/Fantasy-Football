import { normalizeProspect } from "./model/schema.js";

const state = { prospects: [], query: "", position: "ALL", sort: "pick" };
const body = document.querySelector("#prospects");
const count = document.querySelector("#count");
const updated = document.querySelector("#updated");

function parseCsvLine(line) {
  const values = [];
  let value = "";
  let quoted = false;
  for (let i = 0; i < line.length; i += 1) {
    const char = line[i];
    if (char === '"') {
      if (quoted && line[i + 1] === '"') { value += '"'; i += 1; }
      else quoted = !quoted;
    } else if (char === "," && !quoted) {
      values.push(value); value = "";
    } else value += char;
  }
  values.push(value);
  return values;
}

function parseCsv(text) {
  const lines = text.trim().split(/\r?\n/);
  if (lines.length < 2) return [];
  const headers = parseCsvLine(lines[0]).map((h) => h.trim());
  return lines.slice(1).filter(Boolean).map((line) => {
    const values = parseCsvLine(line);
    return Object.fromEntries(headers.map((header, i) => [header, values[i] ?? ""]));
  });
}

function visibleProspects() {
  const q = state.query.toLowerCase();
  return state.prospects.filter((p) =>
    (state.position === "ALL" || p.position === state.position) &&
    (!q || p.name.toLowerCase().includes(q))
  ).sort((a, b) => {
    if (state.sort === "name") return a.name.localeCompare(b.name);
    if (state.sort === "position") return a.position.localeCompare(b.position) || a.projectedPick - b.projectedPick;
    return a.projectedPick - b.projectedPick;
  });
}

function render() {
  const rows = visibleProspects();
  count.textContent = `${rows.length} of ${state.prospects.length} prospects`;
  body.replaceChildren();
  if (!rows.length) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 4; td.className = "empty"; td.textContent = "No prospects match these filters.";
    tr.append(td); body.append(tr); return;
  }
  for (const prospect of rows) {
    const tr = document.createElement("tr");
    const name = document.createElement("td"); name.className = "name"; name.textContent = prospect.name;
    const position = document.createElement("td");
    const badge = document.createElement("span"); badge.className = "pos"; badge.textContent = prospect.position;
    position.append(badge);
    const pick = document.createElement("td"); pick.className = "pick"; pick.textContent = `#${prospect.projectedPick}`;
    const date = document.createElement("td"); date.className = "muted"; date.textContent = prospect.sourceDate ?? "Not dated";
    tr.append(name, position, pick, date); body.append(tr);
  }
}

async function init() {
  try {
    const response = await fetch("../data/college/mock_capital_2027.csv", { cache: "no-store" });
    if (!response.ok) throw new Error(`Could not load prospect input data (${response.status})`);
    const sourceRows = parseCsv(await response.text());
    state.prospects = sourceRows.map(normalizeProspect);
    const dates = [...new Set(state.prospects.map((p) => p.sourceDate).filter(Boolean))].sort();
    updated.textContent = dates.length ? `Input dated ${dates.join(", ")}` : "";
    render();
  } catch (error) {
    count.textContent = "Prospect inputs unavailable";
    body.replaceChildren();
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 4; td.className = "empty"; td.textContent = error.message;
    tr.append(td); body.append(tr);
  }
}

document.querySelector("#search").addEventListener("input", (event) => { state.query = event.target.value; render(); });
document.querySelector("#position").addEventListener("change", (event) => { state.position = event.target.value; render(); });
document.querySelector("#sort").addEventListener("change", (event) => { state.sort = event.target.value; render(); });
init();
