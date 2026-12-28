"""Connection failures are retried. A rejected key or the spend cap is not."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import requests

from agent.brain import complete


class Retry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = {
            key: os.environ.get(key)
            for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_MONTHLY_CAP_USD", "ANTHROPIC_MODEL")
        }
        os.environ["ANTHROPIC_API_KEY"] = "test-key"
        os.environ["ANTHROPIC_MONTHLY_CAP_USD"] = "10"
        os.environ["ANTHROPIC_MODEL"] = "claude-haiku-4-5"
        self.spend = Path(self.tmp.name) / ".spend.json"
        self.patch = patch("agent.brain.SPEND_PATH", self.spend)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def test_connection_error_is_retried(self):
        sleeps: list[int] = []
        calls = {"n": 0}

        class Ok:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "content": [{"type": "text", "text": "good morning"}],
                    "usage": {"input_tokens": 3, "output_tokens": 2},
                }

        def post(*_args, **_kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise requests.ConnectionError("Failed to resolve api.anthropic.com")
            return Ok()

        with patch("requests.post", post):
            reply = complete("hello", sleep=sleeps.append)
        self.assertEqual(reply, "good morning")
        self.assertEqual(calls["n"], 2)
        self.assertEqual(sleeps, [10])

    def test_auth_error_is_not_retried(self):
        sleeps: list[int] = []

        class Denied:
            def raise_for_status(self):
                raise requests.HTTPError("401 Client Error")

            def json(self):
                return {}

        with patch("requests.post", return_value=Denied()) as post:
            reply = complete("hello", sleep=sleeps.append)
        self.assertIn("(brain error:", reply)
        self.assertIn("401", reply)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(sleeps, [])

    def test_spend_cap_is_not_retried(self):
        sleeps: list[int] = []
        os.environ["ANTHROPIC_MONTHLY_CAP_USD"] = "0"
        with patch("requests.post") as post:
            reply = complete("hello", sleep=sleeps.append)
        self.assertIn("(brain skipped: monthly spend cap reached)", reply)
        self.assertEqual(post.call_count, 0)
        self.assertEqual(sleeps, [])
