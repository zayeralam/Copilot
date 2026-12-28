"""Read-only inventory of Git worktrees."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class GitWorktree:
    """Metadata for one registered Git worktree."""

    path: str
    head_sha: str | None
    branch: str | None
    is_current: bool
    is_detached: bool
    is_bare: bool
    is_locked: bool
    lock_reason: str | None
    is_prunable: bool
    prune_reason: str | None


@dataclass(frozen=True, slots=True)
class WorktreeInventory:
    """A bounded view of registered worktrees."""

    worktrees: tuple[GitWorktree, ...]
    total_count: int
    truncated: bool


def inspect_worktrees(
    repository_root: str | os.PathLike[str],
    *,
    limit: int = 100,
) -> WorktreeInventory:
    """List registered worktrees without checking out or pruning any worktree."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("Worktree output limit must be an integer between 1 and 500.")

    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {repository_root}"
        ) from exc
    if not root.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {root}")

    result = _run_git(
        ["git", "-C", str(root), "worktree", "list", "--porcelain", "-z"],
        timeout=20,
    )
    if result.returncode != 0:
        detail = os.fsdecode(result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not enumerate worktrees: {detail or 'unknown Git error'}"
        )

    records: list[dict[str, str | bool]] = []
    current_record: dict[str, str | bool] = {}
    for raw_field in result.stdout.split(b"\0"):
        if not raw_field:
            if current_record:
                records.append(current_record)
                current_record = {}
            continue

        key_raw, separator, value_raw = raw_field.partition(b" ")
        key = os.fsdecode(key_raw)
        value = os.fsdecode(value_raw) if separator else ""
        if key == "bare":
            current_record["is_bare"] = True
        elif key == "detached":
            current_record["is_detached"] = True
        elif key == "locked":
            current_record["is_locked"] = True
            current_record["lock_reason"] = value or None
        elif key == "prunable":
            current_record["is_prunable"] = True
            current_record["prune_reason"] = value or None
        elif key in {"worktree", "HEAD", "branch"}:
            current_record[key] = value
        else:
            raise RepositoryInspectionError(f"Git returned an unknown worktree field: {key}")

    if current_record:
        records.append(current_record)

    worktrees: list[GitWorktree] = []
    for record in records:
        path_value = record.get("worktree")
        if not isinstance(path_value, str) or not path_value:
            raise RepositoryInspectionError("Git returned a worktree record without a path.")

        path = Path(path_value)
        try:
            normalized_path = str(path.resolve(strict=False))
            is_current = path.resolve(strict=False) == root
        except (OSError, RuntimeError):
            normalized_path = str(path)
            is_current = False

        branch_ref = record.get("branch")
        branch = None
        if isinstance(branch_ref, str) and branch_ref:
            branch = branch_ref.removeprefix("refs/heads/")

        head_sha = record.get("HEAD")
        worktrees.append(
            GitWorktree(
                path=normalized_path,
                head_sha=head_sha if isinstance(head_sha, str) and head_sha else None,
                branch=branch,
                is_current=is_current,
                is_detached=bool(record.get("is_detached", False)),
                is_bare=bool(record.get("is_bare", False)),
                is_locked=bool(record.get("is_locked", False)),
                lock_reason=(
                    record.get("lock_reason")
                    if isinstance(record.get("lock_reason"), str)
                    else None
                ),
                is_prunable=bool(record.get("is_prunable", False)),
                prune_reason=(
                    record.get("prune_reason")
                    if isinstance(record.get("prune_reason"), str)
                    else None
                ),
            )
        )

    worktrees.sort(key=lambda item: (not item.is_current, item.path.casefold(), item.path))
    total_count = len(worktrees)
    return WorktreeInventory(
        worktrees=tuple(worktrees[:limit]),
        total_count=total_count,
        truncated=total_count > limit,
    )
