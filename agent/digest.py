"""Plain-language facts for the brief. No LLM, and no call to the API.

Task counts become words. A real tally, such as products, stays a count.
Blockers and unlocks are named in words. S/M/L becomes quick/medium/big.
Feedback lines keep slug, milestone ids, and a short handle because PROPOSE is parsed from them.
The feedback filename stays out of FACTS. Python maps the handle back to it.
"""

from __future__ import annotations

from datetime import date
import re

from .calibrate import done_day
from .parse import Milestone, Project, Task
from .pick import PHASE_DOMAIN, gate_ok, milestones_by_key, tasks_by_key

# A whole title. The comma clause is the set name, not thrown away.
# tests/title_cases.json is the shared contract with web/tasktext.js.
_PLAIN_TITLE_RE = re.compile(
    r"^Items \d+[–-]\d+(?:,\s*(?P<clause>[^:]+))?:\s*(?P<action>.+)$",
    re.I,
)

PHASE_MILESTONE = {
    "learn-craft": ("sketchbook", "lessons"),
    "share-work": ("post-bank", "week-1"),
}

SIZES = {"S": "quick", "M": "medium", "L": "big"}


def note_handle(index: int) -> str:
    """1-based position in this run's feedback list: n1, n2, ...

    The same list order must be passed to parse_proposals. The handle is not
    a filename, and it is the only way a PROPOSE line names its note.
    """
    if index < 1:
        raise ValueError(index)
    return f"n{index}"


def pace_word(done: int, total: int) -> str:
    if total <= 0 or done <= 0:
        return "not started"
    if done >= total:
        return "done"
    frac = done / total
    if frac < 0.25:
        return "just started"
    if frac <= 0.75:
        return "partway"
    return "nearly done"


def listing_tally(milestone: Milestone) -> tuple[int, int] | None:
    """Done and total listing cells: tasks tagged product=, not the art master.

    The launch grid bar reads these same two numbers from the project API.
    An Items N–M title is not a count.
    """
    cells = [t for t in milestone.tasks if t.product and t.step != "master"]
    if not cells:
        return None
    return sum(1 for t in cells if t.done), len(cells)


def status(milestone: Milestone) -> str:
    """Words, plus a product count when the milestone has listing cells."""
    products = listing_tally(milestone)
    if products:
        done, total = products
        return f"{pace_word(done, total)}, {done} of {total} products listed"
    done = sum(1 for task in milestone.tasks if task.done)
    return pace_word(done, len(milestone.tasks))


def _by_id(projects: list[Project]) -> dict[str, Task]:
    return {
        task.id: task
        for project in projects
        for milestone in project.milestones
        for task in milestone.tasks
        if task.id
    }


def _unlocks_next(task: Task, milestone: Milestone | None) -> str:
    if not milestone or not milestone.order_seq:
        return "none"
    waiting = [item for item in milestone.tasks if not item.done]
    if not waiting or waiting[0].title != task.title:
        return "none"
    if len(waiting) < 2:
        return "none"
    return plain_title(waiting[1].title)


def plain_title(title: str) -> str:
    """Drop a leading Items N–M prefix. A comma clause follows the action.

    Listing counts come from product= cells, not from this text.
    """
    match = _PLAIN_TITLE_RE.match(title.strip())
    if not match:
        return title
    action = match.group("action").strip()
    if not action:
        return title
    action = action[0].upper() + action[1:]
    clause = (match.group("clause") or "").strip().rstrip(".")
    if not clause:
        return action
    return f"{action.rstrip('.')} for the {clause}."


def last_done_line(projects: list[Project], today: str, previous_focus: list[str]) -> str:
    """The newest done= task from the last two days, or "" when nothing is that recent."""
    newest = None
    for project in projects:
        for milestone in project.milestones:
            for task in milestone.tasks:
                if task.done and done_day(task.done_at):
                    if newest is None or task.done_at > newest[2].done_at:
                        newest = (project, milestone, task)
    if newest is None:
        return ""
    project, milestone, task = newest
    finished = date.fromisoformat(done_day(task.done_at))
    if not 0 <= (date.fromisoformat(today) - finished).days <= 2:
        return ""
    line = f"last_done: {project.title}: {plain_title(task.title)} ({finished:%b} {finished.day}"
    if task.id and task.id in previous_focus:
        line += ", from yesterday's focus"
    line += ")"
    if all(t.done for t in milestone.tasks):
        line += f". That finished {plain_title(milestone.title)}"
    return line


def _task_state(task: Task, by_key, by_id, tasks) -> str:
    """A task is ready, waiting on one blocker, or done. Pace words stay on milestones."""
    if task.done:
        return "done"
    if task.after and not gate_ok(task.after, by_key, tasks):
        blocker = plain_title(_blocker_title(task.after, by_key, by_id))
        if blocker:
            return f"waiting on {blocker}"
    return "ready"


