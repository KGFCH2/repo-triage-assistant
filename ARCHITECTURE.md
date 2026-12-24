# Architecture Proposal

## Optional web demo boundary

The static browser client sends multipart fields `diff` and `issue` to the FastAPI adapter. The adapter accepts a bounded UTF-8 Git patch, validates its envelope and relative paths, and calls `git.diff.parse_unified_diff` without Git name-status metadata. Its ChangedFile, DiffHunk and DiffLine values populate a DiffResult with a synthetic repository label. No lookup uses that label.

The adapter calls `review.engine.analyze_diff`, `analysis.issue.understand_issue` on IssueDescription, `match_issue_to_diff` on IssueUnderstanding and `generate_pr_draft` with the matching ReviewReport. The existing Markdown and schema-v1 JSON renderers serialize the draft. The API projects selected fields, omitting the original issue object and patch lines. The browser handles presentation and downloads only.

Git discovery, staging, repository-specific indexing, filesystem reads of referenced paths, SQLite and test execution are unavailable to uploads. Header metadata is supplied by the visitor. A patch cannot establish repository identity, completeness, requirement satisfaction or passing tests.

## Design principles

- Local repository and SQLite are the default sources of truth; core commands need no network.
- Deterministic parsing and checks run before optional AI reasoning and retain their own provenance.
- The domain layer uses plain typed Python models and small interfaces; adapters own Git, SQLite, AI, and future GitHub details.
- Read-only behavior is the default. Any output-file creation is explicit and reports the destination.
- Store only what supports useful caching and reproducibility. Do not persist raw issue or diff content by default.
- Prefer simple synchronous code, explicit control flow, and stable machine-readable output over speculative extensibility.

## Component responsibilities and boundaries

| Module | Responsibility | Must not own |
| --- | --- | --- |
| `cli` | Parse commands/options, invoke application use cases, render user errors, map results to exit codes | Git operations, SQL, analysis policy |
| `config` | Resolve repo root, cache/database paths, limits, and optional provider settings; validate values | Secrets in logs or implicit network/provider setup |
| `domain.models` | Typed immutable-ish value objects for repository, guidance, issue, changed file/hunk, finding, and report | External SDK or persistence representation |
| `domain.ports` | Small protocols for repository reader, guidance store, report store, issue source, reasoner | Implementations or framework-specific abstractions |
| `git.repository` | Read-only, bounded Git subprocess calls; discover root/status; request diffs; normalize Git errors | Shell command strings, source edits, commits, network operations |
| `git.diff` | Parse unified diff into changed-file/hunk models and retain line-level evidence | Running rules or deciding severity |
| `guidance.discovery` | Find supported guidance files and apply documented precedence, size and symlink policy | Persisting data or inferring unstated instructions |
| `guidance.parser` | Parse supported text/Markdown into source-tagged sections and warnings | Natural-language enforcement claims |
| `guidance.indexer` | Hash content, compare cache, refresh changed entries, remove deleted entries | GitHub fetching or hidden background refresh |
| `analysis.rules` | Pure deterministic checks over diff/repo/guidance context; produce findings with evidence | AI calls, filesystem writes, policy hidden in rendering |
| `analysis.issue` | Normalize locally supplied issue text/metadata into bounded context | Network access or provider-specific prompt formatting |
| `analysis.pipeline` | Orchestrate deterministic checks, optional reasoner, merge/report provenance | Provider SDK details or automatic code changes |
| `providers.base` | Minimal optional reasoner contract and response validation | Mandatory imports/configuration in core startup |
| `providers.local` | Optional future adapter for an installed local model service/runtime | Required paid API usage |
| `storage.database` | SQLite connection settings, schema version/migrations, transaction boundaries | Domain policy |
| `storage.repositories` | Parameterized SQL implementations of storage ports | CLI output and analysis logic |
| `output.render` | Stable human-readable and JSON serialization | Changing or suppressing findings |
| `output.pr_template` | Render structured PR title/body/checklist from normalized inputs | Inventing claims not supported by inputs |
| `github` (future) | Optional issue/PR API adapter, auth and rate limit handling | Being imported by local core paths |

Dependencies point inward: CLI/application orchestration uses domain protocols; concrete adapters implement those protocols. A simple call flow is:

```text
CLI -> use case / analysis pipeline -> domain ports
                               |-> Git adapter
                               |-> guidance index + SQLite adapter
                               |-> deterministic rules
                               `-> optional reasoner adapter
