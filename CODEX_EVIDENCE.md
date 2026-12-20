# Codex Evidence Log

Record work performed on this project without inferring unavailable model metadata or claiming unrun checks. Use `Not exposed` when the session does not provide a reasoning-effort value. Use `No commit` until a real commit hash exists.

## Completed work

### Task 01 — Initial planning

- **Lifecycle stage:** Planning and design
- **Task description:** Analyzed project requirements and prepared the initial plan, modular architecture, SQLite schema, CLI specification, roadmap, validation strategy, and risk register.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** No selectable or reported effort value was exposed in the session; none is inferred.
- **Changes generated:** `PLAN.md`, `ARCHITECTURE.md`
- **Tests performed:** No software tests; planning artifacts only.
- **Git commit hash:** No commit
- **Outcome:** Initial planning deliverables completed for review.

### Task 02 — Architecture validation and planning review

- **Lifecycle stage:** Design review
- **Task description:** Critically reviewed schedule feasibility, module boundaries, schema, CLI behavior, local-first operation, security/privacy, test coverage, dependencies, and lifecycle coverage. Clarified diff semantics and narrowed MVP persistence/scope.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** No selectable or reported effort value was exposed in the session; none is inferred.
- **Changes generated:** Updated `PLAN.md` and `ARCHITECTURE.md` with lifecycle coverage, MVP simplification, default diff semantics, cache-only persistence, and Git subprocess controls.
- **Tests performed:** `git diff --check` (passed; no whitespace errors). No application tests; no application code existed.
- **Git commit hash:** No commit
- **Outcome:** Review completed; approval requested before implementation.

### Task 03 — Establish project foundation

- **Lifecycle stage:** Development setup
- **Task description:** Established contributor instructions, package metadata, ignore rules, evidence log, and minimal source/test directories without adding application functionality.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** No selectable or reported effort value was exposed in the session; none is inferred.
- **Changes generated:** `AGENTS.md`, `pyproject.toml`, `.gitignore`, `README.md`, `CODEX_EVIDENCE.md`, `src/repo_triage/__init__.py`, and `tests/.gitkeep`.
- **Tests performed:** TOML metadata parse passed; `pip install --dry-run --no-deps --no-build-isolation .` passed and recognized package metadata; `git diff --check` passed. `pytest` ran but collected no tests (exit status 5). Ruff commands were attempted but Ruff is not installed in the environment.
- **Git commit hash:** No commit
- **Outcome:** Foundation scaffold created; no application behavior implemented.

### Task 03.1 — Foundation validation and environment setup

- **Lifecycle stage:** Development setup and validation
- **Task description:** Installed the project editable with its configured development extras, added a package import smoke test, and validated formatting, linting, tests, imports, package metadata, and repository diff state.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** No selectable or reported effort value was exposed in the session; none is inferred.
- **Changes generated:** Added `tests/test_package.py`; configured pytest to import from `src`; Ruff-formatted `src/repo_triage/__init__.py`; installed the project and development extras into the workspace `.venv` in editable mode.
- **Tests performed:** `ruff check .` passed; `ruff format --check .` passed after formatting; `pytest` passed (1 test); editable package import and `pip show` passed; `git diff --check` passed. Initial default isolated installation could not resolve the package index in the sandbox; installation succeeded after authorized network access with build isolation disabled and the workspace as the temporary directory.
- **Git commit hash:** No commit
- **Outcome:** Local editable installation and requested validation completed. No application functionality was implemented.

### Task 03.2 — Final architecture consistency check

- **Lifecycle stage:** Design review and validation
- **Task description:** Aligned the architecture's technical choices with the approved Python, Typer, pytest, Ruff, SQLite, and Git CLI stack; checked the earlier foundation validation record for accuracy.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** No selectable or reported effort value was exposed in the session; none is inferred.
- **Changes generated:** Updated the technical choices section of `ARCHITECTURE.md` and added this evidence entry. No dependencies or application behavior changed.
- **Tests performed:** `python -m pytest` passed (1 test); `python -m ruff check .` passed; `python -m ruff format --check .` passed; `git diff --check` passed.
- **Git commit hash:** No commit
- **Outcome:** Technology decisions are aligned across `AGENTS.md`, `ARCHITECTURE.md`, and `pyproject.toml`.

### Task 04 — Core CLI and Git repository inspection

