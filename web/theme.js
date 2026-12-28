/* Pinned day or night wins. Otherwise follow the desktop. */

function desktopNight() {
  return matchMedia("(prefers-color-scheme: dark)").matches;
}

function readMode() {
  const saved = localStorage.getItem("familiar-theme");
  if (saved === "day" || saved === "night" || saved === "system") return saved;
  return "system";
}

function paintTheme(mode) {
  const night = mode === "night" || (mode !== "day" && desktopNight());
  if (night) document.documentElement.dataset.theme = "night";
  else delete document.documentElement.dataset.theme;
  const now = document.getElementById("theme-now");
  const label = mode === "system" ? "auto" : mode;
  if (now) now.textContent = label + " on";
  const btn = document.getElementById("theme");
  if (!btn) return;
  const next = mode === "system" ? "night" : mode === "night" ? "day" : "auto";
  btn.textContent = next;
  btn.setAttribute("aria-pressed", mode === "night" ? "true" : "false");
}

let mode = readMode();
paintTheme(mode);

matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  if (mode === "system") paintTheme(mode);
});

const themeBtn = document.getElementById("theme");
if (themeBtn) {
  themeBtn.addEventListener("click", () => {
    mode = mode === "system" ? "night" : mode === "night" ? "day" : "system";
    localStorage.setItem("familiar-theme", mode);
    paintTheme(mode);
  });
}
