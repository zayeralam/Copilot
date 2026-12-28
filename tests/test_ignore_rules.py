"""Tests for Git ignore-rule explanation."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.ignore_rules import inspect_ignore_rules


@unittest.skipUnless(shutil.which("git"), "Git is required for ignore-rule tests")
class GitIgnoreExplanationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.run_git("init", "--quiet", "-b", "main")
        self.run_git("config", "user.name", "Copilot Tests")
        self.run_git("config", "user.email", "copilot-tests@example.invalid")
        (self.root / ".gitignore").write_text("*.log\n!important.log\n", encoding="utf-8")
        nested = self.root / "nested"
        nested.mkdir()
        (nested / ".gitignore").write_text("secret.txt\n", encoding="utf-8")
        (self.root / "tracked.log").write_text("tracked\n", encoding="utf-8")
        self.run_git("add", ".gitignore", "nested/.gitignore")
        self.run_git("add", "--force", "tracked.log")
        self.run_git("commit", "--quiet", "-m", "ignore fixtures")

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

    def test_reports_matching_global_and_nested_ignore_rules(self) -> None:
        checks = inspect_ignore_rules(
            self.root,
            ("debug.log", "important.log", "nested/secret.txt", "visible.txt"),
        )
        by_path = {check.path: check for check in checks}

        self.assertTrue(by_path["debug.log"].ignored)
        self.assertEqual(by_path["debug.log"].source, ".gitignore")
        self.assertEqual(by_path["debug.log"].line_number, 1)
        self.assertEqual(by_path["debug.log"].pattern, "*.log")
        self.assertFalse(by_path["important.log"].ignored)
        self.assertEqual(by_path["important.log"].pattern, "!important.log")
        self.assertTrue(by_path["nested/secret.txt"].ignored)
        self.assertEqual(by_path["nested/secret.txt"].source, "nested/.gitignore")
        self.assertFalse(by_path["visible.txt"].ignored)
        self.assertIsNone(by_path["visible.txt"].pattern)

    def test_tracked_file_is_not_reported_as_ignored(self) -> None:
        check = inspect_ignore_rules(self.root, ("tracked.log",))[0]

        self.assertFalse(check.ignored)
        self.assertIsNone(check.pattern)

    def test_preserves_newline_in_path(self) -> None:
        unusual_path = "odd\nname.log"
        check = inspect_ignore_rules(self.root, (unusual_path,))[0]

        self.assertEqual(check.path, unusual_path)
        self.assertTrue(check.ignored)

    def test_rejects_absolute_parent_and_empty_paths(self) -> None:
        for path in ("/tmp/secret", "../secret", "nested/../../secret", ""):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    inspect_ignore_rules(self.root, (path,))

    def test_json_cli_includes_ignore_rule_details(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main(
                [str(self.root), "--explain-ignore", "debug.log", "visible.txt", "--json"]
            )

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        checks = {item["path"]: item for item in payload["ignore_checks"]}
        self.assertTrue(checks["debug.log"]["ignored"])
        self.assertEqual(checks["debug.log"]["pattern"], "*.log")
        self.assertFalse(checks["visible.txt"]["ignored"])

    def test_human_cli_reports_matching_ignore_rule(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--explain-ignore", "debug.log"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Ignored: yes", output.getvalue())
        self.assertIn(".gitignore:1", output.getvalue())
        self.assertIn("*.log", output.getvalue())


if __name__ == "__main__":
    unittest.main()
