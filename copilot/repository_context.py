"""Read-only Git branch, storage, worktree, and partial-clone context."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class RepositoryContext:
    """Current branch, storage format, and Git directory topology."""

    branch: str | None
    head_sha: str | None
    upstream: str | None
    ahead_count: int | None
    behind_count: int | None
    is_shallow: bool
    object_format: str
    git_dir: str
    common_git_dir: str
    is_linked_worktree: bool
    sparse_checkout_enabled: bool
    sparse_index_enabled: bool
    partial_clone_enabled: bool
    partial_clone_remote: str | None
    partial_clone_filter: str | None

    @property
    def is_detached(self) -> bool:
        return self.branch is None and self.head_sha is not None


def _resolve_git_directory(root: Path, option: str) -> Path:
    result = _run_git(
        ["git", "-C", str(root), "rev-parse", option],
        timeout=10,
    )
    if result.returncode != 0:
        detail = os.fsdecode(result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not inspect {option}: {detail or 'unknown Git error'}"
        )
    value = Path(os.fsdecode(result.stdout).strip())
    if not value.is_absolute():
        value = root / value
    try:
        return value.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(f"Git returned an invalid path for {option}.") from exc


def _read_git_boolean_config(root: Path, key: str) -> bool:
    result = _run_git(
        ["git", "-C", str(root), "config", "--bool", "--get", key],
        timeout=10,
    )
    if result.returncode == 1:
        return False
    if result.returncode != 0:
        detail = os.fsdecode(result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not inspect configuration {key}: {detail or 'invalid Git configuration'}"
        )
    value = os.fsdecode(result.stdout).strip().casefold()
    if value not in {"true", "false"}:
        raise RepositoryInspectionError(f"Git returned an invalid boolean value for {key}.")
    return value == "true"


def _read_optional_git_config(root: Path, key: str) -> str | None:
    result = _run_git(
        ["git", "-C", str(root), "config", "--get", key],
        timeout=10,
    )
    if result.returncode == 1:
        return None
    if result.returncode != 0:
        detail = os.fsdecode(result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not inspect configuration {key}: {detail or 'unknown Git error'}"
        )
    value = os.fsdecode(result.stdout).strip()
    if not value:
        raise RepositoryInspectionError(f"Git returned an empty value for configuration {key}.")
    return value


def inspect_repository_context(repository_root: str | os.PathLike[str]) -> RepositoryContext:
    """Read branch, storage, worktree, and partial-clone state without mutation."""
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

    shallow_result = _run_git(
        ["git", "-C", str(root), "rev-parse", "--is-shallow-repository"],
        timeout=10,
    )
    if shallow_result.returncode != 0:
        detail = os.fsdecode(shallow_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not inspect shallow-clone state: {detail or 'unknown Git error'}"
        )
    shallow_value = os.fsdecode(shallow_result.stdout).strip()
    if shallow_value not in {"true", "false"}:
        raise RepositoryInspectionError("Git returned an invalid shallow-repository state.")
    is_shallow = shallow_value == "true"

    object_format_result = _run_git(
        ["git", "-C", str(root), "rev-parse", "--show-object-format"],
        timeout=10,
    )
    if object_format_result.returncode != 0:
        detail = os.fsdecode(object_format_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not inspect the object format: {detail or 'unknown Git error'}"
        )
    object_format = os.fsdecode(object_format_result.stdout).strip()
    if object_format not in {"sha1", "sha256"}:
        raise RepositoryInspectionError(f"Git returned an unsupported object format: {object_format}")

    git_dir = _resolve_git_directory(root, "--git-dir")
    common_git_dir = _resolve_git_directory(root, "--git-common-dir")
    is_linked_worktree = git_dir != common_git_dir

    sparse_checkout_enabled = _read_git_boolean_config(root, "core.sparseCheckout")
    sparse_index_enabled = _read_git_boolean_config(root, "index.sparse")

    remotes_result = _run_git(
        ["git", "-C", str(root), "remote"],
        timeout=10,
    )
    if remotes_result.returncode != 0:
        detail = os.fsdecode(remotes_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not list remotes for partial-clone detection: {detail or 'unknown Git error'}"
        )
    remote_names = sorted(os.fsdecode(remotes_result.stdout).splitlines())
    promisor_remotes = [
        remote
        for remote in remote_names
        if _read_git_boolean_config(root, f"remote.{remote}.promisor")
    ]
    partial_clone_enabled = bool(promisor_remotes)
    partial_clone_remote = promisor_remotes[0] if promisor_remotes else None
    partial_clone_filter = (
        _read_optional_git_config(root, f"remote.{partial_clone_remote}.partialclonefilter")
        if partial_clone_remote is not None
        else None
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
        is_shallow=is_shallow,
        object_format=object_format,
        git_dir=str(git_dir),
        common_git_dir=str(common_git_dir),
        is_linked_worktree=is_linked_worktree,
        sparse_checkout_enabled=sparse_checkout_enabled,
        sparse_index_enabled=sparse_index_enabled,
        partial_clone_enabled=partial_clone_enabled,
        partial_clone_remote=partial_clone_remote,
        partial_clone_filter=partial_clone_filter,
    )