- **Lifecycle stage:** Development and testing
- **Task description:** Implemented the initial Typer CLI and a read-only Git subprocess adapter for resolving and inspecting local working trees.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** Git subprocess safety, porcelain status parsing, and CLI edge cases warranted careful reasoning; the session did not expose a selectable effort value, so none is claimed.
- **Changes generated:** Added `src/repo_triage/cli.py`, `src/repo_triage/git/__init__.py`, and `src/repo_triage/git/repository.py`; centralized package version in `src/repo_triage/__init__.py`; configured dynamic version and the `repo-triage` console entry point in `pyproject.toml`; added CLI and adapter coverage in `tests/test_cli.py` and `tests/test_git_repository.py`; refreshed `README.md` with supported CLI usage.
- **Tests performed:** `python -m pip install -e ".[dev]"` succeeded. `python -m pytest -v` passed (24 tests); `python -m ruff check .` passed; `python -m ruff format --check .` passed; installed `repo-triage --help`, `--version`, and `repo inspect .` commands succeeded; `git diff --check` passed. Coverage includes paths with spaces/Unicode and an unchanged Git index after inspection. Early test runs exposed a Typer argument declaration issue and a Windows-incompatible newline filename fixture; both were corrected before the passing run.
- **Git commit hash:** No commit
- **Outcome:** Local repository inspection works without modifying repository contents or Git state. Indexing, diff analysis, persistence, AI, and web functionality remain unimplemented.

### Task 04.1 — CLI engineering review and security audit

- **Lifecycle stage:** Security review and validation
- **Task description:** Independently reviewed subprocess safety, Git status parsing, CLI behavior, packaging, path handling, read-only behavior, and platform considerations; added targeted tests for identified gaps.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** This audit covers process boundaries, environment influence, Git porcelain semantics, and cross-platform edge cases; careful reasoning is appropriate, but no concrete effort selector was exposed.
- **Changes generated:** README now documents install and actual commands. The adapter clears external-diff and trace environment overrides while retaining normal Git configuration, caps accepted Git output and error detail, and enforces pager/fsmonitor/optional-lock settings. Tests now cover paths containing spaces and Unicode, missing Git at the CLI, timeouts, output-limit rejection, environment overrides, rename counting, and index immutability.
- **Tests performed:** `python -m pytest -v` passed (24 tests); `python -m ruff check .` passed; `python -m ruff format --check .` passed; `git diff --check` passed. Windows console commands for help, version, and repository inspection succeeded. Unix execution was not available in this environment.
- **Review finding:** The 10 MiB output check happens after `subprocess.run(capture_output=True)` returns, so returned output is capped but peak memory is not strictly bounded for exceptionally large Git status output. A streaming subprocess reader would be needed for a hard memory cap and should be considered before repositories with extremely large status output are supported.
- **Git commit hash:** No commit
- **Outcome:** Review and targeted coverage completed. The post-capture memory limitation was carried forward to Task 04.2 for resolution.

### Task 04.2 — Enforce bounded Git subprocess output

- **Lifecycle stage:** Development, security hardening, and testing
- **Task description:** Replaced post-capture output checks with bounded streaming collection for Git child processes, including safe timeout and overflow termination.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** Cross-platform pipe draining, byte accounting across stdout/stderr, process termination, and timeout cleanup require careful reasoning; the session did not expose a specific effort value.
- **Changes generated:** Updated `src/repo_triage/git/repository.py` to use `subprocess.Popen` with argument arrays and `shell=False`, concurrently drain stdout/stderr on reader threads (needed for Windows pipe behavior), retain at most the configured combined byte limit, terminate then kill on output overflow or timeout, and decode bounded results after cleanup. Added configurable output limit and focused process tests.
- **Tests performed:** `python -m pytest -v` passed (29 tests); `python -m ruff check .` passed; `python -m ruff format --check .` passed; `git diff --check` passed. Tests cover below-limit, exact-limit, over-limit, child termination, timeout, stderr capture, combined stream limits, and existing repository inspection cases. Validation ran on Windows.
- **Git commit hash:** No commit
- **Outcome:** Peak retained stdout/stderr data is bounded to the configured combined limit plus fixed-size reader chunks; the child is terminated when excess output is observed. CLI behavior and repository inspection tests remain passing.

### Task 04.2 review — Concurrent pipe collection

