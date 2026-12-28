"""Tests for Git working-tree status inspection."""

from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.diff_summary import inspect_diff_summary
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

    def test_rename_preserves_both_paths(self) -> None:
        self.run_git("mv", "tracked.txt", "renamed file.txt")
        status = inspect_working_tree(self.root)
        self.assertEqual(len(status.entries), 1)
        entry = status.entries[0]
        self.assertEqual(entry.path, "renamed file.txt")
        self.assertEqual(entry.original_path, "tracked.txt")
        self.assertIn("R", entry.status)

    def test_ignored_files_are_not_reported_as_untracked(self) -> None:
        (self.root / ".gitignore").write_text("ignored.tmp\n", encoding="utf-8")
        self.run_git("add", ".gitignore")
        self.run_git("commit", "--quiet", "-m", "ignore rule")
        (self.root / "ignored.tmp").write_text("ignored\n", encoding="utf-8")
        status = inspect_working_tree(self.root)
        self.assertTrue(status.is_clean)

    def test_json_cli_includes_working_tree_status(self) -> None:
        (self.root / "tracked.txt").write_text("modified\n", encoding="utf-8")
        (self.root / "untracked.txt").write_text("untracked\n", encoding="utf-8")
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--json"])
        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertFalse(payload["working_tree"]["is_clean"])
        self.assertEqual(payload["working_tree"]["unstaged_count"], 1)
        self.assertEqual(payload["working_tree"]["untracked_count"], 1)

    def test_json_cli_includes_original_path_for_rename(self) -> None:
        self.run_git("mv", "tracked.txt", "renamed.txt")
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--json"])
        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        rename = payload["working_tree"]["entries"][0]
        self.assertEqual(rename["path"], "renamed.txt")
        self.assertEqual(rename["original_path"], "tracked.txt")

    def test_check_returns_zero_for_clean_repository(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--check"])
        self.assertEqual(exit_code, 0)
        self.assertIn("Clean-tree check: passed", output.getvalue())

    def test_check_returns_one_for_dirty_repository(self) -> None:
        (self.root / "tracked.txt").write_text("changed\n", encoding="utf-8")
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--check"])
        self.assertEqual(exit_code, 1)
        self.assertIn("Clean-tree check: failed", output.getvalue())

    def test_json_check_reports_failure_for_dirty_repository(self) -> None:
        (self.root / "untracked.txt").write_text("untracked\n", encoding="utf-8")
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--check", "--json"])
        self.assertEqual(exit_code, 1)
        payload = json.loads(output.getvalue())
        self.assertFalse(payload["check_passed"])
        self.assertFalse(payload["working_tree"]["is_clean"])

    def test_diff_summary_separates_staged_and_unstaged_changes(self) -> None:
        (self.root / "tracked.txt").write_text("staged content\n", encoding="utf-8")
        self.run_git("add", "tracked.txt")
        (self.root / "tracked.txt").write_text("unstaged content\n", encoding="utf-8")

        summary = inspect_diff_summary(self.root)

        self.assertIn("tracked.txt", summary.staged)
        self.assertIn("tracked.txt", summary.unstaged)
        self.assertFalse(summary.is_empty)

    def test_diff_summary_is_empty_for_clean_repository(self) -> None:
        summary = inspect_diff_summary(self.root)
        self.assertTrue(summary.is_empty)
        self.assertEqual(summary.staged, "")
        self.assertEqual(summary.unstaged, "")

    def test_json_cli_includes_diff_summary(self) -> None:
        (self.root / "tracked.txt").write_text("changed\n", encoding="utf-8")
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertFalse(payload["diff_summary"]["is_empty"])
        self.assertIn("tracked.txt", payload["diff_summary"]["unstaged"])

    def test_diff_stat_option_prints_both_sections(self) -> None:
        (self.root / "tracked.txt").write_text("changed\n", encoding="utf-8")
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--diff-stat"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Diff statistics:", output.getvalue())
        self.assertIn("Unstaged:", output.getvalue())
        self.assertIn("tracked.txt", output.getvalue())

    def test_status_preserves_special_path_characters(self) -> None:
        names = ["tab\tname.txt", "line\nbreak.txt", "unicode-雪.txt"]
        if os.name != "nt":
            names.append("literal\\backslash.txt")
        for name in names:
            (self.root / name).write_text("special path\n", encoding="utf-8")

        status = inspect_working_tree(self.root)

        self.assertEqual(status.untracked_count, len(names))
        for name in names:
            with self.subTest(name=name):
                self.assertIn(("??", name), {(entry.status, entry.path) for entry in status.entries})

    def test_conflicted_merge_is_counted_and_keeps_unmerged_status(self) -> None:
        main_branch = subprocess.run(
            ["git", "-C", str(self.root), "branch", "--show-current"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.strip()
        self.run_git("branch", "conflict-side")
        self.run_git("checkout", "--quiet", "conflict-side")
        (self.root / "tracked.txt").write_text("side branch content\n", encoding="utf-8")
        self.run_git("commit", "-am", "side branch change", "--quiet")
        self.run_git("checkout", "--quiet", main_branch)
        (self.root / "tracked.txt").write_text("main branch content\n", encoding="utf-8")
        self.run_git("commit", "-am", "main branch change", "--quiet")

        merge = subprocess.run(
            ["git", "-C", str(self.root), "merge", "conflict-side"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
        )

        self.assertNotEqual(merge.returncode, 0)
        status = inspect_working_tree(self.root)
        self.assertEqual(status.conflicted_count, 1)
        self.assertEqual(len(status.entries), 1)
        self.assertEqual(status.entries[0].status, "UU")
        self.assertEqual(status.entries[0].path, "tracked.txt")


if __name__ == "__main__":
    unittest.main()
