# Repo Triage Assistant

A local-first repository triage, deterministic diff review, and pull request preparation toolkit. Compare Git diffs against issue descriptions, index repository guidance (`AGENTS.md` and project conventions), and generate structured Markdown or JSON v1 PR drafts — with no API key, paid AI service, or GitHub connection required.

## Live Links

| Resource | URL |
| --- | --- |
| **Web Demo (Frontend)** | <https://repo-triage-assistant.vercel.app/> |
| **API (Backend)** | <https://repo-triage-assistant-api.onrender.com> |
| **API Documentation** | <https://repo-triage-assistant-api.onrender.com/docs> |
| **Repository** | <https://github.com/KGFCH2/repo-triage-assistant> |

## Features

- **Deterministic diff review** — flags trailing whitespace, likely conflict markers, large diffs/files, missing path-matched tests, and broad path spread with file and line references.
- **Issue understanding** — parses Markdown problem statements, expected/actual behavior, reproduction steps, and acceptance criteria without AI.
- **Issue-to-diff alignment** — matches referenced repository-relative paths and surfaces gaps or requirements that still need evidence.
- **PR draft generation** — exports structured Markdown and JSON v1 drafts containing change summaries, open questions, warnings, and unverified validation checklists.
- **Local-first CLI** — inspects repositories, indexes nested guidance files in an out-of-checkout SQLite cache, and reviews staged, working-tree, base-branch, or untracked changes offline.
- **Optional web demo** — a static HTML/CSS/JS frontend backed by FastAPI using the exact same Python analysis engine as the CLI, with zero runtime frameworks, CDNs, or analytics.

## Installation

Requires **Python 3.11+** and **Git** on `PATH`.

```sh
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux:        source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install .
```

For development (including tests and Ruff):

```sh
python -m pip install -e ".[dev]"
```

For the optional FastAPI web backend and web tests:

```sh
python -m pip install -e ".[dev,web,web-test]"
```

## Quickstart (CLI)

Run these commands inside a local Git repository with at least one commit:

```sh
repo-triage repo inspect .
repo-triage guidance index .
repo-triage guidance status .
repo-triage guidance show .
repo-triage diff analyze .
repo-triage pr draft . --issue ../issue.md --title "Fix cache expiry"
repo-triage pr draft . --issue ../issue.md --title "Fix cache expiry" --format json --out ../draft.json
```

### Command Reference

```sh
repo-triage --help
repo-triage --version
repo-triage repo inspect [PATH]
repo-triage guidance index PATH [--force] [--database PATH]
repo-triage guidance show PATH [--database PATH]
repo-triage guidance status PATH [--database PATH]
repo-triage diff analyze PATH [--staged] [--base REF] [--include-untracked] [--database PATH]
repo-triage pr draft PATH [--issue ISSUE_FILE] [--title TEXT] [--staged] [--base REF] [--include-untracked] [--format markdown|json] [--out FILE] [--database PATH] [--validation-report checks.json]
```

- **Repository inspection** reports the resolved root, name, branch or detached `HEAD`, short commit hash, and staged/unstaged/untracked change counts.
- **Guidance indexing** discovers supported guidance files, parses changed files, and stores SHA-256 hashes and source-aware sections in SQLite outside the checkout (`%LOCALAPPDATA%\repo-triage-assistant\guidance.sqlite3` on Windows or `$XDG_DATA_HOME/repo-triage-assistant/guidance.sqlite3` on Linux). Pass `--database PATH` to use an isolated database.
- **Diff selection**: `--staged` and `--base REF` are mutually exclusive; `--staged` rejects `--include-untracked`.
- **PR draft output**: prints Markdown by default or JSON v1 with `--format json`. `--out` never overwrites an existing file. Pass `--validation-report checks.json` (an array of `{"command": "...", "outcome": "passed|failed|unknown"}`) to include user-reported, unverified checks.

## Web Demo

The static frontend in `frontend/` posts a `.diff`/`.patch` upload and optional issue text to the FastAPI backend (`repo_triage.web:app`). All parsing, review rules, alignment, and draft rendering run on the server using the same Python modules as the CLI.

### Run Locally

1. Start the FastAPI backend:

   ```sh
   python -m pip install ".[dev,web,web-test]"
   python -m uvicorn repo_triage.web:app --host 127.0.0.1 --port 8000 --no-access-log
   ```

2. Serve the static frontend:

   ```sh
   python -m http.server 5173 --bind 127.0.0.1 --directory frontend
   ```

3. Open `http://127.0.0.1:5173`, click **Load sample** (or drop a `.diff`/`.patch` file exported with `git diff --no-ext-diff --no-textconv --output=changes.diff HEAD`), and click **Analyze diff**.

### Result Views

The web workspace presents six keyboard-navigable tabs backed by the single API response:

