const slug = routeSlug();
let fullIds = null;

const FIREWORK_MS = 1000;
const FIREWORK_PAUSE = 300;
const FIREWORK_PLAYS = 4;

function newlyFinished(milestones) {
  const full = new Set(
    milestones
      .filter((m) => m.id && m.total > 0 && m.done === m.total)
      .map((m) => m.id)
  );
  const fresh = fullIds === null ? [] : [...full].filter((id) => !fullIds.has(id));
  fullIds = full;
  return new Set(fresh);
}

function attachFireworks() {
  const top = document.getElementById("top");
  const old = document.querySelector(".fireworks");
  if (old) old.remove();
  const row = document.createElement("div");
  row.className = "fireworks";
  row.setAttribute("aria-hidden", "true");
  const slots = [
    ["left", 750],
    ["center", 0],
    ["right", 1000],
  ];
  const cycle = FIREWORK_MS + FIREWORK_PAUSE;
  for (const [place, delay] of slots) {
    const burst = document.createElement("img");
    burst.alt = "";
    if (place === "center") burst.className = "center";
    row.appendChild(burst);
    for (let n = 0; n < FIREWORK_PLAYS; n++) {
      setTimeout(() => {
        burst.src = "/fireworks.gif?p=" + place + "&n=" + n;
      }, delay + n * cycle);
    }
  }
  top.appendChild(row);
  const lastStart = Math.max(...slots.map((slot) => slot[1]));
  const last = lastStart + (FIREWORK_PLAYS - 1) * cycle + FIREWORK_MS;
  setTimeout(() => row.remove(), last);
}

async function load() {
  if (!phoneView()) {
    await api("/api/open", { method: "POST", headers: jsonHeaders, body: "{}" });
  }
  const data = await api("/api/project/" + encodeURIComponent(slug));
  if (data.error) {
    document.getElementById("title").textContent = "Not found";
    return;
  }
  render(data);
}

function meter(done, total) {
  const row = document.createElement("label");
  row.className = "ms-bar";
  const bar = document.createElement("progress");
  bar.max = total || 1;
  bar.value = done;
  row.appendChild(bar);
  row.appendChild(document.createTextNode(" " + done + "/" + total));
  return row;
}

function appendTaskText(parent, title) {
  if (title) parent.appendChild(document.createTextNode(title));
}

function flourishLink(href, text) {
  const wrap = document.createElement("span");
  wrap.className = "flourish";
  const mark = () => {
    const span = document.createElement("span");
    span.setAttribute("aria-hidden", "true");
    span.textContent = "~*~";
    return span;
  };
  const link = document.createElement("a");
  link.href = href;
  link.textContent = text;
  wrap.append(mark(), document.createTextNode(" "), link, document.createTextNode(" "), mark());
  return wrap;
}

function render(data) {
  document.title = data.title;
  document.getElementById("domain").textContent = data.domain;
  const title = document.getElementById("title");
  title.textContent = data.title;
  title.classList.toggle("finished", listFinished(data));
  document.getElementById("summary").textContent = data.summary;
  document.getElementById("chart-link").href = "/project/" + encodeURIComponent(slug) + "/chart";
  const sheet = document.getElementById("brand-sheet");
  sheet.replaceChildren();
  const pages = data.pages || [];
  sheet.hidden = pages.length === 0;
  for (const page of pages) {
    const link = document.createElement("a");
    link.href = "/project/" + encodeURIComponent(slug) + "/page/" + encodeURIComponent(page.id);
    link.textContent = page.title;
    sheet.appendChild(link);
    sheet.appendChild(document.createTextNode(" "));
  }
  const overall = document.getElementById("overall");
  overall.replaceChildren();
  overall.appendChild(meter(data.done, data.total));
  document.getElementById("delete-row").hidden = phoneView();
  renderSuggestions(data.suggestions || []);
  const root = document.getElementById("milestones");
  root.replaceChildren();
  const fresh = newlyFinished(data.milestones);
  if (fresh.size) attachFireworks();
  for (const m of openFirst(data.milestones)) {
    const card = document.createElement("section");
    card.className = "milestone";
    const h = document.createElement("h2");
    h.textContent = m.title + (m.order_seq ? " (in order)" : "");
    card.appendChild(h);
    card.appendChild(meter(m.done, m.total));
    for (const t of m.tasks) {
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.checked = t.done;
      if (phoneView()) {
        // The phone copy shows the check. It does not save.
      } else if (t.id) {
        box.addEventListener("change", () => toggle(t.id, box.checked));
      } else {
        // Finished before this file existed: no id, so a click cannot be saved.
        box.addEventListener("click", (event) => event.preventDefault());
      }
      label.appendChild(box);
      const shown = batchDisplay(t.title);
      const text = document.createElement("span");
      appendTaskText(text, shown.text);
      if (t.size || t.type) {
        const meta = document.createElement("span");
        meta.appendChild(document.createTextNode(" ("));
        if (t.size) {
          const size = document.createElement("strong");
          size.textContent = t.size;
          meta.appendChild(size);
        }
        if (t.size && t.type) meta.appendChild(document.createTextNode(" "));
        if (t.type) {
          const kind = document.createElement("em");
          kind.textContent = t.type;
          meta.appendChild(kind);
        }
        meta.appendChild(document.createTextNode(")"));
        text.appendChild(meta);
      }
      if (shown.total) {
        text.appendChild(document.createElement("br"));
        const total = document.createElement("span");
        total.className = "batch-total";
        total.textContent = shown.total;
        text.appendChild(total);
      }
      label.appendChild(text);
      card.appendChild(label);
    }
    root.appendChild(card);
  }
}

