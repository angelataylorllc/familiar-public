"""Parse project.md files into tasks and milestones. No I/O besides reading paths."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re

HEADING_RE = re.compile(r"^### (.+?)(?: \{([^}]+)\})?\s*$")
TASK_RE = re.compile(r"^- \[([ xX])\] (.+?)(?: \{([^}]+)\})?\s*$")
SESSION_RE = re.compile(r"^projects/([^./][^/]*)/sessions/(\d{4}-\d{2}-\d{2})\.md$")
FEEDBACK_RE = re.compile(r"^projects/([^./][^/]*)/feedback/([^/]+)\.md$")
SESSION_CAP = 400
FEEDBACK_CAP = 1200


@dataclass
class Task:
    id: str | None
    title: str
    done: bool
    done_at: str | None
    size: str | None
    type: str | None
    about: str | None
    after: str | None
    proposed: str | None
    project_slug: str
    domain: str
    milestone_id: str
    design: str | None = None
    product: str | None = None
    step: str | None = None


@dataclass
class Milestone:
    id: str
    title: str
    order_seq: bool
    after: str | None
    project_slug: str
    domain: str
    tasks: list[Task] = field(default_factory=list)

    def complete(self) -> bool:
        return bool(self.tasks) and all(t.done for t in self.tasks)


@dataclass
class Project:
    slug: str
    domain: str
    title: str
    notes: str
    milestones: list[Milestone]
    brief: str = ""


def parse_attrs(block: str | None) -> dict[str, str]:
    out: dict[str, str] = {}
    if not block:
        return out
    for tok in block.split():
        if tok.startswith("#"):
            out["id"] = tok[1:]
        elif "=" in tok:
            k, _, v = tok.partition("=")
            out[k] = v
    return out


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    meta: dict[str, str] = {}
    for line in parts[1].splitlines():
        if ":" not in line:
            continue
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip().strip('"')
    return meta, parts[2]


def _h2(body: str, title: str) -> str:
    """Text under one ## heading, stopping at the next ## heading."""
    marker = f"## {title}"
    start = body.find(marker)
    if start < 0:
        return ""
    rest = body[start + len(marker):].lstrip("\r\n")
    return re.split(r"\n(?=## (?!#))", rest, maxsplit=1)[0].strip()


def parse_project_text(text: str, fallback_slug: str = "") -> Project:
    meta, body = parse_frontmatter(text)
    slug = meta.get("slug") or fallback_slug
    domain = meta.get("domain") or ""
    title = meta.get("title") or slug
    notes = ""
    if "## Notes" in body:
        # Stop at the next ## section so ## Suggestions is not part of the notes.
        rest = body.split("## Notes", 1)[1]
        notes = re.split(r"\n(?=## (?!#))", rest, maxsplit=1)[0].strip()

    milestones: list[Milestone] = []
    current: Milestone | None = None
    for line in body.splitlines():
        # A ## section (Notes, Suggestions) is not a milestone. Checkbox lines
        # under it must not count toward the previous milestone's progress.
        if line.startswith("## "):
            current = None
            continue
        hm = HEADING_RE.match(line)
        if hm:
            attrs = parse_attrs(hm.group(2))
            current = Milestone(
                id=attrs.get("id") or "",
                title=hm.group(1).strip(),
                order_seq=attrs.get("order") == "seq",
                after=attrs.get("after"),
                project_slug=slug,
                domain=domain,
            )
            milestones.append(current)
            continue
        tm = TASK_RE.match(line)
        if tm and current is not None:
            attrs = parse_attrs(tm.group(3))
            current.tasks.append(
                Task(
                    id=attrs.get("id"),
                    title=tm.group(2).strip(),
                    done=tm.group(1).lower() == "x",
                    done_at=attrs.get("done"),
                    size=attrs.get("size"),
                    type=attrs.get("type"),
                    about=attrs.get("about"),
                    after=attrs.get("after"),
                    proposed=attrs.get("proposed"),
                    project_slug=slug,
                    domain=domain,
                    milestone_id=current.id,
                    design=attrs.get("design"),
                    product=attrs.get("product"),
                    step=attrs.get("step"),
                )
            )
    return Project(
        slug=slug,
        domain=domain,
        title=title,
        notes=notes,
        milestones=milestones,
        brief=_h2(body, "For the brief"),
    )


