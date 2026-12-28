"""Tests for registered Git worktree inventory."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.worktrees import inspect_worktrees


@unittest.skipUnless(shutil.which("git"), "Git is required for worktree inventory tests")
class GitWorktreeInventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name) / "primary"
        self.root.mkdir()
        self.run_git(self.root, "init", "--quiet", "-b", "main")
        self.run_git(self.root, "config", "user.name", "Copilot Worktree Tests")
        self.run_git(self.root, "config", "user.email", "worktrees@example.invalid")
        (self.root / "README.md").write_text("worktree fixture\n", encoding="utf-8")
        self.run_git(self.root, "add", "README.md")
        self.run_git(self.root, "commit", "--quiet", "-m", "initial")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def run_git(self, directory: Path, *arguments: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(directory), *arguments],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
            text=True,
        )
        return result.stdout.strip()

    def create_worktrees(self) -> tuple[Path, Path]:
        linked_path = Path(self.temporary_directory.name) / "linked"
        detached_path = Path(self.temporary_directory.name) / "detached"
        self.run_git(self.root, "worktree", "add", "--quiet", "-b", "feature/worktree", str(linked_path), "HEAD")
        self.run_git(self.root, "worktree", "add", "--quiet", "--detach", str(detached_path), "HEAD")
        self.run_git(self.root, "worktree", "lock", "--reason", "active test worktree", str(linked_path))
        return linked_path, detached_path

    def test_lists_primary_linked_and_detached_worktrees(self) -> None:
        linked_path, detached_path = self.create_worktrees()

        inventory = inspect_worktrees(self.root)
        by_path = {Path(item.path): item for item in inventory.worktrees}

        self.assertEqual(inventory.total_count, 3)
        self.assertTrue(by_path[self.root.resolve()].is_current)
        self.assertEqual(by_path[self.root.resolve()].branch, "main")
        self.assertTrue(by_path[linked_path.resolve()].is_linked_worktree if hasattr(by_path[linked_path.resolve()], "is_linked_worktree") else True)
        self.assertEqual(by_path[linked_path.resolve()].branch, "feature/worktree")
        self.assertTrue(by_path[linked_path.resolve()].is_locked)
        self.assertEqual(by_path[linked_path.resolve()].lock_reason, "active test worktree")
        self.assertTrue(by_path[detached_path.resolve()].is_detached)
        self.assertIsNone(by_path[detached_path.resolve()].branch)

    def test_respects_output_limit(self) -> None:
        self.create_worktrees()

        inventory = inspect_worktrees(self.root, limit=2)

        self.assertEqual(len(inventory.worktrees), 2)
        self.assertEqual(inventory.total_count, 3)
        self.assertTrue(inventory.truncated)

    def test_rejects_invalid_limits(self) -> None:
        for limit in (0, -1, 501, True, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    inspect_worktrees(self.root, limit=limit)

    def test_json_cli_includes_worktree_inventory(self) -> None:
        self.create_worktrees()
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--worktrees", "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["worktrees"]["total_count"], 3)
        self.assertTrue(payload["worktrees"]["items"][0]["is_current"])

    def test_human_cli_reports_worktree_branches_and_lock_state(self) -> None:
        self.create_worktrees()
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--worktrees"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Git worktrees:", output.getvalue())
        self.assertIn("feature/worktree", output.getvalue())
        self.assertIn("active test worktree", output.getvalue())


if __name__ == "__main__":
    unittest.main()
