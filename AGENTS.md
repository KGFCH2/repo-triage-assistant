# Development Instructions

## Project overview

Local-First Repo Triage & PR Prep Assistant is a Python CLI for understanding local Git repositories, indexing repository guidance, analyzing changes deterministically, and drafting PR descriptions. Core workflows must work offline and without paid AI. AI and GitHub support are optional future adapters. Do not modify repository source, stage changes, commit, push, or open PRs as part of product behavior.

## Technology stack

- Python 3.11 or newer, with type hints and PEP 8 style.
- Typer for the CLI, pytest for tests, and Ruff for linting/formatting.
- SQLite through Python's `sqlite3` module; use explicit migrations and parameterized SQL.
- Use the Git executable through a narrow subprocess adapter. Do not add GitPython unless a documented limitation of the Git CLI adapter makes it necessary.
- Keep runtime dependencies small. AI, GitHub SDKs, and web frameworks are not core dependencies.

## Architecture and module responsibilities

Follow `ARCHITECTURE.md` and `PLAN.md`. Dependencies point inward toward domain models and small ports; adapters handle external details.

- `cli`: argument parsing, use-case invocation, rendering selection, and exit codes.
- `config` / `errors`: validated paths and settings; actionable application errors.
- `domain`: typed models and narrow interfaces, independent of frameworks and persistence.
- `git`: bounded, read-only Git subprocess access and diff normalization.
- `guidance`: supported-file discovery, parsing, and explicit SQLite cache refresh.
- `analysis`: pure deterministic rules and workflow orchestration; optional reasoning must remain separate and advisory.
- `storage`: SQLite setup, migrations, and parameterized persistence implementations.
- `output`: stable text/JSON and PR draft rendering.
- `github` and AI providers: future optional integrations; do not create until approved and needed.

Create modules only when they own distinct logic. Avoid plugin systems, service containers, speculative interfaces, and duplicated wrappers.

## Installation and development commands

From the repository root, create and activate a virtual environment, then install the project and development tools:

```sh
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Use these commands during development:

```sh
pytest
ruff check .
ruff format --check .
ruff format .
```

Do not add application behavior merely to make an empty scaffold appear functional. Add focused tests alongside each implemented behavior. Do not run tests or verification unless the task requests it or an applicable project instruction requires it.

## Testing, typing, and code quality

- Use pytest with unit tests for pure logic and temporary Git repositories/SQLite databases for integration tests.
- Cover malformed input, unusual and Unicode paths, staged/unstaged/untracked changes, binary files, boundaries, and security-sensitive failures where relevant.
- Keep tests deterministic, offline, and independent of paid services.
- Annotate public functions, domain models, and adapter boundaries. Avoid `Any`; if unavoidable, contain it at an external boundary and explain the validation performed.
- Follow Ruff's configured lint and format rules. Keep functions focused and names explicit. Do not suppress lint findings globally; use narrow, justified suppressions.

## Security and privacy

- Treat repository files, filenames, issue text, and Git metadata as untrusted input.
- Invoke Git with argument arrays, `shell=False`, bounded output, timeouts, and external diff/text conversion disabled. Never execute repository scripts or hooks.
- Canonicalize paths and prevent guidance reads from escaping the repository through symlinks. Bound file count, size, and parsing work.
- Use parameterized SQL. Keep the SQLite cache outside the checkout by default and avoid storing raw diffs/issues unless the user explicitly requests a report.
- Never log credentials, environment variables, raw issue bodies, or full diffs by default. Network and AI use must be explicit and optional.
- Escape terminal control sequences, avoid accidental report overwrites, and preserve deterministic findings when optional reasoning fails.

## Git commits

Use Conventional Commit subjects: `<type>(<scope>): <imperative summary>`, for example `docs(plan): clarify MVP diff behavior` or `feat(cli): add repository inspection`. Keep commits focused, explain user-visible behavior in the body when useful, and do not claim tests that were not run. Do not create a commit unless requested or otherwise authorized for the task.

## Model and reasoning effort

Choose a model and reasoning effort based on the work, not habit:

- Use a fast/low-effort setting for mechanical edits, formatting, and straightforward scaffolding.
- Use a stronger model and medium/high reasoning for architectural changes, security analysis, complex debugging, or broad cross-module work.
- Prefer the least costly setting that can meet the quality bar; escalate when ambiguity, failure risk, or interacting constraints warrant it.
- Respect any task-specific model constraints. Record only the model/effort actually exposed or selected; if unavailable, state that it was not exposed rather than guessing.
