"""Today's brief. Rank the day first, then ask Claude once."""

from __future__ import annotations

from pathlib import Path
import threading

from .brain import complete, failed
from .dayfile import previous_focus_ids, read_focus_ids, recent_focus_note
from .digest import digest, last_done_line
from .parse import load_phase, load_projects, load_recent_sessions
from .pick import pickable_tasks
from .proposals import split_proposals

VOICE = Path(__file__).resolve().parent.parent / "prompts" / "brief-voice.md"
_lock = threading.Lock()


def tasks_for(projects, ids: list[str]):
    by_id = {t.id: t for p in projects for m in p.milestones for t in m.tasks if t.id}
    return [by_id[i] for i in ids if i in by_id]


def split_replace(brief: str) -> tuple[str, list[str] | None]:
    kept: list[str] = []
    repl: list[str] | None = None
    for line in brief.splitlines():
        if line.startswith("REPLACE:"):
            repl = line.split(":", 1)[1].split()
        else:
            kept.append(line)
    return "\n".join(kept).rstrip() + "\n", repl


def build_prompt(
    phase: str,
    focus,
    projects,
    sessions,
    focus_note: str = "",
    focus_n: int = 3,
    last_done: str = "",
) -> str:
    facts = digest(projects, phase, focus, sessions, None, focus_note, last_done)
    structure = (
        "Structure, nothing else:\n"
        "1. One title line: # …\n"
        "2. A short overview.\n"
        "3. ## The day's thread — one short paragraph per task in today_focus, in order. "
        "No paragraph for any other task.\n"
        "4. ## Noticed — at most 3 bullets.\n"
        "No extra sections. No closing slogan.\n"
    )
    if focus_n < 3:
        carry = (
            "Today's focus list was shortened from the calibration counts. "
            "Keep that list. Do not write a REPLACE line.\n"
        )
    else:
        carry = (
            "Today's focus already carries unfinished tasks from yesterday. "
            "Keep them. Add a final line `REPLACE: id id id` only when "
            "recent_sessions show the work turned in a new direction. "
            "Exactly 3 IDs, all from pickable_ids, all different. "
            "If you are not replacing, do not write a REPLACE line.\n"
        )
    return f"{structure}{carry}\nFACTS:\n{facts}\n"


def with_catalog(prompt: str, focus, projects, allow_replace: bool) -> str:
    prompt += f"\ntoday_focus: {' '.join(t.id for t in focus if t.id)}\n"
    if allow_replace:
        catalog = "\n".join(
            f"{t.id} {t.title}" for t in pickable_tasks(projects) if t.id
        )
        prompt += f"pickable_ids:\n{catalog}\n"
    return prompt


def _ready(path: Path) -> bool:
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8")
    return bool(text.strip()) and not failed(text)


def ensure_brief(root: Path, day: str) -> None:
    """Write agent-output/briefs/<day>.md if today does not already have one.

    Call this after the day file exists. A skip or error leaves the file
    missing so the next open can try again. REPLACE and PROPOSE lines are
    stripped; this step does not rewrite the focus list or add suggestions.
    """
    path = root / "agent-output" / "briefs" / f"{day}.md"
    if _ready(path):
        return
    if not VOICE.is_file():
        return
    with _lock:
        if _ready(path):
            return
        projects = load_projects(root)
        phase = load_phase(root)
        day_path = root / "days" / f"{day}.md"
        focus = tasks_for(projects, read_focus_ids(day_path))
        shortened = len(focus) < 3
        prompt = build_prompt(
            phase,
            focus,
            projects,
            load_recent_sessions(root, ["(first-run)"]),
            recent_focus_note(root, day),
            1 if shortened else 3,
            last_done_line(projects, day, previous_focus_ids(root, day)),
        )
        prompt = with_catalog(prompt, focus, projects, allow_replace=not shortened)
        reply = complete(prompt, VOICE.read_text(encoding="utf-8").strip())
        if failed(reply):
            return
        brief, _repl = split_replace(reply)
        brief, _proposed = split_proposals(brief)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(brief, encoding="utf-8")
