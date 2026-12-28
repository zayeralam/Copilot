"""Command-line interface for Copilot."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from copilot import __version__
from copilot.inspector import RepositoryInspectionError, inspect_repository
from copilot.profile import detect_project_profile


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="copilot",
        description="Inspect a Git repository without changing its working tree.",
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="repository directory or a directory inside it (default: current directory)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="print the inventory as JSON",
    )
    parser.add_argument(
        "--profile",
        action="store_true",
        help="infer languages and manifests from file paths",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        snapshot = inspect_repository(args.path)
    except RepositoryInspectionError as exc:
        print(f"copilot: error: {exc}", file=sys.stderr)
        return 2

    profile = detect_project_profile(snapshot) if args.profile or args.as_json else None

    if args.as_json:
        payload = {
            "root": str(snapshot.root),
            "tracked_count": snapshot.tracked_count,
            "untracked_count": snapshot.untracked_count,
            "total_count": snapshot.total_count,
            "files": list(snapshot.files),
        }
        if profile is not None:
            payload["profile"] = {
                "languages": list(profile.languages),
                "manifests": list(profile.manifests),
            }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"Repository: {snapshot.root}")
    print(f"Tracked files: {snapshot.tracked_count}")
    print(f"Non-ignored untracked files: {snapshot.untracked_count}")
    print(f"Total visible paths: {snapshot.total_count}")
    if profile is not None:
        languages = ", ".join(profile.languages) if profile.languages else "Not detected"
        manifests = ", ".join(profile.manifests) if profile.manifests else "None detected"
        print(f"Languages: {languages}")
        print(f"Manifests: {manifests}")
    if snapshot.files:
        print("\nFiles:")
        for file_path in snapshot.files:
            print(f"  {file_path}")
    else:
        print("\nNo tracked or non-ignored untracked files found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
