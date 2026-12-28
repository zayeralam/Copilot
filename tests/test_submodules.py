"""Tests for read-only Git submodule inventory."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.submodules import inspect_submodules


@unittest.skipUnless(shutil.which("git"), "Git is required for submodule inventory tests")
class GitSubmoduleInventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name) / "parent"
        self.root.mkdir()
        self.run_git(self.root, "init", "--quiet", "-b", "main")
        self.run_git(self.root, "config", "user.name", "Copilot Tests")
        self.run_git(self.root, "config", "user.email", "copilot-tests@example.invalid")
        (self.root / "README.md").write_text("parent repository\n", encoding="utf-8")
        self.run_git(self.root, "add", "README.md")
        self.run_git(self.root, "commit", "--quiet", "-m", "parent initial")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def run_git(self, directory: Path, *arguments: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(directory), *arguments],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=15,
            text=True,
        )
        return result.stdout.strip()

    def create_submodule_source(self) -> Path:
        source = Path(self.temporary_directory.name) / "source"
        source.mkdir()
        self.run_git(source, "init", "--quiet", "-b", "main")
        self.run_git(source, "config", "user.name", "Submodule Source")
        self.run_git(source, "config", "user.email", "submodule@example.invalid")
        (source / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
        self.run_git(source, "add", "module.py")
        self.run_git(source, "commit", "--quiet", "-m", "submodule initial")
        return source

    def test_empty_repository_has_no_submodules(self) -> None:
        inventory = inspect_submodules(self.root)

        self.assertEqual(inventory.submodules, ())
        self.assertEqual(inventory.total_count, 0)
        self.assertFalse(inventory.truncated)

    def test_reports_submodule_path_and_gitlink_commit(self) -> None:
        source = self.create_submodule_source()
        self.run_git(
            self.root,
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            "--quiet",
            str(source),
            "modules/sample",
        )
        self.run_git(self.root, "commit", "--quiet", "-m", "add submodule")

        inventory = inspect_submodules(self.root)

        self.assertEqual(inventory.total_count, 1)
        self.assertEqual(inventory.submodules[0].path, "modules/sample")
        self.assertEqual(
            inventory.submodules[0].commit_sha,
            self.run_git(source, "rev-parse", "HEAD"),
        )
        self.assertEqual(inventory.submodules[0].stage, 0)

    def test_respects_output_limit(self) -> None:
        source = self.create_submodule_source()
        for name in ("first", "second", "third"):
            self.run_git(
                self.root,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                "--quiet",
                str(source),
                f"modules/{name}",
            )
        self.run_git(self.root, "commit", "--quiet", "-m", "add submodules")

        inventory = inspect_submodules(self.root, limit=2)

        self.assertEqual(len(inventory.submodules), 2)
        self.assertEqual(inventory.total_count, 3)
        self.assertTrue(inventory.truncated)

    def test_rejects_invalid_limits(self) -> None:
        for limit in (0, -1, 501, True, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    inspect_submodules(self.root, limit=limit)

    def test_json_cli_includes_submodule_gitlinks(self) -> None:
        source = self.create_submodule_source()
        self.run_git(
            self.root,
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            "--quiet",
            str(source),
            "modules/sample",
        )
        self.run_git(self.root, "commit", "--quiet", "-m", "add submodule")
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--submodules", "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["submodules"]["total_count"], 1)
        self.assertEqual(payload["submodules"]["items"][0]["path"], "modules/sample")

    def test_human_cli_reports_submodule_paths(self) -> None:
        source = self.create_submodule_source()
        self.run_git(
            self.root,
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            "--quiet",
            str(source),
            "modules/sample",
        )
        self.run_git(self.root, "commit", "--quiet", "-m", "add submodule")
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--submodules"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Git submodules:", output.getvalue())
        self.assertIn("modules/sample", output.getvalue())


if __name__ == "__main__":
    unittest.main()
