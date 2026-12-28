"""Read-only staged and unstaged diff summaries."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class DiffSummary:
    """Git's concise diff-stat output for the index and working tree."""

    staged: str
    unstaged: str

    @property
    def is_empty(self) -> bool:
        return not self.staged and not self.unstaged


def inspect_diff_summary(repository_root: str | os.PathLike[str]) -> DiffSummary:
    """Return staged and unstaged diff statistics without changing repository state."""
    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {repository_root}"
        ) from exc

    if not root.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {root}")

    staged_result = _run_git(
        ["git", "-C", str(root), "diff", "--cached", "--stat", "--no-ext-diff", "--no-color"],
        timeout=20,
    )
    if staged_result.returncode != 0:
        detail = os.fsdecode(staged_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not summarize staged changes: {detail or 'unknown Git error'}"
        )

    unstaged_result = _run_git(
        ["git", "-C", str(root), "diff", "--stat", "--no-ext-diff", "--no-color"],
        timeout=20,
    )
    if unstaged_result.returncode != 0:
        detail = os.fsdecode(unstaged_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not summarize unstaged changes: {detail or 'unknown Git error'}"
        )

    return DiffSummary(
        staged=os.fsdecode(staged_result.stdout).strip(),
        unstaged=os.fsdecode(unstaged_result.stdout).strip(),
    )
