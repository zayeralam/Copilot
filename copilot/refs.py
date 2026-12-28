"""Read-only inventory of local branches, remote branches, and tags."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


_TRACK_COUNT_PATTERN = re.compile(r"(ahead|behind) (\d+)")


@dataclass(frozen=True, slots=True)
class GitRef:
    """A Git ref and its optional upstream tracking information."""

    full_name: str
    short_name: str
    kind: str
    object_sha: str
    object_type: str
    upstream: str | None
    ahead_count: int | None
    behind_count: int | None
    is_current: bool


@dataclass(frozen=True, slots=True)
class RefInventory:
    """A bounded view of refs with the complete matching count."""

    refs: tuple[GitRef, ...]
    total_count: int
    truncated: bool


def inspect_refs(
    repository_root: str | os.PathLike[str],
    *,
    limit: int = 100,
) -> RefInventory:
    """List refs without updating, checking out, or fetching any Git references."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
        raise ValueError("Reference output limit must be an integer between 1 and 500.")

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
    current_branch = (
        os.fsdecode(branch_result.stdout).strip()
        if branch_result.returncode == 0
        else None
    )

    result = _run_git(
        [
            "git",
            "-C",
            str(root),
            "for-each-ref",
            "--sort=refname",
            "--format=%(refname)%00%(refname:short)%00%(objectname)%00%(objecttype)%00%(upstream:short)%00%(upstream:track)",
            "refs/heads",
            "refs/remotes",
            "refs/tags",
        ],
        timeout=20,
    )
    if result.returncode != 0:
        detail = os.fsdecode(result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not enumerate references: {detail or 'unknown Git error'}"
        )

    refs: list[GitRef] = []
    for line in result.stdout.splitlines():
        fields = line.split(b"\0")
        if len(fields) != 6:
            raise RepositoryInspectionError("Git returned an invalid reference record.")

        full_name, short_name, object_sha, object_type, upstream, tracking = (
            os.fsdecode(field) for field in fields
        )
        if full_name.startswith("refs/heads/"):
            kind = "local_branch"
        elif full_name.startswith("refs/remotes/"):
            kind = "remote_branch"
        elif full_name.startswith("refs/tags/"):
            kind = "tag"
        else:
            kind = "other"

        ahead_count = 0 if upstream and "[gone]" not in tracking else None
        behind_count = 0 if upstream and "[gone]" not in tracking else None
        for direction, count in _TRACK_COUNT_PATTERN.findall(tracking):
            if direction == "ahead":
                ahead_count = int(count)
            elif direction == "behind":
                behind_count = int(count)

        refs.append(
            GitRef(
                full_name=full_name,
                short_name=short_name,
                kind=kind,
                object_sha=object_sha,
                object_type=object_type,
                upstream=upstream or None,
                ahead_count=ahead_count,
                behind_count=behind_count,
                is_current=kind == "local_branch" and short_name == current_branch,
            )
        )

    total_count = len(refs)
    return RefInventory(
        refs=tuple(refs[:limit]),
        total_count=total_count,
        truncated=total_count > limit,
    )