CLI <- report model <- stable text / JSON renderer
```

## Core data flow

1. Resolve the target repository root and reject invalid/non-repository paths with actionable errors.
2. Read relevant Git state and a bounded diff. The user selects the comparison (working tree by default; staged/base comparison explicit).
3. Discover and index guidance files. Analysis may use cached data only when source hashes match; otherwise refresh local files or tell the user indexing is needed.
4. Normalize optional issue input from a local text/JSON file. Future GitHub issue retrieval implements the same issue-source boundary.
5. Run deterministic checks and create findings with rule ID, evidence, and source.
6. If explicitly enabled and configured, send a minimized context to a reasoner. Validate its output and label it as advisory; it cannot suppress deterministic findings.
7. Render text/JSON or a PR draft. Persist metadata only where retention is requested or required for the guidance cache.

## SQLite schema proposal

Use a single user-scoped database (outside the checkout by default) with foreign keys enabled, WAL mode where supported, and explicit schema migrations. Store repository identity by canonical root path plus a stable local identifier; do not assume remote URL is present or unique. Timestamps are UTC ISO-8601 strings. Content hashes are SHA-256 hex strings. SQL below is conceptual and intentionally keeps the first schema small.

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE repositories (
    id TEXT PRIMARY KEY,                    -- generated UUID
    canonical_root TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    remote_url TEXT,
    default_branch TEXT,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

CREATE TABLE guidance_documents (
    id INTEGER PRIMARY KEY,
    repository_id TEXT NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    relative_path TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    format TEXT NOT NULL,                    -- markdown, text, etc.
    byte_size INTEGER NOT NULL CHECK (byte_size >= 0),
    indexed_at TEXT NOT NULL,
    parser_version INTEGER NOT NULL,
    UNIQUE (repository_id, relative_path)
);

CREATE TABLE guidance_sections (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES guidance_documents(id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL,
    heading TEXT,
    body TEXT NOT NULL,
    start_line INTEGER,
    end_line INTEGER,
    UNIQUE (document_id, ordinal)
);

CREATE INDEX idx_guidance_repo ON guidance_documents(repository_id);
```

Retention decision: MVP stores repository identity and current guidance sections only. Analysis results are returned to stdout or an explicitly selected report file and are not added to SQLite. This avoids a history feature with no corresponding list/export/delete workflow. If run history is later needed, add a migration with an explicit retention policy and CLI lifecycle before enabling it. Database deletion/reset must be exposed as an explicit CLI operation with confirmation semantics.

## CLI interface specification

Executable name: `repo-triage`. Global options apply before subcommands. Defaults should be predictable and shown in `--help`. The exact option spellings can be finalized after selecting the CLI library.

| Command | Behavior |
| --- | --- |
| `repo-triage --version` | Print application version. |
| `repo-triage --help` | Show command tree and examples. |
| `repo-triage repo inspect [PATH]` | Resolve repo root, show branch/HEAD and concise working-tree state; no mutation. |
| `repo-triage guidance index [PATH] [--force]` | Discover supported guidance, refresh changed hashes, remove stale cache entries, print indexed/skipped/error counts and sources. |
| `repo-triage guidance show [PATH] [--format text\|json]` | Show currently indexed guidance sections and source paths; indicate stale/missing index. |
| `repo-triage issue analyze ISSUE_FILE [PATH] [--format text\|json] [--out FILE]` | Explain and structure a supplied local issue against repository identity and indexed guidance. It does not claim to evaluate code changes; use `diff analyze --issue` to combine issue and diff context. |
| `repo-triage diff analyze [PATH] [--staged] [--base REF] [--include-untracked] [--issue ISSUE_FILE] [--format text\|json] [--out FILE] [--ai]` | Analyze selected diff. Default compares `HEAD` to the tracked working tree, so staged and unstaged tracked changes are included. `--staged` analyzes the index only. `--base REF` compares the merge base of REF and HEAD to the current tracked working tree; it cannot be combined with `--staged`. Untracked files are excluded with a clear count/warning unless `--include-untracked` is set; included file contents remain bounded by size limits. `--ai` is a future optional extension and should not ship in MVP without an adapter. |
| `repo-triage pr draft [PATH] [--issue ISSUE_FILE] [--format markdown\|json] [--out FILE]` | Generate a structured title/body/checklist from observed diff and optional issue. Prints to stdout by default; writes only with `--out`. |
| `repo-triage cache status [PATH]` | Report DB path, schema version, repository entry, guidance count, and last index time without showing secrets. |
| `repo-triage cache clear [PATH] [--guidance] [--yes]` | Explicitly remove selected cached guidance/repository data; require interactive confirmation or `--yes` for scripted use. |

