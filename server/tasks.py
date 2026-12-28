"""Line-level edits to project.md files. The server is the only writer of task IDs."""

from __future__ import annotations

from pathlib import Path
import re
import shutil

from agent.parse import (
    HEADING_RE,
    TASK_RE,
    parse_attrs,
    parse_frontmatter,
    parse_project_text,
    project_files,
)


def id_prefix(slug: str, meta: dict[str, str]) -> str:
    if meta.get("id_prefix"):
        return meta["id_prefix"]
    parts = [p for p in slug.split("-") if p]
    if len(parts) > 1:
        return "".join(p[0] for p in parts)
    return slug[:2]


ID_PREFIX_RE = re.compile(r"#([A-Za-z0-9]+)-\d+\b")


def longer_prefixes(slug: str):
    """Candidates after the default prefix: initials + next letters of the last
    word (brand-wall: bwa, bwal, ...), or more letters of a one-word slug."""
    parts = [p for p in slug.split("-") if p] or [slug]
    if len(parts) > 1:
        base, tail = "".join(p[0] for p in parts), parts[-1][1:]
    else:
        base, tail = slug[:2], slug[2:]
    for i in range(1, len(tail) + 1):
        yield base + tail[:i]
    n = 2
    while True:
        yield f"{base}{n}"
        n += 1


def max_num(text: str, prefix: str) -> int:
    nums = [int(n) for n in re.findall(rf"#{re.escape(prefix)}-(\d+)\b", text)]
    return max(nums, default=0)


def write_id_prefix(path: Path, prefix: str) -> None:
    text = path.read_text(encoding="utf-8")
    end = text.find("\n---", 3) if text.startswith("---\n") else -1
    if end == -1:
        text = f"---\nid_prefix: {prefix}\n---\n" + text
    else:
        text = text[:end] + f"\nid_prefix: {prefix}" + text[end:]
    path.write_text(text, encoding="utf-8")


def assign_ids(path: Path, prefix: str, floor: int = 0) -> tuple[int, int]:
    """Add {#<prefix>-<n>} to open `- [ ]` lines that have no ID.
    Numbers start above max(existing in file, floor). Returns (added, last number)."""
    text = path.read_text(encoding="utf-8")
    next_n = max(max_num(text, prefix), floor) + 1

    lines = text.split("\n")
    added = 0
    in_suggestions = False
    for i, line in enumerate(lines):
        # Proposals live under ## Suggestions until Accept moves them.
        # They must not receive an ID while they are still proposals.
        if line.startswith("## "):
            in_suggestions = line.strip() == "## Suggestions"
            continue
        if in_suggestions:
            continue
        m = TASK_RE.match(line)
        if not m or m.group(1) != " " or parse_attrs(m.group(3)).get("id"):
            continue
        new_id = f"#{prefix}-{next_n:03d}"
        next_n += 1
        added += 1
        if m.group(3) is None:
            lines[i] = line.rstrip() + f" {{{new_id}}}"
        else:
            block = "{" + m.group(3) + "}"
            at = line.rfind(block)
            lines[i] = line[:at] + "{" + new_id + " " + m.group(3) + "}" + line[at + len(block):]

    if added:
        path.write_text("\n".join(lines), encoding="utf-8")
    return added, next_n - 1


def append_focus(path: Path, task_id: str) -> bool:
    """Append `- <id>` under ## Focus. Does not create the file. Returns True if written."""
    if not path.is_file():
        return False
    lines = path.read_text(encoding="utf-8").split("\n")
    ids: list[str] = []
    in_focus = False
    last_item = -1
    for i, line in enumerate(lines):
        if line.startswith("## "):
            in_focus = line.strip() == "## Focus"
        elif in_focus and line.startswith("- ") and not line[2:].startswith("("):
            ids.append(line[2:].strip())
            last_item = i
    if task_id in ids:
        return False
    entry = f"- {task_id}"
    if last_item >= 0:
        lines.insert(last_item + 1, entry)
    else:
        if lines and lines[-1] != "":
            lines.append("")
        lines.extend(["## Focus", entry])
    path.write_text("\n".join(lines), encoding="utf-8")
    return True


def task_file(root: Path, task_id: str) -> Path | None:
    for path in project_files(root):
        for line in path.read_text(encoding="utf-8").split("\n"):
            m = TASK_RE.match(line)
            if m and parse_attrs(m.group(3)).get("id") == task_id:
                return path
    return None


