"""A brain miss line is not a focus task ID."""

from pathlib import Path
import tempfile
import unittest

from agent.dayfile import note_miss, read_focus_ids


class MissNote(unittest.TestCase):
    def test_miss_line_is_not_a_focus_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "2026-12-01.md"
            path.write_text(
                "---\ndate: 2026-12-01\n---\n\n# 2026-12-01\n\n## Focus\n- sk-102\n",
                encoding="utf-8",
            )
            note_miss(path, "(brain error: Failed to resolve api.anthropic.com)")
            note_miss(path, "(brain error: again)")
            self.assertEqual(read_focus_ids(path), ["sk-102"])
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(
                lines[-1],
                "agent missed this morning: Failed to resolve api.anthropic.com",
            )
