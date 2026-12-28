"""Read-only inspection of the current branch's HEAD reflog."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class GitReflogEntry:
    """One HEAD reflog movement."""

    new_sha: str
    selector: str
    subject: str
    committer_name: str
    committer_email: str
    recorded_at: str | None


@dataclass(frozen=True, slots=True)
class ReflogInventory:
    """A bounded view of recent HEAD reflog entries."""

    entries: tuple[GitReflogEntry, ...]
    total_count: int
    truncated: bool


def inspect_head_reflog(
    repository_root: str | os.PathLike[str],
    *,
    limit: int = 10,
) -> ReflogInventory:
    """Read recent HEAD reflog entries without expiring or rewriting the reflog."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("Reflog output limit must be an integer between 1 and 100.")

    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {repository_root}"
        ) from exc
    if not root.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {root}")

    format_string = "%H%x00%gD%x00%gs%x00%gN%x00%gE"
    result = _run_git(
        [
            "git",
            "-C",
            str(root),
            "reflog",
            "show",
            "HEAD",
            "--date=iso-strict",
            f"--format={format_string}",
            "-n",
            str(limit),
        ],
        timeout=20,
    )
    if result.returncode != 0:
        detail = os.fsdecode(result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not inspect the HEAD reflog: {detail or 'unknown Git error'}"
        )

    entries: list[GitReflogEntry] = []
    for line in result.stdout.splitlines():
        if not line:
            continue
        fields = line.split(b"\0")
        if len(fields) != 5:
            raise RepositoryInspectionError("Git returned an invalid HEAD reflog record.")
        new_sha, selector, subject, committer_name, committer_email = (
            os.fsdecode(field) for field in fields
        )
        recorded_at = selector.partition("{")[2].removesuffix("}") or None
        entries.append(
            GitReflogEntry(
                new_sha=new_sha,
                selector=selector,
                subject=subject,
                committer_name=committer_name,
                committer_email=committer_email,
                recorded_at=recorded_at,
            )
        )

    return ReflogInventory(
        entries=tuple(entries[:limit]),
        total_count=len(entries),
        truncated=len(entries) > limit,
    )
