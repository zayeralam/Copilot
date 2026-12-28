"""Tests for committed-change inspection against a base revision."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.changes import inspect_changed_files
from copilot.cli import main
from copilot.inspector import RepositoryInspectionError


@unittest.skipUnless(shutil.which("git"), "Git is required for change inspection tests")
class ChangedFilesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.run_git("init", "--quiet")
        self.run_git("config", "user.name", "Copilot Tests")
        self.run_git("config", "user.email", "copilot-tests@example.invalid")
        (self.root / "modify.txt").write_text("before\n", encoding="utf-8")
        (self.root / "delete.txt").write_text("remove me\n", encoding="utf-8")
        (self.root / "rename.txt").write_text("rename content\n", encoding="utf-8")
        self.run_git("add", ".")
        self.run_git("commit", "--quiet", "-m", "baseline")
        self.run_git("branch", "baseline")

        (self.root / "modify.txt").write_text("after\n", encoding="utf-8")
        (self.root / "added.txt").write_text("new file\n", encoding="utf-8")
        self.run_git("rm", "--quiet", "delete.txt")
        self.run_git("mv", "rename.txt", "renamed.txt")
        self.run_git("add", "modify.txt", "added.txt")
        self.run_git("commit", "--quiet", "-m", "change files")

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

    def test_reports_added_modified_deleted_and_renamed_paths(self) -> None:
        change_set = inspect_changed_files(self.root, "baseline")
        changes = {(item.status[0], item.path, item.previous_path) for item in change_set.files}

        self.assertEqual(change_set.base_sha, self.run_git("rev-parse", "baseline"))
        self.assertEqual(change_set.head_sha, self.run_git("rev-parse", "HEAD"))
        self.assertIn(("A", "added.txt", None), changes)
        self.assertIn(("M", "modify.txt", None), changes)
        self.assertIn(("D", "delete.txt", None), changes)
        self.assertIn(("R", "renamed.txt", "rename.txt"), changes)

    def test_identical_base_and_head_return_no_changes(self) -> None:
        change_set = inspect_changed_files(self.root, "HEAD")

        self.assertEqual(change_set.files, ())

    def test_rejects_unknown_base_revision(self) -> None:
        with self.assertRaises(RepositoryInspectionError):
            inspect_changed_files(self.root, "refs/heads/not-a-real-branch")

    def test_rejects_empty_base_revision(self) -> None:
        with self.assertRaises(ValueError):
            inspect_changed_files(self.root, " ")

    def test_json_cli_includes_changed_file_records(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--changed-files", "baseline", "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        changed_files = payload["changed_files"]["files"]
        changed_paths = {item["path"] for item in changed_files}
        self.assertEqual(changed_paths, {"added.txt", "modify.txt", "delete.txt", "renamed.txt"})
        rename = next(item for item in changed_files if item["path"] == "renamed.txt")
        self.assertEqual(rename["previous_path"], "rename.txt")

    def test_cli_reports_unknown_base_as_error(self) -> None:
        errors = StringIO()
        with redirect_stderr(errors):
            exit_code = main([str(self.root), "--changed-files", "not-a-branch"])

        self.assertEqual(exit_code, 2)
        self.assertIn("Base revision could not be resolved", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
