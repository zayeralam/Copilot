"""Tests ensuring the published JSON report schema tracks CLI output."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main


class JsonReportSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        schema_path = Path(__file__).resolve().parents[1] / "docs" / "report.schema.json"
        cls.schema = json.loads(schema_path.read_text(encoding="utf-8"))

    def test_schema_declares_version_one_and_required_inventory_fields(self) -> None:
        self.assertEqual(self.schema["properties"]["schema_version"]["const"], 1)
        self.assertEqual(
            set(self.schema["required"]),
            {
                "schema_version",
                "root",
                "tracked_count",
                "untracked_count",
                "total_count",
                "displayed_count",
                "files_truncated",
                "files",
            },
        )
        self.assertFalse(self.schema["additionalProperties"])

    @unittest.skipUnless(shutil.which("git"), "Git is required for CLI schema integration tests")
    def test_current_json_cli_keys_are_declared_in_published_schema(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(
                ["git", "-C", str(root), "init", "--quiet", "-b", "main"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            subprocess.run(
                ["git", "-C", str(root), "config", "user.name", "Copilot Schema Tests"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            subprocess.run(
                ["git", "-C", str(root), "config", "user.email", "schema@example.invalid"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            (root / ".gitignore").write_text("*.log\n", encoding="utf-8")
            (root / "status.py").write_text("STATUS = True\n", encoding="utf-8")
            subprocess.run(
                ["git", "-C", str(root), "add", ".gitignore", "status.py"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            subprocess.run(
                ["git", "-C", str(root), "commit", "--quiet", "-m", "schema fixture"],
                check=True,
                capture_output=True,
                timeout=10,
            )

            output = StringIO()
            with redirect_stdout(output):
                exit_code = main(
                    [
                        str(root),
                        "--relevant-files",
                        "status",
                        "--changed-files",
                        "HEAD",
                        "--commit-details",
                        "HEAD",
                        "--refs",
                        "--submodules",
                        "--worktrees",
                        "--explain-ignore",
                        "debug.log",
                        "--json",
                    ]
                )

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        declared_properties = self.schema["properties"]
        self.assertLessEqual(set(payload), set(declared_properties))

        for field_name, value in payload.items():
            if isinstance(value, dict) and field_name in declared_properties:
                nested_properties = declared_properties[field_name].get("properties", {})
                self.assertLessEqual(set(value), set(nested_properties), field_name)

        context = payload["repository_context"]
        self.assertLessEqual(
            set(context),
            set(declared_properties["repository_context"]["properties"]),
        )
        self.assertIn("refs", payload)
        self.assertIn("submodules", payload)
        self.assertIn("worktrees", payload)
        self.assertIn("ignore_checks", payload)
        self.assertIn("changed_files", payload)
        self.assertIn("commit_details", payload)
        self.assertIn("relevant_files", payload)


if __name__ == "__main__":
    unittest.main()
