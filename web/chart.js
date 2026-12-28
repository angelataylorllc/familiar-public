// /project/<slug>/chart draws one project. /chart draws every project.
const parts = location.pathname.split("/").filter(Boolean);
const slug = parts[0] === "project" ? parts[1] || "" : "";
const SVG_NS = "http://www.w3.org/2000/svg";
const GRID_COL = 20;
const GRID_ROW = 26;
let chart = null;
let chartData = null;
let view = "boxes";
let hideDone = false;
try {
  if (localStorage.getItem("familiar-chart-view") === "grid") view = "grid";
  hideDone = localStorage.getItem("familiar-chart-hide-done") === "1";
} catch (e) {}
// Milestone keys whose tasks are hidden. Columns still come from every task,
// so collapsing a group shortens the chart and leaves the other bars where they are.
const collapsed = new Set();

function toggleGroup(key) {
  if (collapsed.has(key)) collapsed.delete(key);
  else collapsed.add(key);
  paintControls();
  if (chartData) render(chartData);
}

function groupKeys() {
  return chart ? chart.nodes.filter((node) => node.kind === "milestone").map((node) => node.key) : [];
}

function allCollapsed() {
  const keys = groupKeys();
  return keys.length > 0 && keys.every((key) => collapsed.has(key));
}

function setAllCollapsed(hide) {
  collapsed.clear();
  if (hide) for (const key of groupKeys()) collapsed.add(key);
  paintControls();
  if (chartData) render(chartData);
}

function markGroup(el, key) {
  el.classList.add("group-toggle");
  el.setAttribute("aria-expanded", collapsed.has(key) ? "false" : "true");
  el.addEventListener("click", () => toggleGroup(key));
}

function shortKey(key) {
  return key.includes("#") ? key.split("#")[1] : key;
}

function box(node, gatesIn) {
  const el = document.createElement("div");
  el.className = "chart-node " + (node.kind === "milestone" ? "milestone-node" : node.state);
  if (node.focus) el.classList.add("focus");
  if (node.kind === "milestone" && node.done) el.classList.add("done");
  el.dataset.key = node.key;
  const label = document.createElement("span");
  label.className = "chart-label";
  label.textContent = node.kind === "milestone"
    ? (collapsed.has(node.key) ? "▸ " : "▾ ") + node.title + (node.order_seq ? " (in order)" : "")
    : batchDisplay(node.title).text;
  el.appendChild(label);
  if (node.kind === "milestone") markGroup(el, node.key);
  const key = document.createElement("span");
  key.className = "chart-id";
  key.textContent = shortKey(node.key);
  el.appendChild(key);
  for (const gate of gatesIn) {
    const line = document.createElement("span");
    line.className = "chart-why";
    line.textContent = gate.open ? "gate open: " + gate.gate : gate.why;
    el.appendChild(line);
  }
  if (node.kind === "task" && node.blocked.length) el.title = node.blocked.join("; ");
  return el;
}

// Column for each key: one past the latest thing it waits on.
// A milestone's gate moves all of its tasks. The milestone itself sits in the
// column of its last task, because a gate waits on the whole milestone.
function gridColumns() {
  const column = new Map();
  const tasksOf = new Map();
  const gateOf = new Map();
  const orderFrom = new Map();
  for (const node of chart.nodes) {
    column.set(node.key, 0);
    if (node.kind === "task") {
      if (!tasksOf.has(node.milestone)) tasksOf.set(node.milestone, []);
      tasksOf.get(node.milestone).push(node.key);
    }
  }
  for (const link of chart.links) {
    if (!column.has(link.from)) column.set(link.from, 0);
    if (link.kind === "gate") gateOf.set(link.to, link.from);
    else orderFrom.set(link.to, link.from);
  }
  const col = (key) => column.get(key) || 0;
  for (let pass = 0; pass < column.size + 1; pass++) {
    let changed = false;
    const set = (key, c) => {
      if (c > col(key)) {
        column.set(key, c);
        changed = true;
      }
    };
    for (const node of chart.nodes) {
      if (node.kind === "task") {
        let c = 0;
        if (gateOf.has(node.milestone)) c = Math.max(c, col(gateOf.get(node.milestone)) + 1);
        if (gateOf.has(node.key)) c = Math.max(c, col(gateOf.get(node.key)) + 1);
        if (orderFrom.has(node.key)) c = Math.max(c, col(orderFrom.get(node.key)) + 1);
        set(node.key, c);
      }
    }
    for (const node of chart.nodes) {
      if (node.kind !== "milestone") continue;
      let c = gateOf.has(node.key) ? col(gateOf.get(node.key)) + 1 : 0;
      for (const key of tasksOf.get(node.key) || []) c = Math.max(c, col(key));
      set(node.key, c);
    }
    if (!changed) break;
  }
  return column;
}

