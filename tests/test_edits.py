"""Tests for edit proposal validation and read-only diff previews."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
from copilot.edits import (
    EditProposalError,
    load_edit_proposal,
    preview_edit_proposal,
    validate_edit_proposal,
)


def make_payload(path: str, expected_sha256: str, replacement_text: str) -> dict[str, object]:
    return {
        "schema_version": 1,
        "description": "Update a repository text file",
        "edits": [
            {
                "path": path,
                "expected_sha256": expected_sha256,
                "replacement_text": replacement_text,
            }
        ],
    }


class EditProposalTests(unittest.TestCase):
    def test_validates_versioned_edit_proposal(self) -> None:
        digest = hashlib.sha256(b"before\n").hexdigest()
        proposal = validate_edit_proposal(make_payload("README.md", digest, "after\n"))

        self.assertEqual(proposal.schema_version, 1)
        self.assertEqual(proposal.edits[0].path, "README.md")
        self.assertEqual(proposal.edits[0].expected_sha256, digest)

    def test_rejects_absolute_and_parent_traversal_paths(self) -> None:
        digest = hashlib.sha256(b"before\n").hexdigest()
        for unsafe_path in ("/etc/passwd", "../outside.txt", "src/../../secret.txt", "C:\\private\\key.txt"):
            with self.subTest(path=unsafe_path):
                with self.assertRaisesRegex(EditProposalError, "repository-relative"):
                    validate_edit_proposal(make_payload(unsafe_path, digest, "after\n"))

    def test_rejects_duplicate_edit_paths(self) -> None:
        digest = hashlib.sha256(b"before\n").hexdigest()
        payload = make_payload("README.md", digest, "after\n")
        payload["edits"] = [payload["edits"][0], payload["edits"][0]]

        with self.assertRaisesRegex(EditProposalError, "Duplicate edit target"):
            validate_edit_proposal(payload)

    def test_rejects_invalid_hash_and_unsupported_version(self) -> None:
        payload = make_payload("README.md", "not-a-hash", "after\n")
        with self.assertRaisesRegex(EditProposalError, "SHA-256"):
            validate_edit_proposal(payload)

        payload = make_payload("README.md", "0" * 64, "after\n")
        payload["schema_version"] = 2
        with self.assertRaisesRegex(EditProposalError, "integer 1"):
            validate_edit_proposal(payload)

    def test_preview_generates_unified_diff_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "README.md"
            original = "before\nkeep this line\n"
            target.write_text(original, encoding="utf-8")
            digest = hashlib.sha256(original.encode("utf-8")).hexdigest()
            proposal = validate_edit_proposal(
                make_payload("README.md", digest, "after\nkeep this line\n")
            )

            previews = preview_edit_proposal(root, proposal)

            self.assertEqual(len(previews), 1)
            self.assertIn("-before", previews[0].diff)
            self.assertIn("+after", previews[0].diff)
            self.assertTrue(previews[0].has_changes)
            self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_preview_rejects_stale_file_hash(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "README.md"
            target.write_text("changed after context\n", encoding="utf-8")
            proposal = validate_edit_proposal(
                make_payload("README.md", "0" * 64, "replacement\n")
            )

            with self.assertRaisesRegex(EditProposalError, "Stale edit context"):
                preview_edit_proposal(root, proposal)

    def test_preview_rejects_symlink_targets(self) -> None:
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            root = Path(directory)
            outside_file = Path(outside) / "outside.txt"
            outside_file.write_text("outside\n", encoding="utf-8")
            link = root / "linked.txt"
            try:
                link.symlink_to(outside_file)
            except (OSError, NotImplementedError):
                self.skipTest("Symlink creation is not available on this platform")
            digest = hashlib.sha256(b"outside\n").hexdigest()
            proposal = validate_edit_proposal(
                make_payload("linked.txt", digest, "replacement\n")
            )

            with self.assertRaisesRegex(EditProposalError, "escapes the repository|Symlink"):
                preview_edit_proposal(root, proposal)

            self.assertEqual(outside_file.read_text(encoding="utf-8"), "outside\n")

    def test_preview_rejects_non_utf8_target_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "binary.dat"
            target.write_bytes(b"\xff\xfe")
            digest = hashlib.sha256(b"\xff\xfe").hexdigest()
            proposal = validate_edit_proposal(
                make_payload("binary.dat", digest, "replacement")
            )

            with self.assertRaisesRegex(EditProposalError, "Unable to read UTF-8"):
                preview_edit_proposal(root, proposal)

    def test_load_rejects_duplicate_json_keys(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "proposal.json"
            path.write_text(
                '{"schema_version":1,"schema_version":1,"description":"x","edits":[]}',
                encoding="utf-8",
            )

            with self.assertRaisesRegex(EditProposalError, "Duplicate JSON object key"):
                load_edit_proposal(path)

    @unittest.skipUnless(shutil.which("git"), "Git is required for CLI integration tests")
    def test_cli_previews_edit_as_human_readable_diff(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(
                ["git", "-C", str(root), "init", "--quiet"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            original = "old value\n"
            (root / "config.txt").write_text(original, encoding="utf-8")
            proposal_path = root / "proposal.json"
            proposal_path.write_text(
                json.dumps(
                    make_payload(
                        "config.txt",
                        hashlib.sha256(original.encode("utf-8")).hexdigest(),
                        "new value\n",
                    )
                ),
                encoding="utf-8",
            )
            output = StringIO()
            with redirect_stdout(output):
                exit_code = main([str(root), "--preview-edit", str(proposal_path)])
            unchanged_content = (root / "config.txt").read_text(encoding="utf-8")

        self.assertEqual(exit_code, 0)
        self.assertIn("--- a/config.txt", output.getvalue())
        self.assertIn("+new value", output.getvalue())
        self.assertEqual(unchanged_content, original)

    @unittest.skipUnless(shutil.which("git"), "Git is required for CLI integration tests")
    def test_cli_emits_json_edit_preview(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(
                ["git", "-C", str(root), "init", "--quiet"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            original = "old\n"
            (root / "file.txt").write_text(original, encoding="utf-8")
            proposal_path = root / "proposal.json"
            proposal_path.write_text(
                json.dumps(
                    make_payload(
                        "file.txt",
                        hashlib.sha256(original.encode("utf-8")).hexdigest(),
                        "new\n",
                    )
                ),
                encoding="utf-8",
            )
            output = StringIO()
            with redirect_stdout(output):
                exit_code = main([str(root), "--preview-edit", str(proposal_path), "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertTrue(payload["has_changes"])
        self.assertEqual(payload["previews"][0]["path"], "file.txt")

    @unittest.skipUnless(shutil.which("git"), "Git is required for CLI integration tests")
    def test_cli_returns_error_for_stale_edit_proposal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(
                ["git", "-C", str(root), "init", "--quiet"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            (root / "file.txt").write_text("current\n", encoding="utf-8")
            proposal_path = root / "proposal.json"
            proposal_path.write_text(
                json.dumps(make_payload("file.txt", "0" * 64, "replacement\n")),
                encoding="utf-8",
            )
            errors = StringIO()
            with redirect_stderr(errors):
                exit_code = main([str(root), "--preview-edit", str(proposal_path)])

        self.assertEqual(exit_code, 2)
        self.assertIn("Stale edit context", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