- **Lifecycle stage:** Security review and regression validation
- **Task description:** Re-reviewed reader synchronization, shared byte accounting, Windows termination and pipe closure, thread joins, timeout/overflow ordering, and stream-close deadlock behavior.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** The review concerns concurrency and process cleanup across Windows pipe semantics; the session did not expose a selectable effort setting.
- **Changes generated:** Named stdout/stderr reader threads for diagnosability and added assertions that both reader threads stop after output-limit and timeout termination. Documented timeout precedence when its deadline is observed before overflow.
- **Tests performed:** `python -m pytest -v` passed (29 tests); `python -m ruff check .` passed; `python -m ruff format --check .` passed; `git diff --check` passed.
- **Git commit hash:** No commit
- **Outcome:** Shared locking ensures total retained stdout/stderr buffers never exceed the configured byte budget. Each reader holds only one fixed-size chunk while draining; excess bytes are discarded and trigger termination. No race, deadlock, or cleanup issue was reproduced.

### Task 05.1 - Repository guideline discovery and parsing

- **Lifecycle stage:** Development, security review, and validation
- **Task description:** Added bounded local discovery of supported repository guidelines and configuration files, source-aware Markdown parsing, inert metadata extraction for supported configuration formats, and in-memory orchestration.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** Symlink containment, deterministic bounded scanning, Markdown section ranges, and safely treating configuration as data require careful reasoning; the session did not expose a selectable effort value.
- **Changes generated:** Added `src/repo_triage/guidance/{__init__.py,models.py,discovery.py,parser.py,indexer.py}` and `tests/test_guidance.py`. Added `GitRepository.resolve_root()` and reused it in inspection so guidance discovery shares repository-root resolution without duplicating Git logic. Discovery skips common generated directories, reads only bounded UTF-8 files, detects duplicate targets, and reports recoverable warnings. Parsing retains paths, headings, hierarchy, file format, and 1-based line spans.
- **Engineering decisions and limitations:** Markdown, TOML, JSON, and ESLint JSON are parsed as data. ESLint YAML and JavaScript/TypeScript config files are discovered and reported as inventoried but uninterpreted; no project configuration or scripts are executed. The initial indexer builds an in-memory snapshot only; SQLite caching, AI, and diff analysis remain out of scope. Symlink escape regression tests were skipped because this Windows environment does not grant symlink creation privileges; the implementation checks resolved file targets and does not traverse symlink directories.
- **Tests performed:** `python -m pytest -v` passed (48 passed, 2 skipped; symlink creation unavailable). `python -m ruff check .` passed. `python -m ruff format --check .` passed. `git diff --check` passed. Tests use temporary Git repositories and include standard/nested discovery, ignored directories, file/count limits, invalid UTF-8, unreadable files, Markdown hierarchy and ranges, config metadata, malformed/unsupported formats, and in-memory orchestration.
- **Git commit hash:** No commit
- **Outcome:** Local guideline discovery and source-aware parsing are implemented without new dependencies or persistent writes. Symlink-target behavior is covered in code but its positive escape tests could not execute under the current Windows privilege restrictions.

### Task 05.1 review - Guideline discovery and parser security

- **Lifecycle stage:** Engineering review, security validation, and regression testing
- **Task description:** Reviewed nested `AGENTS.md` discovery, symlink containment, Markdown provenance, bounds, deterministic ordering, duplicate handling, error recovery, and non-execution of configuration files.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** This review checks filesystem boundary behavior and parser edge cases; the session did not expose a selectable effort value.
- **Changes generated:** Added platform-independent mocked tests for external file and directory symlink targets, duplicate resolved targets, stable ordering, and exact file-count/file-size limits. Added a recoverable warning for parser recursion errors rather than allowing deeply nested input to escape the parser.
- **Review findings:** Nested `AGENTS.md` files are discovered under traversed directories; ignored build/cache directories are pruned. File symlinks are resolved and checked against the repository root before reading; symlink directories are pruned before traversal. Resolved-target deduplication prevents reading aliases twice. Markdown ranges are 1-based and end before the next peer/ancestor heading; child sections retain their full hierarchy. TOML/JSON are parsed as inert data, and JavaScript/TypeScript and YAML ESLint configurations are not interpreted or executed.
- **Tests performed:** `python -m pytest -v` passed (54 passed, 2 skipped). The two native symlink tests still skip because Windows returned WinError 1314 when creating links; the new mocked escape tests passed on Windows and directly verified both file and directory containment behavior. `python -m ruff check .`, `python -m ruff format --check .`, and `git diff --check` passed.
- **Git commit hash:** No commit
- **Outcome:** Review issues were addressed with regression coverage. No SQLite, AI, diff, or other application functionality was added.