function gridRow(label, className, key) {
  const row = document.createElement("div");
  row.className = "grid-row " + className;
  if (key) row.dataset.key = key;
  row.textContent = label;
  return row;
}

// The all-projects chart follows the ranked lineup: pickable tasks in pick
// order. A milestone row is kept once, at its first ranked task, so a gate
// that points at the milestone still has a bar. Project charts stay in file order.
function rankChart(data) {
  const byKey = new Map(data.chart.nodes.map((node) => [node.key, node]));
  const nodes = [];
  const seen = new Set();
  (data.ranked || []).forEach((id, index) => {
    const task = byKey.get(id);
    if (!task) return;
    const milestone = byKey.get(task.milestone);
    if (milestone && !seen.has(milestone.key)) {
      nodes.push(milestone);
      seen.add(milestone.key);
    }
    task.rank = index + 1;
    nodes.push(task);
    seen.add(task.key);
  });
  for (const link of data.chart.links) {
    for (const key of [link.from, link.to]) {
      const node = byKey.get(key);
      if (node && node.kind === "milestone" && !seen.has(key)) {
        nodes.push(node);
        seen.add(key);
      }
    }
  }
  data.chart.nodes = nodes;
}

function renderGrid(data) {
  const root = document.getElementById("chart");
  root.classList.add("grid-view");
  const projects = data.projects || [{ slug: data.slug, title: data.title }];
  const titles = new Map(projects.map((p) => [p.slug, p.title]));
  const column = gridColumns();
  const here = new Set(chart.nodes.map((n) => n.key));
  // On the lineup chart, a missing order predecessor is just a task that is
  // not pickable. Only a missing gate source gets a stub, so the ranked rows
  // stay at the top.
  const outside = [...new Set(chart.links.filter((l) => !here.has(l.from) && (slug || (l.kind === "gate" && here.has(l.to)))).map((l) => l.from))];

  const wrap = document.createElement("div");
  wrap.className = "grid-wrap";
  const names = document.createElement("div");
  names.className = "grid-names";
  const lanes = document.createElement("div");
  lanes.className = "grid-lanes";
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.id = "grid-arrows";
  svg.setAttribute("aria-hidden", "true");
  lanes.appendChild(svg);

  const rows = [];
  const addRow = (nameEl, laneEl) => {
    names.appendChild(nameEl);
    lanes.appendChild(laneEl);
    rows.push(laneEl);
  };
  const lane = (key, node) => {
    const el = document.createElement("div");
    el.className = "grid-row grid-lane";
    if (key) {
      el.dataset.key = key;
      const bar = document.createElement("span");
      bar.className = "grid-bar " + (node ? (node.kind === "milestone" ? "milestone-bar" : node.state) : "stub");
      if (node && node.focus) bar.classList.add("focus");
      if (node && node.kind === "milestone" && node.done) bar.classList.add("done");
      bar.dataset.col = String(column.get(key));
      if (node && node.kind === "task" && node.blocked.length) bar.title = node.blocked.join("; ");
      el.appendChild(bar);
    }
    return el;
  };

  for (const key of outside) {
    addRow(gridRow(key, "grid-stub", key), lane(key, null));
  }
  let project = "";
  for (const node of chart.nodes) {
    if (!slug && node.project !== project) {
      project = node.project;
      addRow(gridRow(titles.get(project) || project, "grid-project"), lane(""));
    }
    if (node.kind === "milestone") {
      const name = gridRow((collapsed.has(node.key) ? "▸ " : "▾ ") + node.title + (node.order_seq ? " (in order)" : ""), "grid-milestone", node.key);
      markGroup(name, node.key);
      addRow(name, lane(node.key, node));
    } else if (collapsed.has(node.milestone) || (hideDone && node.state === "done")) {
      continue;
    } else {
      const state = node.focus ? "focus" : node.state;
      const title = (node.rank ? "#" + node.rank + " " : "") +
        (!slug && node.rank ? (titles.get(node.project) || node.project) + ": " : "") +
        batchDisplay(node.title).text;
      const name = gridRow(title, "grid-task " + state, node.key);
      name.title = node.blocked.length ? node.blocked.join("; ") : node.title;
      const id = document.createElement("span");
      id.className = "chart-id";
      id.textContent = " " + shortKey(node.key);
      name.appendChild(id);
      addRow(name, lane(node.key, node));
    }
  }
  wrap.append(names, lanes);
  root.appendChild(wrap);
  layoutGrid(column);
}

