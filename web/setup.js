function showStep(data, projectDone) {
  const needKey = !data.key_set;
  const needCap = data.key_set && !data.cap_set;
  const needProject = data.key_set && data.cap_set && !projectDone;
  document.getElementById("step-key").hidden = !needKey;
  document.getElementById("step-cap").hidden = !needCap;
  document.getElementById("step-project").hidden = !needProject;
  document.getElementById("step-done").hidden = needKey || needCap || needProject;
}

function projectFields() {
  return {
    title: document.getElementById("project-title").value.trim(),
    domain: document.getElementById("project-domain").value,
  };
}

function requireProjectFields() {
  const fields = projectFields();
  const message = document.getElementById("project-message");
  if (!fields.title) {
    message.textContent = "project name is required";
    return null;
  }
  message.textContent = "";
  return fields;
}

async function loadSetup() {
  showStep(await api("/api/settings"), false);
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
  message.textContent = "";
  showStep(data, false);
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
  message.textContent = "";
  showStep(data, false);
});

document.getElementById("make-prompt").addEventListener("click", async () => {
  const fields = requireProjectFields();
  if (!fields) return;
  const query = new URLSearchParams(fields);
  const data = await api("/api/setup-prompt?" + query.toString());
  document.getElementById("setup-prompt").value = data.prompt || data.error || "";
  document.getElementById("ai-path").hidden = false;
  document.getElementById("manual-path").hidden = true;
});

document.getElementById("add-manually").addEventListener("click", () => {
  if (!requireProjectFields()) return;
  document.getElementById("manual-path").hidden = false;
  document.getElementById("ai-path").hidden = true;
});

document.getElementById("project-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const fields = requireProjectFields();
  if (!fields) return;
  const message = document.getElementById("project-message");
  const data = await api("/api/projects", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({
      title: fields.title,
      domain: fields.domain,
      task: document.getElementById("project-task").value,
    }),
  });
  if (data.error) {
    message.textContent = data.error;
    return;
  }
  message.textContent = "";
  showStep(await api("/api/settings"), true);
});

function showPreview(projects) {
  const box = document.getElementById("paste-preview");
  box.replaceChildren();
  for (const project of projects) {
    const heading = document.createElement("p");
    heading.textContent = project.title + " · " + project.domain;
    box.appendChild(heading);
    for (const milestone of project.milestones) {
      const mile = document.createElement("p");
      mile.textContent = milestone.title;
      box.appendChild(mile);
      const list = document.createElement("ul");
      for (const task of milestone.tasks) {
        const item = document.createElement("li");
        item.textContent = task;
        list.appendChild(item);
      }
      box.appendChild(list);
    }
  }
  box.hidden = false;
  document.getElementById("save-reply").hidden = false;
}

document.getElementById("preview-reply").addEventListener("click", async () => {
  const message = document.getElementById("project-message");
  const data = await api("/api/setup-preview", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ reply: document.getElementById("ai-reply").value }),
  });
  if (data.error) {
    message.textContent = data.error;
    document.getElementById("paste-preview").hidden = true;
    document.getElementById("save-reply").hidden = true;
    return;
  }
  message.textContent = "";
  showPreview(data.projects || []);
});

document.getElementById("save-reply").addEventListener("click", async () => {
  const message = document.getElementById("project-message");
  const data = await api("/api/setup-save", {
    method: "POST",
    headers: jsonHeaders,
    body: JSON.stringify({ reply: document.getElementById("ai-reply").value }),
  });
  if (data.error) {
    message.textContent = data.error;
    return;
  }
  message.textContent = "";
  showStep(await api("/api/settings"), true);
});

document.getElementById("copy-prompt").addEventListener("click", async () => {
  const box = document.getElementById("setup-prompt");
  const message = document.getElementById("copy-message");
  try {
    await navigator.clipboard.writeText(box.value);
    message.textContent = "Prompt copied.";
  } catch (e) {
    box.focus();
    box.select();
    message.textContent = "Select the prompt and copy it.";
  }
});

document.getElementById("skip-project").addEventListener("click", async () => {
  showStep(await api("/api/settings"), true);
});

loadSetup();