### Task 05.2 - SQLite guideline indexing and cache

- **Lifecycle stage:** Development, integration testing, and local CLI validation
- **Task description:** Implemented a user-local SQLite cache for discovered repository guidance, incremental SHA-256 indexing, change status, indexed section display, and CLI commands.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** This task combines persistence schema design, transaction safety, incremental invalidation, CLI behavior, and local data privacy; the session did not expose a selectable effort value.
- **Changes generated:** Added `src/repo_triage/storage/{__init__.py,database.py,repositories.py}` with schema migration 1, foreign keys, WAL mode where available, bounded SQLite busy wait, corruption errors, and parameterized queries. Expanded `guidance.indexer` to hash documents, skip parsing unchanged content, persist changed/new files, remove deleted documents and sections, provide status counts, and retain the existing in-memory snapshot API. Added `guidance index`, `guidance show`, and `guidance status` with optional `--database` and `--force`; updated README usage and added `tests/test_storage.py` plus CLI coverage.
- **Engineering decisions:** Database defaults to a per-user platform data directory outside the checkout. It stores repository metadata, file hashes/format/size and parser version, and parsed section content/provenance; it does not duplicate raw source files or retain parser metadata that is not needed for display. New/changed/deleted document updates and section replacement share one transaction. Status discovers and hashes current files but does not parse them. An incomplete scan caused by the file-count cap or directory scan errors does not delete cached files that may simply have been omitted.
- **Tests performed:** `python -m pytest -v` passed (68 passed, 2 skipped; pre-existing native symlink creation cases skipped because Windows denied symlink creation). `python -m ruff check .`, `python -m ruff format --check .`, and `git diff --check` passed. Installed CLI smoke test passed for `--version`, `guidance index`, `guidance show`, `guidance status`, and `repo inspect` using a disposable temporary Git repository and database. Editable installation succeeded with `python -m pip install --no-build-isolation -e ".[dev]"`. The normal build-isolated install attempt could not resolve PyPI because network access is unavailable in this environment.
- **Coverage:** Schema and foreign keys; initial and repeated indexing; proving unchanged files are not reparsed; modifications/additions/deletions; stale section removal; incomplete scan retention; transaction rollback; multiple repositories; database reopen persistence; missing-index and corruption errors; CLI output and repository error handling.
- **Limitations:** Only schema version 1 exists so far; future schema changes need a new migration. `guidance show` displays the last stored snapshot and does not refresh it; use `guidance status` to find pending changes and `guidance index` to refresh. ESLint YAML and JavaScript/TypeScript configuration remains inventoried but uninterpreted as established in Task 05.1.
- **Git commit hash:** No commit
- **Outcome:** Local persistent indexing works without additional runtime dependencies or network access. No AI, diff analysis, PR drafting, or web functionality was added.

### Task 05.2.1 - SQLite, installation, and Git synchronization review