// Size the grid to its column: each lane row matches its name row's height,
// and the columns stretch so the bars span the lanes, centered. A column is
// never narrower than GRID_COL; past that the lanes scroll sideways.
function layoutGrid(column) {
  const wrap = document.querySelector(".grid-wrap");
  if (!wrap) return;
  const names = wrap.querySelector(".grid-names");
  const lanes = wrap.querySelector(".grid-lanes");
  const nameRows = names.querySelectorAll(".grid-row");
  const laneRows = lanes.querySelectorAll(".grid-row");
  laneRows.forEach((row) => (row.style.height = ""));
  nameRows.forEach((row, i) => {
    const h = Math.max(GRID_ROW, row.offsetHeight);
    row.style.height = h + "px";
    laneRows[i].style.height = h + "px";
  });

  const cols = Math.max(0, ...column.values()) + 1;
  const avail = lanes.clientWidth;
  const colW = Math.max(GRID_COL, Math.floor(avail / cols));
  const offset = Math.max(0, Math.floor((avail - colW * cols) / 2));
  // Bars stay markers inside their column. When the columns alone span less
  // than half the lanes (a project with few steps), the bars widen so the
  // visual still fills half the column, and the group stays centered.
  let barW = Math.min(28, Math.max(14, colW - 12));
  const span = (cols - 1) * colW + barW;
  if (span < avail * 0.5) barW = Math.min(colW - 4, Math.round(avail * 0.5) - (cols - 1) * colW);
  lanes.dataset.colW = String(colW);
  lanes.dataset.offset = String(offset);
  lanes.dataset.barW = String(barW);
  lanes.dataset.cols = String(cols);
  lanes.style.backgroundSize = colW + "px 100%";
  lanes.style.backgroundPosition = offset + "px 0";
  for (const bar of lanes.querySelectorAll(".grid-bar")) {
    bar.style.width = barW + "px";
    bar.style.left = offset + Number(bar.dataset.col) * colW + Math.round((colW - barW) / 2) + "px";
  }
  drawGridArrows(column);
}

function drawGridArrows(column) {
  const svg = document.getElementById("grid-arrows");
  if (!svg) return;
  const lanes = svg.parentElement;
  const colW = Number(lanes.dataset.colW) || GRID_COL;
  const offset = Number(lanes.dataset.offset) || 0;
  const barW = Number(lanes.dataset.barW) || 14;
  const cols = Number(lanes.dataset.cols) || 1;
  svg.replaceChildren();
  svg.setAttribute("width", Math.max(lanes.clientWidth, offset + cols * colW));
  svg.setAttribute("height", lanes.offsetHeight);
  const defs = document.createElementNS(SVG_NS, "defs");
  defs.innerHTML =
    '<marker id="grid-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">' +
    '<path d="M 0 0 L 10 5 L 0 10 z"></path></marker>';
  svg.appendChild(defs);
  const rowOf = (key) => {
    const el = lanes.querySelector('.grid-lane[data-key="' + CSS.escape(key) + '"]');
    return el ? el.offsetTop + el.offsetHeight / 2 : null;
  };
  const barLeft = (key) => offset + column.get(key) * colW + Math.round((colW - barW) / 2);
  for (const link of chart.links) {
    const y1 = rowOf(link.from);
    const y2 = rowOf(link.to);
    if (y1 === null || y2 === null) continue;
    const x1 = barLeft(link.from) + barW;
    const x2 = barLeft(link.to);
    const bend = x2 > x1 ? Math.round((x1 + x2) / 2) : x1 + Math.round(colW * 0.2);
    const path = document.createElementNS(SVG_NS, "path");
    const d = x2 > x1
      ? `M ${x1} ${y1} L ${bend} ${y1} L ${bend} ${y2} L ${x2} ${y2}`
      : `M ${x1} ${y1} L ${bend} ${y1} L ${bend} ${y2} L ${barLeft(link.to) + barW} ${y2}`;
    path.setAttribute("d", d);
    path.setAttribute("class", "chart-arrow " + link.kind + (link.kind === "gate" && !link.open ? " shut" : ""));
    path.setAttribute("marker-end", "url(#grid-arrow)");
    svg.appendChild(path);
  }
}

