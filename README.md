# Local-First Repo Triage & PR Prep Assistant

Contributors often need to compare an issue with unfamiliar code and scattered contribution rules before opening a PR. This local CLI indexes guidance, reviews a Git diff and prepares a draft with unresolved requirements and suggested checks. It needs no API key, AI service or GitHub connection.

## Install

Use Python 3.11+ and Git on PATH. From this checkout, activate a virtual environment and run `python -m pip install .` for normal use. Dependency installation requires a package index or local wheels. For development use the editable installation below.

```sh
python -m pip install -e ".[dev]"
```

## Optional web demo

The static browser interface posts a patch and optional issue text to FastAPI. It uses the same Python parser, review rules, issue parser, alignment and PR renderers as the CLI. It does not clone repositories, query GitHub, access SQLite or run tests for visitors. Use the CLI for repository inspection, Git selection and indexed guidance.

### Run locally

From the checkout with Python 3.11+ and a virtual environment active, start the API in one terminal.

```sh
python -m pip install ".[dev,web,web-test]"
python -m uvicorn repo_triage.web:app --host 127.0.0.1 --port 8000 --no-access-log
```

In another terminal at the project root, serve only the static frontend.

```sh
python -m http.server 5173 --bind 127.0.0.1 --directory frontend
```

Open http://127.0.0.1:5173 and choose **Load sample**, then **Analyze diff**. The sample fills the inputs and uses the real service. Alternatively, export a tracked diff in a repository with a commit using `git diff --no-ext-diff --no-textconv --output=changes.diff HEAD`. Drop the file in the workspace and optionally add a problem statement, expected behavior and acceptance criteria. Use the four result views and download the PR draft as Markdown or JSON v1. Editing the inputs clears the previous result.

### API

- `GET /health` returns service status and package version.
- `GET /docs` and `GET /openapi.json` expose the interactive documentation and API schema.
- `POST /api/analyze` accepts multipart fields `diff` (required file) and `issue` (optional text). The response includes `review`, `issue`, `alignment`, `warnings`, `markdown` and `draft`. Without issue text, issue and alignment are null.

```sh
curl -F "diff=@changes.diff" -F "issue=Problem: Cache entries expire late" http://127.0.0.1:8000/api/analyze
```

Use UTF-8 Git unified patches with standard a/ and b/ headers. The demo accepts .diff and .patch files up to 512 KiB, 100 files and 12,000 lines. The full multipart request is capped at 576 KiB. Issues may contain up to 10,000 characters and 100 acceptance criteria. Split changes that exceed 500 review findings. Binary patches, combined merge diffs, mode-only changes, email envelopes and empty diffs are unsupported. File metadata is unverified. Missing repository context limits rename detection and test suggestions. The demo renders the Markdown source as text.

### Privacy and deployment

Uploads are sent to the configured server when you analyze. Use only material you have permission to share. Remove secrets first. The application bounds the incoming body before form parsing, keeps small uploads in memory, closes upload handles after requests and does not save submissions or return raw patch lines. Extracted issue text, filenames and findings can still contain sensitive information. Infrastructure logs and browser downloads are separate from application storage. Keep access logs and request-body capture disabled. Restrict traffic and configure rate limits before exposing the unauthenticated demo publicly. CORS limits browser access only.

1. On Render, use the root `render.yaml` blueprint with a Python 3.11+ runtime. Set `FRONTEND_ORIGIN` to the exact HTTPS frontend origin without a path or trailing slash. Use the final Vercel domain once assigned. Render supplies `PORT`. Verify `/health` before testing uploads.
2. On Vercel, select `frontend` as the root directory. Set the public build variable `API_ORIGIN` to the Render HTTPS origin without a trailing slash. `vercel.json` builds with Node via `node build.mjs` and serves `dist`. Rebuild after changing the API address. No client secrets are required.
3. Ensure the frontend URL matches Render's allowed origin, restart the API if changed, and test the sample, errors and both downloads. Preview domains need a matching backend configuration. Locally the HTML uses http://127.0.0.1:8000 and the API allows http://127.0.0.1:5173.

