# familiar — interaction spec

Cottagecore-themed project dashboard. Data lives in markdown; the local server reads and writes files on this computer.

## Home (login screen)

Single summary screen in a **chromeless window** at login.

**Header / atmosphere**

- Greeting
- Quote
- Moon phase and date

**Progress**

- Year, month, week, and day progress bars

**Focus**

- **Today's Focus** — 3 tasks (from the daily focus loop)
- **Currently…** — short lines for what you’re building, learning, making

**PM**

- Latest **PM brief**, written when the dashboard opens after today's focus is ranked

**Domains**

Five tiles, one per domain. Domains are defined by **brain space / mode of work**, not topic:

| Domain | Mode of work |
|--------|--------------|
| **build** | Making systems and code |
| **shop** | Products and commerce |
| **voice** | Branding and communication |
| **art** | Personal craft |
| **life** | Foundations (income, admin, trading) |

Each tile shows:

- Active projects per domain
- Mini progress bars per project
- Click through to project detail

## Daily focus loop

- **When the dashboard opens:** Familiar selects **3 tasks** from open tasks that have IDs, aiming for **domain balance**, and writes their IDs to `days/YYYY-MM-DD.md` if that file is missing.
- Checking a box updates the **daily progress bar immediately** (local server writes `done=` on the task line).
- **Daily bar** = focus tasks that are done, regardless of their `done=` timestamp.
- **Unfinished tasks** return to the pool automatically, because they are still unchecked in `project.md`.
- **Next up**: when a focus task is finished early, offer the next **pickable** task that same day (append its ID to the day file). Pickability is unchanged: `order=seq` still only exposes the first open task in that milestone, so finishing it unlocks the following one immediately. This removes the accidental one-task-per-day cap. The dashboard is the only refill path: it offers the next task on check and appends its ID. Familiar creates the day file only if it is missing and never modifies an existing one.
- Optional **one-tap reflection** at rollover: too much / about right / too little (stored in the day file).

## Completion log

Derived, not written separately: the **proposed** tasks come from `days/` files, and the **completed** tasks come from `done=` timestamps on task lines.

For analytics, a **logical day** runs from rollover to rollover (e.g. 07:00 to 07:00), not midnight to midnight.

Familiar reviews patterns over time and **calibrates** task size, count, type, and domain mix to actual throughput; records findings in `agent-output/calibration.md`.

## Project page

- **Milestones** (e.g. Beta, MVP1, MVP2), each with its own progress bar
- **Tasks** grouped under milestones
- **Progress is derived** from completed tasks
- **Manual milestone override** only when a milestone cannot be broken into tasks

## Tasks

One checkbox line under a milestone heading in `projects/<slug>/project.md`:

```markdown
- [x] Contour drawing of your shoe {#sk-001 size=S type=learn done=2026-12-27T14:22+00:00}
```

- **Project and milestone** come from where the line lives, not from attributes.
- **size** S / M / L; **type** short open vocabulary (build, design, write, learn, admin, research).
- **about=<slug>** (voice tasks): links promotional work to its subject project. Promotional work lives in a voice project, not the subject.
- **type=publish** for posting tasks.
- **done=** ISO 8601 with timezone offset; the single source of truth for completion. `[x]` without `done=` means "finished before tracking": it counts toward progress and is excluded from calibration.
- **order=seq** on a milestone heading (`### Title {#id order=seq}`): tasks must be done in order, so Familiar only proposes the first open one.
- **after=** a gate: `slug#milestone` or `slug#task-id`, allowed on a milestone heading or on a single task line (use sparingly). A milestone gate is satisfied when that milestone is complete. A task gate is satisfied when that task is checked. A bare id never opens.
- **A task is pickable** for daily focus only if all three hold:
  1. its milestone is not `order=seq`, or it is that milestone's first open task;
  2. its milestone's `after=` (if any) is satisfied;
  3. its own `after=` (if any) is satisfied.

## Portfolio strategy

`portfolio.md` (yours) lists ordered phases and a `current_phase` in frontmatter. Familiar reads it first and weights daily focus toward the current phase, then applies domain balance. Phase names (`learn-craft`, `share-work`) deliberately differ from domain names. You advance the phase by editing `current_phase`; Familiar never changes it, but may suggest advancing in a brief.
- Plain `- [ ] task` lines are fine; the local server assigns missing IDs as `<prefix>-<n>`. The prefix is derived from the slug (initials of its hyphen-separated words, e.g. `song-sketches` → `ss`; a one-word slug uses its first two letters, e.g. `sketchbook` → `sk`). An optional `id_prefix` frontmatter field overrides it.

## Session notes

- Path: `projects/<slug>/sessions/YYYY-MM-DD.md`
- AI assists with naming and filing; Familiar reads the notes for priority
- Familiar uses session content for priority and brief decisions

## Local server

- **localhost only**
- Starts at login with the dashboard
- Serves UI and **persists UI actions to markdown** (focus ticks, completions, reflections)
- Writes stay on this computer. The dashboard does not pull, commit, or push; see [ARCHITECTURE.md](ARCHITECTURE.md)
- Ranking and the brief run in the same local server as the dashboard
