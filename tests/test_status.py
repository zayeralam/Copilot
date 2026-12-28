"""Tests for Git working-tree status inspection."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.status import inspect_working_tree


@unittest.skipUnless(shutil.which("git"), "Git is required for working-tree tests")
class WorkingTreeStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.run_git("init", "--quiet")
        self.run_git("config", "user.name", "Copilot Tests")
        self.run_git("config", "user.email", "copilot-tests@example.invalid")
        (self.root / "tracked.txt").write_text("initial\n", encoding="utf-8")
        self.run_git("add", "tracked.txt")
        self.run_git("commit", "--quiet", "-m", "test fixture")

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

    def test_clean_repository_has_no_entries(self) -> None:
        status = inspect_working_tree(self.root)

        self.assertTrue(status.is_clean)
        self.assertEqual(status.entries, ())
        self.assertEqual(status.staged_count, 0)
        self.assertEqual(status.unstaged_count, 0)
        self.assertEqual(status.untracked_count, 0)

    def test_reports_staged_unstaged_and_untracked_paths(self) -> None:
        (self.root / "tracked.txt").write_text("modified\n", encoding="utf-8")
        (self.root / "staged.txt").write_text("staged\n", encoding="utf-8")
        self.run_git("add", "staged.txt")
        (self.root / "untracked.txt").write_text("untracked\n", encoding="utf-8")

        status = inspect_working_tree(self.root)

        self.assertFalse(status.is_clean)
        self.assertEqual(status.staged_count, 1)
        self.assertEqual(status.unstaged_count, 1)
        self.assertEqual(status.untracked_count, 1)
        self.assertEqual(
            {(entry.status, entry.path) for entry in status.entries},
            {(" M", "tracked.txt"), ("A ", "staged.txt"), ("??", "untracked.txt")},
        )

    def test_ignored_files_are_not_reported_as_untracked(self) -> None:
        (self.root / ".gitignore").write_text("ignored.tmp\n", encoding="utf-8")
        self.run_git("add", ".gitignore")
        self.run_git("commit", "--quiet", "-m", "ignore rule")
        (self.root / "ignored.tmp").write_text("ignored\n", encoding="utf-8")

        status = inspect_working_tree(self.root)

        self.assertTrue(status.is_clean)


if __name__ == "__main__":
    unittest.main()
