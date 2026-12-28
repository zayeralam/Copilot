# Architecture

## Status

The initial Python package implements a read-only Git path inventory, path-based project profiling from a broad set of source extensions and common manifests/lockfiles, deterministic task-to-path ranking, deterministic task-plan drafting, versioned task-plan validation, guarded edit-proposal validation and previews, committed base-to-HEAD change reporting, bounded Git reference inventory, raw commit-object inspection, unmerged index-stage inspection, indexed submodule inventory, Git ignore-rule explanations, repository branch/HEAD/upstream context, working-tree status inspection, staged/unstaged diff summaries, recent commit history inspection, and bounded report output. Task-plan drafting and validation are deterministic; edit previews read only the explicitly named target files and never write them. The remaining components below describe the proposed architecture; they are not claims of existing functionality.

## Design goals

1. Keep repository inspection read-only by default.
2. Separate planning from file mutation.
3. Make every proposed change traceable to a user request.
4. Prefer deterministic local operations for filesystem and Git tasks.
5. Make external model providers optional rather than mandatory for core repository operations.

## Implemented components

### Command interface

The Python CLI accepts a repository path and prints a human-readable or JSON report. It can include inferred project metadata, branch/HEAD/upstream context, working-tree status, staged/unstaged diff statistics, a bounded recent commit history, and committed changes relative to a supplied base revision. It can cap the number of emitted file paths while retaining the full inventory count. The cap limits report size; the current inventory is still collected before truncation. JSON output carries an explicit schema version and is documented by docs/report.schema.json. The separate --validate-plan mode validates a plan file without requiring a Git repository. The --draft-plan mode creates a deterministic plan scaffold from repository paths. The --preview-edit mode validates a proposal and emits a unified diff without applying it.

### Repository inspector

The inspector uses Git's read-only commands to discover the repository root and list tracked plus non-ignored untracked paths. It preserves path strings as decoded from Git's NUL-delimited output, including literal backslashes on POSIX and tabs, newlines, and Unicode. It does not alter the working tree. Git commands are invoked with argument arrays rather than through a shell and have execution timeouts.

### Project profiler

The profiler infers likely languages from known source-file extensions and common manifest, lockfile, and tool-configuration basenames. It also identifies common test tools from configuration filenames and CI systems from workflow paths. Its extension map covers compiled languages, scripting languages, data/query languages, and infrastructure definitions. It does not open or parse project files, execute build tools, or make network requests. Test-tool and CI detections are path signals rather than proof that a particular workflow is active. Results are path-based signals, not a guarantee that every detected language is actively used.

### Task-to-path ranker

The ranker tokenizes a task description and candidate repository paths. Filename token matches receive more weight than directory token matches; results are sorted deterministically and include matched terms and a numeric score. It does not read source files or use a model, so it is a transparent candidate-selection heuristic rather than semantic code search.

### Deterministic task-plan builder

The builder turns a task description and ranked candidate paths into a generic three-step plan scaffold: inspect candidates, design a focused change, and verify/review. It records assumptions that candidates came from path names only and that validation commands must be selected from the target repository's own configuration. It does not claim to understand source code, does not invent runnable test commands, and does not execute anything.

### Task-plan validator

The task-plan validator accepts schema version 1 JSON with a bounded task description, assumptions, and ordered steps. It rejects unknown fields, duplicate step identifiers and duplicate JSON object keys, invalid field types, oversized documents, and absolute or parent-traversal file paths. Validation commands remain descriptive data; the validator never executes them. The JSON Schema contract is published at docs/task-plan.schema.json.

### Edit-proposal validator and previewer

The edit-proposal validator accepts schema version 1 JSON with a bounded list of repository-relative UTF-8 file replacements. Every edit must include the expected SHA-256 digest of its target file. The previewer resolves each target within the repository, rejects symlinks and non-regular files, enforces file-size bounds, verifies the expected digest to detect stale context, and emits a unified diff. It does not write files or apply the proposal. The JSON Schema contract is published at docs/edit-proposal.schema.json.

### Unmerged index inspector

