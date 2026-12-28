function showStatus(data) {
  document.getElementById("key-status").textContent = data.key_set
    ? "An API key is saved on this computer."
    : "No API key is saved yet.";
  document.getElementById("cap-status").textContent = data.cap_set
    ? "Monthly cap: $" + data.monthly_cap + "."
    : "No monthly cap is saved yet.";
  if (data.cap_set) document.getElementById("monthly-cap").value = data.monthly_cap;
}

async function loadSettings() {
  showStatus(await api("/api/settings"));
}

document.getElementById("key-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = document.getElementById("api-key");
  const message = document.getElementById("key-message");
  const data = await api("/api/settings", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ api_key: input.value }),
  });
  if (data.error) {
    message.textContent = data.error;
    return;
  }
  input.value = "";
  showStatus(data);
  message.textContent = "Key saved.";
});

document.getElementById("cap-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = document.getElementById("monthly-cap");
  const message = document.getElementById("cap-message");
  const data = await api("/api/settings", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ monthly_cap: input.value }),
  });
  if (data.error) {
    message.textContent = data.error;
    return;
  }
  showStatus(data);
  message.textContent = "Cap saved.";
});

loadSettings();
