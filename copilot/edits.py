"""Validation and read-only previews for reviewable edit proposals."""

from __future__ import annotations

import difflib
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any


class EditProposalError(ValueError):
    """Raised when an edit proposal is invalid, stale, or unsafe to preview."""


@dataclass(frozen=True, slots=True)
class ProposedEdit:
    """A replacement for one repository-relative UTF-8 text file."""

    path: str
    expected_sha256: str
    replacement_text: str


@dataclass(frozen=True, slots=True)
class EditProposal:
    """A versioned collection of reviewable file replacements."""

    schema_version: int
    description: str
    edits: tuple[ProposedEdit, ...]


@dataclass(frozen=True, slots=True)
class EditPreview:
    """A unified diff preview for one validated proposal edit."""

    path: str
    expected_sha256: str
    actual_sha256: str
    diff: str

    @property
    def has_changes(self) -> bool:
        return bool(self.diff)


_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
_TOP_LEVEL_KEYS = {"schema_version", "description", "edits"}
_EDIT_KEYS = {"path", "expected_sha256", "replacement_text"}


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EditProposalError(f"Duplicate JSON object key: {key}")
        result[key] = value
    return result


def _require_text(value: Any, field: str, *, max_length: int, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise EditProposalError(f"{field} must be a string.")
    if not allow_empty and not value.strip():
        raise EditProposalError(f"{field} must be a non-empty string.")
    if len(value) > max_length:
        raise EditProposalError(f"{field} must not exceed {max_length} characters.")
    if "\x00" in value:
        raise EditProposalError(f"{field} must not contain a NUL character.")
    return value


def _validate_relative_path(value: Any, field: str) -> str:
    path = _require_text(value, field, max_length=1024)
    posix_path = PurePosixPath(path)
    windows_path = PureWindowsPath(path)
    normalized_parts = path.replace("\\", "/").split("/")
    if (
        posix_path.is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or any(part == ".." for part in normalized_parts)
    ):
        raise EditProposalError(f"{field} must be repository-relative and must not traverse parent directories.")
    if path in {".", "./"} or path.endswith(("/", "\\")):
        raise EditProposalError(f"{field} must identify a file path.")
    return path


def validate_edit_proposal(payload: Any) -> EditProposal:
    """Validate a decoded JSON value and return an immutable edit proposal."""
    if not isinstance(payload, dict):
        raise EditProposalError("Edit proposal root must be a JSON object.")

    unknown = set(payload) - _TOP_LEVEL_KEYS
    missing = _TOP_LEVEL_KEYS - set(payload)
    if unknown:
        raise EditProposalError(f"Unknown edit proposal fields: {', '.join(sorted(unknown))}.")
    if missing:
        raise EditProposalError(f"Missing edit proposal fields: {', '.join(sorted(missing))}.")

    schema_version = payload["schema_version"]
    if type(schema_version) is not int or schema_version != 1:
        raise EditProposalError("schema_version must be the integer 1.")

    description = _require_text(payload["description"], "description", max_length=4000)
    raw_edits = payload["edits"]
    if not isinstance(raw_edits, list) or not 1 <= len(raw_edits) <= 50:
        raise EditProposalError("edits must be an array containing between 1 and 50 items.")

    edits: list[ProposedEdit] = []
    seen_paths: set[str] = set()
    total_replacement_bytes = 0
    for index, raw_edit in enumerate(raw_edits):
        field = f"edits[{index}]"
        if not isinstance(raw_edit, dict):
            raise EditProposalError(f"{field} must be a JSON object.")
        unknown_edit_fields = set(raw_edit) - _EDIT_KEYS
        missing_edit_fields = _EDIT_KEYS - set(raw_edit)
        if unknown_edit_fields:
            raise EditProposalError(
                f"{field} has unknown fields: {', '.join(sorted(unknown_edit_fields))}."
            )
        if missing_edit_fields:
            raise EditProposalError(
                f"{field} is missing fields: {', '.join(sorted(missing_edit_fields))}."
            )

        path = _validate_relative_path(raw_edit["path"], f"{field}.path")
        if path in seen_paths:
            raise EditProposalError(f"Duplicate edit target path: {path}")
        seen_paths.add(path)

        expected_sha256 = _require_text(
            raw_edit["expected_sha256"], f"{field}.expected_sha256", max_length=64
        )
        if not _SHA256_PATTERN.fullmatch(expected_sha256):
            raise EditProposalError(f"{field}.expected_sha256 must be a lowercase SHA-256 hex digest.")

        replacement_text = _require_text(
            raw_edit["replacement_text"],
            f"{field}.replacement_text",
            max_length=1_048_576,
            allow_empty=True,
        )
        total_replacement_bytes += len(replacement_text.encode("utf-8"))
        if total_replacement_bytes > 5_242_880:
            raise EditProposalError("Combined replacement text must not exceed 5 MiB.")

        edits.append(
            ProposedEdit(
                path=path,
                expected_sha256=expected_sha256,
                replacement_text=replacement_text,
            )
        )

    return EditProposal(
        schema_version=schema_version,
        description=description,
        edits=tuple(edits),
    )


def load_edit_proposal(path: str | Path) -> EditProposal:
    """Load a UTF-8 JSON edit proposal, rejecting duplicate keys and oversized files."""
    proposal_path = Path(path).expanduser()
    try:
        if proposal_path.stat().st_size > 5_242_880:
            raise EditProposalError("Edit proposal file must not exceed 5 MiB.")
        raw_text = proposal_path.read_text(encoding="utf-8")
    except EditProposalError:
        raise
    except (OSError, UnicodeDecodeError) as exc:
        raise EditProposalError(f"Unable to read edit proposal file: {exc}") from exc

    try:
        payload = json.loads(raw_text, object_pairs_hook=_unique_object)
    except EditProposalError:
        raise
    except json.JSONDecodeError as exc:
        raise EditProposalError(
            f"Edit proposal is not valid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc

    return validate_edit_proposal(payload)


def preview_edit_proposal(
    repository_root: str | Path,
    proposal: EditProposal,
) -> tuple[EditPreview, ...]:
    """Create unified diff previews after verifying every target's expected hash.

    No file is written. Symlink targets, paths escaping the repository, non-files,
    oversized files, non-UTF-8 files, and stale hashes are rejected.
    """
    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise EditProposalError(f"Repository root cannot be resolved: {repository_root}") from exc
    if not root.is_dir():
        raise EditProposalError(f"Repository root is not a directory: {root}")

    previews: list[EditPreview] = []
    for edit in proposal.edits:
        relative = PurePosixPath(edit.path)
        target = root.joinpath(*relative.parts)
        try:
            resolved_target = target.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise EditProposalError(f"Edit target does not exist: {edit.path}") from exc

        if not resolved_target.is_relative_to(root):
            raise EditProposalError(f"Edit target escapes the repository: {edit.path}")

        current = root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise EditProposalError(f"Symlink edit targets are not supported: {edit.path}")

        if not resolved_target.is_file():
            raise EditProposalError(f"Edit target is not a regular file: {edit.path}")
        try:
            if resolved_target.stat().st_size > 5_242_880:
                raise EditProposalError(f"Edit target exceeds the 5 MiB preview limit: {edit.path}")
            original_bytes = resolved_target.read_bytes()
            original_text = original_bytes.decode("utf-8")
        except EditProposalError:
            raise
        except (OSError, UnicodeDecodeError) as exc:
            raise EditProposalError(f"Unable to read UTF-8 edit target {edit.path}: {exc}") from exc

        actual_sha256 = hashlib.sha256(original_bytes).hexdigest()
        if actual_sha256 != edit.expected_sha256:
            raise EditProposalError(
                f"Stale edit context for {edit.path}: expected {edit.expected_sha256}, "
                f"found {actual_sha256}."
            )

        diff_lines = difflib.unified_diff(
            original_text.splitlines(keepends=True),
            edit.replacement_text.splitlines(keepends=True),
            fromfile=f"a/{edit.path}",
            tofile=f"b/{edit.path}",
        )
        previews.append(
            EditPreview(
                path=edit.path,
                expected_sha256=edit.expected_sha256,
                actual_sha256=actual_sha256,
                diff="".join(diff_lines),
            )
        )

    return tuple(previews)