- **Overview** — changed file count, review/alignment counts, draft format version, and per-file change summaries.
- **Review** — deterministic findings with severity badges, rule IDs, paths, and line numbers.
- **Issue** — parsed issue sections extracted from Markdown.
- **Alignment** — path matches, missing references, and unverified requirement warnings.
- **PR draft** — escaped Markdown source with copy and download actions.
- **JSON** — structured JSON v1 draft with key highlighting (plain text above 80,000 characters) and download.

### API Endpoints

- `GET /health` — returns service status and package version.
- `GET /docs` and `GET /openapi.json` — interactive OpenAPI documentation and schema.
- `POST /api/analyze` — accepts multipart `diff` (required file) and `issue` (optional text). Returns `review`, `issue`, `alignment`, `warnings`, `markdown`, and `draft`.

```sh
curl -F "diff=@changes.diff" \
  -F "issue=Problem: Cache entries expire late" \
  https://repo-triage-assistant-api.onrender.com/api/analyze
```

### Deployment

1. **Backend (Render)**: deploy from the root `render.yaml` blueprint on Python 3.11+. Set `FRONTEND_ORIGIN` to the exact HTTPS frontend origin (`https://repo-triage-assistant.vercel.app`) without a trailing slash. Verify `/health` before testing uploads.
2. **Frontend (Vercel)**: set the root directory to `frontend`, build command to `node build.mjs`, output directory to `dist`, and `API_ORIGIN` to `https://repo-triage-assistant-api.onrender.com` without a trailing slash. Rebuild after changing `API_ORIGIN`.

## Python API

### Git Diff Extraction

```python
from repo_triage.git.repository import GitRepository

diff = GitRepository().diff("./my-repository", include_untracked=True)
for changed_file in diff.files:
    print(changed_file.change_type, changed_file.path)
    for hunk in changed_file.hunks:
        print(hunk.old_start, hunk.new_start, hunk.additions, hunk.deletions)
```

### Issue Understanding & Alignment

```python
from repo_triage.analysis.issue import understand_issue
from repo_triage.analysis.issue_diff import match_issue_to_diff
from repo_triage.domain.models import IssueDescription
from repo_triage.git.repository import GitRepository

issue = understand_issue(
    IssueDescription(
        title="Retry fails after a timeout",
        body=(
            "## Problem statement\nA timed-out request cannot be retried.\n"
            "## Expected behavior\nA retry starts a new request.\n"
            "## Acceptance criteria\n- A retry succeeds after the timeout.\n"
        ),
    )
)
diff = GitRepository().diff(".", include_untracked=True)
report = match_issue_to_diff(issue, diff)
for finding in report.findings:
    print(finding.finding_id, finding.severity, finding.message)
```

## Security, Privacy, and Limits

- **No code execution or repo mutation**: Git is invoked with argument arrays, `shell=False`, timeouts, bounded output, and hooks/external diff/textconv disabled. The tool never stages, commits, pushes, or opens PRs.
- **Path & input safety**: guidance reads prevent symlink escape; recognized POSIX, Windows drive, rooted backslash, and UNC paths are redacted from extracted hints and drafts.
- **Web upload bounds**: UTF-8 `.diff`/`.patch` files up to **512 KiB**, **100 files**, and **12,000 lines** (full multipart body capped at **576 KiB**). Issues are capped at **10,000 characters** and **100 acceptance criteria**.
- **Web privacy**: uploads are processed temporarily in memory and never saved by the application, nor are raw patch lines returned. Remove secrets before uploading. Infrastructure logs and browser downloads are separate from application storage.
- **CLI draft limits**: up to **500 files**, **5,000 findings**, **200 acceptance criteria**, **100 reported checks**, **10,000 characters** per extracted issue field, **64 KiB** validation files, and **10 MiB** rendered output.

## Architecture

Dependencies point inward toward typed domain models:

- `cli` — Typer command parsing, invocation, rendering selection, and exit codes.
- `domain` — typed models and narrow interfaces.
- `git` — bounded, read-only Git subprocess adapter and diff normalization.
- `guidance` — supported-file discovery, parsing, and SQLite indexing.
- `review` — deterministic rule engine and provenance tracking.
- `analysis` — issue parsing, issue-to-diff matching, and PR draft assembly.
- `output` — Markdown and JSON v1 draft rendering.
- `storage` — SQLite schema and parameterized persistence.
- `web` — optional FastAPI adapter exposing `/health` and `/api/analyze`.
- `frontend/` — self-contained static web UI with local Lucide SVG symbols, Inter/JetBrains Mono variable fonts, and custom SVG artwork.

## Development & Verification

```sh
python -m pytest -v
python -m ruff check . --no-cache
python -m ruff format --check . --no-cache
git diff --check
```

[CI](.github/workflows/ci.yml) runs on pushes and pull requests to `main` using Python 3.11 on Ubuntu with `.[dev,web,web-test]`. See `CODEX_EVIDENCE.md`, `docs/reports/UI_TRANSFORMATION_REPORT.md`, and `docs/reports/FINAL_CHALLENGE_READINESS_REPORT.md` for detailed verification records.

## License

MIT License — see [LICENSE](LICENSE).
