"""Validation for versioned, reviewable task-plan documents."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any


class TaskPlanValidationError(ValueError):
    """Raised when a task-plan document is invalid or cannot be read."""


@dataclass(frozen=True, slots=True)
class TaskPlanStep:
    """One ordered, reviewable task-plan step."""

    id: str
    title: str
    description: str
    files: tuple[str, ...]
    validation: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TaskPlan:
    """A validated task plan using schema version 1."""

    schema_version: int
    task: str
    assumptions: tuple[str, ...]
    steps: tuple[TaskPlanStep, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation of the validated plan."""
        return {
            "schema_version": self.schema_version,
            "task": self.task,
            "assumptions": list(self.assumptions),
            "steps": [
                {
                    "id": step.id,
                    "title": step.title,
                    "description": step.description,
                    "files": list(step.files),
                    "validation": list(step.validation),
                }
                for step in self.steps
            ],
        }


_STEP_ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
_TOP_LEVEL_KEYS = {"schema_version", "task", "assumptions", "steps"}
_STEP_KEYS = {"id", "title", "description", "files", "validation"}


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise TaskPlanValidationError(f"Duplicate JSON object key: {key}")
        result[key] = value
    return result


def _require_string(value: Any, field: str, *, max_length: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TaskPlanValidationError(f"{field} must be a non-empty string.")
    if len(value) > max_length:
        raise TaskPlanValidationError(f"{field} must not exceed {max_length} characters.")
    if "\x00" in value:
        raise TaskPlanValidationError(f"{field} must not contain a NUL character.")
    return value


def _require_string_list(
    value: Any,
    field: str,
    *,
    minimum: int,
    maximum: int,
    item_max_length: int,
) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise TaskPlanValidationError(f"{field} must be an array.")
    if not minimum <= len(value) <= maximum:
        raise TaskPlanValidationError(
            f"{field} must contain between {minimum} and {maximum} items."
        )
    return tuple(
        _require_string(item, f"{field}[{index}]", max_length=item_max_length)
        for index, item in enumerate(value)
    )


def _validate_repository_path(value: Any, field: str) -> str:
    path = _require_string(value, field, max_length=1024)
    posix_path = PurePosixPath(path)
    windows_path = PureWindowsPath(path)
    normalized_parts = path.replace("\\", "/").split("/")
    if (
        posix_path.is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or any(part == ".." for part in normalized_parts)
    ):
        raise TaskPlanValidationError(f"{field} must be a repository-relative path without parent traversal.")
    return path


def validate_task_plan(payload: Any) -> TaskPlan:
    """Validate a decoded JSON value and return an immutable task plan."""
    if not isinstance(payload, dict):
        raise TaskPlanValidationError("Task plan root must be a JSON object.")

    unknown_top_level = set(payload) - _TOP_LEVEL_KEYS
    missing_top_level = _TOP_LEVEL_KEYS - set(payload)
    if unknown_top_level:
        raise TaskPlanValidationError(
            f"Unknown task plan fields: {', '.join(sorted(unknown_top_level))}."
        )
    if missing_top_level:
        raise TaskPlanValidationError(
            f"Missing task plan fields: {', '.join(sorted(missing_top_level))}."
        )

    schema_version = payload["schema_version"]
    if type(schema_version) is not int or schema_version != 1:
        raise TaskPlanValidationError("schema_version must be the integer 1.")

    task = _require_string(payload["task"], "task", max_length=4000)
    assumptions = _require_string_list(
        payload["assumptions"],
        "assumptions",
        minimum=0,
        maximum=50,
        item_max_length=2000,
    )

    raw_steps = payload["steps"]
    if not isinstance(raw_steps, list) or not 1 <= len(raw_steps) <= 100:
        raise TaskPlanValidationError("steps must be an array containing between 1 and 100 items.")

    steps: list[TaskPlanStep] = []
    seen_ids: set[str] = set()
    for index, raw_step in enumerate(raw_steps):
        field = f"steps[{index}]"
        if not isinstance(raw_step, dict):
            raise TaskPlanValidationError(f"{field} must be a JSON object.")
        unknown_step_fields = set(raw_step) - _STEP_KEYS
        missing_step_fields = _STEP_KEYS - set(raw_step)
        if unknown_step_fields:
            raise TaskPlanValidationError(
                f"{field} has unknown fields: {', '.join(sorted(unknown_step_fields))}."
            )
        if missing_step_fields:
            raise TaskPlanValidationError(
                f"{field} is missing fields: {', '.join(sorted(missing_step_fields))}."
            )

        step_id = _require_string(raw_step["id"], f"{field}.id", max_length=64)
        if not _STEP_ID_PATTERN.fullmatch(step_id):
            raise TaskPlanValidationError(
                f"{field}.id has an invalid step id; use lowercase letters, digits, dots, underscores, or hyphens."
            )
        if step_id in seen_ids:
            raise TaskPlanValidationError(f"Duplicate task-plan step id: {step_id}")
        seen_ids.add(step_id)

        title = _require_string(raw_step["title"], f"{field}.title", max_length=200)
        description = _require_string(
            raw_step["description"], f"{field}.description", max_length=4000
        )
        raw_files = raw_step["files"]
        if not isinstance(raw_files, list) or len(raw_files) > 100:
            raise TaskPlanValidationError(f"{field}.files must be an array with at most 100 items.")
        files = tuple(
            _validate_repository_path(path, f"{field}.files[{file_index}]")
            for file_index, path in enumerate(raw_files)
        )
        validation = _require_string_list(
            raw_step["validation"],
            f"{field}.validation",
            minimum=1,
            maximum=20,
            item_max_length=1000,
        )
        steps.append(
            TaskPlanStep(
                id=step_id,
                title=title,
                description=description,
                files=files,
                validation=validation,
            )
        )

    return TaskPlan(
        schema_version=schema_version,
        task=task,
        assumptions=assumptions,
        steps=tuple(steps),
    )


def load_task_plan(path: str | Path) -> TaskPlan:
    """Load and validate a UTF-8 JSON task plan, rejecting duplicate keys."""
    plan_path = Path(path).expanduser()
    try:
        if plan_path.stat().st_size > 1_048_576:
            raise TaskPlanValidationError("Task plan file must not exceed 1 MiB.")
        raw_text = plan_path.read_text(encoding="utf-8")
    except TaskPlanValidationError:
        raise
    except (OSError, UnicodeDecodeError) as exc:
        raise TaskPlanValidationError(f"Unable to read task plan file: {exc}") from exc

    try:
        payload = json.loads(raw_text, object_pairs_hook=_unique_object)
    except TaskPlanValidationError:
        raise
    except json.JSONDecodeError as exc:
        raise TaskPlanValidationError(
            f"Task plan is not valid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc

    return validate_task_plan(payload)
