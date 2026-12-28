"""How many listed focus tasks were checked, and a count for the next day.

A check counts when its done= date is the same day it was listed. A checked
line with no done= was finished before tracking, so it stays out. The
suggested count is the median of the last 7 days, held between 1 and 3.
No history leaves the count at 3.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .dayfile import read_focus_ids
from .parse import load_projects

WINDOW = 7


@dataclass(frozen=True)
class DayPace:
    day: str
    checked: int
    listed: int


@dataclass(frozen=True)
class Calibration:
    days: tuple[DayPace, ...]
    suggested: int


def done_day(done_at: str | None) -> str | None:
    if not done_at or len(done_at) < 10:
        return None
    day = done_at[:10]
    parts = day.split("-")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return None
    return day


def suggested_count(counts: list[int]) -> int:
    if not counts:
        return 3
    ordered = sorted(counts)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        value = float(ordered[mid])
    else:
        value = (ordered[mid - 1] + ordered[mid]) / 2
    rounded = int(value + 0.5)
    if rounded < 1:
        return 1
    if rounded > 3:
        return 3
    return rounded


def pace(
    days: list[tuple[str, list[str]]],
    done_at: dict[str, str | None],
    today: str,
) -> Calibration:
    """Days before today only. `done_at` maps a task id to its done= value."""
    earlier = sorted((day, ids) for day, ids in days if day < today)
    rows: list[DayPace] = []
    for day, ids in earlier[-WINDOW:]:
        listed: list[str] = []
        seen: set[str] = set()
        for tid in ids:
            if tid in seen:
                continue
            seen.add(tid)
            listed.append(tid)
        checked = sum(1 for tid in listed if done_day(done_at.get(tid)) == day)
        rows.append(DayPace(day, checked, len(listed)))
    return Calibration(tuple(rows), suggested_count([row.checked for row in rows]))


def one_line(result: Calibration) -> str:
    """The single FACTS line. The day-by-day record stays in the note file."""
    if not result.days:
        return f"no recent checks. next focus count: {result.suggested}"
    counts = ", ".join(str(row.checked) for row in result.days)
    return f"recent listed checks: {counts}. next focus count: {result.suggested}"


def render(result: Calibration) -> str:
    lines = [f"suggested: {result.suggested}"]
    for row in result.days:
        lines.append(f"{row.day}: {row.checked} of {row.listed}")
    return "\n".join(lines) + "\n"


def write_note(root: Path, result: Calibration) -> str:
    rel = "agent-output/calibration.md"
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(result), encoding="utf-8")
    return rel


def from_vault(root: Path, today: str) -> Calibration:
    done_at: dict[str, str | None] = {}
    for project in load_projects(root):
        for milestone in project.milestones:
            for task in milestone.tasks:
                if task.id:
                    done_at[task.id] = task.done_at
    folder = root / "days"
    rows: list[tuple[str, list[str]]] = []
    if folder.is_dir():
        for path in sorted(folder.glob("*.md")):
            rows.append((path.stem, read_focus_ids(path)))
    return pace(rows, done_at, today)
