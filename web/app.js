async function load() {
  const settings = await api("/api/settings");
  if (!settings.key_set || !settings.cap_set) {
    location.replace("/setup");
    return;
  }
  if (!phoneView()) {
    await api("/api/open", { method: "POST", headers: jsonHeaders, body: "{}" });
  }
  render(await api("/api/home"));
}

function render(data) {
  stopFocusPress();
  document.getElementById("greeting").textContent = data.greeting || "";
  document.getElementById("date").textContent = data.date_label || data.date || "";
  document.getElementById("quote").textContent = data.quote || "";
  const bars = document.getElementById("bars");
  bars.replaceChildren();
  for (const key of ["year", "month", "week", "day"]) {
    const frac = (data.bars && data.bars[key]) || 0;
    const row = document.createElement("label");
    row.textContent = key + " ";
    const meter = document.createElement("progress");
    meter.max = 1;
    meter.value = frac;
    row.appendChild(meter);
    row.appendChild(document.createTextNode(" " + Math.round(frac * 100) + "%"));
    bars.appendChild(row);
    bars.appendChild(document.createElement("br"));
  }
  const moon = document.getElementById("moon");
  moon.replaceChildren();
  if (data.moon) {
    const name = document.createElement("p");
    name.className = "moon-name";
    name.textContent = data.moon.name;
    const disc = document.createElement("div");
    disc.className = "moon-disc";
    const k = (1 - data.moon.illumination) * (data.moon.waxing ? 1 : -1);
    disc.style.setProperty("--k", String(k));
    const pct = document.createElement("p");
    pct.className = "moon-pct";
    pct.textContent = Math.round(data.moon.illumination * 100) + "%";
    moon.append(name, disc, pct);
  }
  const focus = document.getElementById("focus");
  focus.replaceChildren();
  const head = document.createElement("div");
  head.className = "focus-head";
  const heading = document.createElement("h2");
  heading.textContent = "Today's Focus";
  if (!phoneView()) {
    const open = document.createElement("button");
    open.type = "button";
    open.className = "new-focus";
    open.textContent = "new focus";
    open.addEventListener("click", openNewFocus);
    head.append(heading, open);
  } else {
    head.append(heading);
  }
  focus.appendChild(head);
  if (!data.focus.length) {
    const empty = document.createElement("p");
    empty.textContent = "No focus tasks yet.";
    focus.appendChild(empty);
  }
  for (const t of data.focus) {
    const label = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = t.done;
    if (!phoneView()) box.addEventListener("change", () => toggle(t.id, box.checked));
    label.appendChild(box);
    const text = document.createElement("span");
    const project = projectTitle(data, t.project);
    if (project) {
      const name = document.createElement("a");
      name.className = "project";
      name.href = "/project/" + t.project;
      name.textContent = project;
      text.appendChild(name);
      text.appendChild(document.createTextNode(" - "));
    }
    const shown = batchDisplay(t.title || t.id);
    appendTaskText(text, shown.text);
    if (shown.total) {
      text.appendChild(document.createElement("br"));
      const total = document.createElement("span");
      total.className = "batch-total";
      total.textContent = shown.total;
      text.appendChild(total);
    }
    label.appendChild(text);
    focus.appendChild(label);
    focus.appendChild(document.createElement("br"));
  }
  if (data.currently && data.currently.length) {
    const current = document.createElement("h2");
    current.className = "currently";
    current.textContent = "Currently…";
    focus.appendChild(current);
    for (const line of data.currently) {
      const p = document.createElement("p");
      p.className = "now-line";
      const label = document.createElement("span");
      label.className = "now-label";
      label.textContent = line.label;
      p.appendChild(label);
      p.appendChild(document.createTextNode(" " + line.text));
      focus.appendChild(p);
    }
  }
  document.getElementById("nextup").replaceChildren();
  const bar = document.getElementById("bar");
  bar.replaceChildren();
  const n = data.focus.length;
  if (n) {
    const done = data.focus_done || 0;
    const row = document.createElement("label");
    row.appendChild(document.createTextNode("daily"));
    const meter = document.createElement("progress");
    meter.max = n;
    meter.value = done;
    row.appendChild(meter);
    row.appendChild(document.createTextNode(" " + Math.round((done / n) * 100) + "%"));
    bar.appendChild(row);
  }
  const brief = document.getElementById("brief");
  brief.replaceChildren();
  if (data.brief) {
    const head = document.createElement("div");
    head.className = "brief-head";
    const heading = document.createElement("h2");
    heading.textContent = "The day";
    head.appendChild(heading);
    if (data.brief_from) {
      const from = document.createElement("p");
      from.className = "brief-from";
      from.textContent = data.brief_from;
      head.appendChild(from);
    }
    brief.appendChild(head);
    const body = document.createElement("div");
    body.innerHTML = data.brief;
    const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) node.nodeValue = stripItemBatches(node.nodeValue);
    markThreadTitles(body, data.focus);
    brief.appendChild(body);
  }
  const domainMark = {
    build: "🛠️",
    shop: "🛍️",
    voice: "🎙️",
    art: "🎨",
    life: "🌱",
  };
  const domains = document.getElementById("domains");
  domains.replaceChildren();
  for (const tile of data.domains) {
    const wrap = document.createElement("div");
    const h = document.createElement("h3");
    h.textContent = tile.domain;
    wrap.appendChild(h);
    if (!tile.projects.length) {
      wrap.className = "idle";
      const note = document.createElement("p");
      note.className = "empty";
      note.textContent = "nothing active";
      const mark = document.createElement("p");
      mark.className = "mark";
      mark.textContent = domainMark[tile.domain] || "";
      wrap.append(note, mark);
    }
    for (const p of openFirst(tile.projects)) {
      const row = document.createElement("p");
      const link = document.createElement("a");
      link.href = "/project/" + encodeURIComponent(p.slug);
      link.textContent = p.title;
      if (listFinished(p)) link.className = "finished";
      row.appendChild(link);
      const meter = document.createElement("span");
      meter.className = "meter";
      const bar = document.createElement("progress");
      bar.max = p.total > 0 ? p.total : 1;
      bar.value = p.total > 0 ? p.done : 0;
      bar.setAttribute("aria-label", p.done + " of " + p.total);
      const count = document.createElement("span");
      count.className = "count";
      count.textContent = p.done + "/" + p.total;
      meter.append(bar, count);
      row.appendChild(meter);
      wrap.appendChild(row);
    }
    domains.appendChild(wrap);
  }
  const banner = document.getElementById("banner");
  banner.hidden = !data.banner;
  banner.textContent = data.banner || "";
  renderTypeBars(data.types);
  renderReflection(data.reflection);
}

