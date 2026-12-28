"""PROPOSE lines cite n1, n2. Python attaches the feedback filename."""

from contextlib import redirect_stdout
from io import StringIO
import unittest

from agent.digest import digest
from agent.parse import Milestone, Project
from agent.proposals import _handles, parse_proposals, suggestion_line


def song_sketches() -> Project:
    return Project(
        slug="song-sketches",
        domain="build",
        title="Song sketches",
        notes="",
        milestones=[
            Milestone(
                id="mvp",
                title="MVP",
                order_seq=False,
                after=None,
                project_slug="song-sketches",
                domain="build",
            )
        ],
    )


NOTES = [
    {"slug": "song-sketches", "stem": "2026-12-20-lesson", "text": "The second verse is hard to sing."},
    {"slug": "song-sketches", "stem": "2026-12-21-review", "text": "Keep the chorus shorter."},
]


def post_bank() -> Project:
    return Project(
        slug="post-bank",
        domain="voice",
        title="Post bank",
        notes="",
        milestones=[
            Milestone(
                id="mvp",
                title="MVP",
                order_seq=False,
                after=None,
                project_slug="post-bank",
                domain="voice",
            )
        ],
    )


def _parse(raw: list[str], projects: list[Project], notes: list[dict[str, str]]):
    rejected: list[str] = []
    log = StringIO()
    with redirect_stdout(log):
        parsed = parse_proposals(raw, projects, notes, rejected)
    return parsed, rejected, log.getvalue()


class TwoFeedbackNotes(unittest.TestCase):
    def test_facts_show_handles_not_filenames(self):
        text = digest([song_sketches()], "share-work", [], feedback=NOTES)
        self.assertIn("song-sketches n1 milestones=mvp:", text)
        self.assertIn("song-sketches n2 milestones=mvp:", text)
        self.assertNotIn("2026-12-20-lesson", text)
        self.assertNotIn("2026-12-21-review", text)
        self.assertNotIn("[[", text)

    def test_both_handles_become_suggestions(self):
        raw = [
            "PROPOSE song-sketches mvp n1: Make the second verse easier to sing {size=S type=write}",
            "PROPOSE song-sketches mvp n2: Keep the chorus shorter {size=M type=write}",
        ]
        rejected: list[str] = []
        parsed = parse_proposals(raw, [song_sketches()], NOTES, rejected)
        self.assertEqual(rejected, [])
        self.assertEqual(
            [(item["stem"], item["title"]) for item in parsed],
            [
                ("2026-12-20-lesson", "Make the second verse easier to sing"),
                ("2026-12-21-review", "Keep the chorus shorter"),
            ],
        )
        lines = [
            suggestion_line(item["title"], item["stem"], item["size"], item["type"], item["ms"])
            for item in parsed
        ]
        self.assertIn("[[2026-12-20-lesson]]", lines[0])
        self.assertIn("[[2026-12-21-review]]", lines[1])
        self.assertNotIn("n1", lines[0])
        self.assertNotIn("n2", lines[1])

    def test_filename_in_the_title_is_not_the_handle(self):
        raw = [
            "PROPOSE song-sketches mvp [[2026-12-20-lesson]]: Make the second verse easier to sing {size=S type=write}",
        ]
        parsed, rejected, _log = _parse(raw, [song_sketches()], NOTES)
        self.assertEqual(parsed, [])
        self.assertTrue(rejected)

    def test_out_of_range_handle_is_rejected(self):
        raw = ["PROPOSE song-sketches mvp n3: Invent a third note {size=S type=write}"]
        parsed, rejected, log = _parse(raw, [song_sketches()], NOTES)
        self.assertEqual(parsed, [])
        self.assertTrue(rejected)
        self.assertNotIn("[[", log)
        self.assertIn("proposal: song-sketches n3 rejected: no feedback handle n3", log)

    def test_wrong_project_handle_is_rejected(self):
        raw = ["PROPOSE post-bank mvp n1: Use the song note {size=S type=write}"]
        parsed, rejected, log = _parse(raw, [song_sketches(), post_bank()], NOTES)
        self.assertEqual(parsed, [])
        self.assertIn("proposal: post-bank n1 rejected: handle n1 belongs to song-sketches, not post-bank", log)
        self.assertNotIn("[[", "".join(item["title"] for item in parsed))

        only_posts = [
            {"slug": "post-bank", "stem": "week-note", "text": "One post-bank note."},
            *NOTES,
        ]
        raw_n2 = ["PROPOSE post-bank mvp n2: Cite the other project's second note {size=S type=write}"]
        parsed_n2, rejected_n2, log_n2 = _parse(raw_n2, [song_sketches(), post_bank()], only_posts)
        self.assertEqual(parsed_n2, [])
        self.assertTrue(rejected_n2)
        self.assertIn(
            "proposal: post-bank n2 rejected: handle n2 belongs to song-sketches, not post-bank",
            log_n2,
        )

    def test_handle_map_is_keyed_on_slug_and_handle(self):
        mapped = _handles(NOTES + [{"slug": "post-bank", "stem": "week-note", "text": "x"}])
        self.assertEqual(
            set(mapped),
            {("song-sketches", "n1"), ("song-sketches", "n2"), ("post-bank", "n3")},
        )
        self.assertNotIn("n1", mapped)

    def test_stripped_link_is_logged(self):
        raw = [
            "PROPOSE song-sketches mvp n1: Make the second verse easier to sing [[2026-12-20-lesson]] {size=S type=write}",
        ]
        parsed, rejected, log = _parse(raw, [song_sketches()], NOTES)
        self.assertEqual(rejected, [])
        self.assertEqual(parsed[0]["title"], "Make the second verse easier to sing")
        self.assertEqual(parsed[0]["stem"], "2026-12-20-lesson")
        self.assertIn(
            "proposal: song-sketches n1 stripped [[2026-12-20-lesson]]",
            log,
        )
        line = suggestion_line(
            parsed[0]["title"], parsed[0]["stem"], parsed[0]["size"], parsed[0]["type"], parsed[0]["ms"]
        )
        self.assertIn("[[2026-12-20-lesson]]", line)
        self.assertNotIn("[[2026-12-20-lesson]] [[", line)


if __name__ == "__main__":
    unittest.main()
