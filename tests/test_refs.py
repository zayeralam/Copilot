"""Tests for read-only Git reference inventory."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.refs import inspect_refs


@unittest.skipUnless(shutil.which("git"), "Git is required for reference inventory tests")
class GitReferenceInventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.run_git("init", "--quiet", "-b", "main")
        self.run_git("config", "user.name", "Copilot Tests")
        self.run_git("config", "user.email", "copilot-tests@example.invalid")
        (self.root / "README.md").write_text("reference fixture\n", encoding="utf-8")
        self.run_git("add", "README.md")
        self.run_git("commit", "--quiet", "-m", "initial")
        self.run_git("tag", "v1.0.0")
        self.run_git("branch", "feature/ref-inventory")
        self.run_git("update-ref", "refs/remotes/origin/main", "HEAD")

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

    def test_lists_local_branches_remote_branches_and_tags(self) -> None:
        inventory = inspect_refs(self.root)
        refs = {(ref.kind, ref.short_name): ref for ref in inventory.refs}

        self.assertIn(("local_branch", "main"), refs)
        self.assertIn(("local_branch", "feature/ref-inventory"), refs)
        self.assertIn(("remote_branch", "origin/main"), refs)
        self.assertIn(("tag", "v1.0.0"), refs)
        self.assertTrue(refs[("local_branch", "main")].is_current)
        self.assertFalse(refs[("local_branch", "feature/ref-inventory")].is_current)
        self.assertEqual(inventory.total_count, 4)
        self.assertFalse(inventory.truncated)

    def test_respects_output_limit_and_reports_truncation(self) -> None:
        inventory = inspect_refs(self.root, limit=2)

        self.assertEqual(len(inventory.refs), 2)
        self.assertEqual(inventory.total_count, 4)
        self.assertTrue(inventory.truncated)

    def test_reports_ahead_and_behind_tracking_counts(self) -> None:
        with tempfile.TemporaryDirectory() as bare_directory:
            self.run_git("clone", "--quiet", "--bare", str(self.root), bare_directory)
            self.run_git("remote", "add", "origin", bare_directory)
            self.run_git("push", "--quiet", "-u", "origin", "main")
            (self.root / "local.txt").write_text("local change\n", encoding="utf-8")
            self.run_git("add", "local.txt")
            self.run_git("commit", "--quiet", "-m", "local ahead commit")

            inventory = inspect_refs(self.root)
            main_ref = next(ref for ref in inventory.refs if ref.kind == "local_branch" and ref.short_name == "main")

        self.assertEqual(main_ref.upstream, "origin/main")
        self.assertEqual(main_ref.ahead_count, 1)
        self.assertEqual(main_ref.behind_count, 0)

    def test_rejects_invalid_limits(self) -> None:
        for limit in (0, -1, 501, True, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    inspect_refs(self.root, limit=limit)

    def test_json_cli_includes_reference_inventory(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--refs", "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["refs"]["total_count"], 4)
        names = {item["short_name"] for item in payload["refs"]["items"]}
        self.assertIn("main", names)
        self.assertIn("v1.0.0", names)

    def test_human_cli_reports_reference_inventory(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--refs"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Git references:", output.getvalue())
        self.assertIn("local_branch main", output.getvalue())
        self.assertIn("tag v1.0.0", output.getvalue())


if __name__ == "__main__":
    unittest.main()
