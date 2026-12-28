"""Feedback notes become suggestion lines.

The model does not edit project.md. It emits `PROPOSE` lines, and this module
checks them. Public Familiar does not keep a review branch, so the project
page has no open suggestions from git.
"""

from __future__ import annotations

from pathlib import Path
import re

from agent.digest import note_handle
from agent.parse import (
    FEEDBACK_CAP,
    FEEDBACK_RE,
    TASK_RE,
    Project,
    _visible,
    cap_session,
    parse_attrs,
)

LINK_RE = re.compile(r"\[\[([^\]]+)\]\]")
# Images in a feedback note are context for the model. They are not part of the task.
IMAGE_LINK_RE = re.compile(r"\[\[[^\]]+\.(?:jpe?g|png)\]\]", re.IGNORECASE)

# The model cites n1, n2, ... Python attaches the feedback stem. Image links are removed.
PROPOSE_RE = re.compile(
    r"^PROPOSE\s+([a-z0-9-]+)\s+([A-Za-z0-9-]+)\s+(n[1-9][0-9]*):\s+(.+)\s+\{([^}]+)\}\s*$"
)
PROPOSE_SHAPE = "PROPOSE <slug> <milestone> <handle>: <text> {size=S|M|L type=<word>}"
SIZES = {"S", "M", "L"}
TYPES = {"build", "design", "write", "learn", "admin", "research", "publish"}


def split_proposals(brief: str) -> tuple[str, list[str]]:
    """Drop PROPOSE lines from the brief. They are not part of the story."""
    kept: list[str] = []
    raw: list[str] = []
    for line in brief.splitlines():
        if line.startswith("PROPOSE "):
            raw.append(line.strip())
        else:
            kept.append(line)
    return "\n".join(kept).rstrip() + "\n", raw


def suggestion_line(title: str, stem: str, size: str, typ: str, milestone: str) -> str:
    """Format a single unchecked suggestion line with metadata braces."""
    return (
        f"- [ ] {title} [[{stem}]] "
        f"{{size={size} type={typ} ms={milestone}}}"
    )


def task_line(title: str, stem: str, size: str | None, typ: str | None) -> str:
    """Build an unchecked task line, optionally appending size and type metadata."""
    bits: list[str] = []
    if size:
        bits.append(f"size={size}")
    if typ:
        bits.append(f"type={typ}")
    line = f"- [ ] {title} [[{stem}]]"
    if bits:
        line += " {" + " ".join(bits) + "}"
    return line


def linked_title(title: str, stem: str) -> str:
    """Wrap a title with a `[[stem]]` wiki-link reference."""
    return f"{title} [[{stem}]]"


def _handles(notes: list[dict[str, str]]) -> dict[tuple[str, str], dict[str, str]]:
    """Same numbering digest prints, keyed on (slug, handle).

    A bare handle is not enough. n1 for one project does not match n1 cited
    under another slug. Handles stay unique across the run because digest
    numbers the whole list; the pair is what the lookup uses.
    """
    return {
        (note["slug"], note_handle(i)): note
        for i, note in enumerate(notes, start=1)
    }


def _wiki_links(title: str) -> list[str]:
    """Find all [[wiki-link]] references inside the given title."""
    return [f"[[{body}]]" for body in LINK_RE.findall(title)]


def _without_links(title: str) -> str:
    """Drop any [[link]] the model copied. The real stem is attached later."""
    return " ".join(LINK_RE.sub("", title).split())


def _without_images(title: str) -> str:
    """Remove image links like [[file.jpg]] while normalising whitespace."""
    return " ".join(IMAGE_LINK_RE.sub("", title).split())


