"""pick_focus stays the same picker after the shared ranking."""

import unittest
from pathlib import Path

from agent.parse import Milestone, Project, Task, load_phase, load_projects
from agent.pick import lineup, lineup_rows, phase_score, pick_focus, pickable_tasks

ROOT = Path(__file__).resolve().parents[1]


def task(**kwargs) -> Task:
    fields = dict(
        id="t",
        title="Task",
        done=False,
        done_at=None,
        size="S",
        type="build",
        about=None,
        after=None,
        proposed=None,
        project_slug="shop",
        domain="shop",
        milestone_id="m",
    )
    fields.update(kwargs)
    return Task(**fields)


def project(slug, domain, tasks, order_seq=False, after=None, mid="m") -> Project:
    return Project(
        slug=slug,
        domain=domain,
        title=slug,
        notes="",
        milestones=[Milestone(mid, "Milestone", order_seq, after, slug, domain, tasks)],
    )


def legacy_pick(projects, phase, n=3, exclude_ids=None):
    """The picker as it was before rank_tasks. The test is this copy."""
    skip = exclude_ids or set()
    remaining = [t for t in pickable_tasks(projects) if t.id not in skip]
    chosen = []
    used_domains = set()
    while remaining and len(chosen) < n:
        remaining.sort(key=lambda t: t.id or "")
        remaining.sort(
            key=lambda t: phase_score(t, phase) + (50 if t.domain not in used_domains else 0),
            reverse=True,
        )
        chosen.append(remaining.pop(0))
        used_domains.add(chosen[-1].domain)
        remaining = [x for x in remaining if x.id != chosen[-1].id]
    return chosen


class PickUnchanged(unittest.TestCase):
    def test_pick_focus_matches_the_old_loop(self):
        projects = [
            project("post-bank", "shop", [
                task(id="pb-a", project_slug="post-bank", domain="shop", milestone_id="week-1"),
                task(id="pb-b", project_slug="post-bank", domain="shop", milestone_id="week-1"),
            ], mid="week-1"),
            project("song-sketches", "build", [
                task(id="ss-b", project_slug="song-sketches", domain="build"),
                task(id="ss-a", project_slug="song-sketches", domain="build", proposed="1"),
            ]),
            project("drawing", "art", [
                task(id="dr-2", project_slug="drawing", domain="art"),
                task(id="dr-1", project_slug="drawing", domain="art", done=True),
            ], order_seq=True),
            project("voice", "voice", [
                task(id="vo-1", project_slug="voice", domain="voice"),
            ], after="post-bank#week-1"),
        ]
        for phase in ("", "learn-craft", "share-work", "content", "craft"):
            for n in (1, 2, 3, 9):
                for skip in (None, {"pb-a"}):
                    old = [t.id for t in legacy_pick(projects, phase, n, skip)]
                    new = [t.id for t in pick_focus(projects, phase, n, skip)]
                    self.assertEqual(new, old, (phase, n, skip))
                    full = [t.id for t in lineup(projects, phase, skip)]
                    self.assertEqual(new, full[:n])

    def test_sample_projects_match_the_old_loop(self):
        projects = load_projects(ROOT)
        phase = load_phase(ROOT)
        for n in (1, 3, 5):
            old = [t.id for t in legacy_pick(projects, phase, n)]
            new = [t.id for t in pick_focus(projects, phase, n)]
            self.assertEqual(new, old)
            self.assertEqual(new, [t.id for t in lineup(projects, phase)][:n])

    def test_a_checklist_whose_open_tasks_are_all_next_is_one_row(self):
        projects = [
            project("post-bank", "shop", [
                task(id="pb-a", project_slug="post-bank", domain="shop", milestone_id="week-1"),
                task(id="pb-b", project_slug="post-bank", domain="shop", milestone_id="week-1"),
                task(id="pb-done", project_slug="post-bank", domain="shop", milestone_id="week-1", done=True),
            ], mid="week-1"),
            project("drawing", "art", [
                task(id="dr-1", project_slug="drawing", domain="art", milestone_id="seq"),
                task(id="dr-2", project_slug="drawing", domain="art", milestone_id="seq"),
            ], order_seq=True, mid="seq"),
            project("timer", "build", [
                task(id="only", project_slug="timer", domain="build", milestone_id="one"),
            ], mid="one"),
        ]
        projects[0].milestones[0].title = "Week 1 posts"
        rows = lineup_rows(projects, "learn-craft")
        self.assertEqual(
            [(row["kind"], row["title"]) for row in rows],
            [("task", "Task"), ("task", "Task"), ("list", "Week 1 posts")],
        )
        self.assertEqual([row["id"] for row in rows if row["kind"] == "task"], ["dr-1", "only"])

    def test_sample_sketchbook_keeps_later_lessons_out_of_the_lineup(self):
        rows = lineup_rows(load_projects(ROOT), load_phase(ROOT))
        ids = [row.get("id") for row in rows]
        self.assertIn("sk-001", ids)
        self.assertNotIn("sk-002", ids)
        self.assertNotIn("pb-003", ids)
        self.assertNotIn("ss-004", ids)


if __name__ == "__main__":
    unittest.main()
