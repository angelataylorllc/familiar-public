"""Today's focus list. Carry unfinished tasks forward; fill to three."""

from __future__ import annotations

from pathlib import Path

from .parse import Project, Task, parse_frontmatter, preferred_project
from .pick import lineup, open_tasks, pick_focus, pickable_tasks

REFLECTIONS = ("too much", "about right", "too little")
MISS_PREFIX = "agent missed this morning:"


def miss_reason(reply: str) -> str:
    """The part of a brain skip or error worth keeping in the day file."""
    text = reply.strip()
    for prefix in ("(brain error:", "(brain skipped:"):
        if text.startswith(prefix) and text.endswith(")"):
            text = text[len(prefix):-1]
            break
    return " ".join(text.split()) or "unknown"


def note_miss(path: Path, reason: str) -> None:
    """Append one miss line after the focus list. A second call leaves the file alone."""
    line = f"{MISS_PREFIX} {miss_reason(reason)}"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    if any(ln.startswith(MISS_PREFIX) for ln in text.splitlines()):
        return
    if text and not text.endswith("\n"):
        text += "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n" + line + "\n", encoding="utf-8")


def read_focus_ids(path: Path) -> list[str]:
    ids: list[str] = []
    in_focus = False
    if not path.is_file():
        return ids
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            in_focus = line.strip() == "## Focus"
        elif in_focus and line.startswith("- ") and not line[2:].startswith("("):
            ids.append(line[2:].strip())
    return ids


def previous_focus_ids(root: Path, day: str) -> list[str]:
    folder = root / "days"
    if not folder.is_dir():
        return []
    earlier = sorted(p for p in folder.glob("*.md") if p.stem < day)
    if not earlier:
        return []
    return read_focus_ids(earlier[-1])


def choose_focus(
    projects: list[Project],
    phase: str,
    carried_ids: list[str],
    n: int = 3,
    prefer: str = "",
) -> list[Task]:
    """Keep yesterday's unfinished tasks, in the same order, then fill to n."""
    pickable = {t.id: t for t in pickable_tasks(projects) if t.id}
    chosen: list[Task] = []
    seen: set[str] = set()
    for tid in carried_ids:
        task = pickable.get(tid)
        if task is None or tid in seen:
            continue
        chosen.append(task)
        seen.add(tid)
        if len(chosen) == n:
            return chosen
    chosen.extend(
        pick_focus(projects, phase, n=n - len(chosen), exclude_ids=seen, prefer=prefer)
    )
    return chosen


def explain_focus(root: Path, projects: list[Project], phase: str, day: str, n: int = 3) -> dict:
    """Today's Focus list, with where each task came from.

    The day file keeps only ids, so the source is worked out again from the
    files: a task still pickable from the previous day file was carried, and
    one in the rank fill for the open slots came from the ranking. Anything
    else was put there later, by new focus, the next-up offer, or a REPLACE.
    """
    prefer = preferred_project(root)
    earlier = sorted(p for p in (root / "days").glob("*.md") if p.stem < day)
    previous = earlier[-1].stem if earlier else ""
    carried_ids = read_focus_ids(earlier[-1]) if earlier else []
    pickable = {t.id for t in pickable_tasks(projects) if t.id}
    carried: list[str] = []
    for tid in carried_ids:
        if tid in pickable and tid not in carried and len(carried) < n:
            carried.append(tid)
    fill = [
        t.id
        for t in pick_focus(projects, phase, n=n - len(carried), exclude_ids=set(carried), prefer=prefer)
    ]
    rank = {t.id: i for i, t in enumerate(lineup(projects, phase, prefer=prefer), 1)}
    blocked = {t.id: reasons for t, reasons in open_tasks(projects) if t.id}
    tasks = {t.id: t for p in projects for m in p.milestones for t in m.tasks if t.id}
    rows = []
    for tid in read_focus_ids(root / "days" / f"{day}.md"):
        task = tasks.get(tid)
        if tid in carried:
            source = f"carried from {previous}"
        elif tid in fill:
            source = "filled by rank"
        else:
            source = "changed after the morning pick"
        rows.append({
            "id": tid,
            "title": task.title if task else "",
            "project": task.project_slug if task else "",
            "done": bool(task and task.done),
            "source": source,
            "rank": rank.get(tid),
            "blocked": blocked.get(tid, []) if task and not task.done else [],
        })
    return {
        "previous": previous,
        "count": n,
        "carried": carried,
        "fill": fill,
        "rows": rows,
    }


