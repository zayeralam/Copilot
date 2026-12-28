# Architecture

## Status

The initial Python package implements a read-only Git path inventory, a command-line interface, and path-based project profiling. The remaining components below describe the proposed architecture; they are not claims of existing functionality.

## Design goals

1. Keep repository inspection read-only by default.
2. Separate planning from file mutation.
3. Make every proposed change traceable to a user request.
4. Prefer deterministic local operations for filesystem and Git tasks.
5. Make external model providers optional rather than mandatory for core repository operations.

## Implemented components

### Command interface

The Python CLI accepts a repository path and prints a human-readable or JSON inventory. It can optionally display the inferred project profile and returns a non-zero exit code with a concise error when the path cannot be inspected.

### Repository inspector

The inspector uses Git's read-only commands to discover the repository root and list tracked plus non-ignored untracked paths. It does not read file contents or alter the working tree. Git commands are invoked with argument arrays rather than through a shell and have execution timeouts.

### Project profiler

The profiler infers likely languages and common project manifests from file names and extensions in the repository inventory. It does not open manifest files, parse source code, execute build tools, or make network requests. Results are heuristics, not a guarantee that every detected language is actively used.

## Proposed component boundaries

### Context builder

The context builder will convert inspection results into compact, task-specific input. It should record file paths and content fingerprints so later stages can detect stale context.

### Planner

The planner will produce structured steps. Each step should identify its purpose, expected files, validation approach, and assumptions. A plan must be reviewable before edits begin.

### Change engine

The change engine will apply only approved edits. It should reject stale file fingerprints, preserve unrelated modifications, and write through temporary files where practical.

### Verification runner

The runner will execute explicitly configured checks with timeouts and capture exit codes and output. It must report skipped checks separately from passing checks.

### Git safety layer

The Git layer will classify operations by risk. Read-only commands may run during inspection. Operations that rewrite history, discard changes, or move shared refs require explicit approval and a recovery point.

## Intended data flow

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
- Do not send repository contents to a remote provider without explicit provider configuration and clear disclosure.
- Keep provider adapters behind a narrow interface.
- Keep core repository operations testable without network access.