- **Lifecycle stage:** Engineering review, operational validation, and release-readiness check
- **Task description:** Audited SQLite integrity and concurrency behavior, installation metadata, and local Git ancestry before any commit.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** The review checks transactional persistence, package build isolation, and Git history integrity; the session did not expose a selectable effort value.
- **Changes generated:** Added a concurrent initial-index regression test covering two repositories creating/updating one SQLite database simultaneously.
- **SQLite findings:** Foreign keys are enabled on every connection; document deletion cascades to sections. Schema version 1 is applied transactionally and newer versions fail with an upgrade message. Index updates use `BEGIN IMMEDIATE`, commit as one unit, and roll back on insertion failure. The database uses WAL when available and a five-second SQLite busy timeout; concurrent writers serialize and the new regression test passes. SHA-256 comparison skips unchanged parsing. Database errors are surfaced without deleting or silently recreating corrupt data. Multiple canonical repository roots remain isolated by unique repository keys.
- **Installation findings:** `pyproject.toml` declares the required setuptools build backend (`setuptools>=77`), project metadata, dynamic package version, `repo-triage = repo_triage.cli:app`, Typer runtime dependency, and pytest/Ruff development-only dependencies. SQLite uses the standard library; no GitPython or other unnecessary runtime dependency is declared. The normal isolated editable-install attempt failed because build isolation could not resolve PyPI's setuptools while network name resolution was unavailable. Installation then succeeded with the already-installed setuptools using `python -m pip install --no-build-isolation -e ".[dev]"`; this is an environment/network issue, not a package metadata or entry-point failure. `pip check` reported an unrelated pre-existing environment conflict: installed `google-genai` requires `pydantic>=2.12.5,<3`, while this environment has pydantic 2.10.3.
- **Git history findings:** `main` tracks `origin/main`; both point to `d6fea71` (`feat: add repository guideline discovery and parsing`). The requested full commit `d6fea712ef248104c00e8c7f9961c60af6b08fed` exists, and `git merge-base --is-ancestor ... HEAD` exited 0. `origin` points to the requested GitHub repository. No fetch was performed, so this confirms the local tracking ref/history, not whether GitHub received newer commits after the last local fetch. The working tree contains uncommitted Task 05.2 changes; no history repair is needed.
- **Tests performed:** `python -m pytest -v` passed (69 passed, 2 skipped; native Windows symlink tests remain skipped due to WinError 1314). `python -m ruff check .`, `python -m ruff format --check .`, and `git diff --check` passed. The storage-only suite passed (12 tests), including concurrent indexing, rollback, cascade deletion, corruption, and persistence after reopening.
- **Git commit hash:** No commit
- **Outcome:** SQLite behavior and local ancestry are consistent with the approved design. No commit, push, fetch, force-push, Git reinitialization, or history rewrite was performed.

## Entry template

### Task 06.1 — Git diff extraction and parsing engine

- **Lifecycle stage:** Development, integration testing, and CLI regression validation
- **Task description:** Added bounded read-only extraction of tracked Git diffs, optional untracked-file inclusion, and parsing into typed normalized file, hunk, and line objects.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** The task involves safe subprocess reuse, untrusted path handling, output and memory bounds, and strict diff parsing; the session did not expose a selectable effort value.
- **Changes generated:** Added `src/repo_triage/domain/{__init__.py,models.py}` and `src/repo_triage/git/diff.py`; extended `src/repo_triage/git/repository.py`; added `tests/test_diff.py`; documented the Python API and limitations in `README.md`.
- **Engineering decisions:** Reused `GitRepository` root resolution and its existing subprocess timeout, shell-free argument execution, environment hardening, and concurrent bounded stdout/stderr collection. Git's NUL-delimited name-status output is authoritative for paths and change kinds, avoiding ambiguity for spaces, Unicode, and rename pairs. Unified hunks are validated against declared old/new line counts; malformed or truncated input raises an error. Optional untracked content is read only after lexical and resolved-path containment checks; symlinks are represented by their link text without dereferencing their targets. Binary content is identified and not interpreted as text. File, byte, untracked-file, and line limits are enforced.
- **Tests performed:** `python -m pytest -v` passed (93 passed, 2 skipped). The two skipped tests are existing native symlink-creation tests blocked by Windows WinError 1314; platform-independent mocked symlink containment tests passed. Diff-specific tests passed (24 passed). `ruff check .`, `ruff format --check .`, and `git diff --check` passed. `python -m ruff` could not run because Ruff is not installed in the active Python 3.11 environment; the available `ruff` executable ran both checks successfully. Existing CLI `--help`, `--version`, and `repo inspect .` passed through Typer's `CliRunner`; direct `repo-triage` invocation was unavailable because the package is not installed and its script is not on PATH.
- **Coverage:** Added, modified, deleted, renamed, staged, unstaged, base-reference, and optional untracked changes; binary and empty files; Unicode and spaced paths; multiple hunks and line numbering; malformed/truncated input; byte/file/line bounds; unusual repository paths; and checks that source files and the Git index remain unchanged.
- **Limitations:** There is no diff CLI command or semantic review engine. Default comparisons require an existing `HEAD`; staged-only comparison works in an unborn repository. Combined merge diffs are rejected. Git tracks untracked files separately from its diff output, so they are excluded unless requested; unreadable or escaping untracked paths are skipped with warnings. Git subprocess output remains capped at the adapter's configured combined stdout/stderr limit.
- **Git commit hash:** No commit
- **Outcome:** The local diff extraction and parsing foundation is implemented and validated without AI, network access, SQLite changes, or Git state mutation.

