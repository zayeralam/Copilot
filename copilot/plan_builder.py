"""Deterministic task-plan drafting from repository path inventory."""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Iterable

from copilot.plan import TaskPlan, TaskPlanStep
from copilot.relevance import RelevanceMatch, rank_relevant_files


@dataclass(frozen=True, slots=True)
class TaskPlanDraft:
    """A plan scaffold and the path-ranking evidence used to prepare it."""

    plan: TaskPlan
    candidates: tuple[RelevanceMatch, ...]


def build_task_plan_draft(
    task: str,
    repository_paths: Iterable[str],
    *,
    candidate_limit: int = 20,
) -> TaskPlanDraft:
    """Create a reviewable plan scaffold using deterministic path matching only.

    This builder does not read source files, infer implementation details, or
    execute validation commands. Its steps and assumptions are intentionally
    generic and must be reviewed before any implementation work begins.
    """
    candidates = rank_relevant_files(task, repository_paths, limit=candidate_limit)
    candidate_paths = tuple(match.path for match in candidates)

    assumptions = [
        "Candidate files were ranked from repository path names only; inspect their contents before relying on them.",
        "This is a deterministic plan scaffold, not an implementation generated from source-code analysis.",
        "No repository files were modified and no validation commands were executed.",
    ]
    if not candidate_paths:
        assumptions.append("No repository paths matched the task terms; identify relevant files manually.")

    steps = (
        TaskPlanStep(
            id="inspect-candidates",
            title="Inspect candidate files",
            description=(
                "Review the candidate paths, read the relevant source and tests, "
                "and confirm which files actually relate to the requested task."
            ),
            files=candidate_paths,
            validation=("Confirm the selected files are relevant after inspecting their contents.",),
        ),
        TaskPlanStep(
            id="design-focused-change",
            title="Define a focused implementation",
            description=(
                "Choose the smallest change that satisfies the task, record assumptions, "
                "and identify the tests that should protect the behavior."
            ),
            files=candidate_paths,
            validation=("Review the proposed change and its expected behavior before editing.",),
        ),
        TaskPlanStep(
            id="verify-and-review",
            title="Verify and review the result",
            description=(
                "Select project-specific checks from repository documentation and configuration, "
                "run them after approval, and inspect the final diff."
            ),
            files=(),
            validation=(
                "Select validation commands from the repository's own documentation and configuration.",
                "Record test results and review the complete diff before accepting the change.",
            ),
        ),
    )

    return TaskPlanDraft(
        plan=TaskPlan(
            schema_version=1,
            task=task,
            assumptions=tuple(assumptions),
            steps=steps,
        ),
        candidates=candidates,
    )
