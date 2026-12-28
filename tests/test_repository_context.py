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
        return self.run_command(["git", "-C", str(self.root), *arguments])

    def run_command(self, arguments: list[str]) -> str:
        result = subprocess.run(
            arguments,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=20,
            text=True,
        )
        return result.stdout.strip()

    def test_reports_current_branch_and_full_head_sha(self) -> None:
        context = inspect_repository_context(self.root)

        self.assertEqual(context.branch, self.run_git("branch", "--show-current"))
        self.assertEqual(context.head_sha, self.run_git("rev-parse", "HEAD"))
        self.assertFalse(context.is_detached)
        self.assertIsNone(context.upstream)
        self.assertIsNone(context.ahead_count)
        self.assertIsNone(context.behind_count)
        self.assertFalse(context.is_shallow)
        self.assertIn(context.object_format, {"sha1", "sha256"})
        self.assertFalse(context.is_linked_worktree)
        self.assertEqual(context.git_dir, context.common_git_dir)
        self.assertFalse(context.sparse_checkout_enabled)
        self.assertFalse(context.sparse_index_enabled)
        self.assertFalse(context.partial_clone_enabled)
        self.assertIsNone(context.partial_clone_remote)
        self.assertIsNone(context.partial_clone_filter)

    def test_reports_detached_head_without_branch_name(self) -> None:
        expected_head = self.run_git("rev-parse", "HEAD")
        self.run_git("checkout", "--quiet", "--detach", "HEAD")

        context = inspect_repository_context(self.root)

        self.assertIsNone(context.branch)
        self.assertEqual(context.head_sha, expected_head)
        self.assertTrue(context.is_detached)
        self.assertIsNone(context.upstream)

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
        self.assertIsNone(context.upstream)
        self.assertFalse(context.is_shallow)
        self.assertIn(context.object_format, {"sha1", "sha256"})

    def test_reports_shallow_clone_state(self) -> None:
        with tempfile.TemporaryDirectory() as source_directory, tempfile.TemporaryDirectory() as bare_directory, tempfile.TemporaryDirectory() as shallow_directory:
            source = Path(source_directory)
            subprocess.run(["git", "-C", str(source), "init", "--quiet"], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "-C", str(source), "config", "user.name", "Source"], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "-C", str(source), "config", "user.email", "source@example.invalid"], check=True, capture_output=True, timeout=10)
            (source / "first.txt").write_text("first\\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(source), "add", "."], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "-C", str(source), "commit", "--quiet", "-m", "first"], check=True, capture_output=True, timeout=10)
            (source / "second.txt").write_text("second\\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(source), "add", "."], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "-C", str(source), "commit", "--quiet", "-m", "second"], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "clone", "--quiet", "--bare", source_directory, bare_directory], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "clone", "--quiet", "--depth", "1", f"file://{bare_directory}", shallow_directory], check=True, capture_output=True, timeout=10)

            context = inspect_repository_context(shallow_directory)

        self.assertTrue(context.is_shallow)
        self.assertIn(context.object_format, {"sha1", "sha256"})

    def test_reports_linked_worktree_git_directory_topology(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            linked_path = Path(directory) / "linked-worktree"
            self.run_git("worktree", "add", "--quiet", "-b", "linked-test", str(linked_path), "HEAD")

            context = inspect_repository_context(linked_path)

        self.assertEqual(context.branch, "linked-test")
        self.assertTrue(context.is_linked_worktree)
        self.assertNotEqual(context.git_dir, context.common_git_dir)
        self.assertEqual(Path(context.common_git_dir), (self.root / ".git").resolve())

    def test_reports_partial_clone_remote_and_filter(self) -> None:
        with tempfile.TemporaryDirectory() as source_directory, tempfile.TemporaryDirectory() as bare_directory, tempfile.TemporaryDirectory() as partial_directory:
            source = Path(source_directory)
            subprocess.run(["git", "-C", str(source), "init", "--quiet"], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "-C", str(source), "config", "user.name", "Source"], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "-C", str(source), "config", "user.email", "source@example.invalid"], check=True, capture_output=True, timeout=10)
            (source / "source.txt").write_text("partial clone fixture\\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(source), "add", "."], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "-C", str(source), "commit", "--quiet", "-m", "partial clone fixture"], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "clone", "--quiet", "--bare", source_directory, bare_directory], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "--git-dir", bare_directory, "config", "uploadpack.allowFilter", "true"], check=True, capture_output=True, timeout=10)
            subprocess.run(["git", "clone", "--quiet", "--filter=blob:none", f"file://{bare_directory}", partial_directory], check=True, capture_output=True, timeout=20)

            context = inspect_repository_context(partial_directory)

        self.assertTrue(context.partial_clone_enabled)
        self.assertEqual(context.partial_clone_remote, "origin")
        self.assertEqual(context.partial_clone_filter, "blob:none")

    def test_reports_sparse_checkout_and_sparse_index(self) -> None:
        (self.root / "dir-a").mkdir()
        (self.root / "dir-b").mkdir()
        (self.root / "dir-a" / "a.txt").write_text("a\\n", encoding="utf-8")
        (self.root / "dir-b" / "b.txt").write_text("b\\n", encoding="utf-8")
        self.run_git("add", "dir-a", "dir-b")
        self.run_git("commit", "--quiet", "-m", "add sparse checkout fixtures")
        self.run_git("sparse-checkout", "init", "--cone", "--sparse-index")
        self.run_git("sparse-checkout", "set", "dir-a")

        context = inspect_repository_context(self.root)

        self.assertTrue(context.sparse_checkout_enabled)
        self.assertTrue(context.sparse_index_enabled)

    def test_reports_upstream_ahead_and_behind_counts(self) -> None:
        with tempfile.TemporaryDirectory() as remote_directory, tempfile.TemporaryDirectory() as peer_directory:
            branch = self.run_git("branch", "--show-current")
            self.run_command(["git", "init", "--bare", "--quiet", remote_directory])
            self.run_git("remote", "add", "origin", remote_directory)
            self.run_git("push", "--quiet", "origin", f"HEAD:refs/heads/{branch}")
            self.run_command(["git", "--git-dir", remote_directory, "symbolic-ref", "HEAD", f"refs/heads/{branch}"])
            self.run_git("branch", f"--set-upstream-to=origin/{branch}")

            (self.root / "local.txt").write_text("local change\n", encoding="utf-8")
            self.run_git("add", "local.txt")
            self.run_git("commit", "--quiet", "-m", "local ahead commit")

            self.run_command(["git", "clone", "--quiet", remote_directory, peer_directory])
            self.run_command(["git", "-C", peer_directory, "config", "user.name", "Peer"])
            self.run_command(["git", "-C", peer_directory, "config", "user.email", "peer@example.invalid"])
            (Path(peer_directory) / "remote.txt").write_text("remote change\n", encoding="utf-8")
            self.run_command(["git", "-C", peer_directory, "add", "remote.txt"])
            self.run_command(["git", "-C", peer_directory, "commit", "--quiet", "-m", "remote ahead commit"])
            self.run_command(["git", "-C", peer_directory, "push", "--quiet", "origin", f"HEAD:refs/heads/{branch}"])
            self.run_git("fetch", "--quiet", "origin")

            context = inspect_repository_context(self.root)

        self.assertEqual(context.upstream, f"origin/{branch}")
        self.assertEqual(context.ahead_count, 1)
        self.assertEqual(context.behind_count, 1)

    def test_json_cli_includes_repository_context(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        context = payload["repository_context"]
        self.assertEqual(context["branch"], self.run_git("branch", "--show-current"))
        self.assertEqual(context["head_sha"], self.run_git("rev-parse", "HEAD"))
        self.assertFalse(context["is_detached"])
        self.assertIsNone(context["upstream"])
        self.assertFalse(context["is_shallow"])
        self.assertIn(context["object_format"], {"sha1", "sha256"})
        self.assertFalse(context["is_linked_worktree"])
        self.assertEqual(context["git_dir"], context["common_git_dir"])
        self.assertFalse(context["sparse_checkout_enabled"])
        self.assertFalse(context["sparse_index_enabled"])
        self.assertFalse(context["partial_clone_enabled"])
        self.assertIsNone(context["partial_clone_remote"])
        self.assertIsNone(context["partial_clone_filter"])

    def test_context_option_prints_branch_and_head(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--context"])

        self.assertEqual(exit_code, 0)
        self.assertIn(f"Branch: {self.run_git('branch', '--show-current')}", output.getvalue())
        self.assertIn(f"HEAD: {self.run_git('rev-parse', 'HEAD')}", output.getvalue())
        self.assertIn("Upstream: not configured", output.getvalue())
        self.assertIn("Shallow repository: no", output.getvalue())
        self.assertIn("Git object format:", output.getvalue())
        self.assertIn("Linked worktree: no", output.getvalue())
        self.assertIn("Sparse checkout: disabled", output.getvalue())
        self.assertIn("Sparse index: disabled", output.getvalue())
        self.assertIn("Partial clone: disabled", output.getvalue())


if __name__ == "__main__":
    unittest.main()
