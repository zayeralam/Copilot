"""Read-only Git repository inspection."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


class RepositoryInspectionError(RuntimeError):
    """Raised when a repository cannot be inspected safely."""


@dataclass(frozen=True, slots=True)
class RepositorySnapshot:
    """A bounded inventory of paths known to Git."""

    root: Path
    files: tuple[str, ...]
    tracked_count: int
    untracked_count: int

    @property
    def total_count(self) -> int:
        return len(self.files)


def inspect_repository(path: str | os.PathLike[str] = ".") -> RepositorySnapshot:
    """Return Git-tracked and non-ignored untracked paths without reading file contents.

    Git is invoked with an argument vector (never through a shell). The working
    tree is not modified. File names are decoded with the platform filesystem
    encoding so unusual names remain representable on the current platform.
    """
    requested_path = Path(path).expanduser()

    try:
        requested_path = requested_path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {path}"
        ) from exc

    if not requested_path.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {requested_path}")

    try:
        root_result = subprocess.run(
            ["git", "-C", str(requested_path), "rev-parse", "--show-toplevel"],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
        )
    except FileNotFoundError as exc:
        raise RepositoryInspectionError("Git is not installed or is not available on PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise RepositoryInspectionError("Git repository discovery timed out.") from exc
    except OSError as exc:
        raise RepositoryInspectionError(f"Unable to start Git: {exc}") from exc

    if root_result.returncode != 0:
        detail = os.fsdecode(root_result.stderr).strip()
        message = "The selected directory is not inside a Git repository."
        if detail:
            message = f"{message} Git reported: {detail}"
        raise RepositoryInspectionError(message)

    root_text = os.fsdecode(root_result.stdout).strip()
    if not root_text:
        raise RepositoryInspectionError("Git returned an empty repository root.")

    root = Path(root_text).resolve()

    try:
        listing_result = subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "ls-files",
                "--cached",
                "--others",
                "--exclude-standard",
                "-z",
            ],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=20,
        )
    except subprocess.TimeoutExpired as exc:
        raise RepositoryInspectionError("Git file inventory timed out.") from exc
    except OSError as exc:
        raise RepositoryInspectionError(f"Unable to list repository files: {exc}") from exc

    if listing_result.returncode != 0:
        detail = os.fsdecode(listing_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not list repository files: {detail or 'unknown Git error'}"
        )

    raw_paths = [item for item in listing_result.stdout.split(b"\0") if item]
    decoded_paths = [os.fsdecode(item).replace("\\", "/") for item in raw_paths]
    unique_paths = tuple(sorted(set(decoded_paths), key=str.casefold))

    tracked_result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "--cached", "-z"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=20,
    )
    if tracked_result.returncode != 0:
        detail = os.fsdecode(tracked_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not count tracked files: {detail or 'unknown Git error'}"
        )

    tracked_paths = {item for item in tracked_result.stdout.split(b"\0") if item}
    tracked_count = len(tracked_paths)

    return RepositorySnapshot(
        root=root,
        files=unique_paths,
        tracked_count=tracked_count,
        untracked_count=max(0, len(unique_paths) - tracked_count),
    )
