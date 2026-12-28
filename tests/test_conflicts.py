"""Tests for unmerged Git index stage inspection."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.conflicts import inspect_conflicts


@unittest.skipUnless(shutil.which("git"), "Git is required for conflict inspection tests")
class GitConflictInspectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.run_git("init", "--quiet", "-b", "main")
        self.run_git("config", "user.name", "Copilot Conflict Tests")
        self.run_git("config", "user.email", "conflicts@example.invalid")
        (self.root / "conflict.txt").write_text("base value\n", encoding="utf-8")
        (self.root / "odd\nname.txt").write_text("base odd value\n", encoding="utf-8")
        self.run_git("add", ".")
        self.run_git("commit", "--quiet", "-m", "conflict base")
        self.run_git("branch", "feature")

        self.run_git("switch", "feature")
        (self.root / "conflict.txt").write_text("feature value\n", encoding="utf-8")
        (self.root / "odd\nname.txt").write_text("feature odd value\n", encoding="utf-8")
        self.run_git("add", ".")
        self.run_git("commit", "--quiet", "-m", "feature changes")

        self.run_git("switch", "main")
        (self.root / "conflict.txt").write_text("main value\n", encoding="utf-8")
        (self.root / "odd\nname.txt").write_text("main odd value\n", encoding="utf-8")
        self.run_git("add", ".")
        self.run_git("commit", "--quiet", "-m", "main changes")
        merge = subprocess.run(
            ["git", "-C", str(self.root), "merge", "--no-ff", "feature", "-m", "merge feature"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
        )
        self.assertNotEqual(merge.returncode, 0)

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

    def test_groups_base_ours_and_theirs_stages_by_path(self) -> None:
        inventory = inspect_conflicts(self.root)
        by_path = {item.path: item for item in inventory.conflicts}

        self.assertEqual(inventory.total_count, 2)
        self.assertEqual(set(by_path), {"conflict.txt", "odd\nname.txt"})
        for conflict in inventory.conflicts:
            self.assertEqual([stage.stage for stage in conflict.stages], [1, 2, 3])
            self.assertTrue(all(len(stage.object_sha) in {40, 64} for stage in conflict.stages))
            self.assertTrue(all(stage.mode == "100644" for stage in conflict.stages))

    def test_preserves_newline_in_conflict_path(self) -> None:
        inventory = inspect_conflicts(self.root)

        self.assertIn("odd\nname.txt", {item.path for item in inventory.conflicts})

    def test_respects_output_limit(self) -> None:
        inventory = inspect_conflicts(self.root, limit=1)

        self.assertEqual(len(inventory.conflicts), 1)
        self.assertEqual(inventory.total_count, 2)
        self.assertTrue(inventory.truncated)

    def test_rejects_invalid_limits(self) -> None:
        for limit in (0, -1, 501, True, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    inspect_conflicts(self.root, limit=limit)

    def test_json_cli_includes_conflict_stage_records(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--conflicts", "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["conflicts"]["total_count"], 2)
        conflict = next(
            item for item in payload["conflicts"]["items"]
            if item["path"] == "conflict.txt"
        )
        self.assertEqual([item["stage"] for item in conflict["stages"]], [1, 2, 3])

    def test_human_cli_reports_conflict_stages(self) -> None:
        output = StringIO()
        with redirect_stdout(output):
            exit_code = main([str(self.root), "--conflicts"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Unmerged paths:", output.getvalue())
        self.assertIn("conflict.txt", output.getvalue())
        self.assertIn("stage 1 (base)", output.getvalue())
        self.assertIn("stage 2 (ours)", output.getvalue())
        self.assertIn("stage 3 (theirs)", output.getvalue())


if __name__ == "__main__":
    unittest.main()