function paintControls() {
  const toggle = document.getElementById("view-toggle");
  toggle.textContent = view;
  toggle.setAttribute("aria-pressed", view === "grid" ? "true" : "false");
  const hide = document.getElementById("hide-done");
  hide.textContent = hideDone ? "unhide DONE" : "hide DONE";
  hide.setAttribute("aria-pressed", hideDone ? "true" : "false");
  const fold = document.getElementById("fold-all");
  if (fold) fold.textContent = allCollapsed() ? "expand all" : "collapse all";
}

function setView(next) {
  view = next;
  try {
    localStorage.setItem("familiar-chart-view", view);
  } catch (e) {}
  paintControls();
  if (chartData) render(chartData);
}

function setHideDone(next) {
  hideDone = next;
  try {
    localStorage.setItem("familiar-chart-hide-done", hideDone ? "1" : "0");
  } catch (e) {}
  paintControls();
  if (chartData) render(chartData);
}

function render(data) {
  chartData = data;
  chart = data.chart;
  document.getElementById("chart").classList.remove("grid-view");
  document.getElementById("chart").querySelectorAll(".grid-wrap").forEach((el) => el.remove());
  if (view === "grid") {
    const root = document.getElementById("chart");
    root.querySelectorAll(".chart-col, .chart-stubs, .chart-project").forEach((el) => el.remove());
    document.getElementById("chart-arrows").replaceChildren();
    renderGridHead(data);
    renderGrid(data);
    return;
  }
  renderBoxes(data);
}

function renderGridHead(data) {
  document.title = (slug ? data.title : "Lineup") + " chart";
  document.getElementById("title").textContent = slug ? data.title : "Lineup";
  const back = document.getElementById("back");
  back.href = slug ? "/project/" + encodeURIComponent(slug) : "/lineup";
  back.textContent = slug ? "← " + data.title : "← lineup";
}

function renderBoxes(data) {
  const projects = data.projects || [{ slug: data.slug, title: data.title }];
  const titles = new Map(projects.map((p) => [p.slug, p.title]));
  document.title = (slug ? data.title : "Lineup") + " chart";
  document.getElementById("title").textContent = slug ? data.title : "Lineup";
  const back = document.getElementById("back");
  back.href = slug ? "/project/" + encodeURIComponent(slug) : "/lineup";
  back.textContent = slug ? "← " + data.title : "← lineup";

  const root = document.getElementById("chart");
  root.querySelectorAll(".chart-col, .chart-stubs, .chart-project").forEach((el) => el.remove());
  const here = new Set(chart.nodes.map((n) => n.key));
  const gatesTo = new Map();
  for (const link of chart.links) {
    if (link.kind !== "gate") continue;
    if (!gatesTo.has(link.to)) gatesTo.set(link.to, []);
    gatesTo.get(link.to).push(link);
  }

  // Gates that start outside this project get a stub, so their arrow has a start.
  const outside = [...new Set(chart.links.filter((l) => l.kind === "gate" && !here.has(l.from) && (slug || here.has(l.to))).map((l) => l.from))];
  if (outside.length) {
    const stubs = document.createElement("div");
    stubs.className = "chart-stubs";
    for (const key of outside) {
      const stub = document.createElement("div");
      stub.className = "chart-node stub";
      stub.dataset.key = key;
      stub.textContent = key;
      stubs.appendChild(stub);
    }
    root.appendChild(stubs);
  }

  // The lineup chart is one column of ranked tasks. A project chart keeps
  // one column per milestone. The old all-projects bands stay unused here.
  let band = root;
  let bandProject = "";
  let col = null;
  if (!slug) {
    col = document.createElement("section");
    col.className = "chart-col lineup-col";
    root.appendChild(col);
  }
  for (const node of chart.nodes) {
    if (!slug) {
      if (node.kind === "task" && collapsed.has(node.milestone)) continue;
      const item = box(node, gatesTo.get(node.key) || []);
      if (node.rank) item.querySelector(".chart-id").textContent = "#" + node.rank + " " + (titles.get(node.project) || node.project);
      col.appendChild(item);
      continue;
    }
    if (!slug && node.project !== bandProject) {
      bandProject = node.project;
      band = document.createElement("section");
      band.className = "chart-project";
      const h = document.createElement("h2");
      const a = document.createElement("a");
      a.href = "/project/" + encodeURIComponent(node.project) + "/chart";
      a.textContent = titles.get(node.project) || node.project;
      h.appendChild(a);
      band.appendChild(h);
      const row = document.createElement("div");
      row.className = "chart-row";
      band.appendChild(row);
      root.appendChild(band);
      band = row;
      col = null;
    }
    if (node.kind === "milestone") {
      col = document.createElement("section");
      col.className = "chart-col";
      col.appendChild(box(node, gatesTo.get(node.key) || []));
      band.appendChild(col);
    } else if (col && !collapsed.has(node.milestone) && !(hideDone && node.state === "done")) {
      col.appendChild(box(node, gatesTo.get(node.key) || []));
    }
  }
  drawArrows();
}