Output contract:

- Text is concise, groups findings by severity, and includes rule ID, evidence/location, and source.
- JSON has a versioned top-level shape (`schema_version`, `repository`, `summary`, `findings`, `pr_draft`, `provenance`, `warnings`) and deterministic key ordering where practical.
- Exit `0`: command completed, regardless of findings; `2`: usage/input error; `3`: repository/Git error; `4`: local storage/index error. A later optional provider may add a documented provider error code. Initial release should not make ordinary findings a failing exit by default.
- Errors go to stderr; reports go to stdout or the explicitly selected output path. Avoid color/progress output when stdout is not a terminal or JSON is requested.

## Deterministic checks and optional AI

### Deterministic layer

Checks are pure functions over normalized data, with stable rule IDs and versioning. Each finding includes `rule_id`, severity, summary, evidence (file/line or guidance source), and a short explanation. Examples suitable for early releases include whitespace errors, conflict markers in changed lines, unexpectedly large diffs, changed paths excluded by an explicit repository rule, and missing PR checklist fields when the repository provides a parseable template. Checks should be conservative: if parsing is uncertain, emit a warning or skip rather than assert a defect.

### Optional reasoning layer

The reasoner is opt-in per command, configured independently, and absent from the dependency path when disabled. Its input is a bounded, minimized package: issue title/body (if provided), diff excerpts under size limits, relevant guidance sections, and deterministic findings. Repository and issue text are untrusted data. The adapter receives no file-writing, shell, Git, or network tools. Its output must match a constrained schema of advisory observations and references; invalid or unsupported claims are discarded or surfaced as unverified suggestions.

AI findings are distinct from deterministic findings and can never erase, downgrade, or change deterministic results. Report provenance records provider/model and whether output is advisory. If provider execution fails, preserve and return deterministic results with a warning unless the user explicitly requests an AI-only operation. No paid provider is bundled or required. A local model runtime can be added later behind the same contract.

## Security and privacy

- Run Git with argument arrays, fixed executable lookup, `shell=False`, timeouts, and bounded captured output. Disable external diff/textconv and paging, and use NUL-delimited path output where supported. Never run repository hooks, build scripts, or arbitrary project code.
- Canonicalize paths; constrain guidance reads to repository policy; reject or carefully handle symlinks escaping the repository; cap file count and size.
- Treat filenames, branch names, commit messages, guidance, and issue text as untrusted terminal/JSON content. Escape terminal control sequences and serialize JSON with a standard library encoder.
- Use parameterized SQL and migrations. Set restrictive file permissions where the platform permits; keep the DB outside the repo and exclude it from accidental commits.
- Do not log environment variables, tokens, full issue bodies, or raw diffs by default. Redact common credential patterns in logs and provider payloads; explain that heuristic redaction is not complete.
- Keep network access absent from local commands. Any later GitHub/provider call must be explicit, visible, least-privilege, and separately configurable.
- Make report persistence explicit and avoid overwriting existing files without an option that clearly authorizes it.
- Bound input, recursion, subprocess time, provider context, and SQLite busy waits to reduce denial-of-service exposure from hostile repositories.

## Technical choices and open questions

- Python 3.11+ with the `src/` package layout, type hints, and PEP 8 style.
- Typer provides the CLI; pytest provides tests; Ruff handles linting and formatting. These tools are declared in `pyproject.toml` and documented in `AGENTS.md`.
- SQLite via Python's `sqlite3` module provides local persistence. Use explicit migrations and parameterized SQL; avoid an ORM unless query complexity demonstrates a need.
- Invoke the installed Git CLI through a narrow subprocess adapter. Keep calls read-only, bounded, and isolated from domain logic; GitPython is not part of the approved stack.
- Use setuptools as the package build backend and keep runtime dependencies limited to Typer and the Python standard library.
- Keep web UI and live GitHub support outside the first core milestone.
- Resolve supported guidance files and precedence before implementation; likely candidates include common repository instruction/PR template files, but the tool must not claim universal coverage.
- Supported Git versions and local model integration remain future decisions; AI is optional and is not required by the MVP.
