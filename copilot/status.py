"""Read-only Git working-tree status inspection."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class WorkingTreeEntry:
    """One path reported by Git's porcelain status format."""

    status: str
    path: str
    original_path: str | None = None


@dataclass(frozen=True, slots=True)
class WorkingTreeStatus:
    """Summary of staged, unstaged, untracked, and conflicted paths."""

    staged_count: int
    unstaged_count: int
    untracked_count: int
    conflicted_count: int
    entries: tuple[WorkingTreeEntry, ...]

    @property
    def is_clean(self) -> bool:
        return not self.entries


def inspect_working_tree(repository_root: str | os.PathLike[str]) -> WorkingTreeStatus:
    """Read Git's machine-stable porcelain status without changing the worktree."""
    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {repository_root}"
        ) from exc

    if not root.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {root}")

    result = _run_git(
        [
            "git",
            "-C",
            str(root),
            "status",
            "--porcelain=v1",
            "-z",
            "--untracked-files=all",
        ],
        timeout=20,
    )
    if result.returncode != 0:
        detail = os.fsdecode(result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not inspect working-tree status: {detail or 'unknown Git error'}"
        )

    records = result.stdout.split(b"\0")
    entries: list[WorkingTreeEntry] = []
    staged_count = 0
    unstaged_count = 0
    untracked_count = 0
    conflicted_count = 0
    index = 0

    while index < len(records):
        record = records[index]
        index += 1
        if not record:
            continue
        if len(record) < 4 or record[2:3] != b" ":
            raise RepositoryInspectionError("Git returned an invalid porcelain status record.")

        status = record[:2].decode("ascii", errors="replace")
        path = os.fsdecode(record[3:]).replace("\\", "/")
        original_path = None

        if "R" in status or "C" in status:
            if index >= len(records) or not records[index]:
                raise RepositoryInspectionError(
                    "Git returned an incomplete rename or copy status record."
                )
            original_path = os.fsdecode(records[index]).replace("\\", "/")
            index += 1

        entries.append(
            WorkingTreeEntry(
                status=status,
                path=path,
                original_path=original_path,
            )
        )

        if status == "??":
            untracked_count += 1
        else:
            if status[0] != " ":
                staged_count += 1
            if status[1] != " ":
                unstaged_count += 1
            if "U" in status or status in {"AA", "DD"}:
                conflicted_count += 1

    return WorkingTreeStatus(
        staged_count=staged_count,
        unstaged_count=unstaged_count,
        untracked_count=untracked_count,
        conflicted_count=conflicted_count,
        entries=tuple(entries),
    )