function drawArrows() {
  if (!chart) return;
  const root = document.getElementById("chart");
  const svg = document.getElementById("chart-arrows");
  svg.replaceChildren();
  svg.setAttribute("width", root.scrollWidth);
  svg.setAttribute("height", root.scrollHeight);
  const base = root.getBoundingClientRect();
  const place = (key) => {
    const el = root.querySelector('[data-key="' + CSS.escape(key) + '"]');
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return {
      left: r.left - base.left + root.scrollLeft,
      right: r.right - base.left + root.scrollLeft,
      top: r.top - base.top + root.scrollTop,
      bottom: r.bottom - base.top + root.scrollTop,
      midY: r.top - base.top + root.scrollTop + r.height / 2,
    };
  };
  const defs = document.createElementNS(SVG_NS, "defs");
  defs.innerHTML =
    '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
    '<path d="M 0 0 L 10 5 L 0 10 z"></path></marker>';
  svg.appendChild(defs);

  for (const link of chart.links) {
    const a = place(link.from);
    const b = place(link.to);
    if (!a || !b) continue;
    const path = document.createElementNS(SVG_NS, "path");
    let d;
    if (link.kind === "order") {
      const x = a.left + 12;
      d = `M ${x} ${a.bottom} L ${x} ${b.top}`;
    } else if (Math.abs(a.left - b.left) < 4) {
      // Same column: loop out to the right and back in.
      const x = Math.max(a.right, b.right);
      d = `M ${a.right} ${a.midY} C ${x + 26} ${a.midY}, ${x + 26} ${b.midY}, ${b.right} ${b.midY}`;
    } else if (b.left >= a.right) {
      const mid = (a.right + b.left) / 2;
      d = `M ${a.right} ${a.midY} C ${mid} ${a.midY}, ${mid} ${b.midY}, ${b.left} ${b.midY}`;
    } else {
      const mid = (a.left + b.right) / 2;
      d = `M ${a.left} ${a.midY} C ${mid} ${a.midY}, ${mid} ${b.midY}, ${b.right} ${b.midY}`;
    }
    path.setAttribute("d", d);
    path.setAttribute("class", "chart-arrow " + link.kind + (link.kind === "gate" && !link.open ? " shut" : ""));
    path.setAttribute("marker-end", "url(#arrow)");
    svg.appendChild(path);
  }
}

async function load() {
  const data = await api(slug ? "/api/project/" + encodeURIComponent(slug) : "/api/chart");
  if (data.error) {
    document.getElementById("title").textContent = "Not found";
    return;
  }
  if (!slug) rankChart(data);
  render(data);
}

let redraw = 0;
window.addEventListener("resize", () => {
  clearTimeout(redraw);
  redraw = setTimeout(() => (view === "grid" ? layoutGrid(gridColumns()) : drawArrows()), 100);
});

document.getElementById("view-toggle").addEventListener("click", () => setView(view === "grid" ? "boxes" : "grid"));
document.getElementById("hide-done").addEventListener("click", () => setHideDone(!hideDone));
document.getElementById("fold-all").addEventListener("click", () => setAllCollapsed(!allCollapsed()));
paintControls();

load();
if (document.fonts) document.fonts.ready.then(() => {
  if (view === "grid" && chart) layoutGrid(gridColumns());
});
