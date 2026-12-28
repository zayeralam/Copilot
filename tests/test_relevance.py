"""Tests for deterministic task-to-file relevance ranking."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.relevance import rank_relevant_files


class RelevantFileRankingTests(unittest.TestCase):
    def test_filename_matches_rank_above_directory_matches(self) -> None:
        paths = (
            "docs/status/overview.md",
            "copilot/status.py",
            "tests/status_parser.py",
            "copilot/history.py",
        )

        matches = rank_relevant_files("status parser", paths)

        self.assertEqual(matches[0].path, "tests/status_parser.py")
        self.assertEqual(matches[0].score, 8)
        self.assertEqual(matches[1].path, "copilot/status.py")
        self.assertEqual(matches[1].score, 4)
        self.assertEqual(matches[2].path, "docs/status/overview.md")
        self.assertEqual(matches[2].score, 2)

    def test_matches_multiple_filename_terms(self) -> None:
        matches = rank_relevant_files(
            "repository context",
            ("copilot/repository_context.py", "copilot/history.py"),
        )

        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].matched_terms, ("repository", "context"))
        self.assertEqual(matches[0].score, 8)

    def test_results_are_deterministic_and_duplicate_paths_are_removed(self) -> None:
        paths = ("z/status.py", "a/status.py", "a/status.py")

        matches = rank_relevant_files("status", paths)

        self.assertEqual([match.path for match in matches], ["a/status.py", "z/status.py"])

    def test_limit_is_applied_after_ranking(self) -> None:
        matches = rank_relevant_files(
            "status",
            ("z/status.py", "a/status.py", "m/status.py"),
            limit=2,
        )

        self.assertEqual([match.path for match in matches], ["a/status.py", "m/status.py"])

    def test_unmatched_paths_are_omitted(self) -> None:
        matches = rank_relevant_files(
            "database migration",
            ("README.md", "copilot/status.py", "db/migration_runner.py"),
        )

        self.assertEqual([match.path for match in matches], ["db/migration_runner.py"])

    def test_rejects_empty_or_unsearchable_tasks(self) -> None:
        for task in ("", "  ", "a the to"):
            with self.subTest(task=task):
                with self.assertRaises(ValueError):
                    rank_relevant_files(task, ("copilot/cli.py",))

    def test_rejects_invalid_limits_and_paths(self) -> None:
        for limit in (0, -1, 101, True, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    rank_relevant_files("status", ("copilot/status.py",), limit=limit)
        with self.assertRaises(ValueError):
            rank_relevant_files("status", ("",))

    @unittest.skipUnless(shutil.which("git"), "Git is required for CLI integration tests")
    def test_cli_prints_relevant_paths_without_reading_file_contents(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(
                ["git", "-C", str(root), "init", "--quiet"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            (root / "status.py").write_text("secret token not relevant to ranking\n", encoding="utf-8")
            (root / "history.py").write_text("history\n", encoding="utf-8")
            (root / "README.md").write_text("status history words in content only\n", encoding="utf-8")

            output = StringIO()
            with redirect_stdout(output):
                exit_code = main([str(root), "--relevant-files", "status"])

        self.assertEqual(exit_code, 0)
        rendered = output.getvalue()
        relevant_section = rendered.split("Relevant files:\n", 1)[1].split("\nFiles:", 1)[0]
        self.assertIn("status.py", relevant_section)
        self.assertNotIn("README.md", relevant_section)
        self.assertNotIn("secret token", rendered)

    @unittest.skipUnless(shutil.which("git"), "Git is required for CLI integration tests")
    def test_json_cli_includes_relevant_file_scores(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(
                ["git", "-C", str(root), "init", "--quiet"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            (root / "status.py").write_text("pass\n", encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output):
                exit_code = main([str(root), "--relevant-files", "status", "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["relevant_files"][0]["path"], "status.py")
        self.assertEqual(payload["relevant_files"][0]["score"], 4)


if __name__ == "__main__":
    unittest.main()
