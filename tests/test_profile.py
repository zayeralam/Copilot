"""Tests for path-based project profile detection."""

from pathlib import Path
import unittest

from copilot.inspector import RepositorySnapshot
from copilot.profile import detect_project_profile


class ProjectProfileTests(unittest.TestCase):
    def make_snapshot(self, *paths: str) -> RepositorySnapshot:
        return RepositorySnapshot(
            root=Path("/example"),
            files=tuple(paths),
            tracked_count=len(paths),
            untracked_count=0,
        )

    def test_detects_languages_from_manifests(self) -> None:
        snapshot = self.make_snapshot(
            "pyproject.toml",
            "frontend/package.json",
            "frontend/tsconfig.json",
            "backend/Cargo.toml",
            "service/go.mod",
        )

        profile = detect_project_profile(snapshot)

        self.assertEqual(
            set(profile.languages),
            {"Python", "JavaScript", "TypeScript", "Rust", "Go"},
        )
        self.assertEqual(
            set(profile.manifests),
            {"pyproject.toml", "package.json", "tsconfig.json", "cargo.toml", "go.mod"},
        )

    def test_detects_languages_from_source_extensions(self) -> None:
        snapshot = self.make_snapshot(
            "src/main.py",
            "src/app.tsx",
            "native/engine.cpp",
            "server/Main.java",
        )

        profile = detect_project_profile(snapshot)

        self.assertEqual(set(profile.languages), {"Python", "TypeScript", "C++", "Java"})
        self.assertEqual(profile.manifests, ())

    def test_ignores_unknown_extensions_and_directories(self) -> None:
        snapshot = self.make_snapshot("assets/logo.unknown", "docs/", "README.md")

        profile = detect_project_profile(snapshot)

        self.assertEqual(profile.languages, ())
        self.assertEqual(profile.manifests, ())

    def test_nested_manifest_paths_are_normalized_by_basename(self) -> None:
        snapshot = self.make_snapshot("tools/build.gradle.kts")

        profile = detect_project_profile(snapshot)

        self.assertEqual(profile.languages, ("Kotlin",))
        self.assertEqual(profile.manifests, ("build.gradle.kts",))


if __name__ == "__main__":
    unittest.main()
