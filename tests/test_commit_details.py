"""Tests for raw Git commit-object inspection."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.commit_details import inspect_commit_details
from copilot.inspector import RepositoryInspectionError


@unittest.skipUnless(shutil.which("git"), "Git is required for commit inspection tests")
class CommitDetailsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.run_git("init", "--quiet", "-b", "main")
        self.run_git("config", "user.name", "Copilot Commit Tests")
        self.run_git("config", "user.email", "commit-tests@example.invalid")
        (self.root / "first.txt").write_text("first\n", encoding="utf-8")
        self.run_git("add", "first.txt")
        self.run_git("commit", "--quiet", "-m", "initial subject", "-m", "initial body line")
        self.initial_sha = self.run_git("rev-parse", "HEAD")
        (self.root / "second.txt").write_text("second\n", encoding="utf-8")
        self.run_git("add", "second.txt")
        self.run_git("commit", "--quiet", "-m", "second subject", "-m", "second body")
        self.second_sha = self.run_git("rev-parse", "HEAD")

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

    def test_parses_tree_parent_author_committer_and_message(self) -> None:
        details = inspect_commit_details(self.root, "HEAD")

        self.assertEqual(details.sha, self.second_sha)
        self.assertEqual(details.tree_sha, self.run_git("rev-parse", "HEAD^{tree}"))
        self.assertEqual(details.parents, (self.initial_sha,))
        self.assertEqual(details.author.name, "Copilot Commit Tests")
        self.assertEqual(details.author.email, "commit-tests@example.invalid")
        self.assertRegex(details.author.timezone, r"^[+-]\\d{4}$")
        self.assertEqual(details.committer.name, "Copilot Commit Tests")
        self.assertEqual(details.subject, "second subject")
        self.assertEqual(details.body, "second body")
        self.assertFalse(details.signature_present)
        self.assertFalse(details.is_merge_commit)

    def test_resolves_annotated_tag_to_commit(self) -> None:
        self.run_git("tag", "-a", "v1.0.0", "-m", "release tag")

        details = inspect_commit_details(self.root, "v1.0.0")

        self.assertEqual(details.sha, self.second_sha)

    def test_identifies_merge_commit_parents(self) -> None:
        self.run_git("branch", "side", self.initial_sha)
        self.run_git("switch", "side")
        (self.root / "side.txt").write_text("side\n", encoding="utf-8")
        self.run_git("add", "side.txt")
        self.run_git("commit", "--quiet", "-m", "side commit")
        self.run_git("switch", "main")
        self.run_git("merge", "--quiet", "--no-ff", "side", "-m", "merge side")

        details = inspect_commit_details(self.root, "HEAD")

        self.assertEqual(len(details.parents), 2)
        self.assertTrue(details.is_merge_commit)

    def test_rejects_unknown_commit_revision(self) -> None:
        with self.assertRaises(RepositoryInspectionError):
            inspect_commit_details(self.root, "not-a-commit")

    def test_rejects_empty_revision(self) -> None:
        with self.assertRaises(ValueError):
            inspect_commit_details(self.root, " ")

    def test_json_cli_includes_commit_object_details(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--commit-details", "HEAD", "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        details = payload["commit_details"]
        self.assertEqual(details["sha"], self.second_sha)
        self.assertEqual(details["subject"], "second subject")
        self.assertEqual(details["author"]["name"], "Copilot Commit Tests")
        self.assertFalse(details["signature_present"])

    def test_human_cli_prints_commit_details(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--commit-details", "HEAD"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Commit details:", output.getvalue())
        self.assertIn("second subject", output.getvalue())
        self.assertIn("Parents:", output.getvalue())

    def test_cli_reports_invalid_revision(self) -> None:
        errors = StringIO()
        with redirect_stderr(errors):
            exit_code = main([str(self.root), "--commit-details", "not-a-commit"])

        self.assertEqual(exit_code, 2)
        self.assertIn("Commit revision could not be resolved", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
