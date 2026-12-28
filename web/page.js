function routePage() {
  const parts = location.pathname.split("/").filter(Boolean);
  return { slug: parts[1] || "", id: decodeURIComponent(parts[3] || "") };
}

async function load() {
  const route = routePage();
  const back = document.getElementById("back");
  back.href = "/project/" + encodeURIComponent(route.slug);
  back.textContent = "← " + route.slug;
  const data = await api(
    "/api/project/" + encodeURIComponent(route.slug) + "/page/" + encodeURIComponent(route.id)
  );
  if (data.error) {
    document.getElementById("title").textContent = "Not found";
    return;
  }
  document.title = data.title || "Page";
  document.getElementById("title").textContent = data.title || "Page";
  render(data.markdown || "");
}

function render(markdown) {
  const root = document.getElementById("topics");
  root.replaceChildren();
  const lines = markdown.split("\n");
  let i = 0;
  let list = null;
  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith("```")) {
      list = null;
      const buf = [];
      i += 1;
      while (i < lines.length && !lines[i].startsWith("```")) {
        buf.push(lines[i]);
        i += 1;
      }
      const pre = document.createElement("pre");
      pre.textContent = buf.join("\n");
      root.appendChild(pre);
      i += 1;
      continue;
    }
    if (!line.trim()) {
      list = null;
      i += 1;
      continue;
    }
    const heading = line.match(/^(#{1,3}) (.+)$/);
    if (heading) {
      list = null;
      if (heading[1].length > 1) {
        const h = document.createElement("h2");
        h.textContent = heading[2];
        root.appendChild(h);
      }
      i += 1;
      continue;
    }
    const bullet = line.match(/^- (.+)$/);
    if (bullet) {
      if (!list) {
        list = document.createElement("ul");
        root.appendChild(list);
      }
      const li = document.createElement("li");
      appendInline(li, bullet[1]);
      list.appendChild(li);
      i += 1;
      continue;
    }
    list = null;
    const p = document.createElement("p");
    appendInline(p, line.trim());
    root.appendChild(p);
    i += 1;
  }
}

function appendInline(parent, text) {
  const parts = text.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g);
  for (const part of parts) {
    if (part.startsWith("**") && part.endsWith("**")) {
      const strong = document.createElement("strong");
      strong.textContent = part.slice(2, -2);
      parent.appendChild(strong);
    } else if (part.startsWith("*") && part.endsWith("*")) {
      const em = document.createElement("em");
      em.textContent = part.slice(1, -1);
      parent.appendChild(em);
    } else if (part) {
      parent.appendChild(document.createTextNode(part));
    }
  }
}

load();
