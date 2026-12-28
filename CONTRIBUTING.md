# Contributing

Thank you for considering a contribution to Copilot.

Copilot is at the foundation stage. The immediate priority is to establish reliable repository-inspection and change-safety behaviour before adding model integrations or broad automation.

## Before starting

1. Read the [README](README.md), [architecture](docs/architecture.md), and [roadmap](docs/roadmap.md).
2. Check existing issues and pull requests for related work.
3. For substantial changes, describe the problem and proposed approach before implementation.
4. Keep pull requests focused on one behaviour or closely related set of behaviours.

## Engineering expectations

- Preserve existing user changes; never assume a clean worktree.
- Prefer small, deterministic functions with explicit inputs and outputs.
- Add tests for new behaviour and regression tests for fixed defects.
- Do not add network access or external services to core flows without documenting the need.
- Do not log credentials, tokens, private keys, or sensitive file contents.
- Document platform-specific behaviour and failure modes.
- Report validation commands and their actual outcomes in the pull request.

## Git safety

- Inspect the working-tree status before changing files.
- Do not use force-push, hard reset, or history-rewriting commands as routine cleanup.
- Before any operation that can discard or rewrite work, create and verify a recovery point.
- Never use empty or duplicate commits to represent progress.

## Pull request checklist

- [ ] The change has a clear user-facing or maintenance purpose.
- [ ] Related tests were added or updated.
- [ ] Relevant checks were run and their results are reported accurately.
- [ ] Documentation reflects the actual implementation.
- [ ] No secrets or unrelated generated files are included.
- [ ] The diff is focused and reviewable.

## Current project status

The repository does not yet have a selected implementation language or executable application. Contributions that clarify requirements, compare implementation approaches, or improve the foundation documents are welcome. Do not describe planned features as implemented.
