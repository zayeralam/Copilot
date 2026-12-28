"""Tests for read-only repository inspection."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from copilot.cli import main
from copilot.inspector import RepositoryInspectionError, inspect_repository


GIT_AVAILABLE = shutil.which("git") is not None


@unittest.skipUnless(GIT_AVAILABLE, "Git is required for repository integration tests")
class RepositoryInspectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.run_git("init", "--quiet")
        self.run_git("config", "user.name", "Copilot Tests")
        self.run_git("config", "user.email", "copilot-tests@example.invalid")
        (self.root / "tracked.txt").write_text("tracked content\n", encoding="utf-8")
        (self.root / ".gitignore").write_text("ignored.log\n", encoding="utf-8")
        self.run_git("add", "tracked.txt", ".gitignore")
        self.run_git("commit", "--quiet", "-m", "test fixture")
        (self.root / "untracked.txt").write_text("untracked content\n", encoding="utf-8")
        (self.root / "ignored.log").write_text("ignored content\n", encoding="utf-8")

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

    def test_inventory_includes_tracked_and_non_ignored_untracked_paths(self) -> None:
        snapshot = inspect_repository(self.root)
        self.assertEqual(snapshot.root, self.root.resolve())
        self.assertEqual(snapshot.tracked_count, 2)
        self.assertEqual(snapshot.untracked_count, 1)
        self.assertEqual(set(snapshot.files), {".gitignore", "tracked.txt", "untracked.txt"})
        self.assertNotIn("ignored.log", snapshot.files)

    def test_inventory_preserves_special_path_characters(self) -> None:
        names = ["tab\tname.txt", "line\nbreak.txt", "unicode-雪.txt"]
        if os.name != "nt":
            names.append("literal\\backslash.txt")
        for name in names:
            (self.root / name).write_text("special path\n", encoding="utf-8")

        snapshot = inspect_repository(self.root)

        for name in names:
            with self.subTest(name=name):
                self.assertIn(name, snapshot.files)

    def test_directory_inside_repository_resolves_to_repository_root(self) -> None:
        nested = self.root / "nested"
        nested.mkdir()
        snapshot = inspect_repository(nested)
        self.assertEqual(snapshot.root, self.root.resolve())

    def test_non_repository_directory_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as other_directory:
            with self.assertRaises(RepositoryInspectionError):
                inspect_repository(other_directory)

    def test_file_path_is_rejected(self) -> None:
        with self.assertRaises(RepositoryInspectionError):
            inspect_repository(self.root / "tracked.txt")

    def test_json_cli_emits_machine_readable_inventory(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--json"])
        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["tracked_count"], 2)
        self.assertEqual(payload["untracked_count"], 1)
        self.assertIn("untracked.txt", payload["files"])

    def test_cli_returns_error_for_non_repository(self) -> None:
        with tempfile.TemporaryDirectory() as other_directory:
            errors = StringIO()
            with redirect_stderr(errors):
                exit_code = main([other_directory])
        self.assertEqual(exit_code, 2)
        self.assertIn("not inside a Git repository", errors.getvalue())

    def test_max_files_bounds_json_paths_and_reports_truncation(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--json", "--max-files", "2"])
        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["total_count"], 3)
        self.assertEqual(payload["displayed_count"], 2)
        self.assertTrue(payload["files_truncated"])
        self.assertEqual(len(payload["files"]), 2)

    def test_invalid_max_files_limit_returns_error(self) -> None:
        errors = StringIO()
        with redirect_stderr(errors):
            exit_code = main([str(self.root), "--max-files", "0"])
        self.assertEqual(exit_code, 2)
        self.assertIn("between 1 and 10000", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
