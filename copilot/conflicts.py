"""Read-only inspection of unmerged Git index stages."""

from __future__ import annotations

import os
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class ConflictStage:
    """One index stage for an unmerged path."""

    stage: int
    mode: str
    object_sha: str


@dataclass(frozen=True, slots=True)
class ConflictFile:
    """All unmerged index stages for one repository path."""

    path: str
    stages: tuple[ConflictStage, ...]


@dataclass(frozen=True, slots=True)
class ConflictInventory:
    """A bounded view of unmerged paths."""

    conflicts: tuple[ConflictFile, ...]
    total_count: int
    truncated: bool


def inspect_conflicts(
    repository_root: str | os.PathLike[str],
    *,
    limit: int = 100,
) -> ConflictInventory:
    """Group Git's unmerged index entries by path without resolving conflicts."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("Conflict output limit must be an integer between 1 and 500.")

    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {repository_root}"
        ) from exc
    if not root.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {root}")

    result = _run_git(
        ["git", "-C", str(root), "ls-files", "--unmerged", "-z"],
        timeout=20,
    )
    if result.returncode != 0:
        detail = os.fsdecode(result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not inspect unmerged index entries: {detail or 'unknown Git error'}"
        )

    grouped: dict[str, list[ConflictStage]] = defaultdict(list)
    for record in result.stdout.split(b"\0"):
        if not record:
            continue
        metadata, separator, raw_path = record.partition(b"\t")
        if not separator:
            raise RepositoryInspectionError("Git returned an invalid unmerged index entry.")
        fields = metadata.split()
        if len(fields) != 3:
            raise RepositoryInspectionError("Git returned invalid unmerged index metadata.")
        mode, object_sha, raw_stage = fields
        try:
            stage = int(raw_stage)
        except ValueError as exc:
            raise RepositoryInspectionError("Git returned an invalid conflict stage.") from exc
        if stage not in {1, 2, 3}:
            raise RepositoryInspectionError(f"Git returned an unsupported conflict stage: {stage}")
        path = os.fsdecode(raw_path)
        grouped[path].append(
            ConflictStage(
                stage=stage,
                mode=os.fsdecode(mode),
                object_sha=os.fsdecode(object_sha),
            )
        )

    conflicts = [
        ConflictFile(
            path=path,
            stages=tuple(sorted(stages, key=lambda item: item.stage)),
        )
        for path, stages in grouped.items()
    ]
    conflicts.sort(key=lambda item: (item.path.casefold(), item.path))
    total_count = len(conflicts)
    return ConflictInventory(
        conflicts=tuple(conflicts[:limit]),
        total_count=total_count,
        truncated=total_count > limit,
    )
