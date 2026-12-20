# Local-First Repo Triage & PR Prep Assistant

A local-first CLI for inspecting Git repositories and indexing repository guidance. It reports repository identity and working-tree status, then discovers and caches supported guidance locally without modifying repository files or Git state.

## Install

```sh
python -m pip install -e ".[dev]"
```

## Usage

```sh
repo-triage --help
repo-triage --version
repo-triage repo inspect
repo-triage repo inspect PATH
repo-triage guidance index PATH
repo-triage guidance show PATH
repo-triage guidance status PATH
```

Inspection reports the repository root and name, current branch or detached HEAD, short commit hash, and staged, unstaged, and untracked change counts. When `PATH` is nested in a working tree, the command resolves and reports the repository root.

`guidance index` discovers supported guidance files, parses changed files, and stores their SHA-256 hashes and source-aware sections in a local SQLite database. Repeating the command skips parsing unchanged files; changed, new, and removed files are reported. `guidance show` displays the last indexed snapshot, and `guidance status` compares it with the current repository without parsing files. Use `--force` with `guidance index` to reparse all discovered guidance.

The database is stored outside the checkout in the platform's user data directory (for example, `%LOCALAPPDATA%\repo-triage-assistant\guidance.sqlite3` on Windows or `$XDG_DATA_HOME/repo-triage-assistant/guidance.sqlite3` on Linux). Each guidance command accepts `--database PATH` to select a different local database, which is useful for isolated workspaces and tests. No network access or project code execution is used.