The conflict inspector parses NUL-delimited git ls-files --unmerged output and groups index stages 1, 2, and 3 by path. It reports each stage mode and object ID, preserving unusual path characters. It does not choose a side, write files, or resolve conflicts.

### Git ignore-rule inspector

The ignore-rule inspector sends repository-relative paths to git check-ignore through NUL-delimited standard input. It reports whether each path is ignored and, when available, the source ignore file, line number, and matching pattern. Negation patterns are represented as not ignored. It does not modify ignore files or configuration.

### Git submodule inventory

The submodule inspector parses NUL-delimited index entries and selects mode 160000 gitlinks. It reports each path, recorded commit object ID, and index stage, with bounded output. It does not initialize submodules, fetch their remotes, or inspect submodule working-tree contents.

### Worktree inventory

The worktree inspector parses NUL-delimited git worktree list --porcelain output. It reports each registered path, HEAD, branch, current/detached/bare state, and optional lock/prunable metadata. It never locks, unlocks, prunes, or checks out worktrees.

### Commit-object inspector

The commit inspector resolves a user-supplied revision to a commit object, reads it with git cat-file, and parses the tree, parent list, author and committer headers, message, and signature-header presence. It distinguishes merge commits by parent count. Signature presence is metadata only; the inspector does not verify trust or validity.

### Git reference inventory

The reference inventory uses Git for-each-ref to enumerate local branches, remote-tracking branches, and tags. It returns object IDs and types, marks the current local branch, and parses upstream tracking counts when available. Output is bounded while preserving the total ref count. The operation is read-only and never fetches or updates refs.

### Committed change inspector

The change inspector resolves a supplied base revision to a commit, compares its merge base with HEAD, and parses Git's NUL-delimited name-status output. It reports added, modified, deleted, type-changed, and detected rename/copy paths while preserving both paths for renames and copies. It inspects committed history only; uncommitted changes remain the responsibility of the working-tree and diff-summary inspectors.

### Repository context inspector

The context inspector reads the symbolic branch name and full HEAD object ID independently. It also reports shallow-clone state, object format, per-worktree Git directory, shared common Git directory, sparse-checkout configuration, and sparse-index configuration. It also identifies partial-clone promisor remotes and object filters, allowing incomplete object databases to be distinguished from complete clones. It also reports whether the worktree is shallow and the repository object format (SHA-1 or SHA-256). Detached HEAD is represented with a null branch and a populated commit ID; an unborn branch is represented with a branch name and a null commit ID. When an upstream is configured, it reports the upstream ref and counts commits unique to the local branch and upstream. Missing upstream configuration is represented with null divergence fields. It does not check out revisions or update refs.

### Working-tree status inspector

The status inspector uses Git's NUL-delimited porcelain v1 output to identify staged, unstaged, untracked, and conflicted paths. Rename and copy records preserve both the destination path and original path. The parser consumes the extra NUL-delimited source-path record instead of treating it as an independent status entry. It preserves unusual path characters instead of rewriting literal backslashes. Paths are not split on whitespace, and inspection does not modify the working tree.

### Diff summary inspector

The diff summary inspector invokes Git separately for the index diff and working-tree diff. It returns Git's stat-formatted summaries as separate strings, preserving Git's own handling of file names and change statistics. External diff drivers and colour output are disabled. Untracked files are not included because Git's diff commands do not treat them as tracked content changes; their paths remain available through working-tree status.

### Recent history inspector

The history inspector retrieves a caller-bounded number of recent commit summaries using Git's formatted log output. It returns commit IDs, authors, author timestamps, and subjects without checking out revisions or changing refs.

## Proposed component boundaries

### Context builder

The context builder will convert inspection results into compact, task-specific input. It should record file paths and content fingerprints so later stages can detect stale context.

### Planner

A future source-aware planner will improve on the generic deterministic scaffold by inspecting approved file contents, recording evidence for assumptions, and generating concrete validation criteria. Any such context collection must remain explicit and reviewable.

### Change engine

The change engine will apply only approved edits. It should reject stale file fingerprints, preserve unrelated modifications, and write through temporary files where practical. The current edit proposal format is preview-only and does not apply changes.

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
