const jsonHeaders = { "Content-Type": "application/json" };

const TYPES = ["build", "design", "write", "learn", "admin", "research", "publish"];

function phoneView() {
  return document.documentElement.dataset.phone === "1";
}

function routeSlug() {
  const parts = location.pathname.split("/").filter(Boolean);
  if (parts[parts.length - 1] === "index.html") parts.pop();
  return parts.pop() || "";
}

async function api(path, opts) {
  const r = await fetch(path, opts);
  return r.json();
}

function typeRow() {
  const nav = document.createElement("nav");
  nav.id = "types";
  const here = location.pathname.startsWith("/type/")
    ? location.pathname.split("/").filter(Boolean).pop()
    : "";
  for (const typ of TYPES) {
    const a = document.createElement("a");
    a.href = "/type/" + typ;
    a.dataset.type = typ;
    const name = document.createElement("span");
    name.textContent = typ;
    a.appendChild(name);
    if (typ === here) a.setAttribute("aria-current", "page");
    nav.appendChild(a);
  }
  document.body.appendChild(nav);
}

typeRow();
