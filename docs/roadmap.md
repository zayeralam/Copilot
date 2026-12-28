# Roadmap

This roadmap tracks intended work. An item is complete only when the implementation, tests, and documentation support it.

## Phase 0 — Foundation

- [x] Define product direction and trust principles.
- [x] Document proposed component boundaries and data flow.
- [x] Select Python 3.11+ as the initial implementation runtime.
- [ ] Define configuration and privacy defaults.
- [x] Add a minimal package scaffold and automated checks.
- [x] Publish a versioned JSON report schema and verify CLI field coverage in tests.

## Phase 1 — Read-only repository understanding

- [x] Detect repository root from a directory inside a Git worktree.
- [x] Respect Git's standard ignore rules when listing untracked paths.
- [x] Identify common languages from source extensions and ecosystem manifests.
- [x] Recognize common lockfiles and tool configuration files for project profiling.
- [x] Detect common test tools and CI systems from repository paths.
- [x] Cover compiled, scripting, data/query, and infrastructure language extensions.
- [x] Produce a tracked and non-ignored untracked path inventory.
- [x] Preserve unusual Git path characters, including tabs, newlines, Unicode, and POSIX backslashes.
- [x] Report the current branch, full HEAD commit, configured upstream, and ahead/behind counts.
- [x] Report shallow-clone state and Git object format.
- [x] Identify linked worktrees and distinguish per-worktree Git metadata from the shared common directory.
- [x] Inventory registered worktrees, including detached, locked, and prunable states.
- [x] Detect sparse-checkout and sparse-index configuration.
- [x] Detect partial clones, promisor remotes, and configured object filters.
- [x] Handle detached-HEAD and unborn-branch states explicitly.
- [x] Report staged, unstaged, untracked, and conflicted path counts.
- [x] Inspect unmerged index stages and identify base/ours/theirs objects per conflicted path.
- [x] Verify conflicted merge status with an actual temporary Git merge.
- [x] Provide a CI-friendly clean-working-tree check with stable exit codes.
- [x] Preserve both paths for Git rename and copy status records.
- [x] Summarize staged and unstaged tracked-file changes separately.
- [x] Report committed additions, modifications, deletions, and detected renames against a base revision.
- [x] Inventory local branches, remote-tracking branches, and tags with bounded output and tracking metadata.
- [x] Inventory indexed submodule gitlinks without initializing or fetching submodules.
- [x] Explain ignore decisions with source files, line numbers, patterns, and negations.
- [x] Summarize a bounded number of recent commits.
- [x] Inspect raw commit objects, parent topology, identities, messages, and signature-header presence.
- [x] Add integration and unit tests for inventory, profile inference, status parsing, history parsing, and CLI output.
- [x] Bound emitted file-path lists and report omitted-path counts.
- [ ] Stream very large inventories to reduce peak memory use.

## Phase 2 — Task planning

- [x] Define and publish a versioned task-plan schema.
- [x] Validate task-plan structure, identifiers, field bounds, and repository-relative paths.
- [x] Reject duplicate JSON keys and malformed or unsupported plan documents.
- [x] Rank candidate repository paths from a task description using deterministic filename/directory token matching.
- [x] Draft a generic ordered plan with explicit assumptions and review criteria.
- [x] Handle tasks with no matching paths without inventing file candidates.
- [ ] Inspect approved source contents to produce evidence-backed implementation steps.
- [ ] Generate repository-specific validation commands from trusted project configuration.
- [ ] Test ambiguous task descriptions and incomplete generated plans.

## Phase 3 — Reviewable edits

- [x] Define and publish a versioned edit proposal format.
- [x] Detect stale target files using expected SHA-256 fingerprints before preview.
- [ ] Apply approved edits without replacing unrelated work.
- [x] Produce unified diff previews before acceptance.
- [x] Reject unsafe paths, symlink targets, non-UTF-8 files, and oversized preview targets.
- [ ] Test conflict and interrupted-write handling.

## Phase 4 — Verification

- [ ] Discover project-specific validation commands conservatively.
- [ ] Require approval for commands outside an allowlist.
- [ ] Capture exit codes, output, and execution duration.
- [ ] Distinguish passed, failed, skipped, and unavailable checks.
- [ ] Add deterministic tests using temporary repositories.

## Phase 5 — Optional model providers

- [ ] Define a provider-neutral interface.
- [ ] Add explicit provider configuration.
- [ ] Keep secrets out of logs and repository files.
- [ ] Support offline operation for non-model features.
- [ ] Test provider failures, timeouts, and invalid responses.

## Release readiness

- [ ] Publish installation and upgrade instructions.
- [ ] Document supported environments and limitations.
- [ ] Add security and privacy review.
- [ ] Establish versioning and release automation.
- [ ] Verify a clean install from a tagged release.