def set_done(root: Path, task_id: str, done: bool, when: str) -> tuple[Path | None, bool]:
    """Check (`[x]` + done=<when>) or uncheck (`[ ]`, no done=) one task by ID.
    Returns (file it lives in or None if unknown, whether the file was written)."""
    for path in project_files(root):
        lines = path.read_text(encoding="utf-8").split("\n")
        for i, line in enumerate(lines):
            m = TASK_RE.match(line)
            if not m or parse_attrs(m.group(3)).get("id") != task_id:
                continue
            if (m.group(1) != " ") == done:
                return path, False
            tokens = [t for t in m.group(3).split() if not t.startswith("done=")]
            if done:
                tokens.append(f"done={when}")
            box = "x" if done else " "
            lines[i] = f"- [{box}] {m.group(2).strip()} {{{' '.join(tokens)}}}"
            path.write_text("\n".join(lines), encoding="utf-8")
            return path, True
    return None, False


def _group(prefix_of: dict[Path, str]) -> dict[str, list[Path]]:
    groups: dict[str, list[Path]] = {}
    for path, prefix in prefix_of.items():
        groups.setdefault(prefix, []).append(path)
    return groups


def assign_all(root: Path) -> dict[Path, int]:
    """Returns every file written, with the number of IDs added (0 = id_prefix only)."""
    paths = project_files(root)
    texts = {p: p.read_text(encoding="utf-8") for p in paths}
    metas = {p: parse_frontmatter(texts[p])[0] for p in paths}
    slugs = {p: metas[p].get("slug") or p.parent.name for p in paths}
    prefix_of = {p: id_prefix(slugs[p], metas[p]) for p in paths}
    in_use = set(prefix_of.values())
    for text in texts.values():
        in_use.update(ID_PREFIX_RE.findall(text))

    out: dict[Path, int] = {}
    for prefix, group in _group(prefix_of).items():
        if len(group) < 2:
            continue
        keep = [p for p in group if max_num(texts[p], prefix)] or [group[0]]
        keep += [p for p in group if metas[p].get("id_prefix") and p not in keep]
        for p in group:
            if p in keep:
                continue
            new = next(c for c in longer_prefixes(slugs[p]) if c not in in_use)
            in_use.add(new)
            write_id_prefix(p, new)
            out[p] = 0
            prefix_of[p] = new
            others = ", ".join(k.parent.name for k in keep)
            print(
                f"ID prefix collision: {p.parent.name} shared '{prefix}' with "
                f"{others}; set id_prefix: {new} in {p.parent.name}/project.md"
            )

    for prefix, group in _group(prefix_of).items():
        floor = max(max_num(p.read_text(encoding="utf-8"), prefix) for p in group)
        if len(group) > 1:
            names = ", ".join(p.parent.name for p in group)
            print(
                f"WARNING: {names} already have IDs under '{prefix}'; "
                "new IDs are numbered across all of them so none repeat."
            )
        for p in group:
            added, last = assign_ids(p, prefix, floor)
            floor = max(floor, last)
            if added:
                out[p] = out.get(p, 0) + added
    return out


def slug_from_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.strip().lower()).strip("-")


SIZES = {"S", "M", "L"}
TASK_TYPES = {"build", "design", "write", "learn", "admin", "research", "publish"}
DOMAINS = {"build", "shop", "voice", "art", "life"}
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def strip_paste(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def project_chunks(text: str) -> list[str]:
    text = strip_paste(text)
    starts = [m.start() for m in re.finditer(r"(?m)^---\s*$", text)]
    chunks: list[str] = []
    i = 0
    while i + 1 < len(starts):
        end = starts[i + 2] if i + 2 < len(starts) else len(text)
        chunks.append(text[starts[i]:end].strip() + "\n")
        i += 2
    return chunks


def preview_paste(text: str) -> tuple[list[dict] | None, str | None]:
    """Read a pasted AI reply. Returns (preview rows, error)."""
    chunks = project_chunks(text)
    if not chunks:
        return None, "paste the project blocks from the AI reply"
    rows: list[dict] = []
    seen: set[str] = set()
    for chunk in chunks:
        project = parse_project_text(chunk)
        if not project.title or not project.slug:
            return None, "each project needs a title and slug"
        if not SLUG_RE.match(project.slug):
            return None, f"bad slug: {project.slug}"
        if project.domain not in DOMAINS:
            return None, f"unknown domain: {project.domain or '(missing)'}"
        if project.slug in seen:
            return None, f"duplicate slug: {project.slug}"
        seen.add(project.slug)
        tasks = [t for m in project.milestones for t in m.tasks]
        if not project.milestones or not tasks:
            return None, f"{project.title} needs at least one milestone and one task"
        for task in tasks:
            if task.size not in SIZES:
                return None, f"{project.title}: each task needs size S, M, or L"
            if task.type not in TASK_TYPES:
                return None, f"{project.title}: each task needs a known type"
        rows.append({
            "title": project.title,
            "slug": project.slug,
            "domain": project.domain,
            "text": chunk,
            "milestones": [
                {"title": m.title, "tasks": [t.title for t in m.tasks]}
                for m in project.milestones
            ],
        })
    return rows, None


def save_paste(root: Path, text: str) -> tuple[list[str] | None, str | None]:
    rows, err = preview_paste(text)
    if err or rows is None:
        return None, err
    for row in rows:
        path = root / "projects" / row["slug"] / "project.md"
        if path.is_file():
            return None, f"a project named {row['slug']} already exists"
    written: list[str] = []
    for row in rows:
        folder = root / "projects" / row["slug"]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "project.md").write_text(row["text"], encoding="utf-8")
        written.append(row["slug"])
    assign_all(root)
    return written, None


