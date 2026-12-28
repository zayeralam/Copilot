"""Infer project languages and manifests from repository paths only."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from copilot.inspector import RepositorySnapshot


MANIFEST_LANGUAGES = {
    "cargo.lock": "Rust",
    "cargo.toml": "Rust",
    "composer.json": "PHP",
    "composer.lock": "PHP",
    "go.mod": "Go",
    "go.sum": "Go",
    "gemfile": "Ruby",
    "gemfile.lock": "Ruby",
    "mix.exs": "Elixir",
    "package.json": "JavaScript",
    "package-lock.json": "JavaScript",
    "pnpm-lock.yaml": "JavaScript",
    "yarn.lock": "JavaScript",
    "bun.lock": "JavaScript",
    "bun.lockb": "JavaScript",
    "deno.json": "TypeScript",
    "deno.jsonc": "TypeScript",
    "pipfile": "Python",
    "pipfile.lock": "Python",
    "poetry.lock": "Python",
    "pyproject.toml": "Python",
    "uv.lock": "Python",
    "requirements.txt": "Python",
    "requirements-dev.txt": "Python",
    "requirements-test.txt": "Python",
    "requirements-prod.txt": "Python",
    "tox.ini": "Python",
    "noxfile.py": "Python",
    "setup.cfg": "Python",
    "setup.py": "Python",
    "pom.xml": "Java",
    "build.xml": "Java",
    "build.gradle": "Java",
    "settings.gradle": "Java",
    "build.gradle.kts": "Kotlin",
    "settings.gradle.kts": "Kotlin",
    "package.swift": "Swift",
    "pubspec.yaml": "Dart",
    "makefile": "C/C++",
    "cmakelists.txt": "C/C++",
    "meson.build": "C/C++",
    "tsconfig.json": "TypeScript",
}

EXTENSION_LANGUAGES = {
    ".c": "C",
    ".cc": "C++",
    ".cpp": "C++",
    ".cxx": "C++",
    ".cs": "C#",
    ".dart": "Dart",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".go": "Go",
    ".h": "C/C++",
    ".hpp": "C++",
    ".hh": "C++",
    ".java": "Java",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".php": "PHP",
    ".py": "Python",
    ".pyi": "Python",
    ".rb": "Ruby",
    ".rs": "Rust",
    ".swift": "Swift",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".vue": "Vue",
    ".svelte": "Svelte",
}


@dataclass(frozen=True, slots=True)
class ProjectProfile:
    """Language and manifest signals inferred from repository paths."""

    languages: tuple[str, ...]
    manifests: tuple[str, ...]


def detect_project_profile(snapshot: RepositorySnapshot) -> ProjectProfile:
    """Infer languages from known manifest names and source-file extensions.

    This function intentionally uses path names only. It does not open or parse
    project files, execute build tools, or make network requests.
    """
    languages: set[str] = set()
    manifests: set[str] = set()

    for file_path in snapshot.files:
        name = PurePosixPath(file_path).name.casefold()
        suffix = PurePosixPath(name).suffix

        manifest_language = MANIFEST_LANGUAGES.get(name)
        if manifest_language:
            languages.add(manifest_language)
            manifests.add(name)

        extension_language = EXTENSION_LANGUAGES.get(suffix)
        if extension_language:
            languages.add(extension_language)

    return ProjectProfile(
        languages=tuple(sorted(languages, key=str.casefold)),
        manifests=tuple(sorted(manifests, key=str.casefold)),
    )
