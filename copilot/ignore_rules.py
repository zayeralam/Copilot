"""Explain Git ignore decisions without modifying repository state."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from collections.abc import Sequence

from copilot.inspector import RepositoryInspectionError, _run_git


@dataclass(frozen=True, slots=True)
class IgnoreCheck:
    """The ignore-rule decision and optional matching rule for one path."""

    path: str
    ignored: bool
    source: str | None
    line_number: int | None
    pattern: str | None


def _validate_ignore_path(value: str, index: int) -> str:
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValueError(f"Ignore-check path {index} must be a non-empty path without NUL characters.")
    if len(value) > 4096:
        raise ValueError(f"Ignore-check path {index} exceeds 4096 characters.")
    posix_path = PurePosixPath(value)
    windows_path = PureWindowsPath(value)
    normalized_parts = value.replace("\\", "/").split("/")
    if (
        posix_path.is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or any(part == ".." for part in normalized_parts)
    ):
        raise ValueError(f"Ignore-check path {index} must be repository-relative without parent traversal.")
    return value


def inspect_ignore_rules(
    repository_root: str | os.PathLike[str],
    paths: Sequence[str],
) -> tuple[IgnoreCheck, ...]:
    """Explain ignore decisions using Git's NUL-delimited check-ignore output."""
    if not isinstance(paths, Sequence) or isinstance(paths, (str, bytes)):
        raise ValueError("Ignore-check paths must be a sequence of path strings.")
    if not 1 <= len(paths) <= 100:
        raise ValueError("Ignore-check requires between 1 and 100 paths.")

    validated_paths = tuple(
        _validate_ignore_path(path, index)
        for index, path in enumerate(paths)
    )

    try:
        root = Path(repository_root).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise RepositoryInspectionError(
            f"Repository path does not exist or cannot be resolved: {repository_root}"
        ) from exc
    if not root.is_dir():
        raise RepositoryInspectionError(f"Repository path is not a directory: {root}")

    input_data = b"".join(os.fsencode(path) + b"\0" for path in validated_paths)
    result = _run_git(
        [
            "git",
            "-C",
            str(root),
            "check-ignore",
            "--verbose",
            "--non-matching",
            "--null",
            "--stdin",
        ],
        timeout=15,
        input_data=input_data,
    )
    if result.returncode not in {0, 1}:
        detail = os.fsdecode(result.stderr).strip()
        raise RepositoryInspectionError(
            f"Git could not explain ignore rules: {detail or 'unknown Git error'}"
        )

    fields = result.stdout.split(b"\0")
    if fields and fields[-1] == b"":
        fields.pop()
    if len(fields) != len(validated_paths) * 4:
        raise RepositoryInspectionError("Git returned an invalid ignore-check response.")

    checks: list[IgnoreCheck] = []
    for index in range(0, len(fields), 4):
        source_raw, line_raw, pattern_raw, path_raw = fields[index : index + 4]
        source = os.fsdecode(source_raw) or None
        pattern = os.fsdecode(pattern_raw) or None
        line_text = os.fsdecode(line_raw)
        try:
            line_number = int(line_text) if line_text else None
        except ValueError as exc:
            raise RepositoryInspectionError("Git returned an invalid ignore-rule line number.") from exc
        ignored = pattern is not None and not pattern.startswith("!")
        checks.append(
            IgnoreCheck(
                path=os.fsdecode(path_raw),
                ignored=ignored,
                source=source,
                line_number=line_number,
                pattern=pattern,
            )
        )

    return tuple(checks)
