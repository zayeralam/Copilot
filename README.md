# Copilot

A local-first developer copilot for understanding, planning, and safely improving software repositories.

Copilot is being built around a simple principle: repository changes should be understandable, reviewable, and under the developer's control. It should help developers move from an unfamiliar codebase to a clear, testable change without hiding the reasoning or silently rewriting their work.

## Product direction

The initial focus is repository-aware developer assistance:

- **Understand** — map a repository's structure and identify the files relevant to a task.
- **Plan** — turn a request into a small, ordered implementation plan with explicit assumptions.
- **Change** — propose focused edits that preserve existing project conventions.
- **Verify** — run or recommend relevant checks and report exactly what was and was not verified.
- **Review** — explain diffs, risks, and follow-up work before changes are accepted.

## Safety and trust

- Never overwrite user work silently.
- Inspect the working tree before proposing Git operations.
- Treat destructive Git operations as opt-in and provide a recovery path first.
- Do not claim tests passed unless their results were observed.
- Keep generated changes small enough to review.
- Make uncertainty and missing context explicit.

## Project status

This repository is at the project-foundation stage. The product direction and engineering principles are being documented before implementation. Features listed above describe the intended direction, not functionality that is already available.

## Engineering notes

- [Architecture](docs/architecture.md)
- [Roadmap](docs/roadmap.md)
- [Contributing](CONTRIBUTING.md)

## License

No license has been selected yet. Until one is added, all rights are reserved by the repository owner.
