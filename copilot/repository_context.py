"""Read-only Git branch and HEAD context."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class RepositoryContext:
    """Current branch name and commit, when the repository has a commit."""

    branch: str | None
    head_sha: str | None

    @property
    def is_detached(self) -> bool:
        return self.branch is None and self.head_sha is not None


def inspect_repository_context(repository_root: str | os.PathLike[str]) -> RepositoryContext:
    """Read the current branch and HEAD without checking out or changing refs."""
    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {repository_root}"
        ) from exc

    if not root.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {root}")

    branch_result = _run_git(
        ["git", "-C", str(root), "symbolic-ref", "--quiet", "--short", "HEAD"],
        timeout=10,
    )
    if branch_result.returncode not in {0, 1}:
        detail = os.fsdecode(branch_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not inspect the current branch: {detail or 'unknown Git error'}"
        )
    branch = os.fsdecode(branch_result.stdout).strip() if branch_result.returncode == 0 else None

    head_result = _run_git(
        ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
        timeout=10,
    )
    if head_result.returncode == 0:
        head_sha = os.fsdecode(head_result.stdout).strip()
    elif branch is not None:
        head_sha = None
    else:
        detail = os.fsdecode(head_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not inspect HEAD: {detail or 'unknown Git error'}"
        )

    return RepositoryContext(branch=branch, head_sha=head_sha)