def parse_proposals(
    raw: list[str],
    projects: list[Project],
    notes: list[dict[str, str]],
    rejections: list[str] | None = None,
) -> list[dict[str, str]]:
    """Keep a line only when the slug, milestone, handle, size, and type are real.

    `notes` is the feedback list that digest numbered. The model cites n1, n2.
    This function maps that handle to the file stem and drops any [[link]] the
    model wrote. Rejection reasons are appended when `rejections` is set.
    """
    by_slug = {p.slug: p for p in projects}
    by_handle = _handles(notes)
    out: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()

    def reject(line: str, why: str) -> None:
        if rejections is not None:
            rejections.append(f"{line} — {why}")

    for line in raw:
        line = line.strip()
        m = PROPOSE_RE.match(line)
        if not m:
            reject(line, f"want {PROPOSE_SHAPE}")
            continue
        slug, milestone, handle, title, block = m.groups()
        title = " ".join(title.split())
        if not title:
            reject(line, "empty title")
            continue
        if len(title) > 140:
            reject(line, "title longer than 140 characters")
            continue
        attrs = parse_attrs(block)
        size = attrs.get("size")
        typ = attrs.get("type")
        if size not in SIZES or typ not in TYPES:
            reject(line, f"size={size!r} type={typ!r} not in {sorted(SIZES)} / {sorted(TYPES)}")
            continue
        note = by_handle.get((slug, handle))
        if note is None:
            owners = [owner for owner, token in by_handle if token == handle]
            if owners:
                why = f"handle {handle} belongs to {', '.join(owners)}, not {slug}"
            else:
                why = f"no feedback handle {handle}"
            print(f"proposal: {slug} {handle} rejected: {why}")
            reject(line, why)
            continue
        stem = note["stem"]
        copied = _wiki_links(title)
        title = _without_links(_without_images(title))
        if copied:
            print(f"proposal: {slug} {handle} stripped {' '.join(copied)}")
        if not title:
            reject(line, "empty title after removing links")
            continue
        project = by_slug.get(slug)
        if project is None:
            reject(line, f"unknown project {slug}")
            continue
        if milestone not in {ms.id for ms in project.milestones}:
            reject(line, f"unknown milestone {milestone}")
            continue
        key = (slug, title, stem)
        if key in seen:
            reject(line, "duplicate proposal")
            continue
        seen.add(key)
        out.append({
            "slug": slug,
            "ms": milestone,
            "title": title,
            "stem": stem,
            "size": size,
            "type": typ,
        })
    return out


def _show(repo: Path, rel: str) -> str | None:
    """Public Familiar has no review branch, so there is no second copy of `rel`."""
    return None


def _section(text: str, heading: str) -> list[str]:
    """Extract lines between a `heading` line and the next `## ` subheading."""
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip() == heading:
            start = i + 1
            break
    if start is None:
        return []
    end = len(lines)
    for j in range(start, len(lines)):
        if lines[j].startswith("## "):
            end = j
            break
    return lines[start:end]


def _has_title(text: str, title: str) -> bool:
    """Return True when text contains a task line (checked or not) whose title matches."""
    for line in text.splitlines():
        m = TASK_RE.match(line)
        if m and m.group(2).strip() == title:
            return True
    return False


def append_suggestion_text(text: str, line: str) -> str:
    """Insert a suggestion line into the ## Suggestions section, preserving order."""
    if line in text:
        return text
    lines = text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if ln.strip() == "## Suggestions":
            start = i
            break
    if start is None:
        if lines and lines[-1] != "":
            lines.append("")
        lines.extend(["## Suggestions", line])
    else:
        end = len(lines)
        for j in range(start + 1, len(lines)):
            if lines[j].startswith("## "):
                end = j
                break
        lines.insert(end, line)
    return "\n".join(lines).rstrip() + "\n"


def build_review_files(root: Path, proposals: list[dict[str, str]]) -> dict[str, str]:
    """Full project.md texts to commit on familiar/agent. Main is not modified.

    The branch copy is the base, so earlier suggestions stay. A proposal whose
    title is already a real task on main is skipped (it was accepted).
    """
    if not proposals:
        return {}
    by_slug: dict[str, list[dict[str, str]]] = {}
    for item in proposals:
        by_slug.setdefault(item["slug"], []).append(item)
    files: dict[str, str] = {}
    for slug, items in by_slug.items():
        rel = f"projects/{slug}/project.md"
        main_path = root / rel
        if not main_path.is_file():
            continue
        main = main_path.read_text(encoding="utf-8")
        text = _show(root, rel) or main
        changed = False
        for item in items:
            title = linked_title(item["title"], item["stem"])
            line = suggestion_line(
                item["title"], item["stem"], item["size"], item["type"], item["ms"]
            )
            if _has_title(main.split("\n## Suggestions", 1)[0], title):
                continue
            if line in text:
                continue
            text = append_suggestion_text(text, line)
            changed = True
        if changed:
            files[rel] = text
    return files


