"""Auto-push publishes dashboard data only, and only from main."""

from pathlib import Path
import subprocess
import tempfile
import unittest

from server.sync import BANNER, Sync


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "git",
            "-c", "user.email=familiar-test@example.com",
            "-c", "user.name=familiar test",
            *args,
        ],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )


def repo_pair(tmp: Path) -> tuple[Path, Path]:
    origin = tmp / "origin.git"
    repo = tmp / "repo"
    git(tmp, "init", "--bare", "-b", "main", str(origin))
    git(tmp, "clone", str(origin), str(repo))
    (repo / "projects" / "sketchbook").mkdir(parents=True)
    (repo / "projects" / "sketchbook" / "project.md").write_text("seed\n", encoding="utf-8")
    git(repo, "add", "projects/sketchbook/project.md")
    git(repo, "commit", "-m", "seed")
    git(repo, "push", "origin", "main")
    git(repo, "branch", "--set-upstream-to=origin/main", "main")
    return origin, repo


def head(cwd: Path) -> str:
    return git(cwd, "rev-parse", "HEAD").stdout.strip()


class PushGate(unittest.TestCase):
    def test_code_on_main_skips_the_push(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            origin, repo = repo_pair(tmp)
            origin_at = head(origin)
            (repo / "server").mkdir()
            (repo / "server" / "app.py").write_text("code\n", encoding="utf-8")
            (repo / "projects" / "sketchbook" / "project.md").write_text("tick\n", encoding="utf-8")
            git(repo, "add", "server/app.py", "projects/sketchbook/project.md")
            git(repo, "commit", "-m", "code and a tick")
            sync = Sync(repo)
            sync._push_if_ahead()
            self.assertEqual(sync.push_hold(), BANNER)
            self.assertEqual(head(origin), origin_at)
            self.assertNotEqual(head(repo), origin_at)

    def test_data_only_pushes_main(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            origin, repo = repo_pair(tmp)
            (repo / "days").mkdir()
            (repo / "days" / "2026-11-14.md").write_text("focus\n", encoding="utf-8")
            (repo / "portfolio.md").write_text("learn-craft\n", encoding="utf-8")
            (repo / "projects" / "sketchbook" / "project.md").write_text("checked\n", encoding="utf-8")
            git(repo, "add", "days/2026-11-14.md", "portfolio.md", "projects/sketchbook/project.md")
            git(repo, "commit", "-m", "familiar: dashboard ticks")
            sync = Sync(repo)
            self.assertEqual(sync.push_hold(), "")
            sync._push_if_ahead()
            self.assertEqual(head(origin), head(repo))
            self.assertEqual(sync.push_hold(), "")

    def test_shutdown_publishes_a_fresh_session_note(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            origin, repo = repo_pair(tmp)
            note = repo / "projects" / "sketchbook" / "sessions" / "2026-12-20.md"
            note.parent.mkdir()
            note.write_text("goal met\n", encoding="utf-8")
            project = repo / "projects" / "sketchbook" / "project.md"
            project.write_text("still editing\n", encoding="utf-8")
            sync = Sync(repo)
            sync.shutdown()
            self.assertEqual(head(origin), head(repo))
            shown = git(origin, "show", "HEAD:projects/sketchbook/sessions/2026-12-20.md")
            self.assertEqual(shown.stdout, "goal met\n")
            listed = git(repo, "ls-files", "projects/sketchbook/project.md")
            committed = git(repo, "show", "HEAD:projects/sketchbook/project.md")
            self.assertIn("project.md", listed.stdout)
            self.assertEqual(committed.stdout, "seed\n")

    def test_refuses_when_head_is_not_main(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            origin, repo = repo_pair(tmp)
            origin_at = head(origin)
            (repo / "days").mkdir()
            (repo / "days" / "2026-11-14.md").write_text("focus\n", encoding="utf-8")
            git(repo, "checkout", "-b", "wip")
            git(repo, "add", "days/2026-11-14.md")
            git(repo, "commit", "-m", "day on the wrong branch")
            sync = Sync(repo)
            sync._push_if_ahead()
            self.assertEqual(head(origin), origin_at)
            self.assertEqual(sync.push_hold(), "")
