"""Read-only Git branch, upstream, and HEAD context."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class RepositoryContext:
    """Current branch, commit, and optional upstream divergence."""

    branch: str | None
    head_sha: str | None
    upstream: str | None
    ahead_count: int | None
    behind_count: int | None

    @property
    def is_detached(self) -> bool:
        return self.branch is None and self.head_sha is not None


def inspect_repository_context(repository_root: str | os.PathLike[str]) -> RepositoryContext:
    """Read branch and upstream state without checking out or changing refs."""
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

    upstream = None
    ahead_count = None
    behind_count = None
    if branch is not None and head_sha is not None:
        upstream_result = _run_git(
            ["git", "-C", str(root), "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"],
            timeout=10,
        )
        if upstream_result.returncode == 0:
            upstream = os.fsdecode(upstream_result.stdout).strip()
            divergence_result = _run_git(
                ["git", "-C", str(root), "rev-list", "--left-right", "--count", f"HEAD...{upstream}"],
                timeout=20,
            )
            if divergence_result.returncode != 0:
                detail = os.fsdecode(divergence_result.stderr).strip()
                raise RepositoryInspectionError(
                    f"Git could not compare the current branch with its upstream: {detail or 'unknown Git error'}"
                )
            counts = os.fsdecode(divergence_result.stdout).split()
            if len(counts) != 2:
                raise RepositoryInspectionError("Git returned invalid upstream divergence counts.")
            try:
                ahead_count, behind_count = (int(value) for value in counts)
            except ValueError as exc:
                raise RepositoryInspectionError("Git returned non-integer upstream divergence counts.") from exc

    return RepositoryContext(
        branch=branch,
        head_sha=head_sha,
        upstream=upstream,
        ahead_count=ahead_count,
        behind_count=behind_count,
    )
