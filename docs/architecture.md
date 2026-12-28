# Architecture

## Status

This document describes the intended architecture. It is a design baseline, not a claim that these components have been implemented.

## Design goals

1. Keep repository inspection read-only by default.
2. Separate planning from file mutation.
3. Make every proposed change traceable to a user request.
4. Prefer deterministic local operations for filesystem and Git tasks.
5. Make external model providers optional rather than mandatory for core repository operations.

## Proposed component boundaries

### Command interface

The command interface accepts a task, selects the repository root, and presents plans, diffs, and verification results. It should not contain Git or model-provider logic.

### Repository inspector

The inspector gathers bounded, relevant context:

- repository metadata and working-tree state;
- tracked file paths and project manifests;
- relevant source files and tests;
- recent history when it helps explain current conventions.

Inspection must respect ignore rules and avoid collecting secrets, build outputs, or unrelated large files.

### Context builder

The context builder converts inspection results into a compact, task-specific input. It records file paths and content fingerprints so later stages can detect stale context.

### Planner

The planner produces structured steps. Each step identifies its purpose, expected files, validation approach, and assumptions. A plan must be reviewable before edits begin.

### Change engine

The change engine applies only approved edits. It should reject stale file fingerprints, preserve unrelated modifications, and write through temporary files where practical.

### Verification runner

The runner executes explicitly configured checks with timeouts and captures exit codes and output. It reports skipped checks separately from passing checks.

### Git safety layer

The Git layer classifies operations by risk. Read-only commands may run during inspection. Operations that rewrite history, discard changes, or move shared refs require explicit approval and a recovery point.

## Data flow

1. Receive a developer task.
2. Inspect repository state without modifying it.
3. Build task-specific context.
4. Produce a plan and surface assumptions.
5. Wait for approval before applying edits.
6. Apply focused changes with stale-context checks.
7. Run relevant verification.
8. Present the diff, command results, and remaining risks.

## Initial implementation constraints

- Do not require API credentials for repository inspection.
- Do not execute arbitrary model-generated shell commands automatically.
- Do not send repository contents to a remote provider without an explicit provider configuration and clear disclosure.
- Keep provider adapters behind a narrow interface.
- Make the first implementation testable without network access.