#### Task 06.1 independent engineering and security review

- **Review scope:** Git comparison semantics, parser correctness, path handling, subprocess bounds, resource limits, regression coverage, and existing CLI/guidance boundaries.
- **Review changes:** No application code or tests were changed during the review. This evidence entry records findings only.
- **Findings:** Default `git diff HEAD` includes staged and unstaged tracked content; `--cached` isolates staged content; explicit base references resolve to a commit ID before use. NUL-delimited name-status metadata preserves normal Unicode, whitespace, and rename paths. Hunk counting and old/new line numbering are validated against real-repository tests. The adapter uses the existing shell-free bounded subprocess runner, timeout, disabled external diff/text conversion, and bounded error text. File, line, and per-file limits are present.
- **Defects requiring approval before fixes:** (1) `_read_untracked_file` has a filesystem TOCTOU window: it resolves and checks containment, then opens the resolved path by name; a concurrent replacement with a symlink/reparse point could cause an outside target to be followed. Recommend opening without following links where supported and validating the opened handle's canonical target, with platform-specific Windows handling and a race regression test. (2) `parse_unified_diff` without `file_metadata` cannot infer paths for Git's normal binary patch format, which lacks `---`/`+++` headers; the adapter path works because it always supplies NUL metadata, but the standalone parser does not fulfill its binary parsing capability. Recommend parsing the `diff --git` path pair as fallback metadata and adding binary parser fixtures. (3) Git subprocess output is decoded as UTF-8 with replacement, so non-UTF-8 path/content bytes are silently altered; standard Unicode paths are covered, but arbitrary POSIX byte names are not lossless. Recommend preserving undecodable bytes with `surrogateescape` or surfacing an explicit warning, plus an invalid-byte fixture.
- **Additional coverage gaps:** Rename detection with content changes; deletion-only and zero-count hunk boundary assertions; direct parser test for binary diff with and without metadata; symlink/reparse replacement race; invalid UTF-8 tracked diff output; Git conflict/unmerged index behavior; and mutation between metadata and patch subprocess calls. The last condition may result in a clean parse error due to inconsistent snapshots, but it is not currently exercised.
- **Validation performed:** `python -m pytest -v tests/test_diff.py tests/test_git_repository.py` passed (37 passed). The earlier Task 06.1 full-suite result was 93 passed, 2 skipped; no files other than this evidence log were changed during the review. `git diff --check` passed. Direct binary-parser reproduction confirmed `DiffParseError: File paths are required when name-status metadata is omitted.`
- **Review outcome:** Core tracked extraction behavior and ordinary parser cases are supported by the tests. The untracked-file containment race is a security concern, and standalone binary parsing plus lossless decoding are concrete correctness gaps. Minimal remediations are proposed above; no fixes have been applied pending approval.

### Task 06.1.1 — Resolve diff parser review findings

- **Lifecycle stage:** Defect remediation, regression testing, and CLI validation
- **Task description:** Improved rename and fallback path metadata, preserved undecodable Git stdout bytes, and added standalone Git binary-patch framing and validation.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** The changes touch untrusted Git output decoding, filename normalization, binary patch framing, and compatibility of the existing adapter; the session did not expose a selectable effort value.
- **Changes generated:** Updated `src/repo_triage/git/diff.py` and `src/repo_triage/git/repository.py`; expanded `tests/test_diff.py`; documented byte handling and standalone binary parsing in `README.md`.
- **Fixes:** Rename `rename from`/`rename to` metadata now takes precedence over file headers, and `diff --git` header paths provide fallback metadata for header-only and binary changes. Subprocess stdout decodes with UTF-8 `surrogateescape`; parser size checks round-trip those bytes, and untracked text preserves undecodable bytes with surrogate escapes. The adapter reports warnings for undecodable Git paths/content. Binary marker and binary patch section framing are validated without decoding or treating payload data as source lines; missing, malformed, and truncated sections fail explicitly.
- **Tests performed:** `python -m pytest -v` passed (108 passed, 2 skipped). The skips are existing Windows symlink-creation tests blocked by WinError 1314. Diff-focused suite passed (39 passed). `ruff check .`, `ruff format --check .`, and `git diff --check` passed. The requested `python -m ruff` forms could not run because Ruff is absent from the active Python 3.11 environment; the available `ruff` executable completed both checks successfully. CLI `--help`, `--version`, `repo inspect`, `guidance index`, `guidance show`, and `guidance status` all exited successfully through Typer's `CliRunner`; guidance commands used a temporary database.
- **Coverage:** Modified real Git renames with Unicode paths; rename metadata fixtures; deletion after rename; deleted paths; standalone quoted binary file markers; fixture and Git-generated `GIT binary patch` blocks; malformed and truncated binary markers/sections; invalid UTF-8 in subprocess stdout, name metadata, tracked diff content, and untracked content; warning emission and byte round-tripping; prior existing staging, extraction, limit, and read-only behavior.
- **Limitations:** Surrogate-escaped strings preserve original bytes but may not render as Unicode; callers should escape them for terminal or interchange output. Binary patch framing is validated, but payload compression/base85 content is intentionally not decoded or verified. The untracked-path TOCTOU concern from the prior review was outside the three findings specified by Task 06.1.1 and remains open for a separate targeted security fix.
- **Git commit hash:** No commit
- **Outcome:** The three Task 06.1.1 findings have targeted fixes and regression coverage. No Git index, source repository files, commits, or branches were modified by the diff extraction behavior; no commit or push was made.