def unhandled_feedback(root: Path) -> list[dict[str, str]]:
    """Feedback notes with no [[stem]] on a suggestion or a real task.

    One link handles the whole note. A missed proposal stays here, so the
    next run reads the note again even when git shows no new change.
    """
    notes: list[tuple[str, str, Path]] = []
    for path in _visible(root / "projects", "*/feedback/*.md"):
        rel = path.relative_to(root).as_posix()
        m = FEEDBACK_RE.match(rel)
        if m:
            notes.append((m.group(1), m.group(2), path))
    if not notes:
        return []
    by_slug: dict[str, list[tuple[str, Path]]] = {}
    for slug, stem, path in notes:
        by_slug.setdefault(slug, []).append((stem, path))
    out: list[dict[str, str]] = []
    for slug, items in by_slug.items():
        rel = f"projects/{slug}/project.md"
        main_path = root / rel
        main = main_path.read_text(encoding="utf-8") if main_path.is_file() else ""
        branch = _show(root, rel) or ""
        linked = set(LINK_RE.findall(main))
        linked.update(LINK_RE.findall("\n".join(_section(branch, "## Suggestions"))))
        for stem, path in items:
            if stem in linked:
                continue
            out.append({
                "slug": slug,
                "stem": stem,
                "text": cap_session(path.read_text(encoding="utf-8"), FEEDBACK_CAP),
            })
    return out


def feedback_quotes(root: Path, slug: str, stem: str) -> list[str]:
    """Collect checklist items (checked or unchecked) from a feedback note, minus image links."""
    path = root / "projects" / slug / "feedback" / f"{stem}.md"
    if not path.is_file():
        return []
    quotes: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^- \[[ xX]\]\s+(.+)$", line)
        if not m:
            continue
        quote = _without_images(m.group(1).strip().strip('"'))
        if quote:
            quotes.append(quote)
    return quotes


def best_quote(title: str, quotes: list[str]) -> str:
    """Pick the feedback quote that shares the most words with the given title."""
    words = {w.lower() for w in re.findall(r"[A-Za-z0-9']+", title) if len(w) > 3}
    if not quotes:
        return ""
    if not words:
        return quotes[0] if len(quotes) == 1 else ""
    best = ""
    score = 0
    for quote in quotes:
        qwords = {w.lower() for w in re.findall(r"[A-Za-z0-9']+", quote)}
        hit = len(words & qwords)
        if hit > score:
            score = hit
            best = quote
    return best if score >= 2 else ""


def list_suggestions(root: Path) -> list[dict[str, str]]:
    """Open suggestions on familiar/agent that are not already tasks on main."""
    from agent.parse import load_projects

    projects = {p.slug: p for p in load_projects(root)}
    out: list[dict[str, str]] = []
    for slug, project in projects.items():
        rel = f"projects/{slug}/project.md"
        main_path = root / rel
        main = main_path.read_text(encoding="utf-8") if main_path.is_file() else ""
        branch = _show(root, rel)
        if branch is None:
            continue
        milestones = {m.id: m.title for m in project.milestones}
        body = main.split("\n## Suggestions", 1)[0]
        for line in _section(branch, "## Suggestions"):
            m = TASK_RE.match(line)
            if not m or m.group(1) != " ":
                continue
            attrs = parse_attrs(m.group(3))
            ms = attrs.get("ms")
            if not ms or ms not in milestones:
                continue
            stored = m.group(2).strip()
            link_at = stored.rfind("[[")
            if link_at < 0 or not stored.endswith("]]"):
                continue
            stem = stored[link_at + 2 : -2]
            title = _without_images(stored[:link_at].strip())
            plain = _without_images(stored)
            if not title or not stem or _has_title(body, stored) or _has_title(body, plain):
                continue
            out.append({
                "slug": slug,
                "project": project.title,
                "title": title,
                "quote": best_quote(title, feedback_quotes(root, slug, stem)),
                "link": stem,
                "size": attrs.get("size") or "",
                "type": attrs.get("type") or "",
                "ms": ms,
                "milestone": milestones[ms],
            })
    return out