def drop_focus_ids(path: Path, gone: set[str]) -> None:
    """Remove these task IDs from ## Focus. Leave the rest of the day file alone."""
    if not path.is_file() or not gone:
        return
    lines = path.read_text(encoding="utf-8").split("\n")
    out: list[str] = []
    in_focus = False
    for line in lines:
        if line.startswith("## "):
            in_focus = line.strip() == "## Focus"
        elif in_focus and line.startswith("- ") and line[2:].strip() in gone:
            continue
        out.append(line)
    path.write_text("\n".join(out), encoding="utf-8")


def delete_project(root: Path, slug: str, day_path: Path | None = None) -> str | None:
    """Remove projects/<slug>/ and drop its task IDs from the day file. Returns an error or None."""
    if not SLUG_RE.match(slug):
        return "bad project name"
    folder = (root / "projects" / slug).resolve()
    projects = (root / "projects").resolve()
    if folder.parent != projects or not (folder / "project.md").is_file():
        return "unknown project"
    project = parse_project_text((folder / "project.md").read_text(encoding="utf-8"), slug)
    gone = {task.id for milestone in project.milestones for task in milestone.tasks if task.id}
    shutil.rmtree(folder)
    if day_path is not None:
        drop_focus_ids(day_path, gone)
    return None


def create_project(root: Path, title: str, domain: str, task: str) -> tuple[str | None, str | None]:
    """Write projects/<slug>/project.md with one start task. Returns (slug, error)."""
    title = " ".join(title.split())
    task = " ".join(task.split())
    if not title:
        return None, "project name is required"
    if not task:
        return None, "first task is required"
    if domain not in ("build", "shop", "voice", "art", "life"):
        return None, "unknown domain"
    slug = slug_from_title(title)
    if not slug:
        return None, "project name needs letters or numbers"
    folder = root / "projects" / slug
    path = folder / "project.md"
    if path.is_file():
        return None, "a project with that name already exists"
    kind = {"art": "learn", "voice": "write"}.get(domain, "build")
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n"
        f"title: {title}\n"
        f"slug: {slug}\n"
        f"domain: {domain}\n"
        "status: active\n"
        f"summary: {title}\n"
        "---\n\n"
        "## Milestones\n\n"
        "### Start {#start}\n"
        f"- [ ] {task} {{size=S type={kind}}}\n",
        encoding="utf-8",
    )
    assign_all(root)
    return slug, None


def insert_task(path: Path, milestone_id: str, line: str) -> bool:
    """Append one checkbox under the milestone with this id. False if it isn't there."""
    text = path.read_text(encoding="utf-8")
    if line in text:
        return False
    lines = text.split("\n")
    start = None
    for i, ln in enumerate(lines):
        hm = HEADING_RE.match(ln)
        if hm and parse_attrs(hm.group(2)).get("id") == milestone_id:
            start = i
            break
    if start is None:
        return False
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("### ") or lines[j].startswith("## "):
            end = j
            break
    lines.insert(end, line)
    path.write_text("\n".join(lines), encoding="utf-8")
    return True


def dismiss_suggestion(root: Path, slug: str, title: str, stem: str) -> Path | None:
    """Remember a no. The line is not a task; list_suggestions then skips it."""
    path = root / "projects" / slug / "project.md"
    if not path.is_file():
        return None
    line = f"- [x] {title} [[{stem}]]"
    text = path.read_text(encoding="utf-8")
    if line in text:
        return path
    if not text.endswith("\n"):
        text += "\n"
    if "\n## Dismissed\n" not in f"\n{text}":
        text += "\n## Dismissed\n"
    text += line + "\n"
    path.write_text(text, encoding="utf-8")
    return path


def accept_suggestion(
    root: Path,
    slug: str,
    milestone_id: str,
    title: str,
    stem: str,
    size: str | None,
    typ: str | None,
) -> Path | None:
    """Move an accepted proposal onto main as a normal task, then give it an ID."""
    from agent.proposals import task_line

    path = root / "projects" / slug / "project.md"
    if not path.is_file():
        return None
    if not insert_task(path, milestone_id, task_line(title, stem, size, typ)):
        return None
    assign_all(root)
    return path
