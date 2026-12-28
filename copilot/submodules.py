"""Read-only inventory of Git submodule gitlinks in the index."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class GitSubmodule:
    """A submodule gitlink recorded in the index."""

    path: str
    commit_sha: str
    stage: int


@dataclass(frozen=True, slots=True)
class SubmoduleInventory:
    """A bounded inventory of submodule gitlinks."""

    submodules: tuple[GitSubmodule, ...]
    total_count: int
    truncated: bool


def inspect_submodules(
    repository_root: str | os.PathLike[str],
    *,
    limit: int = 100,
) -> SubmoduleInventory:
    """Read submodule gitlinks from the index without initializing submodules."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("Submodule output limit must be an integer between 1 and 500.")

    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {repository_root}"
        ) from exc
    if not root.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {root}")

    result = _run_git(
        ["git", "-C", str(root), "ls-files", "--stage", "-z"],
        timeout=20,
    )
    if result.returncode != 0:
        detail = os.fsdecode(result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not inspect indexed paths: {detail or 'unknown Git error'}"
        )

    submodules: list[GitSubmodule] = []
    for record in result.stdout.split(b"\0"):
        if not record:
            continue
        metadata, separator, raw_path = record.partition(b"\t")
        if not separator:
            raise RepositoryInspectionError("Git returned an invalid index entry.")
        fields = metadata.split()
        if len(fields) != 3:
            raise RepositoryInspectionError("Git returned invalid index metadata.")
        mode, object_sha, raw_stage = fields
        if mode != b"160000":
            continue
        try:
            stage = int(raw_stage)
        except ValueError as exc:
            raise RepositoryInspectionError("Git returned an invalid index stage.") from exc
        submodules.append(
            GitSubmodule(
                path=os.fsdecode(raw_path),
                commit_sha=os.fsdecode(object_sha),
                stage=stage,
            )
        )

    submodules.sort(key=lambda item: (item.path.casefold(), item.path, item.stage))
    total_count = len(submodules)
    return SubmoduleInventory(
        submodules=tuple(submodules[:limit]),
        total_count=total_count,
        truncated=total_count > limit,
    )
