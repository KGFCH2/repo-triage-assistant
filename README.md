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

## Git diff extraction

The Git adapter exposes a bounded, read-only Python API for normalized changes. The default comparison includes staged and unstaged tracked changes against `HEAD`; `staged_only=True` selects the index, and `base_reference="main"` compares the merge base with that reference to the current tracked working tree. Untracked files are counted and reported as excluded unless `include_untracked=True` is requested.

```python
from repo_triage.git.repository import GitRepository

diff = GitRepository().diff("./my-repository", include_untracked=True)
for changed_file in diff.files:
    print(changed_file.change_type, changed_file.path)
    for hunk in changed_file.hunks:
        print(hunk.old_start, hunk.new_start, hunk.additions, hunk.deletions)
```

The result preserves old/new paths, rename and binary status, and line-level additions, deletions, and context with old/new line numbers. Extraction uses the existing timeout and subprocess byte limit, plus file, line, and per-untracked-file bounds. There is not yet a `repo-triage diff` CLI command or semantic review engine; this milestone provides the extraction and parsing foundation only.

Git output containing undecodable UTF-8 bytes is preserved with Python's `surrogateescape` representation and reported with a warning; callers should escape such values before terminal or interchange rendering. Standalone parser input supports Git binary markers and binary patch framing without interpreting binary payloads. The adapter compares file metadata before and after patch collection and asks the caller to retry if the changed-file set moves during collection. This detects common concurrent changes but cannot create an atomic snapshot of a live working tree.
