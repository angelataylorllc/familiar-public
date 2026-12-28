#!/usr/bin/env python3
"""Localhost dashboard server: serves web/ and a small JSON API over the markdown files."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import html
import json
import mimetypes
import os
from pathlib import Path
import re
import signal
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent.brain import failed, load_env
from agent.brief import ensure_brief
from agent.calibrate import from_vault
from agent.dayfile import (
    REFLECTIONS,
    ensure_today,
    explain_focus,
    pending_reflection,
    read_focus_ids,
    read_focus_note,
    set_focus_ids,
    set_frontmatter,
    write_reflection,
)
from agent.digest import listing_tally, plain_title
from agent.parse import (
    load_phase,
    load_projects,
    parse_frontmatter,
    parse_project,
    preferred_project,
    project_files,
)
from agent.pick import (
    gate_block,
    lineup,
    lineup_rows,
    lineup_scored,
    milestones_by_key,
    open_tasks,
    tasks_by_key,
    pick_focus,
    pickable_tasks,
)
from agent.proposals import TYPES, list_suggestions
from server.sync import Sync
from server.tasks import (
    accept_suggestion,
    append_focus,
    assign_all,
    create_project,
    delete_project,
    dismiss_suggestion,
    preview_paste,
    save_paste,
    set_done,
    task_file,
)

HOST, PORT = "127.0.0.1", 8765
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
ALLOWED_ORIGINS = {f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"}
MAX_BODY = 10_000
WEB = ROOT / "web"
DOMAINS = ("build", "shop", "voice", "art", "life")
SYNC = Sync(ROOT)


def now_local() -> datetime:
    """This computer's local time. A settings timezone can replace this later."""
    return datetime.now().astimezone()


def today() -> str:
    return now_local().date().isoformat()


