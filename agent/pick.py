"""Pickability and daily focus selection. Deterministic; no LLM."""

from __future__ import annotations

from .parse import Milestone, Project, Task

# current_phase → domain the agent should prefer
PHASE_DOMAIN = {
    "learn-craft": "art",
    "share-work": "voice",
}


def milestones_by_key(projects: list[Project]) -> dict[tuple[str, str], Milestone]:
    """(project slug, milestone id) → milestone. Shared with the brief."""
    return {(p.slug, m.id): m for p in projects for m in p.milestones}


def tasks_by_key(projects: list[Project]) -> dict[tuple[str, str], Task]:
    """(project slug, task id) → task. A gate can wait on one task this way."""
    return {
        (p.slug, t.id): t
        for p in projects
        for m in p.milestones
        for t in m.tasks
        if t.id
    }


def gate_block(
    after: str | None,
    by_key: dict[tuple[str, str], Milestone],
    tasks: dict[tuple[str, str], Task] | None = None,
) -> str:
    """Why an after= gate is shut. Empty when it is open or there is no gate.

    `slug#milestone` waits on the whole milestone. `slug#task-id` waits on that
    one task. A bare id never opens, because it does not say which project.
    """
    if not after:
        return ""
    if "#" not in after:
        return f"gate {after} is not in slug#milestone form, so it never opens"
    key = tuple(after.split("#", 1))
    m = by_key.get(key)
    if m is not None:
        if not m.complete():
            return f"waits on {after}"
        return ""
    task = (tasks or {}).get(key)
    if task is None:
        return f"gate {after} names no milestone or task"
    if not task.done:
        return f"waits on {after}"
    return ""


def gate_ok(
    after: str | None,
    by_key: dict[tuple[str, str], Milestone],
    tasks: dict[tuple[str, str], Task] | None = None,
) -> bool:
    return not gate_block(after, by_key, tasks)


def block_reasons(
    task: Task,
    milestone: Milestone,
    by_key: dict[tuple[str, str], Milestone],
    earlier_open: bool,
    tasks: dict[tuple[str, str], Task] | None = None,
) -> list[str]:
    """Why an open task is not pickable. Empty means it is.

    earlier_open: an open task comes before this one in the same milestone.
    """
    reasons = []
    shut = gate_block(milestone.after, by_key, tasks)
    if shut:
        reasons.append("milestone " + shut)
    if milestone.order_seq and earlier_open:
        reasons.append("an earlier task in this in-order milestone is still open")
    if not task.id:
        reasons.append("no id")
    if task.proposed:
        reasons.append("proposed, not accepted yet")
    shut = gate_block(task.after, by_key, tasks)
    if shut:
        reasons.append("task " + shut)
    return reasons


def open_tasks(projects: list[Project]) -> list[tuple[Task, list[str]]]:
    """Every open task with its block reasons, in project file order."""
    by_key = milestones_by_key(projects)
    tasks = tasks_by_key(projects)
    out: list[tuple[Task, list[str]]] = []
    for p in projects:
        for m in p.milestones:
            earlier_open = False
            for t in m.tasks:
                if t.done:
                    continue
                out.append((t, block_reasons(t, m, by_key, earlier_open, tasks)))
                earlier_open = True
    return out


def pickable_tasks(projects: list[Project]) -> list[Task]:
    return [t for t, reasons in open_tasks(projects) if not reasons]


def score_parts(task: Task, phase: str, prefer: str = "") -> dict[str, int]:
    """Each named piece of a task's score. A piece that does not apply is 0."""
    domain = PHASE_DOMAIN.get(phase, "")
    return {
        "phase domain": 10 if domain and task.domain == domain else 0,
        # A session note names one project to lead.
        "prefer": 100 if prefer and task.project_slug == prefer else 0,
    }


def phase_score(task: Task, phase: str, prefer: str = "") -> int:
    return sum(score_parts(task, phase, prefer).values())


def rank_tasks(tasks: list[Task], phase: str, used_domains: set[str], prefer: str = "") -> list[Task]:
    """Order one round of the focus picker.

    Higher phase score first. A domain not yet chosen this lineup gets +50.
    Equal scores keep id order. This is the only sort the picker uses.
    """
    ranked = sorted(tasks, key=lambda t: t.id or "")
    ranked.sort(
        key=lambda t: phase_score(t, phase, prefer) + (50 if t.domain not in used_domains else 0),
        reverse=True,
    )
    return ranked


def lineup(
    projects: list[Project],
    phase: str,
    exclude_ids: set[str] | None = None,
    prefer: str = "",
) -> list[Task]:
    """Every pickable task, in the order pick_focus would take them."""
    return [task for task, _score in lineup_scored(projects, phase, exclude_ids, prefer)]


def lineup_scored(
    projects: list[Project],
    phase: str,
    exclude_ids: set[str] | None = None,
    prefer: str = "",
) -> list[tuple[Task, dict[str, int]]]:
    """The lineup, each task with the score it had at the moment it was chosen.

    "new domain" is the +50, which depends on the tasks chosen before it.
    """
    skip = exclude_ids or set()
    remaining = [t for t in pickable_tasks(projects) if t.id not in skip]
    chosen: list[tuple[Task, dict[str, int]]] = []
    used: set[str] = set()
    while remaining:
        remaining = rank_tasks(remaining, phase, used, prefer)
        task = remaining.pop(0)
        score = score_parts(task, phase, prefer)
        score["new domain"] = 0 if task.domain in used else 50
        score["total"] = sum(score.values())
        chosen.append((task, score))
        used.add(task.domain)
        remaining = [item for item in remaining if item.id != task.id]
    return chosen


def pick_focus(
    projects: list[Project],
    phase: str,
    n: int = 3,
    exclude_ids: set[str] | None = None,
    prefer: str = "",
) -> list[Task]:
    return lineup(projects, phase, exclude_ids, prefer)[:n]


def lineup_rows(projects: list[Project], phase: str, prefer: str = "") -> list[dict]:
    """The lineup as a short list of checklists and leftover tasks.

    A checklist becomes one row when every open task in it is already next.
    That row keeps the place of the checklist's first task. A checklist with
    one open task, or with an open task that is not next, stays as tasks.
    """
    ordered = lineup(projects, phase, prefer=prefer)
    by_key = milestones_by_key(projects)
    titles = {p.slug: p.title for p in projects}
    present: dict[tuple[str, str], set[str]] = {}
    for task in ordered:
        present.setdefault((task.project_slug, task.milestone_id), set()).add(task.id or "")
    folded: set[tuple[str, str]] = set()
    rows: list[dict] = []
    for task in ordered:
        key = (task.project_slug, task.milestone_id)
        if key in folded:
            continue
        milestone = by_key.get(key)
        open_ids = {
            item.id for item in milestone.tasks if item.id and not item.done
        } if milestone else set()
        if len(open_ids) > 1 and open_ids <= present.get(key, set()):
            folded.add(key)
            rows.append({
                "kind": "list",
                "title": milestone.title,
                "project": titles.get(task.project_slug, task.project_slug),
                "slug": task.project_slug,
                "domain": task.domain,
            })
            continue
        rows.append({
            "kind": "task",
            "id": task.id,
            "title": task.title,
            "project": titles.get(task.project_slug, task.project_slug),
            "slug": task.project_slug,
            "domain": task.domain,
        })
    return rows