### Task 06.1.2 — Final security and consistency review

- **Lifecycle stage:** Security review, consistency hardening, regression testing, and CLI validation
- **Task description:** Investigated concurrent repository mutation, binary patch framing, and surrogate-escaped data handling across parser, CLI error output, and JSON serialization.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** This review crosses Git process boundaries, filesystem race behavior, binary input validation, and output encoding; the session did not expose a selectable effort value.
- **Changes generated:** Extended `src/repo_triage/git/repository.py`, `src/repo_triage/git/diff.py`, `tests/test_diff.py`, and `tests/test_cli.py`; clarified consistency behavior in `README.md`.
- **Consistency decision:** Git has no read-only atomic snapshot for a mutable index and working tree. Comparisons now pin existing HEAD/base references to resolved commit IDs, and the adapter collects bounded name-status metadata before and after patch capture. A changed file set or status produces an actionable retry error. This catches ordinary concurrent mutations but cannot guarantee atomicity if files change in place while Git reads them, or if a transient change returns to the same metadata state.
- **Security and framing review:** Untracked regular files are opened with `O_NOFOLLOW`/nonblocking flags where supported, then the opened descriptor identity is checked against a fresh in-repository resolution before reading. A mocked replacement test confirms a substituted external file is rejected before its bytes are read. Binary patch sections remain opaque; framing checks validate section headers, payload line alphabet and encoded lengths, and reject malformed/truncated sections. Surrogate escapes remain ASCII-escaped by the CLI error renderer; Python's default JSON serializer escapes them and round-trips the value. No application JSON output command exists yet.
- **Tests performed:** `python -m pytest -v` passed (112 passed, 2 skipped; native Windows symlink creation remains unavailable due to WinError 1314). Diff and CLI focused suites passed (61 passed). `ruff check .`, `ruff format --check .`, and `git diff --check` passed. `python -m ruff check .` and `python -m ruff format --check .` could not run because Ruff is not installed as a module in the active Python 3.11 environment; the available `ruff` executable passed both checks. CLI `--help`, `--version`, `repo inspect`, and guidance `index`, `show`, and `status` smoke commands all exited successfully via Typer's `CliRunner`, with guidance using a temporary database.
- **Limitations:** A fully atomic working-tree snapshot is not practical through the current read-only Git CLI workflow; use a filesystem snapshot or quiesce edits if strict point-in-time consistency is required. Descriptor identity checks mitigate final-component replacement, but portable race-free traversal of all parent components differs by operating system; a hostile process concurrently replacing directory components remains a platform-specific limitation. Binary payload compression/base85 content is not decoded or semantically verified, only its framing is checked. Surrogate-escaped text should be escaped by consumers before display or interchange.
- **Git commit hash:** No commit
- **Outcome:** Added bounded detection of common diff collection races, safe output handling for surrogate escapes, tighter binary framing validation, and an untracked-file replacement regression test. No commit or push was made.

## Entry template

### Task <number> — <short name>

- **Lifecycle stage:**
- **Task description:**
- **Model used:**
- **Reasoning effort used:**
- **Reason for selecting that effort:**
- **Changes generated:**
- **Tests performed:**
- **Git commit hash:**
- **Outcome:**
