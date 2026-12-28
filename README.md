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

Copilot currently provides a read-only Git repository inventory, path-based project profile, branch/upstream context, working-tree status summary, staged/unstaged diff statistics, recent commit history, task-plan validation and drafting, deterministic task-to-path ranking, committed change reporting, and guarded edit previews.

- Detects the Git repository root from the selected directory or a nested directory.
- Lists tracked files and non-ignored untracked files.
- Preserves unusual path characters, including tabs, newlines, Unicode, and literal backslashes on POSIX.
- Respects Git's standard ignore rules.
- Infers common languages from source extensions and common manifests, lockfiles, and tool configuration filenames.
- Recognizes compiled, scripting, data, infrastructure, and query languages through path extensions.
- Detects common test runners and frameworks from configuration filenames, plus CI systems from workflow paths.
- Reports the current branch, full HEAD commit SHA, configured upstream, and ahead/behind counts.
- Reports whether the repository is shallow and whether Git uses SHA-1 or SHA-256 object IDs.
- Identifies linked worktrees and reports their per-worktree Git directory and shared common Git directory.
- Inventories all registered worktrees, including detached, locked, and prunable states.
- Detects sparse-checkout and sparse-index configuration so partial working-tree layouts are visible in reports.
- Detects partial clones and reports their promisor remote and configured object filter.
- Handles detached-HEAD and unborn-branch states explicitly.
- Reports staged, unstaged, untracked, and conflicted path counts.
- Preserves both source and destination paths for Git rename/copy status records.
- Inspects unmerged index entries and reports base, ours, and theirs object stages for each conflicted path.
- Summarizes staged and unstaged textual changes separately using Git's diff-stat output.
- Lists committed additions, modifications, deletions, and renames between a base revision and HEAD.
- Inventories local branches, remote-tracking branches, and tags with object IDs, current-branch markers, and upstream divergence where available.
- Lists indexed submodule gitlinks with their recorded commit IDs without initializing or updating submodules.
- Explains Git ignore decisions, including the matching source file, line number, and negation rule where applicable.
- Shows recent commit subjects, authors, dates, and abbreviated SHAs.
- Inspects raw commit objects for tree IDs, parent IDs, author/committer identities, message bodies, merge status, and signature-header presence.
- Can cap the number of paths emitted in a report.
- Ranks candidate repository paths against task descriptions using deterministic filename/directory token matching; it does not read file contents.
- Drafts a generic, reviewable task plan from a task description and path-ranking results; the draft does not inspect source contents or run checks.
- Validates version 1 task plans with bounded steps, unique identifiers, repository-relative file paths, and explicit validation criteria.
- Validates version 1 edit proposals with expected SHA-256 hashes and previews unified diffs only when target files still match their expected hashes.
- Rejects unsafe paths and symlink targets during edit preview.
- Does not apply edit proposals, execute task-plan validation commands, or modify the working tree or Git refs.

This is a repository-understanding, plan-drafting, and edit-preview foundation, not yet an AI-powered coding assistant. Semantic task understanding, approved edit application, verification orchestration, and model-provider integrations remain on the roadmap.

## Requirements

- Python 3.11 or newer
- Git 2.29 or newer available on PATH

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

Include a language, manifest, test-tool, and CI-system summary:

```bash
copilot --profile
```

Tooling detection is path-based and intentionally conservative; it does not parse dependency manifests or workflow contents.

Include working-tree status:

```bash
copilot --status
```

Show staged and unstaged change summaries:

```bash
copilot --diff-stat
```

Show branch, HEAD, upstream divergence, shallow-clone state, object format, linked-worktree, sparse-checkout, and partial-clone metadata:

```bash
copilot --context
```

List all registered worktrees, including detached and locked entries:

```bash
copilot --worktrees
copilot --worktrees --worktree-limit 25 --json
```

This uses Git worktree metadata only; it does not prune, lock, unlock, or check out worktrees.

Rank likely file paths for a task using repository path names only:

```bash
copilot --relevant-files "update JSON report schema"
copilot --relevant-files "fix working tree status" --relevant-limit 10
copilot --relevant-files "update JSON report schema" --json
```

The ranking is a transparent heuristic: filename token matches score above directory token matches. It is not semantic code search and does not inspect file contents.

Create a deterministic task-plan draft from the repository inventory:

```bash
copilot --draft-plan "Add a safe JSON report export"
copilot --draft-plan "Improve status parsing" --relevant-limit 10 --json
```

The draft contains generic inspect, design, and verify steps plus path-based candidate files. Review its assumptions and select real project checks before using it; no source files are read and no commands are executed.

Preview a versioned edit proposal without changing files:

```bash
copilot --preview-edit edit-proposal.json
copilot --preview-edit edit-proposal.json --json
```

Each edit includes a repository-relative path, the target file's expected SHA-256 digest, and replacement UTF-8 text. The preview rejects stale hashes and symlink targets, then emits a unified diff. The command never applies the proposal. See [docs/edit-proposal.schema.json](docs/edit-proposal.schema.json).

List committed changes relative to a base branch or revision:

```bash
copilot --changed-files main
copilot --changed-files origin/main --json
```

The report includes change status and preserves the original path for detected renames. It compares committed history only; uncommitted working-tree changes are reported separately by --status and --diff-stat.

Inspect a commit by branch, tag, or object ID:

```bash
copilot --commit-details HEAD
copilot --commit-details v1.0.0 --json
```

Commit inspection reports whether a signature header is present; it does not claim that the signature is trusted or valid.

List local branches, remote-tracking branches, and tags:

```bash
copilot --refs
copilot --refs --refs-limit 50 --json
```

Reference output is bounded and reports the total number of refs when truncated. It does not fetch, update, or switch refs.

Inspect submodule gitlinks recorded in the index:

```bash
copilot --submodules
copilot --submodules --submodule-limit 25 --json
```

This reports the committed gitlink path, object ID, and index stage. It does not initialize submodules, fetch their repositories, or inspect their contents.

Inspect unresolved merge conflicts and their index stages:

```bash
copilot --conflicts
copilot --conflicts --conflict-limit 20 --json
```

Stages 1, 2, and 3 represent the merge base, ours, and theirs. This command only reads the index; it does not resolve or modify conflicts.

Explain why paths are or are not ignored:

```bash
copilot --explain-ignore build.log src/main.py
copilot --explain-ignore build.log src/main.py --json
```

Git evaluates the repository's ignore rules, including nested .gitignore files and negations. The command reports the matching rule without changing ignore configuration.

Validate a versioned task plan without inspecting a repository:

```bash
copilot --validate-plan plan.json
copilot --validate-plan plan.json --json
```

The task-plan schema is documented in [docs/task-plan.schema.json](docs/task-plan.schema.json). The validator checks structure and repository-relative paths only; it never runs commands listed in a plan.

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

JSON reports currently use schema version `1`, exposed as the top-level `schema_version` integer. The complete JSON Schema contract is published at [docs/report.schema.json](docs/report.schema.json). Consumers should check the version before relying on fields; incompatible report changes will require a schema-version increment. JSON reports include staged and unstaged diff-stat strings under `diff_summary`, and branch, HEAD, upstream, and divergence information under `repository_context`. Ahead/behind counts are null when no upstream is configured.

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
- [Task-plan schema](docs/task-plan.schema.json)
- [JSON report schema](docs/report.schema.json)
- [Edit-proposal schema](docs/edit-proposal.schema.json)
- [Contributing](CONTRIBUTING.md)

## License

No license has been selected yet. Until one is added, all rights are reserved by the repository owner.
