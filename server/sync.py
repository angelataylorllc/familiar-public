"""Git sync for the laptop server: pull on open, debounced commit + push of its own
writes, and a hand-edit safeguard. Only the listed data paths are ever committed."""

from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess
import threading
import time

from agent.parse import SESSION_RE

DATA_PATHS = ("projects", "days", "portfolio.md")
DEBOUNCE_S = 120
QUIET_S = 600
MESSAGE = "familiar: dashboard ticks"
# What an automatic push is allowed to publish. The server writes task lines
# in project.md, the day file, and (when it is hand-edited) portfolio.md.
# A commit that also touches code must be pushed by hand.
BANNER = "Unreviewed code commits on main — push manually."


def dashboard_path(path: str) -> bool:
    if path == "portfolio.md":
        return True
    if path.startswith("days/") and path.count("/") == 1 and path.endswith(".md"):
        return True
    if SESSION_RE.match(path):
        return True
    parts = path.split("/")
    return (
        len(parts) == 3
        and parts[0] == "projects"
        and parts[1] not in ("", ".", "..")
        and parts[2] == "project.md"
    )


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Sync:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.lock = threading.RLock()
        # rel path -> hash of what the server last wrote; None = hand-edited
        self.written: dict[str, str | None] = {}
        self.timer: threading.Timer | None = None

    def git(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True, check=False
        )

    def pull(self) -> tuple[bool, str]:
        with self.lock:
            r = self.git("pull", "--rebase", "--autostash", "origin", "main")
        msg = (r.stdout + r.stderr).strip()
        if r.returncode != 0:
            print("sync: pull failed:", msg)
        return r.returncode == 0, msg

    def before_write(self, path: Path) -> None:
        """Call before the server edits a file: if it changed since the server last
        wrote it (or is dirty vs HEAD with no server write pending), it's hand-edited."""
        rel = path.resolve().relative_to(self.root.resolve()).as_posix()
        with self.lock:
            if rel in self.written:
                expected = self.written[rel]
                if expected is not None and _sha(path) != expected:
                    self.written[rel] = None
            elif self.git("diff", "--quiet", "HEAD", "--", rel).returncode != 0:
                self.written[rel] = None

    def record_write(self, path: Path) -> None:
        rel = path.resolve().relative_to(self.root.resolve()).as_posix()
        with self.lock:
            if rel in self.written and self.written[rel] is None:
                pass
            else:
                self.written[rel] = _sha(path)
            self._schedule()

    def scan_leftovers(self) -> None:
        """Uncommitted data-path changes from before startup count as hand edits."""
        r = self.git("status", "--porcelain", "-z", "-uall", "--", *DATA_PATHS)
        # Hand edits outside the dashboard paths stay uncommitted. A session
        # note is a dashboard path, so a leftover one is picked up here.
        found = [
            e[3:] for e in r.stdout.split("\0")
            if len(e) > 3 and dashboard_path(e[3:])
        ]
        with self.lock:
            for rel in found:
                self.written[rel] = None
            if found:
                print("sync: leftover changes treated as hand edits:", ", ".join(found))
                self._schedule()

    def _schedule(self) -> None:
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(DEBOUNCE_S, self.flush)
        self.timer.daemon = True
        self.timer.start()

    def _ready(self, rel: str, now: float, stopping: bool = False) -> bool:
        path = self.root / rel
        if not path.exists():
            return True
        expected = self.written.get(rel)
        if expected is not None and _sha(path) == expected:
            return True
        # A menu shutdown is the end of the session, so a note just saved
        # still goes up. Other hand edits keep the idle wait.
        if stopping and SESSION_RE.match(rel):
            return True
        return now - path.stat().st_mtime >= QUIET_S

    def flush(self, *, stopping: bool = False) -> None:
        with self.lock:
            now = time.time()
            ready = [
                rel for rel in self.written
                if dashboard_path(rel) and self._ready(rel, now, stopping)
            ]
            for rel in [r for r in self.written if not dashboard_path(r)]:
                self.written.pop(rel, None)
            if ready:
                self.git("add", "--", *ready)
                c = self.git("commit", "-m", MESSAGE, "--", *ready)
                if c.returncode == 0:
                    print("sync: committed", ", ".join(ready))
                elif not any(s in c.stdout + c.stderr for s in ("nothing to commit", "no changes added")):
                    print("sync: commit failed:", (c.stdout + c.stderr).strip())
                for rel in ready:
                    self.written.pop(rel, None)
            self._push_if_ahead()
            if self.written:
                self._schedule()

    def outside_data(self) -> list[str]:
        """Files in origin/main..HEAD that the dashboard does not write."""
        names = self.git("diff", "--name-only", "origin/main..HEAD")
        if names.returncode != 0:
            return []
        return [p for p in names.stdout.splitlines() if p and not dashboard_path(p)]

    def push_hold(self) -> str:
        """The banner, when auto-push must wait. Empty when a push is allowed."""
        branch = self.git("rev-parse", "--abbrev-ref", "HEAD")
        if branch.returncode != 0 or branch.stdout.strip() != "main":
            return ""
        if self.outside_data():
            return BANNER
        return ""

    def _push_if_ahead(self) -> None:
        ahead = self.git("rev-list", "--count", "origin/main..HEAD")
        if ahead.returncode != 0 or ahead.stdout.strip() in ("", "0"):
            return
        branch = self.git("rev-parse", "--abbrev-ref", "HEAD")
        if branch.returncode != 0 or branch.stdout.strip() != "main":
            name = branch.stdout.strip() or "(unknown)"
            print(f"sync: refusing to push, HEAD is {name} not main")
            return
        blocked = self.outside_data()
        if blocked:
            print("sync: skip push:", BANNER, "outside data:", ", ".join(blocked))
            return
        ok, _ = self.pull()
        if not ok:
            return
        if self.git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() != "main":
            print("sync: refusing to push, HEAD is not main")
            return
        p = self.git("push", "origin", "main")
        if p.returncode == 0:
            print("sync: pushed")
        else:
            print("sync: push failed, keeping local commit:", p.stderr.strip())

    def shutdown(self) -> None:
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
        self.scan_leftovers()
        self.flush(stopping=True)
        with self.lock:
            if self.timer:
                self.timer.cancel()
