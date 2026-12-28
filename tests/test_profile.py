"""Tests for path-based project profile detection."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from copilot.cli import main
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

    def test_detects_languages_from_ecosystem_lockfiles_and_tool_configs(self) -> None:
        snapshot = self.make_snapshot(
            "python/uv.lock",
            "python/requirements-dev.txt",
            "frontend/pnpm-lock.yaml",
            "frontend/bun.lock",
            "frontend/deno.json",
            "rust/Cargo.lock",
            "go/go.sum",
            "java/settings.gradle.kts",
            "ruby/Gemfile.lock",
            "php/composer.lock",
        )

        profile = detect_project_profile(snapshot)

        self.assertEqual(
            set(profile.languages),
            {"Python", "JavaScript", "TypeScript", "Rust", "Go", "Kotlin", "Ruby", "PHP"},
        )
        self.assertEqual(
            set(profile.manifests),
            {
                "uv.lock",
                "requirements-dev.txt",
                "pnpm-lock.yaml",
                "bun.lock",
                "deno.json",
                "cargo.lock",
                "go.sum",
                "settings.gradle.kts",
                "gemfile.lock",
                "composer.lock",
            },
        )

    def test_detects_additional_compiled_and_scripting_languages(self) -> None:
        snapshot = self.make_snapshot(
            "scripts/deploy.sh",
            "scripts/profile.ps1",
            "database/schema.sql",
            "analytics/report.R",
            "engine/main.scala",
            "embedded/controller.lua",
            "functional/Main.hs",
            "mobile/App.kt",
            "contracts/Token.sol",
            "infra/main.tf",
            "api/schema.graphql",
            "systems/worker.erl",
            "compiler/parser.ml",
            "native/bridge.mm",
            "web/app.clj",
        )

        profile = detect_project_profile(snapshot)

        self.assertEqual(
            set(profile.languages),
            {
                "Shell",
                "PowerShell",
                "SQL",
                "R",
                "Scala",
                "Lua",
                "Haskell",
                "Kotlin",
                "Solidity",
                "Terraform",
                "GraphQL",
                "Erlang",
                "OCaml",
                "Objective-C++",
                "Clojure",
            },
        )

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

    @unittest.skipUnless(shutil.which("git"), "Git is required for CLI integration tests")
    def test_json_cli_includes_project_profile(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(
                ["git", "-C", str(root), "init", "--quiet"],
                check=True,
                capture_output=True,
                timeout=10,
            )
            (root / "package.json").write_text("{}", encoding="utf-8")
            source_dir = root / "src"
            source_dir.mkdir()
            (source_dir / "app.ts").write_text("export {}\n", encoding="utf-8")

            output = StringIO()
            with redirect_stdout(output):
                exit_code = main([str(root), "--json"])

        self.assertEqual(exit_code, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(set(payload["profile"]["languages"]), {"JavaScript", "TypeScript"})
        self.assertEqual(payload["profile"]["manifests"], ["package.json"])


if __name__ == "__main__":
    unittest.main()
