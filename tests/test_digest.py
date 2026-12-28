"""Digest words, product counts, and the ids that PROPOSE still needs."""

from pathlib import Path
import json
import unittest

from agent.digest import digest, listing_tally, pace_word, plain_title
from agent.parse import Milestone, Project, Task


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
        project_slug="sketchbook",
        domain="art",
        milestone_id="lessons",
    )
    fields.update(kwargs)
    return Task(**fields)


def milestone(tasks, **kwargs) -> Milestone:
    fields = dict(
        id="lessons",
        title="Lessons",
        order_seq=False,
        after=None,
        project_slug="sketchbook",
        domain="art",
        tasks=tasks,
    )
    fields.update(kwargs)
    return Milestone(**fields)


def project(milestones, **kwargs) -> Project:
    fields = dict(slug="sketchbook", domain="art", title="Sketchbook", notes="", milestones=milestones)
    fields.update(kwargs)
    return Project(**fields)


class PaceWords(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual(pace_word(0, 10), "not started")
        self.assertEqual(pace_word(1, 10), "just started")
        self.assertEqual(pace_word(2, 10), "just started")
        self.assertEqual(pace_word(1, 4), "partway")
        self.assertEqual(pace_word(3, 4), "partway")
        self.assertEqual(pace_word(4, 5), "nearly done")
        self.assertEqual(pace_word(10, 10), "done")


class DigestText(unittest.TestCase):
    def test_products_stay_and_task_counts_become_words(self):
        done = task(
            id="sk-000",
            title="Items 1–2: finish 2 studies",
            done=True,
            size="M",
        )
        designed = task(
            id="sk-005",
            title="Items 13–17: draw 5 studies",
            done=True,
            size="L",
            type="design",
        )
        current = task(
            id="sk-001",
            title="Items 3–7: draw 5 studies",
            size="L",
            type="design",
        )
        nxt = task(
            id="sk-002",
            title="Items 3–7: ink 5 pages",
        )
        lessons = milestone(
            [done, designed, current, nxt],
            title="Lessons.",
            order_seq=True,
        )
        book = project([lessons])
        text = digest([book], "learn-craft", [current])
        self.assertIn("Lessons. is partway", text)
        self.assertNotIn("products listed", text)
        self.assertNotIn("of 30", text)
        self.assertIn("Sketchbook: Draw 5 studies", text)
        self.assertIn(". ready", text)
        self.assertIn("once_done: Ink 5 pages", text)
        self.assertNotIn("Items 3–7", text)
        self.assertIn("(big, design, art)", text)

    def test_product_count_matches_grid_cells(self):
        """Items 1–5 plus a title of 30 used to read as 6 of 30. The grid counts cells."""
        ranged = task(
            id="sk-old",
            title="Items 1–5: list prints",
            done=True,
        )
        card = task(
            id="sk-100",
            title="SK-001 Apple: list card",
            done=True,
            product="card",
            design="SK-001",
        )
        print_task = task(
            id="sk-102",
            title="SK-001 Apple: list print",
            product="print",
            design="SK-001",
        )
        art = task(
            id="sk-101",
            title="SK-001 Apple: draw the master",
            done=True,
            type="design",
            step="master",
            design="SK-001",
        )
        lessons = milestone(
            [ranged, card, print_task, art],
            title="Print set (30 studies).",
        )
        book = project([lessons])
        self.assertEqual(listing_tally(lessons), (1, 2))
        text = digest([book], "learn-craft", [])
        self.assertIn("1 of 2 products listed", text)
        self.assertNotIn("6 of 30", text)
        self.assertNotIn("of 30 products", text)
        self.assertNotIn("tasks", text)
        self.assertNotIn("size=", text)
        self.assertNotIn("sk-001", text)

    def test_waiting_on_uses_a_task_title(self):
        blocker = task(id="ss-007", title="Pick the loop", project_slug="song-sketches", domain="build", milestone_id="words")
        blocked = task(
            id="ss-008",
            title="Write the chorus",
            after="ss-007",
            project_slug="song-sketches",
            domain="build",
            milestone_id="words",
        )
        words = milestone([blocker, blocked], id="words", title="Words", project_slug="song-sketches", domain="build")
        songs = project([words], slug="song-sketches", domain="build", title="Song sketches")
        text = digest([songs], "share-work", [])
        self.assertIn("Write the chorus is waiting on Pick the loop", text)
        self.assertNotIn("ss-007", text)

    def test_feedback_keeps_ids_for_propose(self):
        box = milestone([], id="mvp", title="MVP", project_slug="song-sketches", domain="build")
        songs = project([box], slug="song-sketches", domain="build", title="Song sketches")
        text = digest(
            [songs],
            "share-work",
            [],
            feedback=[{"slug": "song-sketches", "stem": "note", "text": "Save the session."}],
        )
        self.assertIn("song-sketches n1 milestones=mvp:", text)
        self.assertNotIn("[[note]]", text)

    def test_digest_has_no_raw_task_fraction(self):
        tasks = [
            task(
                id=f"t{i}",
                title=f"Task {i}",
                done=i < 2,
            )
            for i in range(14)
        ]
        book = project([milestone(tasks, title="Modules")])
        text = digest([book], "learn-craft", [tasks[2]])
        self.assertNotRegex(text, r"\d+/\d+")
        self.assertIn(". ready", text)
        self.assertNotIn("2/14", text)

    def test_item_range_prefix_is_stripped(self):
        current = task(
            id="sk-001",
            title="Items 3–7: draw 5 studies",
        )
        nxt = task(
            id="sk-002",
            title="Items 3-7: ink 5 pages",
        )
        later = task(
            id="sk-004",
            title="Items 8–12: ink 5 pages",
            after="sk-001",
        )
        lessons = milestone(
            [current, nxt, later],
            title="Lessons: 30 studies",
            order_seq=True,
        )
        book = project([lessons])
        text = digest([book], "learn-craft", [current])
        self.assertIn("focus: Sketchbook: Draw 5 studies", text)
        self.assertIn("once_done: Ink 5 pages", text)
        self.assertIn("Ink 5 pages is waiting on Draw 5 studies", text)
        self.assertNotRegex(text, r"Items \d+[–-]\d+")

    def test_shared_title_cases(self):
        path = Path(__file__).with_name("title_cases.json")
        cases = json.loads(path.read_text(encoding="utf-8"))
        ranged = "Items 3–7: ink 5 pages"
        expected = "Ink 5 pages"
        self.assertIn(expected, [row["plain"] for row in cases if row["title"] == ranged])
        for row in cases:
            self.assertEqual(plain_title(row["title"]), row["plain"], row["title"])


if __name__ == "__main__":
    unittest.main()