def render_day(day: str, tasks: list[Task]) -> str:
    ids = "\n".join(f"- {t.id}" for t in tasks) or "- (none pickable)"
    return f"---\ndate: {day}\n---\n\n# {day}\n\n## Focus\n{ids}\n"


def ensure_today(
    root: Path, projects: list[Project], phase: str, day: str, n: int = 3
) -> bool:
    """Write days/<day>.md if it is missing. Return whether this call created it.

    `n` is the calibration count. An existing day file is left alone.
    """
    path = root / "days" / f"{day}.md"
    if path.is_file():
        return False
    tasks = choose_focus(
        projects, phase, previous_focus_ids(root, day), n=n, prefer=preferred_project(root)
    )
    path.parent.mkdir(exist_ok=True)
    path.write_text(render_day(day, tasks), encoding="utf-8")
    return True


def read_reflection(path: Path) -> str | None:
    if not path.is_file():
        return None
    meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
    value = meta.get("reflection", "")
    return value if value in REFLECTIONS else None


def pending_reflection(root: Path, day: str) -> str | None:
    """The latest day before `day` that has a file and no reflection yet."""
    folder = root / "days"
    if not folder.is_dir():
        return None
    earlier = sorted(p for p in folder.glob("*.md") if p.stem < day)
    if not earlier or read_reflection(earlier[-1]):
        return None
    return earlier[-1].stem


def set_frontmatter(path: Path, key: str, value: str) -> None:
    """Set one frontmatter line. The focus list below it stays put."""
    value = " ".join(value.split())
    if not value:
        raise ValueError(key)
    text = path.read_text(encoding="utf-8")
    line = f"{key}: {value}"
    if not text.startswith("---"):
        path.write_text(f"---\n{line}\n---\n\n" + text, encoding="utf-8")
        return
    parts = text.split("---", 2)
    if len(parts) < 3:
        path.write_text(f"---\n{line}\n---\n\n" + text, encoding="utf-8")
        return
    lines = [ln for ln in parts[1].splitlines() if ln and not ln.startswith(f"{key}:")]
    lines.append(line)
    body = parts[2]
    if body.startswith("\n"):
        body = body[1:]
    path.write_text("---\n" + "\n".join(lines) + "\n---\n" + body, encoding="utf-8")


def write_reflection(path: Path, value: str) -> None:
    """Set `reflection:` in the day file's frontmatter. Focus lines stay put."""
    if value not in REFLECTIONS:
        raise ValueError(value)
    set_frontmatter(path, "reflection", value)


def read_focus_note(path: Path) -> str:
    if not path.is_file():
        return ""
    meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
    return " ".join(meta.get("focus_note", "").split())


def recent_focus_note(root: Path, day: str) -> str:
    """Today's focus note, or the previous day file's note when today has none."""
    folder = root / "days"
    today = folder / f"{day}.md"
    note = read_focus_note(today)
    if note or not folder.is_dir():
        return note
    earlier = sorted(p for p in folder.glob("*.md") if p.stem < day)
    if not earlier:
        return ""
    return read_focus_note(earlier[-1])


def set_focus_ids(path: Path, ids: list[str]) -> None:
    text = path.read_text(encoding="utf-8")
    head, sep, _tail = text.partition("## Focus\n")
    if not sep:
        head = text.rstrip() + "\n\n"
    body = "\n".join(f"- {i}" for i in ids) + "\n"
    path.write_text(head + "## Focus\n" + body, encoding="utf-8")