## CLI usage

```sh
repo-triage --help
repo-triage --version
repo-triage repo inspect
repo-triage repo inspect PATH
repo-triage guidance index PATH
repo-triage guidance show PATH
repo-triage guidance status PATH
repo-triage diff analyze PATH [--staged] [--base REF] [--include-untracked]
repo-triage pr draft PATH --issue ISSUE_FILE --format json
```

Inspection reports the repository root and name, current branch or detached HEAD, short commit hash, and staged, unstaged, and untracked change counts. When `PATH` is nested in a working tree, the command resolves and reports the repository root.

`guidance index` discovers supported guidance files, parses changed files, and stores their SHA-256 hashes and source-aware sections in a local SQLite database. Repeating the command skips parsing unchanged files; changed, new, and removed files are reported. `guidance show` displays the last indexed snapshot, and `guidance status` compares it with the current repository without parsing files. Use `--force` with `guidance index` to reparse all discovered guidance.

The database is stored outside the checkout in the platform's user data directory (for example, `%LOCALAPPDATA%\repo-triage-assistant\guidance.sqlite3` on Windows or `$XDG_DATA_HOME/repo-triage-assistant/guidance.sqlite3` on Linux). Each guidance command accepts `--database PATH` to select a different local database, which is useful for isolated workspaces and tests. No network access or project code execution is used.

## Local MVP workflow

Run these commands in a repository with a commit. Supply a UTF-8 issue file outside the checkout at `../issue.md` and choose a new output filename. Refresh guidance after changing contribution rules.

```sh
repo-triage repo inspect .
repo-triage guidance index .
repo-triage guidance status .
repo-triage guidance show .
repo-triage diff analyze .
repo-triage pr draft . --issue ../issue.md --title "Fix cache expiry"
repo-triage pr draft . --issue ../issue.md --title "Fix cache expiry" --format json --out ../draft.json
```

To include indexed guidance in a draft, pass the same explicit `--database PATH` to indexing and drafting. The draft command opens an existing database read-only. A missing explicit database is an error. Without the option, drafts disclose that guidance was omitted.

Markdown excerpt for that title

```markdown
# Fix cache expiry

## Summary

> Fix cache expiry
```

Selected JSON fields for a clean diff

```json
{
  "schema_version": 1,
  "summary": {"changed_files": 0, "additions": 0, "deletions": 0},
  "pr_draft": {"title": "Fix cache expiry", "title_source": "issue_title"}
}
```

## Architecture and verification

The v0.1.0 release candidate passed 226 of 228 tests on Windows with zero failures. Two native symlink tests were skipped because Windows denied symlink creation (WinError 1314). Ruff lint, formatting and Git whitespace checks passed. The release checks also verified Markdown and JSON v1 output using the packaged CLI.

The Typer CLI connects the bounded Git subprocess adapter and SQLite-backed guidance index to typed domain models. Review rules consume normalized changes and optional guidance. Analysis parses the issue, matches paths and assembles a draft. Output renders Markdown or JSON. The local MVP stops at draft generation. Contributors verify requirements, run tests and publish manually.

After installing development dependencies, run the following from the project root. See CODEX_EVIDENCE.md for platform-specific results.

```sh
python -m pytest -v
python -m ruff check . --no-cache
python -m ruff format --check . --no-cache
git diff --check
```

## Continuous integration

[CI](.github/workflows/ci.yml) is configured for pushes to `main` and pull requests targeting `main`. The Ubuntu job uses Python 3.11, installs `python -m pip install ".[dev,web,web-test]"`, then runs pytest, Ruff lint and Ruff formatting checks. It has read-only repository access and does not publish packages or create releases. Install these extras locally for web tests. CLI-only development environments can skip the optional web module.

Use the verification commands above to reproduce the checks locally. Check the **Actions** tab for the hosted result on a specific commit.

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

