"""Read-only inspection of raw Git commit objects."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from copilot.inspector import RepositoryInspectionError, _run_git


_IDENTITY_PATTERN = re.compile(r"^(.*) <(.*)> (-?\d+) ([+-]\d{4})$")


@dataclass(frozen=True, slots=True)
class CommitIdentity:
    """An author or committer identity recorded in a commit object."""

    name: str
    email: str
    timestamp: int
    timezone: str


@dataclass(frozen=True, slots=True)
class CommitDetails:
    """Structured metadata parsed from a Git commit object."""

    sha: str
    tree_sha: str
    parents: tuple[str, ...]
    author: CommitIdentity
    committer: CommitIdentity
    subject: str
    body: str
    signature_present: bool

    @property
    def is_merge_commit(self) -> bool:
        return len(self.parents) > 1


def _parse_identity(value: bytes, field: str) -> CommitIdentity:
    text = value.decode("utf-8", errors="replace")
    match = _IDENTITY_PATTERN.fullmatch(text)
    if match is None:
        raise RepositoryInspectionError(f"Git returned an invalid {field} identity header.")
    name, email, timestamp_text, timezone = match.groups()
    try:
        timestamp = int(timestamp_text)
    except ValueError as exc:
        raise RepositoryInspectionError(f"Git returned an invalid {field} timestamp.") from exc
    return CommitIdentity(
        name=name,
        email=email,
        timestamp=timestamp,
        timezone=timezone,
    )


def inspect_commit_details(
    repository_root: str | os.PathLike[str],
    revision: str,
) -> CommitDetails:
    """Resolve a revision and parse its commit object without changing repository state."""
    if not isinstance(revision, str) or not revision.strip() or "\x00" in revision:
        raise ValueError("Commit revision must be a non-empty Git revision string.")

    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {repository_root}"
        ) from exc
    if not root.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {root}")

    resolved = _run_git(
        [
            "git",
            "-C",
            str(root),
            "rev-parse",
            "--verify",
            "--end-of-options",
            f"{revision}^{{commit}}",
        ],
        timeout=10,
    )
    if resolved.returncode != 0:
        detail = os.fsdecode(resolved.stderr).strip()
        raise RepositoryInspectionError(
            f"Commit revision could not be resolved: {detail or revision}"
        )
    commit_sha = os.fsdecode(resolved.stdout).strip()

    object_result = _run_git(
        ["git", "-C", str(root), "cat-file", "-p", commit_sha],
        timeout=15,
    )
    if object_result.returncode != 0:
        detail = os.fsdecode(object_result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not read commit object {commit_sha}: {detail or 'unknown Git error'}"
        )

    header, separator, raw_message = object_result.stdout.partition(b"\n\n")
    if not separator:
        raise RepositoryInspectionError("Git returned a malformed commit object.")

    tree_sha: str | None = None
    parents: list[str] = []
    author_header: bytes | None = None
    committer_header: bytes | None = None
    signature_present = False

    for line in header.split(b"\n"):
        if line.startswith(b"tree "):
            if tree_sha is not None:
                raise RepositoryInspectionError("Commit object contains multiple tree headers.")
            tree_sha = os.fsdecode(line[5:])
        elif line.startswith(b"parent "):
            parents.append(os.fsdecode(line[7:]))
        elif line.startswith(b"author "):
            author_header = line[7:]
        elif line.startswith(b"committer "):
            committer_header = line[10:]
        elif line.startswith((b"gpgsig ", b"gpgsig-sha256 ")):
            signature_present = True

    if tree_sha is None or author_header is None or committer_header is None:
        raise RepositoryInspectionError("Commit object is missing required metadata headers.")

    message = raw_message.decode("utf-8", errors="replace")
    message_lines = message.splitlines()
    subject = message_lines[0] if message_lines else ""
    body = "\n".join(message_lines[1:]).lstrip("\n").rstrip("\n") if len(message_lines) > 1 else ""

    return CommitDetails(
        sha=commit_sha,
        tree_sha=tree_sha,
        parents=tuple(parents),
        author=_parse_identity(author_header, "author"),
        committer=_parse_identity(committer_header, "committer"),
        subject=subject,
        body=body,
        signature_present=signature_present,
    )