function renderTypeBars(rows) {
  const byType = {};
  for (const row of rows || []) byType[row.type] = row;
  for (const a of document.querySelectorAll("#types a")) {
    const old = a.querySelector("progress");
    if (old) old.remove();
    const row = byType[a.dataset.type];
    if (!row) continue;
    const bar = document.createElement("progress");
    bar.max = row.total > 0 ? row.total : 1;
    bar.value = row.total > 0 ? row.done : 0;
    bar.setAttribute("aria-label", row.done + " of " + row.total);
    a.appendChild(bar);
  }
}

function projectTitle(data, slug) {
  for (const tile of data.domains || []) {
    const found = (tile.projects || []).find((p) => p.slug === slug);
    if (found) return found.title;
  }
  return "";
}

function renderReflection(reflection) {
  const el = document.getElementById("reflection");
  el.replaceChildren();
  if (phoneView() || !reflection) return;
  el.appendChild(document.createTextNode("How was " + reflection.weekday + "?"));
  for (const value of ["too much", "about right", "too little"]) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = value;
    btn.addEventListener("click", () => saveReflection(value));
    el.appendChild(btn);
  }
}

async function openNewFocus() {
  const focus = document.getElementById("focus");
  const opener = focus.querySelector("button.new-focus");
  if (!opener || opener.disabled || document.getElementById("new-focus-panel")) return;
  opener.disabled = true;
  const data = await api("/api/pickable");
  const tasks = focus.querySelectorAll("label, br");
  tasks.forEach((el) => el.remove());
  const panel = document.createElement("div");
  panel.id = "new-focus-panel";
  const field = document.createElement("textarea");
  field.maxLength = 400;
  field.placeholder = "What should today be about?";
  field.value = data.note || "";
  panel.appendChild(field);
  const actions = document.createElement("p");
  actions.className = "new-focus-actions";
  const save = document.createElement("button");
  save.type = "button";
  save.textContent = "save";
  save.addEventListener("click", () => saveNewFocus(panel, save));
  const cancel = document.createElement("button");
  cancel.type = "button";
  cancel.textContent = "cancel";
  cancel.addEventListener("click", () => {
    pressButtons(cancel);
    load();
  });
  actions.append(save, cancel);
  panel.appendChild(actions);
  const selected = new Set(data.selected || []);
  const locked = new Set(data.locked || []);
  for (const item of data.locked_tasks || []) {
    panel.appendChild(focusChoice(item, true, true));
  }
  for (const group of data.groups || []) {
    const name = document.createElement("h3");
    name.textContent = group.project;
    panel.appendChild(name);
    for (const task of group.tasks) {
      const isLocked = locked.has(task.id);
      panel.appendChild(focusChoice(task, selected.has(task.id) || isLocked, isLocked));
    }
  }
  const current = focus.querySelector("h2.currently");
  focus.insertBefore(panel, current);
  field.focus();
}

