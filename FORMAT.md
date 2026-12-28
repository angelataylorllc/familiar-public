# Task line format

Tasks live in `projects/<slug>/project.md`. One checkbox line under a milestone:

```markdown
- [ ] Title text {#sk-017 size=S type=learn}
- [x] Finished title {#sk-021 size=S type=admin done=2026-12-27T20:17+00:00}
```

The `{...}` block is space-separated `key=value` tokens. `#id` is the id token (no `id=` prefix).

## Required for a clickable dashboard checkbox

The dashboard only posts a toggle when the line has `{#id}`. Open lines with no id get one on dashboard startup via `assign_ids`. Checked lines with no id are historical; a click cannot be saved.

## size and type

- **size:** `S`, `M`, or `L`
- **type:** `build`, `design`, `write`, `learn`, `admin`, `research`, `publish`

Do not put size/type in the title, e.g. `(S design)`. Put them in the attribute block.

## Other attributes

- **done=** ISO 8601 with timezone offset. `[x]` without `done=` means finished before tracking.
- **after=** a gate: `task-id` or `slug#milestone`.
- **about=** subject project slug (voice/promo tasks).
- **proposed=** set when a suggestion is accepted.

## Headings

- **`### Title {#id}`** — a milestone. Tasks under it belong to that milestone. Optional `order=seq` (do in file order) and `after=`.
- **`## Notes`**, **`## For the brief`**, **`## Suggestions`** — file sections, not milestones. A `## ` line ends the current milestone; checkbox lines after it are ignored until the next `###`.

Do not write a heading as a task (`- [ ]## Setup`). Notes go under `## Notes` or as a `Note:` line in the milestone body.
