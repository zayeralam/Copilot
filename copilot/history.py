"""Read-only recent Git commit history."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class CommitSummary:
    """A compact summary of one recent commit."""

    sha: str
    author: str
    authored_at: str
    subject: str


def inspect_recent_commits(
    repository_root: str | os.PathLike[str],
    limit: int = 5,
) -> tuple[CommitSummary, ...]:
    """Return recent commits using a control-character-delimited Git format."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("Commit history limit must be an integer between 1 and 100.")

    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {repository_root}"
        ) from exc

    if not root.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {root}")

    head_result = _run_git(
        ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
        timeout=10,
    )
    if head_result.returncode != 0:
        worktree_result = _run_git(
            ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
            timeout=10,
        )
        if worktree_result.returncode == 0 and worktree_result.stdout.strip() == b"true":
            return ()
        detail = os.fsdecode(head_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not verify repository history: {detail or 'unknown Git error'}"
        )

    result = _run_git(
        [
            "git",
            "-C",
            str(root),
            "log",
            f"--max-count={limit}",
            "--format=%H%x1f%an%x1f%aI%x1f%s%x1e",
        ],
        timeout=20,
    )
    if result.returncode != 0:
        detail = os.fsdecode(result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not read commit history: {detail or 'unknown Git error'}"
        )

    commits: list[CommitSummary] = []
    for record in result.stdout.split(b"\x1e"):
        record = record.strip(b"\r\n")
        if not record:
            continue
        fields = record.split(b"\x1f", 3)
        if len(fields) != 4:
            raise RepositoryInspectionError("Git returned an invalid commit history record.")
        sha, author, authored_at, subject = (os.fsdecode(field) for field in fields)
        commits.append(
            CommitSummary(
                sha=sha,
                author=author,
                authored_at=authored_at,
                subject=subject,
            )
        )

    return tuple(commits)
