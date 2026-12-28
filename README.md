# Copilot

A local-first developer copilot for understanding, planning, and safely improving software repositories.

Copilot is being built around a simple principle: repository changes should be understandable, reviewable, and under the developer's control. It helps developers move from an unfamiliar codebase to a clear, testable change without silently rewriting their work.

## Product direction

The project is being developed in stages:

- **Understand** — map a repository's structure and identify files relevant to a task.
- **Plan** — turn a request into a small, ordered implementation plan with explicit assumptions.
- **Change** — propose focused edits that preserve existing project conventions.
- **Verify** — run or recommend relevant checks and report exactly what was and was not verified.
- **Review** — explain diffs, risks, and follow-up work before changes are accepted.

## Current functionality

Copilot currently provides a read-only Git repository inventory, path-based project profile, branch/upstream context, working-tree status summary, staged/unstaged diff statistics, and recent commit history.

- Detects the Git repository root from the selected directory or a nested directory.
- Lists tracked files and non-ignored untracked files.
- Preserves unusual path characters, including tabs, newlines, Unicode, and literal backslashes on POSIX.
- Respects Git's standard ignore rules.
- Infers common languages from source extensions and common manifests, lockfiles, and tool configuration filenames.
- Recognizes compiled, scripting, data, infrastructure, and query languages through path extensions.
- Reports the current branch, full HEAD commit SHA, configured upstream, and ahead/behind counts.
- Handles detached-HEAD and unborn-branch states explicitly.
- Reports staged, unstaged, untracked, and conflicted path counts.
- Preserves both source and destination paths for Git rename/copy status records.
- Summarizes staged and unstaged textual changes separately using Git's diff-stat output.
- Shows recent commit subjects, authors, dates, and abbreviated SHAs.
- Can cap the number of paths emitted in a report.
- Supports human-readable and JSON output.
- Includes a schema version in JSON reports so automation can identify the report contract.
- Provides `--check` for CI pipelines; it exits with code `0` for a clean working tree and `1` when changes are present.
- Does not modify the working tree or Git refs.

This is a repository-understanding foundation, not yet an AI-powered coding assistant. Task planning, edit proposals, verification orchestration, and model-provider integrations remain on the roadmap.

## Requirements

- Python 3.11 or newer
- Git available on PATH

## Install

From the repository root:

```bash
python -m pip install .
```

## Usage

Inspect the current repository:

```bash
copilot
```

Include a language and manifest summary:

```bash
copilot --profile
```

Include working-tree status:

```bash
copilot --status
```

Show staged and unstaged change summaries:

```bash
copilot --diff-stat
```

Show branch, HEAD, and upstream divergence:

```bash
copilot --context
```

Show the five most recent commits, or choose a limit up to 100:

```bash
copilot --history
copilot --history 10
```

Limit emitted file paths to 200 while retaining the total count:

```bash
copilot --max-files 200
```

Fail a CI step when the working tree contains changes:

```bash
copilot --check
```

Combine the clean-tree check with machine-readable output:

```bash
copilot --check --json
```

Print the complete machine-readable report:

```bash
copilot --json
```

JSON reports currently use schema version `1`, exposed as the top-level `schema_version` integer. Consumers should check this value before relying on fields; incompatible report changes will require a schema-version increment. JSON reports include staged and unstaged diff-stat strings under `diff_summary`, and branch, HEAD, upstream, and divergence information under `repository_context`. Ahead/behind counts are null when no upstream is configured.

The module entry point is also available:

```bash
python -m copilot --json .
```

## Run tests

```bash
python -m unittest discover -s tests -v
```

## Safety and trust

- Never overwrite user work silently.
- Inspect the working tree before proposing Git operations.
- Treat destructive Git operations as opt-in and provide a recovery path first.
- Do not claim tests passed unless their results were observed.
- Keep generated changes small enough to review.
- Make uncertainty and missing context explicit.

## Engineering notes

- [Architecture](docs/architecture.md)
- [Roadmap](docs/roadmap.md)
- [Contributing](CONTRIBUTING.md)

## License

No license has been selected yet. Until one is added, all rights are reserved by the repository owner.
