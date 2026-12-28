"""Tests for recent Git commit history inspection."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.history import inspect_recent_commits


@unittest.skipUnless(shutil.which("git"), "Git is required for history tests")
class RecentHistoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.run_git("init", "--quiet")
        self.run_git("config", "user.name", "Copilot Tests")
        self.run_git("config", "user.email", "copilot-tests@example.invalid")
        for index in range(3):
            (self.root / "history.txt").write_text(f"revision {index}\n", encoding="utf-8")
            self.run_git("add", "history.txt")
            self.run_git("commit", "--quiet", "-m", f"history commit {index}")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def run_git(self, *arguments: str) -> None:
        subprocess.run(
            ["git", "-C", str(self.root), *arguments],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
        )

    def test_returns_recent_commits_newest_first(self) -> None:
        commits = inspect_recent_commits(self.root, limit=2)

        self.assertEqual(len(commits), 2)
        self.assertEqual(
            [commit.subject for commit in commits],
            ["history commit 2", "history commit 1"],
        )
        self.assertTrue(all(len(commit.sha) == 40 for commit in commits))
        self.assertTrue(all(commit.author == "Copilot Tests" for commit in commits))
        self.assertTrue(all(commit.authored_at for commit in commits))

    def test_limit_is_enforced(self) -> None:
        commits = inspect_recent_commits(self.root, limit=1)

        self.assertEqual(len(commits), 1)
        self.assertEqual(commits[0].subject, "history commit 2")

    def test_invalid_limits_are_rejected(self) -> None:
        for limit in (0, -1, 101, True, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    inspect_recent_commits(self.root, limit=limit)

    def test_empty_repository_returns_no_commits(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(
                ["git", "-C", directory, "init", "--quiet"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(inspect_recent_commits(directory), ())

    def test_json_cli_includes_recent_commit_history(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["recent_commits"][0]["subject"], "history commit 2")
        self.assertEqual(len(payload["recent_commits"]), 3)


if __name__ == "__main__":
    unittest.main()
