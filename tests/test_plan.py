"""Tests for versioned task-plan validation and CLI integration."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import tempfile
import unittest
from pathlib import Path

from copilot.cli import main
from copilot.plan import TaskPlanValidationError, load_task_plan, validate_task_plan


def valid_payload() -> dict[str, object]:
    return {
        "schema_version": 1,
        "task": "Add a bounded repository report",
        "assumptions": ["The repository is a Git worktree."],
        "steps": [
            {
                "id": "inspect-state",
                "title": "Inspect repository state",
                "description": "Read the repository inventory and working-tree status.",
                "files": ["copilot/inspector.py", "copilot/status.py"],
                "validation": ["python -m unittest discover -s tests -v"],
            }
        ],
    }


class TaskPlanValidationTests(unittest.TestCase):
    def test_valid_payload_returns_immutable_plan(self) -> None:
        plan = validate_task_plan(valid_payload())

        self.assertEqual(plan.schema_version, 1)
        self.assertEqual(plan.task, "Add a bounded repository report")
        self.assertEqual(len(plan.steps), 1)
        self.assertEqual(plan.steps[0].files, ("copilot/inspector.py", "copilot/status.py"))
        self.assertEqual(plan.to_dict()["schema_version"], 1)

    def test_rejects_boolean_schema_version(self) -> None:
        payload = valid_payload()
        payload["schema_version"] = True

        with self.assertRaisesRegex(TaskPlanValidationError, "integer 1"):
            validate_task_plan(payload)

    def test_rejects_unsupported_schema_version(self) -> None:
        payload = valid_payload()
        payload["schema_version"] = 2

        with self.assertRaisesRegex(TaskPlanValidationError, "integer 1"):
            validate_task_plan(payload)

    def test_rejects_unknown_and_missing_top_level_fields(self) -> None:
        payload = valid_payload()
        payload["provider"] = "remote"

        with self.assertRaisesRegex(TaskPlanValidationError, "Unknown task plan fields"):
            validate_task_plan(payload)

        payload = valid_payload()
        del payload["assumptions"]
        with self.assertRaisesRegex(TaskPlanValidationError, "Missing task plan fields"):
            validate_task_plan(payload)

    def test_rejects_duplicate_step_ids(self) -> None:
        payload = valid_payload()
        payload["steps"] = [payload["steps"][0], payload["steps"][0]]

        with self.assertRaisesRegex(TaskPlanValidationError, "Duplicate task-plan step id"):
            validate_task_plan(payload)

    def test_rejects_invalid_step_id(self) -> None:
        payload = valid_payload()
        payload["steps"][0]["id"] = "Invalid ID"

        with self.assertRaisesRegex(TaskPlanValidationError, "step id"):
            validate_task_plan(payload)

    def test_rejects_absolute_and_parent_traversal_paths(self) -> None:
        for unsafe_path in ("/etc/passwd", "../secrets.txt", "src/../../secret.txt", "C:\\private\\key.txt"):
            with self.subTest(path=unsafe_path):
                payload = valid_payload()
                payload["steps"][0]["files"] = [unsafe_path]
                with self.assertRaisesRegex(TaskPlanValidationError, "repository-relative"):
                    validate_task_plan(payload)

    def test_rejects_empty_validation_list(self) -> None:
        payload = valid_payload()
        payload["steps"][0]["validation"] = []

        with self.assertRaisesRegex(TaskPlanValidationError, "between 1 and 20"):
            validate_task_plan(payload)

    def test_rejects_duplicate_json_object_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(
                '{"schema_version":1,"schema_version":1,"task":"x","assumptions":[],"steps":[]}',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(TaskPlanValidationError, "Duplicate JSON object key"):
                load_task_plan(path)

    def test_loads_valid_utf8_json_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(valid_payload(), ensure_ascii=False), encoding="utf-8")

            plan = load_task_plan(path)

        self.assertEqual(plan.task, "Add a bounded repository report")

    def test_documented_example_validates(self) -> None:
        example_path = Path(__file__).resolve().parents[1] / "examples" / "task-plan.example.json"

        plan = load_task_plan(example_path)

        self.assertEqual(plan.schema_version, 1)
        self.assertEqual(len(plan.steps), 2)

    def test_cli_validates_plan_without_a_repository(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(valid_payload()), encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output):
                exit_code = main(["--validate-plan", str(path)])

        self.assertEqual(exit_code, 0)
        self.assertIn("Task plan: valid", output.getvalue())
        self.assertIn("Steps: 1", output.getvalue())

    def test_cli_emits_json_for_valid_plan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(valid_payload()), encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output):
                exit_code = main(["--validate-plan", str(path), "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertTrue(payload["valid"])
        self.assertEqual(payload["plan"]["schema_version"], 1)

    def test_cli_returns_two_for_invalid_plan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text('{"schema_version":2}', encoding="utf-8")
            errors = StringIO()
            with redirect_stderr(errors):
                exit_code = main(["--validate-plan", str(path)])

        self.assertEqual(exit_code, 2)
        self.assertIn("invalid task plan", errors.getvalue())

    def test_cli_rejects_mixing_plan_validation_and_repository_options(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(valid_payload()), encoding="utf-8")
            errors = StringIO()
            with redirect_stderr(errors):
                exit_code = main(["--validate-plan", str(path), "--status"])

        self.assertEqual(exit_code, 2)
        self.assertIn("cannot be combined", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