The result preserves old/new paths, rename and binary status, and line-level additions, deletions, and context with old/new line numbers. Extraction uses the existing timeout and subprocess byte limit, plus file, line, and per-untracked-file bounds. Use `diff analyze` for deterministic checks. Select either `--staged` or `--base REF`, never both.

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

## Pull request drafts

Git inspection runs status and diff against a temporary Git metadata snapshot with a fresh configuration. Repository, global and system filter definitions cannot be enabled by changing the original configuration during inspection. Git transport access, hooks, external diff and text conversion are disabled. The original index is copied and automatic refresh is disabled. Filtered files are compared without their configured transformations, and dirty submodule worktrees are ignored; gitlink commit changes remain visible. Review such changes separately with trusted Git tooling when needed.

The snapshot retains a limited set of comparison settings and repository-local attributes and excludes. Global attributes and excludes, replacement objects and custom Git settings are not applied. Sparse worktrees are rejected. The worktree and object database remain live, so concurrent file or object changes can still produce an inconsistent result or an error. This is not a sandbox against another process running as the same user that can alter the temporary directory or executable.

RC-01 fixed a boundary check that missed local paths surrounded by Markdown and could turn their suffixes into repository references. Issue extraction now redacts recognized POSIX, Windows drive, rooted backslash and UNC paths before collecting file hints. The same policy covers guidance headings, review evidence derived from those headings, CLI warnings and generated PR drafts. Tests cover emphasis, strikethrough, punctuation, repeated separators and relative references following a private filename.

For example, `Check */home/private/secret.py* then src/main.py` retains the instruction and the relative reference. Redaction uses filename extensions and delimiters to estimate the end of a path. Ambiguous text may be omitted through the end of the line. Unusual filenames, obfuscated paths and arbitrary secrets require manual review. The original issue and local guidance cache retain their source text. PR Markdown and JSON omit raw guidance evidence.

If `pr draft --out` cannot write a file, it exits with code 2 and suggests a remedy without printing the destination path. Choose a new filename in an existing writable directory.

Local inspection and guidance commands intentionally display the repository root. Keep their console transcripts private. Cached sections, issue originals and user-reported commands may contain confidential material. Redaction recognizes common path syntax and cannot detect arbitrary secrets.

Staged-only selection rejects `--include-untracked` for both `diff analyze` and `pr draft`.

Generate a local draft from the current tracked changes, optionally supplying a UTF-8 issue description and title.

```sh
repo-triage pr draft .
repo-triage pr draft . --issue issue.md --title "Cache invalidation" --staged
repo-triage pr draft . --base main --include-untracked --format json --out draft.json
repo-triage pr draft . --database path/to/guidance.sqlite3
```

The command prints Markdown by default. JSON uses schema version 1. The optional output file must be new and is never overwritten. Without an explicit database, the draft discloses that indexed guidance checks were omitted. An explicit database is opened read-only and its guidance may be stale.

Supply user-reported checks with `--validation-report checks.json`. The file must contain an array such as `[{"command":"python -m pytest","outcome":"passed"}]`. Outcomes may be `passed`, `failed`, or `unknown`. These results are labeled unverified. Recommended checks remain unchecked and the command never runs them. There are no independently verified results in this version.

Drafts include extracted issue fields, file and line counts, rename paths, review findings, and unresolved issue alignment. Path and keyword matches cannot establish completion. Missing or ambiguous fields remain unknown. Raw diff lines and the original issue body are excluded, although selected issue fields and user-reported commands are included and should be reviewed before sharing. Markdown escapes untrusted content, and JSON omits the absolute repository root. Draft generation is offline and does not stage, commit, or push.

The generator limits drafts to 500 files, 5,000 findings, 200 acceptance criteria, and 100 reported checks. Individual extracted issue fields are limited to 10,000 characters, validation files to 64 KiB, and rendered output to 10 MiB. Existing Git diff and issue parser limits also apply. Oversized inputs are rejected.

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
