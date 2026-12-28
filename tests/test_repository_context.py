"""Tests for current branch and HEAD context inspection."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.repository_context import inspect_repository_context


@unittest.skipUnless(shutil.which("git"), "Git is required for repository context tests")
class RepositoryContextTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.run_git("init", "--quiet")
        self.run_git("config", "user.name", "Copilot Tests")
        self.run_git("config", "user.email", "copilot-tests@example.invalid")
        (self.root / "tracked.txt").write_text("fixture\n", encoding="utf-8")
        self.run_git("add", "tracked.txt")
        self.run_git("commit", "--quiet", "-m", "test fixture")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def run_git(self, *arguments: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(self.root), *arguments],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
            text=True,
        )
        return result.stdout.strip()

    def test_reports_current_branch_and_full_head_sha(self) -> None:
        context = inspect_repository_context(self.root)

        self.assertEqual(context.branch, self.run_git("branch", "--show-current"))
        self.assertEqual(context.head_sha, self.run_git("rev-parse", "HEAD"))
        self.assertFalse(context.is_detached)

    def test_reports_detached_head_without_branch_name(self) -> None:
        expected_head = self.run_git("rev-parse", "HEAD")
        self.run_git("checkout", "--quiet", "--detach", "HEAD")

        context = inspect_repository_context(self.root)

        self.assertIsNone(context.branch)
        self.assertEqual(context.head_sha, expected_head)
        self.assertTrue(context.is_detached)

    def test_reports_unborn_branch_without_head_commit(self) -> None:
        with tempfile.TemporaryDirectory() as empty_directory:
            subprocess.run(
                ["git", "-C", empty_directory, "init", "--quiet"],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=10,
            )

            context = inspect_repository_context(empty_directory)

        self.assertIsNotNone(context.branch)
        self.assertIsNone(context.head_sha)
        self.assertFalse(context.is_detached)

    def test_json_cli_includes_repository_context(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["repository_context"]["branch"], self.run_git("branch", "--show-current"))
        self.assertEqual(payload["repository_context"]["head_sha"], self.run_git("rev-parse", "HEAD"))
        self.assertFalse(payload["repository_context"]["is_detached"])

    def test_context_option_prints_branch_and_head(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--context"])

        self.assertEqual(exit_code, 0)
        self.assertIn(f"Branch: {self.run_git('branch', '--show-current')}", output.getvalue())
        self.assertIn(f"HEAD: {self.run_git('rev-parse', 'HEAD')}", output.getvalue())


if __name__ == "__main__":
    unittest.main()
