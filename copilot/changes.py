"""Read-only committed-change inspection against a base revision."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class ChangedFile:
    """One committed path change, including the source path for renames/copies."""

    status: str
    path: str
    previous_path: str | None = None


@dataclass(frozen=True, slots=True)
class ChangeSet:
    """Committed changes between a base commit and the current HEAD."""

    base_ref: str
    base_sha: str
    head_sha: str
    files: tuple[ChangedFile, ...]


def inspect_changed_files(
    repository_root: str | os.PathLike[str],
    base_ref: str,
) -> ChangeSet:
    """List committed changes from base_ref to HEAD without changing refs or files."""
    if not isinstance(base_ref, str) or not base_ref.strip() or "\x00" in base_ref:
        raise ValueError("Base revision must be a non-empty Git revision string.")

    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {repository_root}"
        ) from exc

    if not root.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {root}")

    base_result = _run_git(
        [
            "git",
            "-C",
            str(root),
            "rev-parse",
            "--verify",
            "--end-of-options",
            f"{base_ref}^{{commit}}",
        ],
        timeout=10,
    )
    if base_result.returncode != 0:
        detail = os.fsdecode(base_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Base revision could not be resolved: {detail or base_ref}"
        )
    base_sha = os.fsdecode(base_result.stdout).strip()

    head_result = _run_git(
        ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
        timeout=10,
    )
    if head_result.returncode != 0:
        detail = os.fsdecode(head_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Current HEAD could not be resolved: {detail or 'repository has no commits'}"
        )
    head_sha = os.fsdecode(head_result.stdout).strip()

    diff_result = _run_git(
        [
            "git",
            "-C",
            str(root),
            "diff",
            "--name-status",
            "-z",
            "--find-renames",
            "--no-ext-diff",
            f"{base_sha}...{head_sha}",
        ],
        timeout=20,
    )
    if diff_result.returncode != 0:
        detail = os.fsdecode(diff_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not compare revisions: {detail or 'unknown Git error'}"
        )

    records = [record for record in diff_result.stdout.split(b"\0") if record]
    files: list[ChangedFile] = []
    index = 0
    while index < len(records):
        status = records[index].decode("ascii", errors="replace")
        index += 1
        if not status or status[0] not in {"A", "C", "D", "M", "R", "T", "U", "X", "B"}:
            raise RepositoryInspectionError("Git returned an invalid name-status record.")

        required_paths = 2 if status[0] in {"R", "C"} else 1
        if index + required_paths > len(records):
            raise RepositoryInspectionError("Git returned an incomplete name-status record.")

        if required_paths == 2:
            previous_path = os.fsdecode(records[index])
            path = os.fsdecode(records[index + 1])
            index += 2
        else:
            previous_path = None
            path = os.fsdecode(records[index])
            index += 1

        files.append(
            ChangedFile(
                status=status,
                path=path,
                previous_path=previous_path,
            )
        )

    return ChangeSet(
        base_ref=base_ref,
        base_sha=base_sha,
        head_sha=head_sha,
        files=tuple(files),
    )
