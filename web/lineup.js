const SCORE_PARTS = ["phase domain", "prefer", "new domain"];

function cell(text, className) {
  const td = document.createElement("td");
  td.textContent = text;
  if (className) td.className = className;
  return td;
}

function table(headers, rows, className) {
  const t = document.createElement("table");
  if (className) t.className = className;
  const head = document.createElement("tr");
  for (const h of headers) {
    const th = document.createElement("th");
    th.textContent = h;
    head.appendChild(th);
  }
  t.appendChild(head);
  for (const row of rows) t.appendChild(row);
  return t;
}

function heading(text) {
  const h = document.createElement("h2");
  h.textContent = text;
  return h;
}

function note(text) {
  const p = document.createElement("p");
  p.className = "dev-note";
  p.textContent = text;
  return p;
}

function renderFocus(focus) {
  const box = document.createElement("section");
  box.appendChild(heading("Today's Focus"));
  if (!focus) {
    box.appendChild(note("No day file yet."));
    return box;
  }
  box.appendChild(note(
    focus.day + ": calibration allows " + focus.count + ". Carried from " +
    (focus.previous || "no earlier day") + ": " + (focus.carried.join(", ") || "none") +
    ". Filled by rank: " + (focus.fill.join(", ") || "none") + "."
  ));
  const rows = focus.rows.map((r) => {
    const tr = document.createElement("tr");
    const state = r.done ? "done" : r.blocked.length ? r.blocked.join("; ") : "open";
    tr.append(
      cell(r.id),
      cell(r.project),
      cell(batchDisplay(r.title || r.id).text),
      cell(r.source),
      cell(r.rank ? "#" + r.rank : "not in lineup"),
      cell(state),
    );
    return tr;
  });
  box.appendChild(table(["Id", "Project", "Task", "Where from", "Lineup rank", "State"], rows));
  return box;
}

function renderRanked(ranked, focusIds) {
  const box = document.createElement("section");
  box.appendChild(heading("Ranked lineup"));
  box.appendChild(note(
    "Each row shows the score at the moment it was picked. \"new domain\" is +50 " +
    "for the first task from a domain not picked yet. Equal totals keep id order."
  ));
  const rows = ranked.map((r) => {
    const tr = document.createElement("tr");
    if (focusIds.has(r.id)) tr.className = "in-focus";
    tr.append(
      cell(String(r.rank), "num"),
      cell(r.id),
      cell(r.project),
      cell(r.domain),
      cell(batchDisplay(r.title).text),
    );
    for (const part of SCORE_PARTS) tr.appendChild(cell(String(r.score[part]), "num"));
    tr.appendChild(cell(String(r.score.total), "num total"));
    return tr;
  });
  box.appendChild(table(
    ["#", "Id", "Project", "Domain", "Task", ...SCORE_PARTS, "total"],
    rows,
    "dev-ranked",
  ));
  return box;
}

function renderBlocked(blocked) {
  const box = document.createElement("section");
  box.appendChild(heading("Blocked tasks (" + blocked.length + ")"));
  box.appendChild(note("Open tasks the picker skips, and every reason each one is skipped."));
  const rows = blocked.map((b) => {
    const tr = document.createElement("tr");
    tr.append(
      cell(b.id || "no id"),
      cell(b.project),
      cell(batchDisplay(b.title).text),
      cell(b.reasons.join("; ")),
    );
    return tr;
  });
  box.appendChild(table(["Id", "Project", "Task", "Why blocked"], rows));
  return box;
}

async function showDev(on) {
  const panel = document.getElementById("dev");
  const plain = document.getElementById("lineup-table");
  const button = document.getElementById("dev-toggle");
  button.setAttribute("aria-pressed", on ? "true" : "false");
  button.textContent = on ? "dev mode on" : "dev mode";
  plain.hidden = on;
  panel.hidden = !on;
  try {
    localStorage.setItem("familiar-lineup-dev", on ? "1" : "0");
  } catch (e) {}
  if (!on) return;
  const data = await api("/api/lineup/dev");
  panel.replaceChildren();
  panel.appendChild(note(
    "Phase: " + (data.phase || "none") + ". Preferred project: " +
    (data.prefer || "none, the newest session note sets no prefer") + "."
  ));
  const focusIds = new Set(((data.focus && data.focus.rows) || []).map((r) => r.id));
  panel.appendChild(renderFocus(data.focus));
  panel.appendChild(renderRanked(data.ranked || [], focusIds));
  panel.appendChild(renderBlocked(data.blocked || []));
}

async function load() {
  const data = await api("/api/lineup");
  const groups = [];
  const seen = new Map();
  for (const row of data.rows || []) {
    const name = row.slug || row.project || "";
    let group = seen.get(name);
    if (!group) {
      group = { project: row.project || name, slug: row.slug || "", items: [] };
      seen.set(name, group);
      groups.push(group);
    }
    group.items.push(row.kind === "list" ? row.title : batchDisplay(row.title || row.id).text);
  }
  const list = document.getElementById("rows");
  for (const group of groups) {
    const tr = document.createElement("tr");
    const project = document.createElement("td");
    project.className = "project";
    const link = document.createElement("a");
    link.href = "/project/" + group.slug;
    link.textContent = group.project;
    project.appendChild(link);
    const tasks = document.createElement("td");
    tasks.className = "tasks";
    const items = document.createElement("ul");
    for (const title of group.items) {
      const li = document.createElement("li");
      li.textContent = title;
      items.appendChild(li);
    }
    tasks.appendChild(items);
    tr.append(project, tasks);
    list.appendChild(tr);
  }
}

document.getElementById("dev-toggle").addEventListener("click", () => {
  const on = document.getElementById("dev-toggle").getAttribute("aria-pressed") !== "true";
  showDev(on);
});

let startDev = false;
try {
  startDev = localStorage.getItem("familiar-lineup-dev") === "1";
} catch (e) {}

load();
if (startDev) showDev(true);