def daily_quote(now: datetime | None = None) -> str:
    """One line from quotes.md, stable for the calendar day. Blank if the file is missing or empty."""
    path = ROOT / "quotes.md"
    if not path.is_file():
        return ""
    lines = [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    if not lines:
        return ""
    now = now or now_local()
    return lines[(now.timetuple().tm_yday - 1) % len(lines)]


_DOING = {
    "build": "building",
    "design": "designing",
    "write": "writing",
    "learn": "learning",
    "admin": "organizing",
    "research": "researching",
    "publish": "publishing",
}
_SHORT_MAX = 45


def short_title(title: str) -> str:
    """The name before a colon, unless that name is one word. Long text stops at a word, with …"""
    text = re.sub(r"\s*\[\[[^\]]*\]\]", "", plain_title(title)).strip()
    head = text.split(":", 1)[0].strip()
    if ":" in text and len(head.split()) > 1:
        text = head
    if len(text) <= _SHORT_MAX:
        return text
    cut = text[:_SHORT_MAX].rsplit(" ", 1)[0].rstrip(" ,;-–—(")
    return cut + "…"


def current_lines() -> list[dict]:
    """The Currently… lines: the first task of each of the next three types in the lineup."""
    projects = load_projects(ROOT)
    titles = {p.slug: p.title for p in projects}
    lines: list[dict] = []
    seen: set[str] = set()
    for task in lineup(projects, load_phase(ROOT), prefer=preferred_project(ROOT)):
        if not task.type or task.type in seen:
            continue
        seen.add(task.type)
        project = titles.get(task.project_slug, task.project_slug)
        lines.append({
            "label": _DOING.get(task.type, task.type),
            "text": f"{project} · {short_title(task.title)}",
        })
        if len(lines) == 3:
            break
    return lines


def _frac(now: datetime, start: datetime, end: datetime) -> float:
    span = (end - start).total_seconds()
    if span <= 0:
        return 0.0
    return min(1.0, max(0.0, (now - start).total_seconds() / span))


def clock(now: datetime | None = None) -> dict:
    now = now or now_local()
    hour = now.hour
    if 5 <= hour < 12:
        greeting = "Good morning"
    elif 12 <= hour < 17:
        greeting = "Good afternoon"
    elif 17 <= hour < 21:
        greeting = "Good evening"
    else:
        greeting = "Good night"
    y0 = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    m0 = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    d0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    w0 = d0 - timedelta(days=now.weekday())
    m1 = datetime(now.year + (now.month == 12), now.month % 12 + 1, 1, tzinfo=now.tzinfo)
    return {
        "greeting": greeting,
        "date_label": now.strftime("%A, %B ") + str(now.day) + now.strftime(", %Y"),
        "bars": {
            "year": _frac(now, y0, y0.replace(year=y0.year + 1)),
            "month": _frac(now, m0, m1),
            "week": _frac(now, w0, w0 + timedelta(days=7)),
            "day": _frac(now, d0, d0 + timedelta(days=1)),
        },
        "moon": moon_info(now),
    }


# Mean new moon 2000-01-06 18:14 UTC; synodic month.
_NEW_MOON = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
_SYNODIC = 29.530588853
_MOON_NAMES = (
    "New moon",
    "Waxing crescent",
    "First quarter",
    "Waxing gibbous",
    "Full moon",
    "Waning gibbous",
    "Last quarter",
    "Waning crescent",
)


def moon_info(now: datetime) -> dict:
    age = (now.astimezone(timezone.utc) - _NEW_MOON).total_seconds() / 86400.0 % _SYNODIC
    illum = (1 - math.cos(2 * math.pi * age / _SYNODIC)) / 2
    idx = int((age / _SYNODIC * 8 + 0.5) % 8)
    return {
        "name": _MOON_NAMES[idx],
        "illumination": round(illum, 3),
        "waxing": age < _SYNODIC / 2,
    }


def shown_day() -> str | None:
    """Today after the agent has written it. Otherwise the latest day file. Never creates one."""
    day = today()
    folder = ROOT / "days"
    if (folder / f"{day}.md").is_file():
        return day
    if not folder.is_dir():
        return None
    earlier = sorted(
        p.stem for p in folder.glob("*.md") if p.stem < day and not p.name.startswith(".")
    )
    return earlier[-1] if earlier else None


def load_projects_with_status() -> list[tuple[str, object]]:
    out = []
    for path in project_files(ROOT):
        meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
        out.append((meta.get("status", "active"), parse_project(path)))
    return out


def pickable_payload() -> dict:
    projects = load_projects(ROOT)
    titles = {p.slug: p.title for p in projects}
    by_id = {
        t.id: t
        for p in projects
        for m in p.milestones
        for t in m.tasks
        if t.id
    }
    groups: list[dict] = []
    index: dict[str, dict] = {}
    for t in pickable_tasks(projects):
        group = index.get(t.project_slug)
        if group is None:
            group = {"project": titles.get(t.project_slug, t.project_slug), "tasks": []}
            index[t.project_slug] = group
            groups.append(group)
        group["tasks"].append({"id": t.id, "title": t.title})
    current = read_focus_ids(ROOT / "days" / f"{shown}.md") if (shown := shown_day()) else []
    locked = []
    for tid in current:
        task = by_id.get(tid)
        if task and task.done:
            locked.append({
                "id": tid,
                "title": task.title,
                "project": titles.get(task.project_slug, task.project_slug),
            })
    day_path = ROOT / "days" / f"{shown}.md" if shown else None
    return {
        "groups": groups,
        "selected": current,
        "locked": [item["id"] for item in locked],
        "locked_tasks": locked,
        "note": read_focus_note(day_path) if day_path else "",
    }


def lineup_dev() -> dict:
    """Everything behind the lineup: inputs, Today's Focus, scores, and blocked tasks."""
    projects = load_projects(ROOT)
    phase = load_phase(ROOT)
    prefer = preferred_project(ROOT)
    titles = {p.slug: p.title for p in projects}
    milestones = {(p.slug, m.id): m.title for p in projects for m in p.milestones}
    day = shown_day()
    focus = None
    if day:
        n = from_vault(ROOT, day).suggested
        focus = {"day": day, **explain_focus(ROOT, projects, phase, day, n)}
    ranked = [
        {
            "rank": i,
            "id": t.id,
            "title": t.title,
            "project": titles.get(t.project_slug, t.project_slug),
            "milestone": milestones.get((t.project_slug, t.milestone_id), t.milestone_id),
            "domain": t.domain,
            "score": score,
        }
        for i, (t, score) in enumerate(lineup_scored(projects, phase, prefer=prefer), 1)
    ]
    blocked = [
        {
            "id": t.id,
            "title": t.title,
            "project": titles.get(t.project_slug, t.project_slug),
            "reasons": reasons,
        }
        for t, reasons in open_tasks(projects)
        if reasons
    ]
    return {
        "phase": phase,
        "prefer": prefer,
        "focus": focus,
        "ranked": ranked,
        "blocked": blocked,
    }


def new_focus_ids(chosen: list[str]) -> tuple[list[str] | None, str]:
    """Done focus tasks stay. The rest must be pickable. One to three total."""
    projects = load_projects(ROOT)
    by_id = {
        t.id: t
        for p in projects
        for m in p.milestones
        for t in m.tasks
        if t.id
    }
    allowed = {t.id for t in pickable_tasks(projects)}
    shown = shown_day()
    locked = [tid for tid in (read_focus_ids(ROOT / "days" / f"{shown}.md") if shown else []) if by_id.get(tid) and by_id[tid].done]
    picked: list[str] = []
    seen = set(locked)
    for tid in chosen:
        if tid in seen:
            continue
        if tid not in allowed:
            return None, "unknown task"
        picked.append(tid)
        seen.add(tid)
    ids = locked + picked
    if not ids or len(ids) > 3:
        return None, "choose 1 to 3 tasks"
    return ids, ""


def next_up() -> dict | None:
    shown = shown_day()
    ids = set(read_focus_ids(ROOT / "days" / f"{shown}.md") if shown else [])
    projects = load_projects(ROOT)
    picked = pick_focus(
        projects, load_phase(ROOT), n=1, exclude_ids=ids, prefer=preferred_project(ROOT)
    )
    if not picked:
        return None
    t = picked[0]
    return {
        "id": t.id,
        "title": t.title,
        "project": t.project_slug,
        "domain": t.domain,
    }


def task_key(task) -> str:
    """A task's chart key: its id, or its place in the milestone when it has none."""
    return task.id or f"{task.project_slug}#{task.milestone_id}:{task.title}"


def gate_link(after: str, by_key: dict, task_keys: dict[tuple[str, str], str], tasks=None) -> dict:
    """One arrow into a gated milestone or task.

    from is a chart key. `slug#milestone` points at the milestone. `slug#task-id`
    points at that task. A bare task id still points at the task when exactly
    one task has the id, but that gate stays shut.
    """
    shut = gate_block(after, by_key, tasks)
    source = after
    if "#" not in after:
        source = task_keys.get((after, ""), after)
    elif tuple(after.split("#", 1)) not in by_key:
        source = task_keys.get((after.split("#", 1)[1], ""), after)
    return {"from": source, "gate": after, "open": not shut, "why": shut}


def chart_data(projects: list, slug: str = "") -> dict:
    """Milestones, tasks, and the links between them, for one project or all.

    Keys are shared across projects: slug#milestone for a milestone, the task
    id for a task. A link's from and to use those keys, so charts of separate
    projects can be joined later.
    """
    by_key = milestones_by_key(projects)
    tasks = tasks_by_key(projects)
    reasons = {(t.project_slug, t.milestone_id, task_key(t)): r for t, r in open_tasks(projects)}
    day = shown_day()
    focus = set(read_focus_ids(ROOT / "days" / f"{day}.md") if day else [])
    id_counts: dict[str, int] = {}
    for p in projects:
        for m in p.milestones:
            for t in m.tasks:
                if t.id:
                    id_counts[t.id] = id_counts.get(t.id, 0) + 1
    task_keys = {(tid, ""): tid for tid, n in id_counts.items() if n == 1}

    nodes: list[dict] = []
    links: list[dict] = []
    for p in projects:
        if slug and p.slug != slug:
            continue
        for m in p.milestones:
            mkey = f"{p.slug}#{m.id}"
            nodes.append({
                "key": mkey,
                "kind": "milestone",
                "project": p.slug,
                "title": m.title,
                "order_seq": m.order_seq,
                "done": m.complete(),
            })
            if m.after:
                links.append({"to": mkey, "kind": "gate", **gate_link(m.after, by_key, task_keys, tasks)})
            previous = ""
            for t in m.tasks:
                key = task_key(t)
                blocked = reasons.get((p.slug, m.id, key), [])
                nodes.append({
                    "key": key,
                    "kind": "task",
                    "project": p.slug,
                    "milestone": mkey,
                    "title": t.title,
                    "state": "done" if t.done else "blocked" if blocked else "pickable",
                    "focus": bool(t.id and t.id in focus),
                    "blocked": blocked,
                })
                if m.order_seq and previous:
                    links.append({"from": previous, "to": key, "kind": "order"})
                if t.after:
                    links.append({"to": key, "kind": "gate", **gate_link(t.after, by_key, task_keys, tasks)})
                previous = key
    return {"nodes": nodes, "links": links}


def project_pages(slug: str) -> list[dict]:
    """Extra markdown files in the project folder, besides project.md."""
    folder = ROOT / "projects" / slug
    if not folder.is_dir():
        return []
    pages = []
    for path in sorted(folder.glob("*.md")):
        if path.name == "project.md" or path.name.startswith("."):
            continue
        title = path.stem.replace("-", " ")
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
                break
        pages.append({"id": path.stem, "title": title})
    return pages


def project_page(slug: str, page_id: str) -> dict | None:
    folder = (ROOT / "projects" / slug).resolve()
    path = (folder / f"{page_id}.md").resolve()
    if not path.is_relative_to(folder) or path.name == "project.md" or not path.is_file():
        return None
    title = path.stem.replace("-", " ")
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
            break
    return {"slug": slug, "title": title, "markdown": text}


def project_detail(slug: str) -> dict | None:
    path = ROOT / "projects" / slug / "project.md"
    if not path.is_file():
        return None
    meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
    p = parse_project(path)
    milestones = []
    for m in p.milestones:
        tasks = [
            {
                "id": t.id,
                "title": t.title,
                "done": t.done,
                "size": t.size,
                "type": t.type,
                "design": t.design,
                "product": t.product,
                "step": t.step,
            }
            for t in m.tasks
        ]
        done = sum(1 for t in m.tasks if t.done)
        total = len(m.tasks)
        products = listing_tally(m)
        milestones.append({
            "id": m.id,
            "title": m.title,
            "order_seq": m.order_seq,
            "done": done,
            "total": total,
            "listed": None if products is None else products[0],
            "listing_total": None if products is None else products[1],
            "tasks": tasks,
        })
    all_done = sum(m["done"] for m in milestones)
    all_total = sum(m["total"] for m in milestones)
    try:
        suggestions = [s for s in list_suggestions(ROOT) if s["slug"] == slug]
    except Exception as err:
        print("suggestions:", err)
        suggestions = []
    return {
        "slug": p.slug,
        "title": p.title,
        "domain": p.domain,
        "summary": meta.get("summary") or "",
        "done": all_done,
        "total": all_total,
        "milestones": milestones,
        "suggestions": suggestions,
        "chart": chart_data(load_projects(ROOT), slug),
        "pages": project_pages(slug),
    }


def type_detail(typ: str) -> dict | None:
    """Every task of one type, grouped by project. None when the type is unknown."""
    if typ not in TYPES:
        return None
    projects = []
    done_n = total = 0
    for p in load_projects(ROOT):
        tasks = [
            {
                "id": t.id,
                "title": t.title,
                "done": t.done,
                "size": t.size,
            }
            for m in p.milestones
            for t in m.tasks
            if t.type == typ
        ]
        if not tasks:
            continue
        done = sum(1 for t in tasks if t["done"])
        projects.append({
            "slug": p.slug,
            "title": p.title,
            "done": done,
            "total": len(tasks),
            "project_done": sum(1 for m in p.milestones for t in m.tasks if t.done),
            "project_total": sum(len(m.tasks) for m in p.milestones),
            "tasks": tasks,
        })
        done_n += done
        total += len(tasks)
    return {"type": typ, "done": done_n, "total": total, "projects": projects}


def type_counts(projects) -> list[dict]:
    """Done and total for each type, in the same order as the home row."""
    order = ("build", "design", "write", "learn", "admin", "research", "publish")
    done = {typ: 0 for typ in order}
    total = {typ: 0 for typ in order}
    for p in projects:
        for m in p.milestones:
            for t in m.tasks:
                if t.type not in done:
                    continue
                total[t.type] += 1
                if t.done:
                    done[t.type] += 1
    return [{"type": typ, "done": done[typ], "total": total[typ]} for typ in order]


def api_key_set() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


def monthly_cap() -> str:
    return os.environ.get("ANTHROPIC_MONTHLY_CAP_USD", "").strip()


def settings_payload() -> dict:
    cap = monthly_cap()
    return {"key_set": api_key_set(), "monthly_cap": cap, "cap_set": bool(cap)}


def save_env_value(name: str, value: str) -> None:
    """Write one .env line and the current process. Never log secrets."""
    path = ROOT / ".env"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    out: list[str] = []
    found = False
    prefix = name + "="
    for line in lines:
        if line.strip().startswith(prefix):
            out.append(prefix + value)
            found = True
        else:
            out.append(line)
    if not found:
        out.append(prefix + value)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.environ[name] = value


def save_api_key(key: str) -> None:
    save_env_value("ANTHROPIC_API_KEY", key)


def save_monthly_cap(cap: str) -> None:
    save_env_value("ANTHROPIC_MONTHLY_CAP_USD", cap)


def home() -> dict:
    day = today()
    ensure_today(
        ROOT,
        load_projects(ROOT),
        load_phase(ROOT),
        day,
        from_vault(ROOT, day).suggested,
    )
    ensure_brief(ROOT, day)
    shown = shown_day()
    projects = load_projects_with_status()
    tasks = {
        t.id: t
        for _, p in projects
        for m in p.milestones
        for t in m.tasks
        if t.id
    }

    focus = []
    for tid in read_focus_ids(ROOT / "days" / f"{shown}.md") if shown else []:
        t = tasks.get(tid)
        focus.append({
            "id": tid,
            "title": t.title if t else None,
            "project": t.project_slug if t else None,
            "domain": t.domain if t else None,
            "done": bool(t and t.done),
        })

    domains = []
    for d in DOMAINS:
        items = []
        for status, p in projects:
            if status != "active" or p.domain != d:
                continue
            all_tasks = [t for m in p.milestones for t in m.tasks]
            items.append({
                "slug": p.slug,
                "title": p.title,
                "done": sum(1 for t in all_tasks if t.done),
                "total": len(all_tasks),
            })
        domains.append({"domain": d, "projects": items})

    brief_path = ROOT / "agent-output" / "briefs" / f"{shown}.md" if shown else None
    brief = brief_path.read_text(encoding="utf-8") if brief_path and brief_path.is_file() else ""
    if failed(brief):
        brief = ""

    payload = {
        "date": day,
        "focus": focus,
        "focus_done": sum(1 for f in focus if f["done"]),
        "brief": brief_html(brief),
        "domains": domains,
        "types": type_counts([p for _, p in projects]),
        "banner": "",
        "quote": daily_quote(),
        "currently": current_lines(),
        "reflection": reflection_offer(day),
        **clock(),
    }
    if shown and shown != day:
        when = datetime.strptime(shown, "%Y-%m-%d")
        payload["brief_from"] = "Brief from " + when.strftime("%a %b ") + str(when.day) + "."
    return payload


def reflection_offer(day: str) -> dict | None:
    stem = pending_reflection(ROOT, day)
    if not stem:
        return None
    when = datetime.strptime(stem, "%Y-%m-%d").replace(tzinfo=now_local().tzinfo)
    return {"date": stem, "weekday": when.strftime("%A").lower()}


def _bold(s: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)


def brief_html(src: str) -> str:
    """Escape first, then headings / bold / lists only."""
    if not src:
        return ""
    out: list[str] = []
    in_list = False
    for raw in html.escape(src).splitlines():
        m = re.match(r"^(#{1,3}) (.+)$", raw)
        if m:
            if in_list:
                out.append("</ul>")
                in_list = False
            tag = f"h{len(m.group(1))}"
            out.append(f"<{tag}>{_bold(m.group(2))}</{tag}>")
            continue
        if raw.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{_bold(raw[2:])}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        if raw.strip():
            out.append(f"<p>{_bold(raw)}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/api/home":
            self.send_json(home())
            return
        if path == "/api/settings":
            self.send_json(settings_payload())
            return
        if path == "/api/setup-prompt":
            prompt = ROOT / "prompts" / "setup-projects.md"
            if not prompt.is_file():
                return self.send_json({"error": "setup prompt missing"}, 404)
            query = self.path.split("?", 1)[1] if "?" in self.path else ""
            fields = {}
            for part in query.split("&"):
                if "=" not in part:
                    continue
                key, _, value = part.partition("=")
                fields[unquote(key)] = unquote(value.replace("+", " "))
            title = " ".join(fields.get("title", "").split())
            domain = fields.get("domain", "").strip()
            if not title:
                return self.send_json({"error": "project name is required"}, 400)
            if domain not in DOMAINS:
                return self.send_json({"error": "unknown domain"}, 400)
            text = (
                f"The project name is {title}. The kind of work is {domain}.\n"
                "Write one project with that name and domain, unless the person "
                "clearly describes more than one project.\n\n"
                + prompt.read_text(encoding="utf-8")
            )
            return self.send_json({"prompt": text})
        if path == "/settings":
            return self.send_static("/settings.html")
        if path == "/setup":
            return self.send_static("/setup.html")
        if path == "/lineup":
            return self.send_static("/lineup.html")
        if path == "/api/lineup":
            projects = load_projects(ROOT)
            return self.send_json({
                "rows": lineup_rows(projects, load_phase(ROOT), preferred_project(ROOT))
            })
        if path == "/api/lineup/dev":
            return self.send_json(lineup_dev())
        if path == "/api/chart":
            projects = load_projects(ROOT)
            phase = load_phase(ROOT)
            prefer = preferred_project(ROOT)
            return self.send_json({
                "projects": [{"slug": p.slug, "title": p.title} for p in projects],
                "chart": chart_data(projects),
                "ranked": [task.id for task in lineup(projects, phase, prefer=prefer)],
            })
        if path == "/chart":
            return self.send_static("/chart.html")
        if path == "/api/pickable":
            self.send_json(pickable_payload())
            return
        proj = re.fullmatch(r"/api/project/([a-z0-9-]+)", path)
        if proj:
            data = project_detail(proj.group(1))
            if data is None:
                return self.send_json({"error": "unknown project"}, 404)
            return self.send_json(data)
        page = re.fullmatch(r"/api/project/([a-z0-9-]+)/page/([^/]+)", path)
        if page:
            data = project_page(page.group(1), unquote(page.group(2)))
            if data is None:
                return self.send_json({"error": "not found"}, 404)
            return self.send_json(data)
        if re.fullmatch(r"/project/[a-z0-9-]+", path):
            return self.send_static("/project.html")
        if re.fullmatch(r"/project/[a-z0-9-]+/chart", path):
            return self.send_static("/chart.html")
        if re.fullmatch(r"/project/[a-z0-9-]+/page/[^/]+", path):
            return self.send_static("/page.html")
        kind = re.fullmatch(r"/api/type/([a-z]+)", path)
        if kind:
            data = type_detail(kind.group(1))
            if data is None:
                return self.send_json({"error": "unknown type"}, 404)
            return self.send_json(data)
        if re.fullmatch(r"/type/[a-z]+", path):
            return self.send_static("/type.html")
        self.send_static(path)

    def do_POST(self) -> None:
        if (self.headers.get("Host") or "").lower() not in ALLOWED_HOSTS:
            return self.send_json({"error": "bad host"}, 403)
        origin = self.headers.get("Origin")
        if origin is not None and origin not in ALLOWED_ORIGINS:
            return self.send_json({"error": "bad origin"}, 403)
        ctype = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            return self.send_json({"error": "expected application/json"}, 415)

        path = self.path.split("?", 1)[0]
        limit = 50_000 if path in ("/api/setup-preview", "/api/setup-save") else MAX_BODY
        body = self.read_json(limit)
        if body is None:
            return self.send_json({"error": "bad json"}, 400)

        if path == "/api/open":
            # Public Familiar is one computer. Opening a page does not pull git.
            return self.send_json({"ok": True, "message": ""})

        if path == "/api/settings":
            if "monthly_cap" in body:
                raw = body.get("monthly_cap", "")
                if not isinstance(raw, str):
                    return self.send_json({"error": "monthly_cap must be text"}, 400)
                raw = raw.strip()
                try:
                    cap = float(raw)
                except ValueError:
                    return self.send_json({"error": "monthly cap must be a number"}, 400)
                if cap < 0:
                    return self.send_json({"error": "monthly cap cannot be negative"}, 400)
                save_monthly_cap(raw)
                return self.send_json(settings_payload())
            key = body.get("api_key", "")
            if not isinstance(key, str):
                return self.send_json({"error": "api_key must be text"}, 400)
            key = key.strip()
            if not key or any(ch.isspace() for ch in key):
                return self.send_json({"error": "paste the API key on one line"}, 400)
            save_api_key(key)
            return self.send_json(settings_payload())

        if path == "/api/projects":
            title = body.get("title", "")
            domain = body.get("domain", "")
            task = body.get("task", "")
            if not all(isinstance(value, str) for value in (title, domain, task)):
                return self.send_json({"error": "title, domain, and task must be text"}, 400)
            with SYNC.lock:
                slug, err = create_project(ROOT, title, domain, task)
            if err:
                return self.send_json({"error": err}, 400)
            return self.send_json({"slug": slug})

        if path == "/api/project-delete":
            slug = body.get("slug", "")
            if not isinstance(slug, str):
                return self.send_json({"error": "slug must be text"}, 400)
            shown = shown_day()
            day_path = ROOT / "days" / f"{shown}.md" if shown else None
            with SYNC.lock:
                err = delete_project(ROOT, slug, day_path)
            if err:
                return self.send_json({"error": err}, 400)
            return self.send_json({"ok": True, "slug": slug})

        if path in ("/api/setup-preview", "/api/setup-save"):
            reply = body.get("reply", "")
            if not isinstance(reply, str):
                return self.send_json({"error": "reply must be text"}, 400)
            if path == "/api/setup-preview":
                rows, err = preview_paste(reply)
                if err:
                    return self.send_json({"error": err}, 400)
                preview = [
                    {k: row[k] for k in ("title", "slug", "domain", "milestones")}
                    for row in rows
                ]
                return self.send_json({"projects": preview})
            with SYNC.lock:
                slugs, err = save_paste(ROOT, reply)
            if err:
                return self.send_json({"error": err}, 400)
            return self.send_json({"slugs": slugs})

        task = re.fullmatch(r"/api/task/([A-Za-z0-9_-]+)", path)
        if task:
            if not isinstance(body.get("done"), bool):
                return self.send_json({"error": "done must be true or false"}, 400)
            when = now_local().isoformat(timespec="minutes")
            with SYNC.lock:
                file = task_file(ROOT, task.group(1))
                if file is None:
                    return self.send_json({"error": "unknown task"}, 404)
                set_done(ROOT, task.group(1), body["done"], when)
            nxt = next_up() if body["done"] else None
            return self.send_json({"id": task.group(1), "done": body["done"], "next_up": nxt})

        if path == "/api/new-focus":
            note = body.get("note", "")
            chosen = body.get("ids")
            if not isinstance(note, str) or not isinstance(chosen, list):
                return self.send_json({"error": "note and ids required"}, 400)
            if not all(isinstance(tid, str) and tid for tid in chosen):
                return self.send_json({"error": "ids must be task ids"}, 400)
            note = " ".join(note.split())
            if len(note) > 400:
                return self.send_json({"error": "note is too long"}, 400)
            ids, err = new_focus_ids(chosen)
            if ids is None:
                return self.send_json({"error": err}, 400)
            shown = shown_day()
            day_path = ROOT / "days" / f"{shown}.md" if shown else None
            if day_path is None or not day_path.is_file():
                return self.send_json({"error": "no day file"}, 404)
            changed = ids != read_focus_ids(ROOT / "days" / f"{shown}.md")
            if not note and not changed:
                return self.send_json({"error": "nothing to save"}, 400)
            with SYNC.lock:
                if note:
                    set_frontmatter(day_path, "focus_note", note)
                if changed:
                    set_focus_ids(day_path, ids)
            return self.send_json({"ok": True, "ids": ids, "note": note})

        if path == "/api/reflection":
            value = body.get("value")
            if value not in REFLECTIONS:
                return self.send_json({"error": "value must be a reflection"}, 400)
            stem = pending_reflection(ROOT, today())
            day_path = ROOT / "days" / f"{stem}.md" if stem else None
            if day_path is None or not day_path.is_file():
                return self.send_json({"error": "nothing to reflect on"}, 409)
            with SYNC.lock:
                write_reflection(day_path, value)
            return self.send_json({"ok": True, "date": stem, "value": value})

        if path == "/api/focus":
            tid = body.get("id")
            if not isinstance(tid, str) or not tid:
                return self.send_json({"error": "id required"}, 400)
            shown = shown_day()
            day_path = ROOT / "days" / f"{shown}.md" if shown else None
            if day_path is None or not day_path.is_file():
                return self.send_json({"error": "no day file"}, 404)
            if task_file(ROOT, tid) is None:
                return self.send_json({"error": "unknown task"}, 404)
            with SYNC.lock:
                append_focus(day_path, tid)
            return self.send_json({"ok": True, "id": tid})

        if path == "/api/suggestion":
            wanted = {k: body.get(k) for k in ("slug", "ms", "title", "link", "size", "type")}
            if not all(isinstance(v, str) and v for v in wanted.values()):
                return self.send_json({"error": "missing fields"}, 400)
            match = next(
                (
                    s for s in list_suggestions(ROOT)
                    if s["slug"] == wanted["slug"]
                    and s["ms"] == wanted["ms"]
                    and s["title"] == wanted["title"]
                    and s["link"] == wanted["link"]
                    and s["size"] == wanted["size"]
                    and s["type"] == wanted["type"]
                ),
                None,
            )
            if match is None:
                return self.send_json({"error": "unknown suggestion"}, 404)
            if body.get("action") == "dismiss":
                with SYNC.lock:
                    wrote = dismiss_suggestion(
                        ROOT, match["slug"], match["title"], match["link"]
                    )
                    if wrote is None:
                        return self.send_json({"error": "could not dismiss"}, 409)
                return self.send_json({"ok": True, "slug": match["slug"]})
            with SYNC.lock:
                wrote = accept_suggestion(
                    ROOT,
                    match["slug"],
                    match["ms"],
                    match["title"],
                    match["link"],
                    match["size"] or None,
                    match["type"] or None,
                )
                if wrote is None:
                    return self.send_json({"error": "could not accept"}, 409)
            return self.send_json({"ok": True, "slug": match["slug"]})

        self.send_json({"error": "not found"}, 404)

    def read_json(self, limit: int = MAX_BODY) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0 or length > limit:
            return None
        try:
            data = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def send_json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_static(self, path: str) -> None:
        rel = "index.html" if path == "/" else path.lstrip("/")
        target = (WEB / rel).resolve()
        if not target.is_relative_to(WEB.resolve()) or not target.is_file():
            self.send_error(404)
            return
        body = target.read_bytes()
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    load_env(ROOT / ".env")
    written = assign_all(ROOT)
    for path, n in written.items():
        print(f"assigned {n} task IDs in {path.parent.name}")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"familiar dashboard on http://{HOST}:{PORT}")

    def _stop(_signum, _frame) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _stop)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
