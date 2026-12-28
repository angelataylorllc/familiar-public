# familiar — architecture

Local-first project dashboard. Markdown files are the data. One computer runs the dashboard. Ranking and the brief run in that same server when the page opens. Git is optional backup that you run yourself. The dashboard does not commit or push.

## System roles

| Component | Role |
|-----------|------|
| **This computer** | Source of truth. Runs the **local dashboard server** (localhost only). |
| **Git remote** | Optional history. You commit and push by hand if you want a copy elsewhere. |

## Brief runtime

- **Schedule:** when the dashboard opens on this computer.
- **Flow:** rank today's focus if the day file is missing → assemble project context → brain adapter → write `agent-output/briefs/YYYY-MM-DD.md` if today's brief is missing. If the key or monthly cap is missing, or the brain errors, the dashboard still opens and the brief stays empty.
- **Runtime:** plain Python and `requests` for HTTP. The model runs off this computer. The ranking and brief code lives in the `agent/` folder.

## Brain (swappable adapter)

Config-driven (`base_url`, `model`, `api_key` or equivalent). Same prompt/context layer; swap backend without rewriting the brief code.

| Phase | Backend |
|-------|---------|
| **Setup** | Browser Claude. The user pastes a drafted prompt, then pastes the reply back. |
| **Briefs** | Claude API via plain HTTP (`requests`), once a Developer API key is set. Use a **small/cheap model** for routine runs. Enforce a **monthly spend limit**; fail closed or skip gracefully when exceeded. |

**Not planned:** training or fine-tuning. Customization = **prompts + project context** (markdown, session notes, completion logs).

## Files the dashboard writes

The dashboard writes markdown on this computer. It does not use a review branch.

**Day files:** the dashboard creates `days/<today>.md` only if it is missing and does not rewrite an existing focus list. The dashboard server only appends to it (next up). Briefs in `agent-output/briefs/` are written on open when today's brief is missing.

The brief may still emit `PROPOSE` or `REPLACE` lines. Those lines are stripped from the saved brief. They are not turned into tasks.

## Local dashboard server

- Binds **localhost only**.
- Serves the UI described in [SPEC.md](SPEC.md).
- **Writes through to markdown files** on disk (daily focus ticks, task completion, reflections) so the UI feels instant.
- **Assigns task IDs:** the only component that does. Scans on startup and on file change; fills in `{#id}` for plain `- [ ] task` lines.
- **No git on open:** opening a page does not pull, commit, or push.
- The brief reads those files on open for patterns and today's story.

Interaction details, screens, and data behavior: [SPEC.md](SPEC.md).

## Build order (each layer useful alone)

1. Data format + folder structure + seed projects
2. Local server + dashboard (per SPEC; **next up** on focus check)
3. On-open ranking and brief (brain adapter, monthly cap)
4. Setup wizard, start files, Obsidian manual, and a way to add a first project