def _waiting_on(after: str, by_key, by_id) -> str:
    if "#" in after:
        slug, name = after.split("#", 1)
        milestone = by_key.get((slug, name))
        if milestone:
            return f"{plain_title(milestone.title)}, which is {status(milestone)}"
        task = by_id.get(name)
        if task:
            return plain_title(task.title)
    task = by_id.get(after)
    if task:
        return plain_title(task.title)
    return ""


def _blocker_title(after: str, by_key, by_id) -> str:
    if "#" in after:
        slug, name = after.split("#", 1)
        milestone = by_key.get((slug, name))
        if milestone:
            return plain_title(milestone.title)
        task = by_id.get(name)
        return plain_title(task.title) if task else ""
    task = by_id.get(after)
    return plain_title(task.title) if task else ""


def _waiting_lines(projects: list[Project], by_key, by_id, tasks) -> list[str]:
    """One line per blocker. A later step in a chain is left out."""
    raw: list[tuple[str, str, str]] = []
    for project in projects:
        for milestone in project.milestones:
            if milestone.after and not gate_ok(milestone.after, by_key, tasks):
                name = _waiting_on(milestone.after, by_key, by_id)
                if name:
                    raw.append((plain_title(milestone.title), name, milestone.after))
            for task in milestone.tasks:
                if task.done or not task.after or gate_ok(task.after, by_key, tasks):
                    continue
                name = _waiting_on(task.after, by_key, by_id)
                if name:
                    raw.append((plain_title(task.title), name, task.after))
    blocked = {title for title, _, _ in raw}
    groups: dict[str, list[str]] = {}
    order: list[str] = []
    for title, display, after in raw:
        if plain_title(_blocker_title(after, by_key, by_id)) in blocked:
            continue
        if display not in groups:
            order.append(display)
            groups[display] = []
        groups[display].append(title)
    lines: list[str] = []
    for display in order:
        titles = groups[display]
        if len(titles) == 1:
            lines.append(f"{titles[0]} is waiting on {display}")
        elif len(titles) == 2:
            lines.append(f"{titles[0]} and {titles[1]} are waiting on {display}")
        else:
            lines.append(f"{', '.join(titles[:-1])}, and {titles[-1]} are waiting on {display}")
    return lines


def digest(
    projects: list[Project],
    phase: str,
    focus: list[Task],
    sessions: list[dict[str, str]] | None = None,
    feedback: list[dict[str, str]] | None = None,
    focus_note: str = "",
    last_done: str = "",
) -> str:
    by_key = milestones_by_key(projects)
    by_id = _by_id(projects)
    tasks = tasks_by_key(projects)
    titles = {project.slug: project.title for project in projects}
    lines: list[str] = [f"phase: {phase}"]
    prefer = PHASE_DOMAIN.get(phase, "")
    if prefer:
        lines.append(f"prefers {prefer}")
    if focus_note.strip():
        lines.append("focus note: " + " ".join(focus_note.split()))
    if last_done:
        lines.append(last_done)

    mapped = PHASE_MILESTONE.get(phase)
    if mapped and mapped in by_key:
        key_milestone = by_key[mapped]
        lines.append(f"{plain_title(key_milestone.title)} is {status(key_milestone)}")

    for task in focus:
        milestone = by_key.get((task.project_slug, task.milestone_id))
        size = SIZES.get(task.size or "", "")
        kind = ", ".join(part for part in (size, task.type or "", task.domain or "") if part)
        who = titles.get(task.project_slug, task.project_slug)
        line = f"{who}: {plain_title(task.title)}" + (f" ({kind})" if kind else "")
        line += f". {_task_state(task, by_key, by_id, tasks)}"
        nxt = _unlocks_next(task, milestone)
        if nxt != "none":
            line += f". once_done: {plain_title(nxt)}"
        if task.about:
            line += f". about {titles.get(task.about, task.about)}"
        lines.append("focus: " + line)

    waiting = _waiting_lines(projects, by_key, by_id, tasks)
    if waiting:
        lines.append("waiting_on:")
        lines.extend(f"  - {line}" for line in waiting)

    notes = [f"{project.title}: {project.brief.strip()}" for project in projects if project.brief.strip()]
    if notes:
        lines.append("notes:")
        lines.extend(f"  - {note}" for note in notes)

    if sessions:
        lines.append("recent sessions:")
        for session in sessions:
            who = titles.get(session["slug"], session["slug"])
            lines.append(f"  - {who} {session['date']}: {session['text']}")

    # Slug, milestone ids, and a short handle stay here on purpose.
    # The model cites the handle. It never sees the feedback filename.
    if feedback:
        lines.append("feedback:")
        for index, note in enumerate(feedback, start=1):
            project = next((p for p in projects if p.slug == note["slug"]), None)
            miles = ", ".join(m.id for m in project.milestones) if project else ""
            lines.append(
                f"  - {note['slug']} {note_handle(index)} milestones={miles}: {note['text']}"
            )
    return "\n".join(lines)