function renderSuggestions(items) {
  const box = document.getElementById("suggestions");
  box.replaceChildren();
  if (!items.length) {
    box.hidden = true;
    return;
  }
  box.hidden = false;
  const heading = document.createElement("h2");
  heading.textContent = "Suggestions";
  box.appendChild(heading);
  for (const s of items) {
    const row = document.createElement("div");
    row.className = "proposal";
    const quote = document.createElement("p");
    quote.className = "quote-line";
    quote.textContent = s.quote || s.title;
    row.appendChild(quote);
    const meta = document.createElement("p");
    meta.className = "meta";
    meta.appendChild(document.createTextNode("would add: " + s.title + " ("));
    if (s.size) {
      const size = document.createElement("strong");
      size.textContent = s.size;
      meta.appendChild(size);
    }
    if (s.size && s.type) meta.appendChild(document.createTextNode(" "));
    if (s.type) {
      const kind = document.createElement("em");
      kind.textContent = s.type;
      meta.appendChild(kind);
    }
    meta.appendChild(document.createTextNode(")"));
    row.appendChild(meta);
    const actions = document.createElement("p");
    if (!phoneView()) {
      for (const action of ["accept", "dismiss"]) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = action;
        btn.addEventListener("click", () => sendSuggestion(s, action, btn));
        actions.appendChild(btn);
      }
      row.appendChild(actions);
    }
    box.appendChild(row);
  }
}

async function sendSuggestion(s, action, btn) {
  const row = btn.closest(".proposal");
  row.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  const res = await api("/api/suggestion", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({
      action,
      slug: s.slug,
      ms: s.ms,
      title: s.title,
      link: s.link,
      size: s.size,
      type: s.type,
    }),
  });
  if (!res || res.error) {
    row.querySelectorAll("button").forEach((b) => { b.disabled = false; });
    btn.textContent = "try again";
    return;
  }
  render(await api("/api/project/" + encodeURIComponent(slug)));
}

document.getElementById("delete-project").addEventListener("click", () => {
  document.getElementById("delete-project").hidden = true;
  document.getElementById("delete-confirm").hidden = false;
  document.getElementById("delete-message").textContent = "";
});

document.getElementById("delete-no").addEventListener("click", () => {
  document.getElementById("delete-confirm").hidden = true;
  document.getElementById("delete-project").hidden = false;
});

document.getElementById("delete-yes").addEventListener("click", async () => {
  const message = document.getElementById("delete-message");
  const data = await api("/api/project-delete", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ slug }),
  });
  if (data.error) {
    message.textContent = data.error;
    return;
  }
  location.replace("/");
});

async function toggle(id, done) {
  await api("/api/task/" + encodeURIComponent(id), {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ done }),
  });
  render(await api("/api/project/" + encodeURIComponent(slug)));
}

load();