function focusChoice(task, checked, disabled) {
  const label = document.createElement("label");
  const box = document.createElement("input");
  box.type = "checkbox";
  box.value = task.id;
  box.checked = checked;
  box.disabled = disabled;
  box.addEventListener("change", () => {
    const panel = document.getElementById("new-focus-panel");
    const boxes = [...panel.querySelectorAll("input")];
    if (boxes.filter((el) => el.checked).length > 3) box.checked = false;
  });
  label.appendChild(box);
  label.appendChild(document.createTextNode(" "));
  appendTaskText(label, batchDisplay(task.title || task.id).text);
  return label;
}

let focusPressTimer = null;

function stopFocusPress() {
  clearInterval(focusPressTimer);
  focusPressTimer = null;
}

function pressButtons(btn) {
  const actions = btn.closest(".new-focus-actions");
  if (!actions) return;
  const buttons = [...actions.querySelectorAll("button")];
  buttons.forEach((b) => { b.disabled = true; });
  btn.classList.add("pressed");
  const frames = [".", "..", "..."];
  let step = 0;
  const tick = () => {
    btn.textContent = frames[step % frames.length];
    step += 1;
  };
  tick();
  stopFocusPress();
  focusPressTimer = setInterval(tick, 320);
}

async function saveNewFocus(panel, save) {
  pressButtons(save);
  const note = panel.querySelector("textarea").value;
  const ids = [...panel.querySelectorAll("input:checked")].map((el) => el.value);
  const res = await api("/api/new-focus", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ note, ids }),
  });
  if (res.error) {
    stopFocusPress();
    const buttons = panel.querySelectorAll(".new-focus-actions button");
    buttons.forEach((b) => {
      b.disabled = false;
      b.classList.remove("pressed");
    });
    buttons[0].textContent = "save";
    buttons[1].textContent = "cancel";
    save.textContent = res.error;
    return;
  }
  render(await api("/api/home"));
}

async function saveReflection(value) {
  const el = document.getElementById("reflection");
  el.querySelectorAll("button").forEach((btn) => { btn.disabled = true; });
  await api("/api/reflection", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ value }),
  });
  render(await api("/api/home"));
}

async function toggle(id, done) {
  const res = await api("/api/task/" + encodeURIComponent(id), {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ done }),
  });
  render(await api("/api/home"));
  if (done && res.next_up) {
    offer(res.next_up);
  }
}

function offer(task) {
  const el = document.getElementById("nextup");
  el.replaceChildren();
  el.appendChild(document.createTextNode("Next up: "));
  appendTaskText(el, batchDisplay(task.title).text);
  el.appendChild(document.createTextNode(" "));
  const yes = document.createElement("button");
  yes.type = "button";
  yes.textContent = "Add";
  yes.addEventListener("click", async () => {
    await api("/api/focus", {
      method: "POST",
      headers: jsonHeaders,
      body: JSON.stringify({ id: task.id }),
    });
    el.replaceChildren();
    render(await api("/api/home"));
  });
  const no = document.createElement("button");
  no.type = "button";
  no.textContent = "Skip";
  no.addEventListener("click", () => el.replaceChildren());
  el.appendChild(yes);
  el.appendChild(no);
}

function markThreadTitles(body, focus) {
  const names = (focus || [])
    .map((task) => batchDisplay(task.title || "").text)
    .filter(Boolean)
    .sort((a, b) => b.length - a.length);
  let inThread = false;
  for (const el of body.children) {
    if (el.tagName === "H1" || el.tagName === "H2" || el.tagName === "H3") {
      inThread = el.textContent.trim() === "The day's thread";
      continue;
    }
    if (!inThread || el.tagName !== "P") continue;
    const node = el.firstChild;
    if (!node || node.nodeType !== Node.TEXT_NODE) continue;
    const value = node.nodeValue;
    const name = names.find((n) => value.toLowerCase().startsWith(n.toLowerCase()));
    if (!name) continue;
    const lead = document.createElement("span");
    lead.className = "task-lead";
    lead.textContent = value.slice(0, name.length);
    node.nodeValue = value.slice(name.length);
    el.insertBefore(lead, node);
  }
}

function appendTaskText(parent, title) {
  if (title) parent.appendChild(document.createTextNode(title));
}

load();
