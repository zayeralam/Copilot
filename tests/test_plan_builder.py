"""Tests for deterministic task-plan drafting."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.plan_builder import build_task_plan_draft


class TaskPlanBuilderTests(unittest.TestCase):
    def test_builds_three_step_plan_from_ranked_paths(self) -> None:
        draft = build_task_plan_draft(
            "update repository status parser",
            (
                "copilot/status.py",
                "tests/test_status.py",
                "copilot/history.py",
                "README.md",
            ),
        )

        self.assertEqual(draft.plan.schema_version, 1)
        self.assertEqual(draft.plan.task, "update repository status parser")
        self.assertEqual(len(draft.plan.steps), 3)
        self.assertEqual(draft.plan.steps[0].id, "inspect-candidates")
        self.assertEqual(
            set(draft.plan.steps[0].files),
            {"copilot/status.py", "tests/test_status.py"},
        )
        self.assertEqual(draft.plan.steps[2].files, ())
        self.assertTrue(any("path names only" in item for item in draft.plan.assumptions))
        self.assertEqual(
            tuple(match.path for match in draft.candidates),
            ("copilot/status.py", "tests/test_status.py"),
        )

    def test_empty_candidate_set_is_explicit_in_assumptions(self) -> None:
        draft = build_task_plan_draft("database migration", ("README.md", "copilot/cli.py"))

        self.assertEqual(draft.candidates, ())
        self.assertEqual(draft.plan.steps[0].files, ())
        self.assertTrue(any("No repository paths matched" in item for item in draft.plan.assumptions))

    def test_draft_is_valid_under_the_published_task_plan_validator(self) -> None:
        draft = build_task_plan_draft("improve status", ("copilot/status.py",))

        from copilot.plan import validate_task_plan

        validated = validate_task_plan(draft.plan.to_dict())
        self.assertEqual(validated, draft.plan)

    def test_rejects_invalid_task_and_candidate_limit(self) -> None:
        with self.assertRaises(ValueError):
            build_task_plan_draft(" ", ("copilot/status.py",))
        with self.assertRaises(ValueError):
            build_task_plan_draft("status", ("copilot/status.py",), candidate_limit=0)

    @unittest.skipUnless(shutil.which("git"), "Git is required for CLI integration tests")
    def test_cli_drafts_human_readable_plan_without_modifying_repository(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(
                ["git", "-C", str(root), "init", "--quiet"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            (root / "status.py").write_text("do not read file contents\n", encoding="utf-8")
            before = subprocess.run(
                ["git", "-C", str(root), "status", "--porcelain"],
                check=True,
                capture_output=True,
                timeout=10,
            ).stdout

            output = StringIO()
            with redirect_stdout(output):
                exit_code = main([str(root), "--draft-plan", "improve status"])

            after = subprocess.run(
                ["git", "-C", str(root), "status", "--porcelain"],
                check=True,
                capture_output=True,
                timeout=10,
            ).stdout

        self.assertEqual(exit_code, 0)
        self.assertIn("Task plan draft", output.getvalue())
        self.assertIn("Inspect candidate files", output.getvalue())
        self.assertEqual(before, after)
        self.assertNotIn("do not read file contents", output.getvalue())

    @unittest.skipUnless(shutil.which("git"), "Git is required for CLI integration tests")
    def test_cli_emits_valid_json_task_plan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(
                ["git", "-C", str(root), "init", "--quiet"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            (root / "status.py").write_text("status\n", encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output):
                exit_code = main([str(root), "--draft-plan", "improve status", "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["plan"]["schema_version"], 1)
        self.assertEqual(len(payload["plan"]["steps"]), 3)
        self.assertEqual(payload["candidates"][0]["path"], "status.py")


if __name__ == "__main__":
    unittest.main()
