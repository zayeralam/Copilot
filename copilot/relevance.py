"""Deterministic task-to-file relevance ranking using repository paths only."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from collections.abc import Iterable


_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "change", "do", "for",
    "from", "fix", "in", "into", "is", "it", "of", "on", "or", "the", "to",
    "update", "with",
}
_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True, slots=True)
class RelevanceMatch:
    """A repository path ranked against a task description."""

    path: str
    score: int
    matched_terms: tuple[str, ...]


def _tokens(value: str) -> tuple[str, ...]:
    return tuple(
        token
        for token in _TOKEN_PATTERN.findall(value.casefold())
        if token not in _STOP_WORDS and len(token) > 1
    )


def rank_relevant_files(
    task: str,
    file_paths: Iterable[str],
    *,
    limit: int = 20,
) -> tuple[RelevanceMatch, ...]:
    """Rank paths by filename and directory-token overlap with a task.

    Filename matches receive more weight than directory matches. This is a
    deterministic heuristic over path strings only; it does not inspect file
    contents or claim semantic understanding.
    """
    if not isinstance(task, str) or not task.strip():
        raise ValueError("Task description must be a non-empty string.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("Relevant-file limit must be an integer between 1 and 100.")

    task_terms = tuple(dict.fromkeys(_tokens(task)))
    if not task_terms:
        raise ValueError("Task description must contain at least one searchable term.")

    matches: list[RelevanceMatch] = []
    seen_paths: set[str] = set()
    for path in file_paths:
        if not isinstance(path, str) or not path:
            raise ValueError("Repository file paths must be non-empty strings.")
        if path in seen_paths:
            continue
        seen_paths.add(path)

        normalized_path = path.replace("\\", "/")
        path_parts = PurePosixPath(normalized_path).parts
        filename = PurePosixPath(normalized_path).name
        filename_terms = set(_tokens(filename))
        directory_terms = set(_tokens("/".join(path_parts[:-1])))
        matched_filename = [term for term in task_terms if term in filename_terms]
        matched_directories = [
            term for term in task_terms
            if term in directory_terms and term not in matched_filename
        ]
        score = len(matched_filename) * 4 + len(matched_directories) * 2
        if score == 0:
            continue
        matched_terms = tuple(matched_filename + matched_directories)
        matches.append(
            RelevanceMatch(
                path=path,
                score=score,
                matched_terms=matched_terms,
            )
        )

    matches.sort(key=lambda match: (-match.score, match.path.casefold(), match.path))
    return tuple(matches[:limit])