def parse_project(path: Path) -> Project:
    return parse_project_text(path.read_text(encoding="utf-8"), path.parent.name)


def _visible(base: Path, pattern: str) -> list[Path]:
    # pathlib's glob matches dot-folders; projects/ is an Obsidian vault (.obsidian/, .trash/).
    return sorted(
        p for p in base.glob(pattern)
        if not any(part.startswith(".") for part in p.relative_to(base).parts)
    )


def project_files(root: Path) -> list[Path]:
    return _visible(root / "projects", "*/project.md")


def session_files(root: Path) -> list[Path]:
    return _visible(root / "projects", "*/sessions/*.md")


def load_projects(root: Path) -> list[Project]:
    return [parse_project(p) for p in project_files(root)]


def load_phase(root: Path) -> str:
    meta, _ = parse_frontmatter((root / "portfolio.md").read_text(encoding="utf-8"))
    return meta.get("current_phase") or ""


def preferred_project(root: Path) -> str:
    """The project named by the newest session note that contains `prefer:`.

    A later note with no prefer line leaves the earlier choice in place, so a
    day with nothing new does not need another note.
    """
    notes: list[tuple[str, float, Path]] = []
    for path in session_files(root):
        rel = path.relative_to(root).as_posix()
        match = SESSION_RE.match(rel)
        if not match:
            continue
        notes.append((match.group(2), path.stat().st_mtime, path))
    for _day, _mtime, path in sorted(notes, reverse=True):
        for line in path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if text.lower().startswith("prefer:"):
                return text.split(":", 1)[1].strip()
    return ""


def cap_session(text: str, n: int = SESSION_CAP) -> str:
    one = " ".join(text.split())
    if len(one) <= n:
        return one
    return one[: n - 1].rstrip() + "…"


def load_recent_sessions(
    root: Path, changed: list[str], per_project: int = 3
) -> list[dict[str, str]]:
    """Last N session files per project that changed since the last run.

    On first run, take the newest N on disk per project.
    """
    if changed == ["(first-run)"]:
        paths = [
            p.relative_to(root).as_posix()
            for p in session_files(root)
        ]
    else:
        paths = [p for p in changed if SESSION_RE.match(p)]
    by_slug: dict[str, list[tuple[str, Path]]] = {}
    for rel in paths:
        m = SESSION_RE.match(rel)
        if not m:
            continue
        path = root / rel
        if not path.is_file():
            continue
        by_slug.setdefault(m.group(1), []).append((m.group(2), path))
    out: list[dict[str, str]] = []
    for slug, items in sorted(by_slug.items()):
        items.sort(key=lambda x: x[0], reverse=True)
        for date, path in items[:per_project]:
            out.append({
                "slug": slug,
                "date": date,
                "text": cap_session(path.read_text(encoding="utf-8")),
            })
    return out


def load_changed_feedback(root: Path, changed: list[str]) -> list[dict[str, str]]:
    """Markdown feedback notes new or changed since the last run.

    Only `projects/<slug>/feedback/*.md` is read. A jpeg or png next to the
    note is context for a person; this function never opens it.
    """
    if changed == ["(first-run)"]:
        paths = [
            p.relative_to(root).as_posix()
            for p in _visible(root / "projects", "*/feedback/*.md")
        ]
    else:
        paths = [p for p in changed if FEEDBACK_RE.match(p)]
    out: list[dict[str, str]] = []
    for rel in paths:
        m = FEEDBACK_RE.match(rel)
        if not m:
            continue
        path = root / rel
        if not path.is_file():
            continue
        out.append({
            "slug": m.group(1),
            "stem": m.group(2),
            "text": cap_session(path.read_text(encoding="utf-8"), FEEDBACK_CAP),
        })
    return out
