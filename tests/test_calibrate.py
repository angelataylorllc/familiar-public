"""The calibration count is a median of listed checks, not a file write."""

from pathlib import Path
import tempfile
import unittest

from agent.calibrate import one_line, pace, render, suggested_count
from agent.dayfile import ensure_today, read_focus_ids
from agent.parse import parse_project


class SuggestedCount(unittest.TestCase):
    def test_no_history_stays_at_three(self):
        self.assertEqual(suggested_count([]), 3)
        self.assertEqual(pace([], {}, "2026-11-13").suggested, 3)

    def test_quiet_days_shrink_to_one(self):
        days = [(f"2026-11-0{n}", ["a", "b", "c"]) for n in range(1, 8)]
        result = pace(days, {}, "2026-11-13")
        self.assertEqual([row.checked for row in result.days], [0, 0, 0, 0, 0, 0, 0])
        self.assertEqual(result.suggested, 1)

    def test_steady_twos_stay_two(self):
        days = [
            ("2026-11-01", ["a", "b", "c"]),
            ("2026-11-02", ["d", "e", "c"]),
        ]
        done = {
            "a": "2026-11-01",
            "b": "2026-11-01",
            "d": "2026-11-02",
            "e": "2026-11-02",
        }
        result = pace(days, done, "2026-11-03")
        self.assertEqual([row.checked for row in result.days], [2, 2])
        self.assertEqual(result.suggested, 2)

    def test_two_checked_on_the_day_they_were_listed(self):
        done = {"a": "2026-11-01T09:00-08:00", "b": "2026-11-01T15:00-08:00"}
        result = pace([("2026-11-01", ["a", "b", "c"])], done, "2026-11-02")
        self.assertEqual(result.days[0].checked, 2)
        self.assertEqual(result.suggested, 2)

    def test_a_later_check_does_not_count_for_the_earlier_day(self):
        done = {"a": "2026-11-02T09:00-08:00"}
        result = pace(
            [("2026-11-01", ["a"]), ("2026-11-02", ["a"])],
            done,
            "2026-11-03",
        )
        self.assertEqual([row.checked for row in result.days], [0, 1])

    def test_missing_done_stamp_stays_out(self):
        result = pace([("2026-11-01", ["a"])], {"a": None}, "2026-11-02")
        self.assertEqual(result.days[0].checked, 0)

    def test_only_the_last_seven_days_before_today(self):
        days = [(f"2026-11-{n:02d}", ["a", "b", "c", "d"]) for n in range(1, 12)]
        done = {tid: "2026-11-01" for tid in "abcd"}
        result = pace(days, done, "2026-11-12")
        self.assertEqual([row.day for row in result.days], [f"2026-11-{n:02d}" for n in range(5, 12)])
        self.assertEqual(result.days[0].checked, 0)
        self.assertEqual(result.suggested, 1)

    def test_four_checks_clamp_to_three(self):
        done = {tid: "2026-11-01" for tid in "abcd"}
        result = pace([("2026-11-01", list("abcd"))], done, "2026-11-02")
        self.assertEqual(result.days[0].checked, 4)
        self.assertEqual(result.suggested, 3)

    def test_note_is_the_day_list_and_one_facts_line(self):
        result = pace([("2026-11-12", ["a", "b", "c"])], {}, "2026-11-13")
        self.assertEqual(render(result), "suggested: 1\n2026-11-12: 0 of 3\n")
        self.assertEqual(one_line(result), "recent listed checks: 0. next focus count: 1")

    def test_new_day_keeps_the_first_carried_task_when_count_is_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "projects" / "sketchbook"
            project.mkdir(parents=True)
            (project / "project.md").write_text(
                "---\nslug: sketchbook\ndomain: art\ntitle: Sketchbook\n---\n\n"
                "### Lessons {#lessons}\n"
                "- [ ] First {#sk-001 size=S type=learn}\n"
                "- [ ] Second {#sk-002 size=S type=learn}\n",
                encoding="utf-8",
            )
            days = root / "days"
            days.mkdir()
            (days / "2026-11-12.md").write_text(
                "---\ndate: 2026-11-12\n---\n\n# 2026-11-12\n\n## Focus\n- sk-001\n- sk-002\n",
                encoding="utf-8",
            )
            projects = [parse_project(project / "project.md")]
            created = ensure_today(root, projects, "learn-craft", "2026-11-13", 1)
            self.assertTrue(created)
            self.assertEqual(read_focus_ids(days / "2026-11-13.md"), ["sk-001"])
            again = ensure_today(root, projects, "learn-craft", "2026-11-13", 1)
            self.assertFalse(again)
            self.assertEqual(read_focus_ids(days / "2026-11-13.md"), ["sk-001"])


class SharedFocusReader(unittest.TestCase):
    def test_server_and_agent_read_the_same_ids(self):
        import server.app as app
        from agent import dayfile

        self.assertIs(app.read_focus_ids, dayfile.read_focus_ids)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "2026-11-14.md"
            path.write_text(
                "## Focus\n- sk-100\n- (none pickable)\n- sk-101\n\n## Done\n- sk-999\n",
                encoding="utf-8",
            )
            self.assertEqual(app.read_focus_ids(path), ["sk-100", "sk-101"])
            self.assertEqual(dayfile.read_focus_ids(path), app.read_focus_ids(path))


if __name__ == "__main__":
    unittest.main()
