const typ = routeSlug();

async function load() {
  if (!phoneView()) {
    await api("/api/open", { method: "POST", headers: jsonHeaders, body: "{}" });
  }
  const data = await api("/api/type/" + encodeURIComponent(typ));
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

function render(data) {
  document.title = data.type;
  document.getElementById("title").textContent = data.type;
  const overall = document.getElementById("overall");
  overall.replaceChildren();
  overall.appendChild(meter(data.done, data.total));
  const root = document.getElementById("projects");
  root.replaceChildren();
  for (const p of openFirst(data.projects)) {
    const card = document.createElement("section");
    card.className = "milestone";
    const h = document.createElement("h2");
    const link = document.createElement("a");
    link.href = "/project/" + encodeURIComponent(p.slug);
    link.textContent = p.title;
    if (listFinished({ done: p.project_done, total: p.project_total })) {
      link.className = "finished";
    }
    h.appendChild(link);
    card.appendChild(h);
    card.appendChild(meter(p.done, p.total));
    for (const t of p.tasks) {
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.checked = t.done;
      if (phoneView()) {
        // Shown, not saved.
      } else if (t.id) {
        box.addEventListener("change", () => toggle(t.id, box.checked));
      } else {
        box.addEventListener("click", (event) => event.preventDefault());
      }
      label.appendChild(box);
      const text = document.createElement("span");
      text.appendChild(document.createTextNode(batchDisplay(t.title).text));
      if (t.size) {
        const meta = document.createElement("span");
        meta.appendChild(document.createTextNode(" ("));
        const size = document.createElement("strong");
        size.textContent = t.size;
        meta.appendChild(size);
        meta.appendChild(document.createTextNode(")"));
        text.appendChild(meta);
      }
      label.appendChild(text);
      card.appendChild(label);
    }
    root.appendChild(card);
  }
}

async function toggle(id, done) {
  await api("/api/task/" + encodeURIComponent(id), {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ done }),
  });
  render(await api("/api/type/" + encodeURIComponent(typ)));
}

load();
