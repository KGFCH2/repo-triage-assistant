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
repo-triage diff analyze PATH [--staged] [--base REF] [--include-untracked]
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

## Local issue understanding

Issue descriptions can be parsed in-process without a network request or AI provider. The parser recognizes common headings or colon labels for the problem, expected and actual behavior, reproduction steps, and acceptance criteria:

```python
from repo_triage.analysis.issue import understand_issue
from repo_triage.domain.models import IssueDescription

issue = IssueDescription(
    title="Retry fails after a timeout",
    body=(
        "## Problem statement\nA timed-out request cannot be retried.\n"
        "## Expected behavior\nA retry starts a new request.\n"
        "## Steps to reproduce\n1. Start a request.\n2. Let it time out.\n"
        "## Acceptance criteria\n- A retry succeeds after the timeout.\n"
    ),
)
understanding = understand_issue(issue)
print(understanding.problem_statement)
print(understanding.reproduction_steps)
print(understanding.warnings)
```

The result keeps the original `IssueDescription` verbatim. Missing fields stay `None` or empty tuples; duplicate recognized sections are left unset and reported as ambiguous. Non-list reproduction or acceptance text is not converted into guessed steps. Unlabelled introductory text can be copied into `problem_statement`, with an explicit warning. Keywords use deterministic lexical frequency, and potentially affected file/module references are candidates copied from issue text only; they are not checked against a repository. The parser accepts at most 1,000,000 body characters and 20,000 lines, and bounds extracted references and keywords. It does not infer code behavior, test coverage, or whether a mentioned file exists.

## Deterministic diff review

Run deterministic checks against the current tracked working tree, staged changes, an explicit base reference, and optionally bounded untracked files:

```sh
repo-triage diff analyze .
repo-triage diff analyze . --staged
repo-triage diff analyze . --base main --include-untracked
repo-triage diff analyze . --database ./local-guidance.sqlite3
```

The review reports trailing whitespace and likely conflict markers on added lines, changed source files without a path-matched changed test, diffs over 500 changed lines, per-file changes over 200 lines, applicable indexed instruction sections, and broad path spread (at least 12 changed files across at least 4 product-level directories). Conflict detection tracks nested marker blocks and skips recognizable Markdown fences, common block comments, and multiline strings; because it does not parse every language, ambiguous literal marker lines outside those contexts may still be reported. Python test matching supports common `test_*.py`, `*_test.py`, mirrored `tests/` paths, nested test directories, and `unit`/`integration` suite groups under common `src/`, `app/`, and `lib/` source roots. Findings are deterministic and ordered by severity, path, line, and rule ID. Guidance is matched by repository-wide scope or the directory scope of nested `AGENTS.md` files, including both paths for renames; matching surfaces references and does not claim that free-form instructions were violated. The test and scope checks are diff-local heuristics, not coverage analysis or issue-scope inference. Broad path spread is informational and does not claim that work is unrelated or out of scope. The command does not run tests, inspect unchanged source contents, call AI, or make repository changes. Index guidance first with `repo-triage guidance index PATH`; stale or missing indexes are reported as warnings.

## Issue-to-diff matching

The issue parser can be combined with the local Git diff model to surface possible path gaps, changed paths that may be unrelated, and issue requirements that still need review:

```python
from repo_triage.analysis.issue import understand_issue
from repo_triage.analysis.issue_diff import match_issue_to_diff
from repo_triage.domain.models import IssueDescription
from repo_triage.git.repository import GitRepository

issue = understand_issue(
    IssueDescription(
        title="Cache invalidation fails",
        body=(
            "## Problem statement\nStale cache entries remain.\n"
            "## Expected behavior\nCache invalidation removes stale entries.\n"
            "## Potentially affected files\n- src/cache/invalidation.py\n"
        ),
    )
)
diff = GitRepository().diff(".", include_untracked=True)
report = match_issue_to_diff(issue, diff)
for finding in report.findings:
    print(finding.finding_id, finding.severity, finding.message)
```

Matching uses exact, case-sensitive repository-relative path hints and conservative token overlap against changed paths. It reports a missing/deleted referenced path as a warning; possible unrelated paths and requirements with path overlap are informational, while requirements without path evidence are warnings. Every requirement remains unverified: path names cannot establish that behavior was implemented. Unsafe absolute or traversal paths are ignored with warnings. Renames use both old and new paths and are represented once. This pure offline heuristic does not read repository files, inspect changed code, determine semantic completion, or prove that a change is unrelated.

Git diff paths retain their exact spelling, including literal backslashes, so distinct POSIX paths are not merged. Issue references use native Windows backslash separators on Windows; POSIX backslashes remain literal. Generic tokens such as `user`, `users`, and `data` are excluded from keyword evidence. Token overlap remains a low-confidence relevance hint and never indicates requirement completion.
