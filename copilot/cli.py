"""Command-line interface for Copilot."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from copilot import __version__
from copilot.changes import inspect_changed_files
from copilot.commit_details import inspect_commit_details
from copilot.conflicts import inspect_conflicts
from copilot.diff_summary import inspect_diff_summary
from copilot.edits import EditProposalError, load_edit_proposal, preview_edit_proposal
from copilot.history import inspect_recent_commits
from copilot.ignore_rules import inspect_ignore_rules
from copilot.inspector import RepositoryInspectionError, inspect_repository
from copilot.plan import TaskPlanValidationError, load_task_plan
from copilot.plan_builder import build_task_plan_draft
from copilot.profile import detect_project_profile
from copilot.relevance import rank_relevant_files
from copilot.refs import inspect_refs
from copilot.repository_context import inspect_repository_context
from copilot.status import inspect_working_tree
from copilot.submodules import inspect_submodules
from copilot.worktrees import inspect_worktrees


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="copilot",
        description="Inspect a Git repository without changing its working tree.",
    )
    parser.add_argument(
        "path", nargs="?", default=".",
        help="repository directory or a directory inside it (default: current directory)",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="print the inventory as JSON")
    parser.add_argument("--profile", action="store_true", help="infer languages and manifests from file paths")
    parser.add_argument("--status", action="store_true", help="include staged, unstaged, untracked, and conflicted path counts")
    parser.add_argument("--diff-stat", action="store_true", help="show staged and unstaged diff statistics")
    parser.add_argument("--context", action="store_true", help="show branch, HEAD, and upstream divergence")
    parser.add_argument("--validate-plan", metavar="FILE", help="validate a versioned JSON task-plan document")
    parser.add_argument("--draft-plan", metavar="TASK", help="draft a reviewable plan from a task description and repository paths")
    parser.add_argument("--preview-edit", metavar="FILE", help="preview a versioned edit proposal without modifying files")
    parser.add_argument("--relevant-files", metavar="TASK", help="rank repository paths against a task description")
    parser.add_argument("--relevant-limit", type=int, default=20, metavar="N", help="maximum relevant paths or plan candidates (1–100)")
    parser.add_argument("--changed-files", metavar="BASE", help="list committed changes from BASE to current HEAD")
    parser.add_argument("--commit-details", metavar="REV", help="inspect a commit object by revision, tag, or SHA")
    parser.add_argument("--conflicts", action="store_true", help="list unmerged paths and their index stages")
    parser.add_argument("--conflict-limit", type=int, default=100, metavar="N", help="maximum unmerged paths to report (1–500)")
    parser.add_argument("--worktrees", action="store_true", help="list registered primary, linked, and detached worktrees")
    parser.add_argument("--worktree-limit", type=int, default=100, metavar="N", help="maximum worktrees to report (1–500)")
    parser.add_argument("--refs", action="store_true", help="list local branches, remote branches, and tags")
    parser.add_argument("--refs-limit", type=int, default=100, metavar="N", help="maximum references to report (1–500)")
    parser.add_argument("--submodules", action="store_true", help="list indexed Git submodule entries without initializing them")
    parser.add_argument("--submodule-limit", type=int, default=100, metavar="N", help="maximum submodule entries to report (1–500)")
    parser.add_argument("--explain-ignore", nargs="+", metavar="PATH", help="explain Git ignore decisions for repository-relative paths")
    parser.add_argument(
        "--check", action="store_true",
        help="return exit code 1 when the working tree is not clean (CI-friendly)",
    )
    parser.add_argument(
        "--history", nargs="?", const=5, default=None, type=int, metavar="N",
        help="include the N most recent commits (default: 5; maximum: 100)",
    )
    parser.add_argument("--max-files", type=int, default=None, metavar="N", help="limit the number of file paths printed (1–10000)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.preview_edit is not None:
        incompatible_options = (
            args.validate_plan is not None
            or args.draft_plan is not None
            or args.profile
            or args.status
            or args.diff_stat
            or args.context
            or args.relevant_files is not None
            or args.relevant_limit != 20
            or args.changed_files is not None
            or args.check
            or args.history is not None
            or args.max_files is not None
            or args.refs
            or args.refs_limit != 100
            or args.submodules
            or args.submodule_limit != 100
            or args.explain_ignore is not None
            or args.commit_details is not None
            or args.conflicts
            or args.conflict_limit != 100
            or args.worktrees
            or args.worktree_limit != 100
        )
        if incompatible_options:
            print(
                "copilot: error: --preview-edit cannot be combined with other inspection options.",
                file=sys.stderr,
            )
            return 2
        try:
            snapshot = inspect_repository(args.path)
            proposal = load_edit_proposal(args.preview_edit)
            previews = preview_edit_proposal(snapshot.root, proposal)
        except (EditProposalError, RepositoryInspectionError) as exc:
            print(f"copilot: edit preview failed: {exc}", file=sys.stderr)
            return 2

        if args.as_json:
            print(
                json.dumps(
                    {
                        "description": proposal.description,
                        "has_changes": any(preview.has_changes for preview in previews),
                        "previews": [
                            {
                                "path": preview.path,
                                "expected_sha256": preview.expected_sha256,
                                "actual_sha256": preview.actual_sha256,
                                "diff": preview.diff,
                            }
                            for preview in previews
                        ],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            print(f"Edit proposal: {proposal.description}")
            for preview in previews:
                if preview.diff:
                    print(preview.diff, end="" if preview.diff.endswith("\n") else "\n")
                else:
                    print(f"No content changes: {preview.path}")
            print("Preview only. No repository files were modified.")
        return 0

    if args.validate_plan is not None:
        incompatible_options = (
            args.draft_plan is not None
            or args.profile
            or args.status
            or args.diff_stat
            or args.context
            or args.relevant_files is not None
            or args.relevant_limit != 20
            or args.changed_files is not None
            or args.check
            or args.history is not None
            or args.max_files is not None
            or args.refs
            or args.refs_limit != 100
            or args.submodules
            or args.submodule_limit != 100
            or args.explain_ignore is not None
            or args.commit_details is not None
            or args.conflicts
            or args.conflict_limit != 100
            or args.worktrees
            or args.worktree_limit != 100
            or args.path != "."
        )
        if incompatible_options:
            print(
                "copilot: error: --validate-plan cannot be combined with repository inspection options.",
                file=sys.stderr,
            )
            return 2
        try:
            plan = load_task_plan(args.validate_plan)
        except TaskPlanValidationError as exc:
            print(f"copilot: invalid task plan: {exc}", file=sys.stderr)
            return 2
        if args.as_json:
            print(json.dumps({"valid": True, "plan": plan.to_dict()}, ensure_ascii=False, indent=2))
        else:
            print("Task plan: valid")
            print(f"Schema version: {plan.schema_version}")
            print(f"Task: {plan.task}")
            print(f"Steps: {len(plan.steps)}")
            for index, step in enumerate(plan.steps, start=1):
                print(f"  {index}. {step.title} [{step.id}]")
        return 0

    if args.draft_plan is not None:
        incompatible_options = (
            args.validate_plan is not None
            or args.preview_edit is not None
            or args.profile
            or args.status
            or args.diff_stat
            or args.context
            or args.relevant_files is not None
            or args.changed_files is not None
            or args.check
            or args.history is not None
            or args.max_files is not None
            or args.refs
            or args.refs_limit != 100
            or args.submodules
            or args.submodule_limit != 100
            or args.explain_ignore is not None
            or args.commit_details is not None
            or args.conflicts
            or args.conflict_limit != 100
            or args.worktrees
            or args.worktree_limit != 100
        )
        if incompatible_options:
            print(
                "copilot: error: --draft-plan cannot be combined with other inspection options.",
                file=sys.stderr,
            )
            return 2
        try:
            snapshot = inspect_repository(args.path)
            draft = build_task_plan_draft(
                args.draft_plan,
                snapshot.files,
                candidate_limit=args.relevant_limit,
            )
        except (RepositoryInspectionError, ValueError) as exc:
            print(f"copilot: error: {exc}", file=sys.stderr)
            return 2

        if args.as_json:
            print(
                json.dumps(
                    {
                        "plan": draft.plan.to_dict(),
                        "candidates": [
                            {
                                "path": match.path,
                                "score": match.score,
                                "matched_terms": list(match.matched_terms),
                            }
                            for match in draft.candidates
                        ],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            print("Task plan draft")
            print(f"Task: {draft.plan.task}")
            print("Assumptions:")
            for assumption in draft.plan.assumptions:
                print(f"  - {assumption}")
            print("Steps:")
            for index, step in enumerate(draft.plan.steps, start=1):
                print(f"  {index}. {step.title} [{step.id}]")
                print(f"     {step.description}")
                if step.files:
                    print(f"     Candidate files: {', '.join(step.files)}")
                for check in step.validation:
                    print(f"     Review: {check}")
        return 0

    try:
        if args.max_files is not None and not 1 <= args.max_files <= 10000:
            raise ValueError("File output limit must be an integer between 1 and 10000.")
        if not args.refs and args.refs_limit != 100:
            raise ValueError("--refs-limit requires --refs.")
        if not args.submodules and args.submodule_limit != 100:
            raise ValueError("--submodule-limit requires --submodules.")
        if not args.conflicts and args.conflict_limit != 100:
            raise ValueError("--conflict-limit requires --conflicts.")
        if not args.worktrees and args.worktree_limit != 100:
            raise ValueError("--worktree-limit requires --worktrees.")

        snapshot = inspect_repository(args.path)
        profile = detect_project_profile(snapshot) if args.profile or args.as_json else None
        working_tree = (
            inspect_working_tree(snapshot.root)
            if args.status or args.check or args.as_json
            else None
        )
        diff_summary = (
            inspect_diff_summary(snapshot.root)
            if args.diff_stat or args.as_json
            else None
        )
        repository_context = (
            inspect_repository_context(snapshot.root)
            if args.context or args.as_json
            else None
        )
        relevant_files = (
            rank_relevant_files(args.relevant_files, snapshot.files, limit=args.relevant_limit)
            if args.relevant_files is not None
            else None
        )
        change_set = (
            inspect_changed_files(snapshot.root, args.changed_files)
            if args.changed_files is not None
            else None
        )
        commit_details = (
            inspect_commit_details(snapshot.root, args.commit_details)
            if args.commit_details is not None
            else None
        )
        conflict_inventory = (
            inspect_conflicts(snapshot.root, limit=args.conflict_limit)
            if args.conflicts
            else None
        )
        worktree_inventory = (
            inspect_worktrees(snapshot.root, limit=args.worktree_limit)
            if args.worktrees
            else None
        )
        refs_inventory = (
            inspect_refs(snapshot.root, limit=args.refs_limit)
            if args.refs
            else None
        )
        submodule_inventory = (
            inspect_submodules(snapshot.root, limit=args.submodule_limit)
            if args.submodules
            else None
        )
        ignore_checks = (
            inspect_ignore_rules(snapshot.root, args.explain_ignore)
            if args.explain_ignore is not None
            else None
        )
        history = (
            inspect_recent_commits(snapshot.root, limit=args.history if args.history is not None else 5)
            if args.history is not None or args.as_json
            else None
        )
    except (RepositoryInspectionError, ValueError) as exc:
        print(f"copilot: error: {exc}", file=sys.stderr)
        return 2

    displayed_files = snapshot.files[: args.max_files] if args.max_files is not None else snapshot.files
    files_truncated = len(displayed_files) < snapshot.total_count

    if args.as_json:
        payload = {
            "schema_version": 1,
            "root": str(snapshot.root),
            "tracked_count": snapshot.tracked_count,
            "untracked_count": snapshot.untracked_count,
            "total_count": snapshot.total_count,
            "displayed_count": len(displayed_files),
            "files_truncated": files_truncated,
            "files": list(displayed_files),
        }
        if profile is not None:
            payload["profile"] = {
                "languages": list(profile.languages),
                "manifests": list(profile.manifests),
                "test_tools": list(profile.test_tools),
                "ci_systems": list(profile.ci_systems),
            }
        if working_tree is not None:
            payload["working_tree"] = {
                "is_clean": working_tree.is_clean,
                "staged_count": working_tree.staged_count,
                "unstaged_count": working_tree.unstaged_count,
                "untracked_count": working_tree.untracked_count,
                "conflicted_count": working_tree.conflicted_count,
                "entries": [
                    {"status": entry.status, "path": entry.path, "original_path": entry.original_path}
                    for entry in working_tree.entries
                ],
            }
        if diff_summary is not None:
            payload["diff_summary"] = {
                "is_empty": diff_summary.is_empty,
                "staged": diff_summary.staged,
                "unstaged": diff_summary.unstaged,
            }
        if repository_context is not None:
            payload["repository_context"] = {
                "branch": repository_context.branch,
                "head_sha": repository_context.head_sha,
                "is_detached": repository_context.is_detached,
                "upstream": repository_context.upstream,
                "ahead_count": repository_context.ahead_count,
                "behind_count": repository_context.behind_count,
                "is_shallow": repository_context.is_shallow,
                "object_format": repository_context.object_format,
                "git_dir": repository_context.git_dir,
                "common_git_dir": repository_context.common_git_dir,
                "is_linked_worktree": repository_context.is_linked_worktree,
                "sparse_checkout_enabled": repository_context.sparse_checkout_enabled,
                "sparse_index_enabled": repository_context.sparse_index_enabled,
                "partial_clone_enabled": repository_context.partial_clone_enabled,
                "partial_clone_remote": repository_context.partial_clone_remote,
                "partial_clone_filter": repository_context.partial_clone_filter,
            }
        if relevant_files is not None:
            payload["relevant_files"] = [
                {
                    "path": match.path,
                    "score": match.score,
                    "matched_terms": list(match.matched_terms),
                }
                for match in relevant_files
            ]
        if refs_inventory is not None:
            payload["refs"] = {
                "total_count": refs_inventory.total_count,
                "displayed_count": len(refs_inventory.refs),
                "truncated": refs_inventory.truncated,
                "items": [
                    {
                        "full_name": ref.full_name,
                        "short_name": ref.short_name,
                        "kind": ref.kind,
                        "object_sha": ref.object_sha,
                        "object_type": ref.object_type,
                        "upstream": ref.upstream,
                        "ahead_count": ref.ahead_count,
                        "behind_count": ref.behind_count,
                        "is_current": ref.is_current,
                    }
                    for ref in refs_inventory.refs
                ],
            }
        if submodule_inventory is not None:
            payload["submodules"] = {
                "total_count": submodule_inventory.total_count,
                "displayed_count": len(submodule_inventory.submodules),
                "truncated": submodule_inventory.truncated,
                "items": [
                    {"path": item.path, "commit_sha": item.commit_sha, "stage": item.stage}
                    for item in submodule_inventory.submodules
                ],
            }
        if ignore_checks is not None:
            payload["ignore_checks"] = [
                {
                    "path": check.path,
                    "ignored": check.ignored,
                    "source": check.source,
                    "line_number": check.line_number,
                    "pattern": check.pattern,
                }
                for check in ignore_checks
            ]
        if worktree_inventory is not None:
            payload["worktrees"] = {
                "total_count": worktree_inventory.total_count,
                "displayed_count": len(worktree_inventory.worktrees),
                "truncated": worktree_inventory.truncated,
                "items": [
                    {
                        "path": worktree.path,
                        "head_sha": worktree.head_sha,
                        "branch": worktree.branch,
                        "is_current": worktree.is_current,
                        "is_detached": worktree.is_detached,
                        "is_bare": worktree.is_bare,
                        "is_locked": worktree.is_locked,
                        "lock_reason": worktree.lock_reason,
                        "is_prunable": worktree.is_prunable,
                        "prune_reason": worktree.prune_reason,
                    }
                    for worktree in worktree_inventory.worktrees
                ],
            }
        if conflict_inventory is not None:
            payload["conflicts"] = {
                "total_count": conflict_inventory.total_count,
                "displayed_count": len(conflict_inventory.conflicts),
                "truncated": conflict_inventory.truncated,
                "items": [
                    {
                        "path": conflict.path,
                        "stages": [
                            {
                                "stage": stage.stage,
                                "mode": stage.mode,
                                "object_sha": stage.object_sha,
                            }
                            for stage in conflict.stages
                        ],
                    }
                    for conflict in conflict_inventory.conflicts
                ],
            }
        if commit_details is not None:
            payload["commit_details"] = {
                "sha": commit_details.sha,
                "tree_sha": commit_details.tree_sha,
                "parents": list(commit_details.parents),
                "author": {
                    "name": commit_details.author.name,
                    "email": commit_details.author.email,
                    "timestamp": commit_details.author.timestamp,
                    "timezone": commit_details.author.timezone,
                },
                "committer": {
                    "name": commit_details.committer.name,
                    "email": commit_details.committer.email,
                    "timestamp": commit_details.committer.timestamp,
                    "timezone": commit_details.committer.timezone,
                },
                "subject": commit_details.subject,
                "body": commit_details.body,
                "signature_present": commit_details.signature_present,
                "is_merge_commit": commit_details.is_merge_commit,
            }
        if change_set is not None:
            payload["changed_files"] = {
                "base_ref": change_set.base_ref,
                "base_sha": change_set.base_sha,
                "head_sha": change_set.head_sha,
                "files": [
                    {
                        "status": item.status,
                        "path": item.path,
                        "previous_path": item.previous_path,
                    }
                    for item in change_set.files
                ],
            }
        if args.check:
            payload["check_passed"] = working_tree.is_clean
        if history is not None:
            payload["recent_commits"] = [
                {"sha": commit.sha, "author": commit.author, "authored_at": commit.authored_at, "subject": commit.subject}
                for commit in history
            ]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1 if args.check and not working_tree.is_clean else 0

    print(f"Repository: {snapshot.root}")
    print(f"Tracked files: {snapshot.tracked_count}")
    print(f"Non-ignored untracked files: {snapshot.untracked_count}")
    print(f"Total visible paths: {snapshot.total_count}")
    if profile is not None:
        languages = ", ".join(profile.languages) if profile.languages else "Not detected"
        manifests = ", ".join(profile.manifests) if profile.manifests else "None detected"
        test_tools = ", ".join(profile.test_tools) if profile.test_tools else "Not detected"
        ci_systems = ", ".join(profile.ci_systems) if profile.ci_systems else "Not detected"
        print(f"Languages: {languages}")
        print(f"Manifests: {manifests}")
        print(f"Test tools: {test_tools}")
        print(f"CI systems: {ci_systems}")
    if repository_context is not None:
        print(f"Branch: {repository_context.branch or 'detached HEAD'}")
        print(f"HEAD: {repository_context.head_sha or 'No commits yet'}")
        print(f"Shallow repository: {'yes' if repository_context.is_shallow else 'no'}")
        print(f"Git object format: {repository_context.object_format}")
        print(f"Linked worktree: {'yes' if repository_context.is_linked_worktree else 'no'}")
        print(f"Git directory: {repository_context.git_dir}")
        print(f"Common Git directory: {repository_context.common_git_dir}")
        print(f"Sparse checkout: {'enabled' if repository_context.sparse_checkout_enabled else 'disabled'}")
        print(f"Sparse index: {'enabled' if repository_context.sparse_index_enabled else 'disabled'}")
        print(f"Partial clone: {'enabled' if repository_context.partial_clone_enabled else 'disabled'}")
        if repository_context.partial_clone_enabled:
            print(f"Partial clone remote: {repository_context.partial_clone_remote}")
            print(f"Partial clone filter: {repository_context.partial_clone_filter or 'unspecified'}")
        if repository_context.upstream is not None:
            print(f"Upstream: {repository_context.upstream}")
            print(
                f"Divergence: {repository_context.ahead_count} ahead, "
                f"{repository_context.behind_count} behind"
            )
        else:
            print("Upstream: not configured")
    if working_tree is not None:
        print(f"Working tree clean: {'yes' if working_tree.is_clean else 'no'}")
        print(
            "Changes: "
            f"{working_tree.staged_count} staged, "
            f"{working_tree.unstaged_count} unstaged, "
            f"{working_tree.untracked_count} untracked, "
            f"{working_tree.conflicted_count} conflicted"
        )
        for entry in working_tree.entries:
            if entry.original_path is not None:
                print(f"  [{entry.status}] {entry.original_path} -> {entry.path}")
            else:
                print(f"  [{entry.status}] {entry.path}")
    if diff_summary is not None:
        print("\nDiff statistics:")
        print("Staged:")
        print(diff_summary.staged or "  No staged content changes.")
        print("Unstaged:")
        print(diff_summary.unstaged or "  No unstaged content changes.")
    if relevant_files is not None:
        print("\nRelevant files:")
        if relevant_files:
            for match in relevant_files:
                terms = ", ".join(match.matched_terms)
                print(f"  {match.path} (score {match.score}; matched: {terms})")
        else:
            print("  No matching repository paths found.")
    if refs_inventory is not None:
        print(f"\nGit references: {len(refs_inventory.refs)} of {refs_inventory.total_count}")
        for ref in refs_inventory.refs:
            current_marker = " (current)" if ref.is_current else ""
            tracking = ""
            if ref.upstream is not None:
                tracking = f" -> {ref.upstream} (ahead {ref.ahead_count}, behind {ref.behind_count})"
            print(f"  {ref.kind} {ref.short_name} [{ref.object_type}]{current_marker}{tracking}")
        if refs_inventory.truncated:
            print(f"  ... {refs_inventory.total_count - len(refs_inventory.refs)} references omitted")
    if submodule_inventory is not None:
        print(f"\nGit submodules: {len(submodule_inventory.submodules)} of {submodule_inventory.total_count}")
        for item in submodule_inventory.submodules:
            print(f"  {item.path} -> {item.commit_sha} (index stage {item.stage})")
        if submodule_inventory.truncated:
            print(f"  ... {submodule_inventory.total_count - len(submodule_inventory.submodules)} submodules omitted")
    if ignore_checks is not None:
        print("\nGit ignore decisions:")
        for check in ignore_checks:
            print(f"  {check.path} — Ignored: {'yes' if check.ignored else 'no'}")
            if check.source is not None and check.line_number is not None:
                print(f"    Rule: {check.source}:{check.line_number} ({check.pattern})")
    if worktree_inventory is not None:
        print(f"\nGit worktrees: {len(worktree_inventory.worktrees)} of {worktree_inventory.total_count}")
        for worktree in worktree_inventory.worktrees:
            state = "current" if worktree.is_current else "registered"
            if worktree.is_detached:
                state += ", detached"
            if worktree.is_bare:
                state += ", bare"
            if worktree.is_locked:
                state += f", locked: {worktree.lock_reason or 'no reason supplied'}"
            if worktree.is_prunable:
                state += f", prunable: {worktree.prune_reason or 'reason unavailable'}"
            print(f"  {worktree.path} [{state}]")
            if worktree.branch is not None:
                print(f"    Branch: {worktree.branch}")
            if worktree.head_sha is not None:
                print(f"    HEAD: {worktree.head_sha}")
        if worktree_inventory.truncated:
            print(f"  ... {worktree_inventory.total_count - len(worktree_inventory.worktrees)} worktrees omitted")
    if conflict_inventory is not None:
        print(f"\nUnmerged paths: {len(conflict_inventory.conflicts)} of {conflict_inventory.total_count}")
        stage_names = {1: "base", 2: "ours", 3: "theirs"}
        for conflict in conflict_inventory.conflicts:
            print(f"  {conflict.path}")
            for stage in conflict.stages:
                print(f"    stage {stage.stage} ({stage_names[stage.stage]}): {stage.object_sha}")
        if conflict_inventory.truncated:
            print(f"  ... {conflict_inventory.total_count - len(conflict_inventory.conflicts)} conflicts omitted")
    if commit_details is not None:
        print("\nCommit details:")
        print(f"  SHA: {commit_details.sha}")
        print(f"  Tree: {commit_details.tree_sha}")
        print(f"  Parents: {', '.join(commit_details.parents) if commit_details.parents else 'none'}")
        print(f"  Merge commit: {'yes' if commit_details.is_merge_commit else 'no'}")
        print(f"  Author: {commit_details.author.name} <{commit_details.author.email}>")
        print(f"  Committer: {commit_details.committer.name} <{commit_details.committer.email}>")
        print(f"  Signature present: {'yes' if commit_details.signature_present else 'no'}")
        print(f"  Subject: {commit_details.subject}")
        if commit_details.body:
            print(f"  Body: {commit_details.body}")
    if change_set is not None:
        print(f"\nCommitted changes from {change_set.base_ref}:")
        if change_set.files:
            for item in change_set.files:
                if item.previous_path is not None:
                    print(f"  {item.status} {item.previous_path} -> {item.path}")
                else:
                    print(f"  {item.status} {item.path}")
        else:
            print("  No committed changes.")
    if args.check:
        print(f"Clean-tree check: {'passed' if working_tree.is_clean else 'failed'}")
    if history is not None:
        print("\nRecent commits:")
        for commit in history:
            print(f"  {commit.sha[:8]}  {commit.authored_at}  {commit.subject}")
    if displayed_files:
        print("\nFiles:")
        for file_path in displayed_files:
            print(f"  {file_path}")
        if files_truncated:
            print(f"  ... {snapshot.total_count - len(displayed_files)} more paths omitted")
    else:
        print("\nNo tracked or non-ignored untracked files found.")
    return 1 if args.check and not working_tree.is_clean else 0


if __name__ == "__main__":
    raise SystemExit(main())
