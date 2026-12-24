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

### Task 06.5 — Deterministic pull request drafts

- **Lifecycle stage:** Implementation, testing, independent code review, and documentation
- **Task description:** Added pure PR draft assembly, Markdown and versioned JSON renderers, and the local `pr draft` command.
- **Model used:** GPT-6 (session model identification)
- **Reasoning effort used:** Not exposed
- **Reason for selecting that effort:** The work required reviewing existing model boundaries, privacy controls, and adversarial rendering cases. No selectable effort value was exposed.
- **Changes generated:** Added `src/repo_triage/analysis/pr_draft.py`, `src/repo_triage/output/__init__.py`, `src/repo_triage/output/pr_template.py`, `tests/test_pr_draft.py`, and `tests/test_pr_template.py`. Updated `src/repo_triage/analysis/__init__.py`, `src/repo_triage/cli.py`, `tests/test_cli.py`, and `README.md`.
- **Implementation decisions:** Reused the existing diff, issue, review and alignment APIs. Draft models retain selected issue fields, file metadata and concise findings, excluding original issue bodies and raw source evidence. Titles and ordering are deterministic. Markdown escapes untrusted text and JSON uses an explicit versioned projection without the repository root. The default review discloses omitted guidance checks. Explicit guidance databases are opened read-only without initialization or migrations and may be stale. Output files must be newly created.
- **Validation provenance:** Recommended checks are unchecked. User-reported outcomes are labeled unverified. No independent test results are inferred or executed by the generator.
- **Tests performed:** Final `python -m pytest -q` passed with 193 passed and 2 skipped in 79.48 seconds. The two existing guidance symlink tests were skipped because Windows denied symlink creation with WinError 1314. Ruff lint and formatting checks passed, with 41 files formatted. `git diff --check` passed. Installed CLI version, repository inspection, draft help and JSON generation succeeded.
- **Independent review:** Checked path traversal and Windows-rooted paths, bounded inputs, Markdown/HTML and control-character escaping, surrogate handling, root redaction, read-only database access, output-file overwrite protection and Git index preservation. Added regression coverage for these cases.
- **Limitations:** Drafts do not establish semantic completion or independently verify tests. Guidance from an explicitly supplied cache can be stale. Selected issue fields and reported commands may contain sensitive information and should be reviewed before sharing. Output is bounded after rendering. The command inherits the existing diff extraction consistency limits.
- **Git commit hash:** No commit
- **Outcome:** Implemented and validated locally. No staging, commit or push was performed.

### Phase 2 — Targeted QA remediation

- **Lifecycle stage:** Security remediation and regression validation
- **Model used:** GPT-6 (session model identification)
- **Reasoning effort:** Not exposed
- **Changes:** Disabled configured Git clean/process drivers for inspection, blocked Git transports and lazy fetch, and avoided dirty-submodule inspection. Rejected staged-only selection with untracked inclusion. Removed raw diagnostic text and rejected paths from shareable issue/diff warnings. Bound review reports to a SHA-256 fingerprint of the complete normalized diff.
- **Validation:** `python -m pytest -q` passed with 199 passed and 2 skipped in 98.96 seconds. The two existing symlink tests were skipped because Windows denied symlink creation (WinError 1314). Ruff lint and formatting checks and `git diff --check` passed.
- **Security probes:** Controlled clean/process filter fixtures passed without creating their execution marker. Repeated private-heading and absolute-path probes found no disclosure in Markdown, JSON or alignment warnings. Conflicting staged/untracked options were rejected. Matching review fingerprints were accepted and mismatched ones rejected.
- **Limitations:** Filter transformations and dirty submodule worktrees are omitted from inspection. Filter configuration is inspected before each relevant Git command, so concurrent changes to Git configuration remain a race. Selected issue fields and explicitly reported commands are still included in drafts and should be reviewed before sharing.
- **Git commit hash:** No commit
- **Outcome:** All four reported findings were addressed locally. No staging, commit or push was performed.

### Phase 2.3 — Privacy remediation and regression validation

- GPT-6.3-astra. Reasoning effort was not exposed.
- Reused the issue redactor for labeled problem statements and each guidance heading before joining the hierarchy. Preserved original issue input and relative guidance references. Replaced raw draft output filesystem errors with path-free messages and retained exit code 2.
- Added eight cases in tests/test_issue.py and tests/test_cli.py and strengthened the existing exclusive-create test. Covered POSIX, drive and UNC paths in sentences, indexed AGENTS.md headings, Markdown and JSON, and simulated permission, invalid destination and other write failures. A real repeated write preserved the existing file.
- The project environment ran `python -m pytest -v` with 214 passed and 2 skipped in 253.27 seconds. Windows denied native file and directory symlink creation (WinError 1314). Ruff lint and format checks with --no-cache passed across 42 files. Git diff whitespace checks passed.
- Redaction removes the rest of a matching line and does not detect arbitrary secrets. Original issue and cached guidance content remain private inputs. No Git adapter changes or commit.

### Local MVP completion — Integration and release readiness

- Security review and regression validation with GPT-6.3-astra. Reasoning effort was not exposed. No project commit.
- Confirmed Phase 2.3 redaction and exclusive output handling. Extended redaction to guidance display, including nested headings repeated in parent content, and application error diagnostics. Replaced input read errors with fixed guidance. Successful repository inspection still displays local identity.
- A same-size edit with unchanged file timestamp produced a native patch but an empty adapter diff. Preserving the original index timestamp on the private copy restored the patch. Added a regression and checked original index bytes. The live worktree is still mutable.
- Independent disposable Git probes injected clean and process settings immediately before status and name-status. All four isolated calls avoided the marker and native controls triggered it. Compared index bytes across stale-stat, staged and unstaged inspections. Checked incompatible flags, provenance mismatch, existing outputs and missing directories.
- Exercised empty and mixed diffs, added, renamed, deleted, binary and Unicode paths with spaces, incomplete, malformed, duplicate and oversized issues, stale and missing guidance, path privacy, Markdown escaping and repeatable JSON. The project launcher passed 11 help checks and six workflow commands outside the checkout.
- Windows Python 3.11 project environment, python -m pytest -v, 217 collected, 215 passed, zero failures, two skips in 239.20 seconds. Windows denied native file and directory symlink creation with WinError 1314 at tests/test_guidance.py lines 121 and 138. Ruff lint and formatting passed with --no-cache across 42 files. git diff --check passed.
- Built a wheel from a disposable source copy with local build tools and checked every Python module. Installed offline with cached wheels. The first clean environment passed pip check but its launcher exited 1 without diagnostics. In a second temporary location pip check, Python and console version 0.1.0 and seven help checks passed. First failure unexplained. Fresh online dependency resolution and other operating systems were not tested.
- Reviewed 15 modified and six untracked files. No generated artifacts or matching credential patterns found. This scan cannot rule out every secret. No remote verification or publication.

### RC-01 — Release candidate privacy remediation

- The earlier root boundary excluded Markdown delimiters and missed repeated separators. Relative-file extraction could then recover a private path suffix. Updated the shared issue redactor to recognize formatted roots before reference extraction, preserve surrounding prose at identifiable filename boundaries and sanitize CLI review and guidance warnings. Existing alignment, guidance and draft consumers reuse that policy.
- Expanded issue, indexed nested heading and PR template tests. The focused selection passed 27 cases. A separate in-memory matrix passed five path forms with seven wrappers each across extraction, alignment, Markdown and JSON, retaining repository-relative references.
- Windows project environment, `python -m pytest -v --tb=short` collected 228 tests. 226 passed, zero failed and two skipped in 151.45 seconds. Native file and directory symlinks were unavailable at tests/test_guidance.py lines 121 and 138 (WinError 1314). Filter isolation, stale-index, staged selection, provenance and SQLite regressions passed. Ruff lint and format checks with --no-cache passed for 42 files. Git diff whitespace check passed.
- Built the 0.1.0 wheel offline in a temporary copy, checked package modules and entry point, then used the existing environment launcher with the wheel on PYTHONPATH outside the checkout. Version, seven help commands and staged Markdown and JSON v1 passed. The first harness held the archive open during cleanup (WinError 32). Repeating with a closed archive passed including cleanup. No fresh dependency installation in this run.
- Path boundaries are heuristic. Original issue text and cached guidance are retained. No guarantee for obfuscated paths, ambiguous filenames or arbitrary secrets. No project commit.

### Automate — Local CI configuration

- The checkout had no tracked CI configuration. Added .github/workflows/ci.yml for pushes to main and pull requests targeting main. Read-only Ubuntu job, Python 3.11, checkout credentials disabled, project extras installed through pip, pytest and both Ruff checks. Expanded the install step to include the optional web tests.
- Parsed YAML locally and checked triggers, permissions, Python version and commands. Offline pip dry runs against the existing environment resolved both the initial development extra and the combined extras. Baseline Windows pytest before the web extension recorded 226 passed and two skipped in 220.16 seconds. No hosted Actions run was performed or verified.

### Web demonstration — Design, build, integration and deployment preparation

- Session model GPT-6.3-astra. Reasoning effort was not reported. Added optional web and web-test dependencies, a FastAPI upload adapter, static HTML/CSS/JavaScript, API tests and Render and Vercel configurations. Kept the CLI entry point and base dependencies. Standalone header scanning now stops before hunks so changed lines resembling file headers cannot replace the reported paths.
- The adapter bounds the multipart stream before form parsing, reads UTF-8 data, checks relative paths and reuses Python diff, review, issue, alignment and draft APIs. It returns selected fields and both draft formats without running Git or consulting a database. No server-side upload history. Issue content and path metadata can still be sensitive. Use access controls, traffic limits and reviewed logging policies before accepting public traffic.
- Full Windows project environment run of python -m pytest -v --tb=short collected 241 tests. 239 passed, zero failed, two native symlink cases skipped for WinError 1314, one Starlette TestClient AnyIO deprecation warning, 260.72 seconds. All 13 web tests passed, including error handling and file closure. Both Ruff checks passed across 44 files. Git whitespace check passed.
- An ad hoc Playwright test in local headless Chrome used real local HTTP servers and a delayed request to verify file validation, malformed patch errors, loading state, sample submission, four result views, Markdown and JSON downloads, clearing and horizontal overflow at 375, 768 and 1360 pixels. Browser tooling was installed outside the project. Node syntax and a temporary static build with an example HTTPS origin passed. Parsed Render YAML and Vercel JSON locally. No hosted deployment, external service creation, project commit or push.
- Unsupported inputs include binary and mode-only patches and combined diffs. Uploaded metadata cannot prove repository provenance, test execution or issue completion. Hosted Linux execution, provider configuration, public origins and external abuse protection remain unverified.

### Web pre-commit remediation — Local integration and regression testing

- WEB-01. Posted a patch for `src/upload.py` with the problem “File upload fails” through FastAPI TestClient. The synthetic root previously replaced “upload” with “[repository]”. Using the existing neutral root `Path(".")` preserved both fields on replay. Tests compare review paths, JSON and escaped Markdown for that file and `src/uploads/handler.py`. The genuine-root redactor is unchanged.
- WEB-02. Generated an addition using Git diff --no-index from /dev/null to a scratch file named `demo site/index.html`. Git's terminal tab in the unified header previously caused HTTP 422. Removing just that delimiter before unquoting returned HTTP 200 with the exact path. A temporary Git fixture exercises native added, edited, deleted and quoted Unicode space-containing paths.
- WEB-03. Changed only the diff --git identities to “other” while retaining src/cache.py unified headers, then separately appended unexpected text to a valid hunk. Both previously returned 200 and now return sanitized 422 responses. Uploads opt into strict header checks against decoded paths, rename pairs, file modes and /dev/null sides. Tests include consistent plain and edited renames, missing or contradictory headers, trailing records and newline markers. These checks establish internal consistency only.
- Local Windows validation with pytest -q -rs --tb=short -p no:cacheprovider recorded 260 passed, zero failed, two native guidance symlink skips (WinError 1314), one Starlette/AnyIO deprecation warning in 308.90 seconds. The focused web suite passed all 34 cases including 21 additions. Ruff lint and format checks passed (44 files), as did git diff --check and a temporary frontend build using node build.mjs with an example HTTPS API origin. No hosted verification or deployment.

## Entry template (archive)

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

### Task 06.2 — Deterministic review rules engine

- **Lifecycle stage:** Development, integration testing, CLI validation, and documentation
- **Task description:** Implemented deterministic findings for whitespace, merge markers, diff-local test indicators, large changes, applicable indexed guidance, and broad path spread.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** The task integrates Git diff data, indexed guidance, rule conservatism, stable ordering, and CLI behavior; the session did not expose a selectable effort value.
- **Changes generated:** Added `src/repo_triage/review/{__init__.py,models.py,rules.py,engine.py}`; updated `src/repo_triage/cli.py` with `diff analyze`; added `tests/test_review.py` and CLI integration coverage in `tests/test_cli.py`; updated `README.md`.
- **Architecture decisions:** Rule functions in `review.rules` remain pure over existing `DiffResult` and `GuidanceSection` models; `review.engine` runs and sorts results. No persistence or dependencies were added. The CLI retrieves the current local guidance index, warns on stale or missing guidance, and reports findings without changing normal exit status. Ordering is deterministic by severity, case-folded path, line, rule ID, evidence, and message.
- **Rule behavior:** Trailing whitespace and conflict markers are checked on added text lines only. The test rule checks whether a similarly named test path changed in this diff; it does not assert the repository lacks existing coverage. Size warnings use thresholds greater than 500 changed lines overall and greater than 200 lines per file. Guidance findings surface applicable instruction-section references by repository-wide or nested `AGENTS.md` scope and do not infer violations from prose. Scope spread is a warning heuristic for at least 8 changed paths across at least 4 product-level directories.
- **Tests performed:** `python -m pytest -v` passed (127 passed, 2 skipped; existing Windows symlink-creation cases skipped due to WinError 1314). `ruff check .`, `ruff format --check .`, and `git diff --check` passed using the available `ruff` executable. CLI smoke checks for `--help`, `--version`, `repo inspect .`, and `diff analyze . --include-untracked --database <temporary path>` all exited successfully; the review smoke produced 7 findings (0 errors, 3 warnings, 4 info). CLI integration tests also exercise indexed and missing guidance.
- **Coverage:** Positive and negative cases for each rule; exact size boundaries; empty and binary diffs; deleted and renamed sources; Unicode paths; missing line numbers; nested guideline scope and configuration exclusion; multiple findings; deterministic ordering; CLI rendering and cached guidance use.
- **Limitations:** Test correspondence is based only on similar names among changed paths, not test discovery or coverage. Scope spread has no issue context and may flag valid cross-package work. Guideline matching provides relevant section references only; it does not assess instruction compliance. Binary file size is unavailable in current diff models, so size rules count text lines only. Review JSON output and an explicit issue-scope comparison are not implemented.
- **Git commit hash:** No commit
- **Outcome:** The deterministic review engine and `diff analyze` command work offline on the existing Git diff and local guidance index. No AI, network access, schema change, source editing, commit, or push was added.

### Task 06.2.1 — Independent review engine audit

- **Lifecycle stage:** Independent engineering review, adversarial rule probes, integration validation, and evidence update
- **Task description:** Audited each deterministic rule, CLI/Git/guidance integration, resource boundaries, output determinism, and potential overclaims without changing implementation files.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** This review spans rule semantics, false-positive behavior, Git modes, guidance scope, and CLI errors; the session did not expose a selectable effort value.
- **Changes generated:** Updated this evidence log with audit findings only. No application or test implementation files were changed.
- **Findings:** Confirmed a test-indicator false negative: matching uses only the source/test basename, so `src/account/worker.py` is treated as having a changed corresponding test when only `tests/billing/test_worker.py` changes. Confirmed renamed-file guidance is evaluated only against the destination path; nested `AGENTS.md` guidance scoped to the old path is omitted when a file is renamed out of that scope. Conflict-marker detection is intentionally line-based and therefore flags literal marker lines in Markdown/code examples as errors; it also does not recognize a bare `<<<<<<<`/`>>>>>>>` token without the expected following space. The existing explanation correctly limits guidance and missing-test claims, and scope-spread already explains that it cannot determine cohesion, but legitimate broad cross-module work can trigger its warning.
- **Rule checks:** Direct probes confirmed spaces/tabs on blank added lines are reported; clean CRLF lines are accepted; trailing whitespace before CR is reported; conflict-like marker text in comment-prefixed lines is ignored; literal `=======` and `<<<<<<< HEAD` lines trigger findings. Existing tests cover exact overall/per-file thresholds and over-threshold behavior, empty/binary/deleted/renamed/Unicode diffs, nested guidance, and stable same-input ordering. Coverage gaps remain for varied test layouts and cross-package name collisions, rename-out guidance, literal conflict markers in docs/multiline strings, alternate/bare markers, and legitimate multi-module scope spreads.
- **Integration checks:** Existing tests cover Git-level staged, unstaged, untracked, deleted, renamed, and empty diff extraction. A temporary repository with a path containing spaces was exercised through `CliRunner`; default, staged-only, and `--include-untracked` analysis exited 0, invalid `--base` exited 3, and a non-repository path exited 3. `--help`, `--version`, `repo inspect .`, and `diff analyze . --include-untracked` all exited 0 through `CliRunner`. The installed `repo-triage` executable was not present on PATH, so console-script invocation was unavailable in this environment.
- **Tests performed:** `python -m pytest -v` passed (127 passed, 2 skipped in 95.27 seconds); the two skips are existing Windows symlink-creation tests blocked by WinError 1314. `ruff check .`, `ruff format --check .`, and `git diff --check` passed.
- **Security and architecture:** Review rules remain separate from orchestration and use normalized diff/guidance models. Git output limits bound input before analysis, and guidance matching caps displayed references at five per changed file; no new repository reads or code execution occur in rules. The findings are deterministic heuristics, not claims of semantic correctness. The quadratic file-by-guidance-section matching cost is bounded indirectly by current diff-file and guidance-discovery limits, though a large index can still make matching needlessly expensive.
- **Recommended follow-up:** Before treating the audit as clean, add conservative tests and decide policy for conflict-marker literals, match test files using path/module context (or explicitly narrow the claim), and consider applying nested guidance to both paths of a content-modified rename. Add a legitimate cross-module scope-spread fixture to make the heuristic tradeoff explicit. No fixes were applied pending approval.
- **Git commit hash:** No commit
- **Outcome:** Audit completed; concrete heuristic defects and missing coverage were documented. No implementation changes, commit, or push were made.

### Task 06.2.1 — Audit finding corrections

- **Lifecycle stage:** Corrective development, regression testing, CLI validation, and documentation
- **Task description:** Applied targeted corrections for conflict-marker literal false positives/token misses, cross-package test-name collisions, nested guidance on renames, and overly strong scope-spread warnings.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** The fixes affect interacting parsing heuristics and findings semantics; the session did not expose a selectable effort value.
- **Changes generated:** Updated `src/repo_triage/review/rules.py`, `tests/test_review.py`, `README.md`, and this evidence log. CLI behavior and structured finding models remain unchanged.
- **Fixes:** Conflict detection now recognizes opening/closing marker tokens without a following space, recognizes separator lines only while a conflict block is open, and skips recognizable Markdown fenced blocks, common block comments, and triple-quoted/template literal contexts. Test matching now compares normalized module paths across common Python `test_*.py`, `*_test.py`, mirrored `tests/`, and nested `tests/` layouts; `.pyi` is included as a source suffix. Guidance matching checks both old and new paths for renames. Scope spread now requires at least 12 changed files across at least 4 product areas and emits an informational signal whose explanation explicitly avoids claiming unrelated or out-of-scope work.
- **Tests added:** Bare-token opening/closing markers, grouped separator behavior, Markdown fence/block-comment/Python-string suppression, mirrored/nested Python test paths, same-basename cross-package non-match, both nested scopes for cross-directory rename, focused versus broad scope spread, and informational severity.
- **Tests performed:** `python -m pytest -v` passed (132 passed, 2 skipped in 80.67 seconds); skips remain Windows symlink tests blocked by WinError 1314. `ruff check .`, `ruff format --check .`, and `git diff --check` passed. CLI `--help`, `--version`, `repo inspect .`, and `diff analyze <temporary-repository> --include-untracked` passed via `CliRunner`; the diff smoke returned exit 0 and findings as expected.
- **Remaining limitations:** Conflict suppression is a small lexical heuristic, not a parser for every language or embedded format. Ambiguous marker-looking lines outside the recognized literal contexts can still be reported, and markers inside unrecognized multiline constructs can still be missed. Test matching is path/name based, only detects tests changed in this diff, and can miss project-specific layouts or coverage tests whose names do not mirror the module. Scope spread remains a path-only informational cue with no issue intent. The installed `repo-triage` executable was unavailable on PATH, so smoke tests used the application's Typer `CliRunner` directly.
- **Git commit hash:** No commit
- **Outcome:** Confirmed audit findings received targeted fixes and regression tests; all requested suite and quality checks passed. No commit or push was made.

### Task 06.2.2 — Final independent regression audit

- **Lifecycle stage:** Independent regression audit, adversarial probes, integration validation, and evidence update
- **Task description:** Rechecked the Task 06.2 and 06.2.1 findings, rule boundaries, guidance path behavior, scope thresholds, output determinism, CLI errors, and Task 06.1 regression coverage without changing application or test code.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** The audit spans parser state, path matching, Git integration, and CLI behavior; the session did not expose a selectable effort value.
- **Changes generated:** Updated this evidence log only. No application code or test files were changed.
- **Prior audit comparison:** The original cross-package test-name collision is corrected; `src/account/worker.py` no longer treats `tests/billing/test_worker.py` as a corresponding test. Cross-directory rename guidance now includes nested `AGENTS.md` references from both old and destination paths. Scope spread now requires 12 files across 4 areas, is informational, and avoids asserting a semantic scope violation. Markdown fences, common block comments, and tested Python triple-quoted strings suppress conflict-marker findings; bare open/close tokens are recognized.
- **Residual findings:** Nested conflict markers are not fully tracked: the boolean conflict state resets at the inner closing marker, so an outer separator is missed in a nested marker sequence (direct probe reported lines 1, 2, 3, 4, and 6, omitting line 5). The missing-test matcher still produces a false negative for conventional suite-grouping layouts such as `tests/unit/test_widget.py` and `tests/integration/test_widget.py` paired with `src/widget.py`; the extra suite directory becomes part of the key. Nonstandard source roots such as `app/` are not normalized like `src/` and `lib/`. The scope function docstring still says “Warn” although the finding severity is now informational. These are proposed corrections only; no fixes were applied pending approval.
- **Other rule checks:** Real opening/separator/closing blocks and bare opening/closing tokens are covered by the existing regression tests. Documentation setext separators, Markdown fenced examples, C block comments, and Python triple-quoted examples are covered. Added/deleted/renamed guidance scopes passed direct probes. Scope tests cover 11 files below the threshold, 12 files across 4 areas at the threshold, and 12 files across only 2 areas. A repeated report probe produced identical output and no duplicate `ReviewFinding` values; existing tests verify stable sorting and line locations.
- **Regression and integration checks:** The full suite includes existing Task 06.1 diff/parser/Git security coverage. `python -m pytest -q` passed (132 passed, 2 skipped; Windows symlink creation remains unavailable due to WinError 1314). CLI smoke checks through `CliRunner`: `--help`, `--version`, `repo inspect .`, and diff analysis exited 0; invalid base exited 3; an unresolvable path exited 2 with an actionable error. `ruff check .`, `ruff format --check .`, and `git diff --check` passed.
- **Limitations:** Conflict detection remains a bounded lexical heuristic; state resets per hunk and does not parse all languages, so markers within literal contexts absent from a hunk or in unsupported syntax may be misclassified. Missing-test detection is a diff-local path/name heuristic, not repository test discovery or coverage analysis. No test was added for the newly observed nested-block or suite-directory cases because application/test changes await approval.
- **Git commit hash:** No commit
- **Outcome:** Prior findings were rechecked. The implemented corrections behave as intended in covered cases, with two concrete remaining rule gaps and one docstring inconsistency reported for approval. No commit or push was made.

### Task 06.2.3 — Resolve final review findings

- **Lifecycle stage:** Corrective development, regression testing, CLI validation, and documentation
- **Task description:** Fixed nested conflict marker tracking, normalized common test suite grouping/source roots, and corrected scope-spread rule documentation.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** Changes target deterministic parser state and package-path matching while preserving rule semantics; the session did not expose a selectable effort value.
- **Changes generated:** Updated `src/repo_triage/review/rules.py`, `tests/test_review.py`, `README.md`, and this evidence log. No dependencies, CLI changes, or model changes were introduced.
- **Root causes and fixes:** Nested conflict parsing used a boolean, so an inner closing token cleared an outer block; it now tracks marker depth and keeps separators active until the outer close. Test matching retained `unit`/`integration` as package components and normalized only `src`/`lib`; it now removes one recognized suite grouping directory and normalizes `app`, `src`, and `lib` roots while retaining actual package path components. `detect_scope_spread` had a stale “Warn” docstring despite returning info; its docstring now calls the finding informational.
- **Tests added:** Nested conflict blocks assert all six marker locations; malformed unclosed/orphan separator/orphan close cases; `tests/unit` and `tests/integration` layouts with `app`, `lib`, and `src` source roots; the previous unrelated-package non-match remains covered. The existing broad/focused scope tests verify informational severity and thresholds.
- **Tests performed:** `python -m pytest -q` passed (135 passed, 2 skipped in 76.15 seconds); skips are Windows symlink tests blocked by WinError 1314. `ruff check .`, `ruff format --check .`, and `git diff --check` passed. CLI `--help`, `--version`, `repo inspect .`, and diff analysis on a temporary repository path containing spaces exited 0; an invalid base reference exited 3 and a missing repository path exited 2 with actionable messages. The `repo-triage` console executable was not present on PATH, so CLI smoke checks used Typer's `CliRunner`.
- **Remaining limitations:** Conflict marker state is still reset for each diff hunk and the literal-context recognizer is not a full parser for all languages. Test matching recognizes the listed root and suite conventions only; custom source/test layouts and tests whose names do not mirror modules can still be missed. Scope spread remains informational and has no issue-intent context.
- **Git commit hash:** No commit
- **Outcome:** All three confirmed Task 06.2.2 findings were corrected and regression-tested. No commit or push was made.

### Task 06.3 — Intelligent issue understanding

- **Lifecycle stage:** Development, unit testing, documentation, and validation
- **Task description:** Added deterministic, offline extraction of issue fields and candidate references from developer-provided text.
- **Model used:** GPT-6 (as identified by the session)
- **Reasoning effort used:** Not exposed to the agent
- **Reason for selecting that effort:** The implementation required typed extraction and safe handling of ambiguous, malformed, and bounded input; the session did not expose a selectable effort value.
- **Changes generated:** Added `src/repo_triage/analysis/__init__.py` and `src/repo_triage/analysis/issue.py`; added `IssueDescription`, `IssueWarning`, `IssueWarningCode`, and `IssueUnderstanding` to `src/repo_triage/domain/models.py`; added `tests/test_issue.py`; updated `README.md` with an API example and limitations.
- **Implementation decisions:** `understand_issue` is pure and does not inspect a repository, execute issue content, access a network, or mutate Git state. The exact input title/body remains attached as `IssueUnderstanding.original`. Output uses explicit nullable scalar fields, tuples for list/reference fields, and typed warning codes. Common Markdown heading and colon-label aliases are normalized deterministically. Duplicate field sections are left unset with a warning; malformed list sections are not promoted into guessed steps. Only unlabelled leading text is used as a problem statement, with an explicit warning. Keywords are frequency-ranked deterministically; path/module candidates are unverified text references.
- **Resource handling:** Issue bodies are limited to 1,000,000 characters and 20,000 lines for parsing; titles over 10,000 characters are preserved but excluded from lexical extraction. Candidate files/modules are capped at 100 each and keywords at 30. Unsupported control characters are replaced only in the parsing view and reported; source text is retained unchanged.
- **Tests performed:** Focused issue tests passed (15 passed). Full `python -m pytest -v` passed (150 passed, 2 skipped in 110.74 seconds). Skips are existing Windows symlink tests blocked by WinError 1314. `ruff check .`, `ruff format --check .` (34 files already formatted), and `git diff --check` passed. Existing CLI and Task 06.1/06.2 regression tests ran in the full suite.
- **Coverage:** Full and inline labelled descriptions, missing and duplicate fields, malformed list sections, unknown headings and fenced examples, Unicode/CRLF/control characters, deterministic and unverified references, title/body/reference bounds, invalid API type, and a Git-state/source-content non-mutation check.
- **Limitations:** Parsing recognizes a deliberately small set of Markdown headings, labels, and list forms. It does not resolve contradictory prose inside one section, validate candidate paths against a repository, infer omitted behavior, or establish test coverage. It does not add a CLI issue command or persist issue content. Keyword frequency is a lexical relevance heuristic, not semantic understanding. Malformed/unrecognized section warnings can be noisy for arbitrary issue templates.
- **Git commit hash:** No commit
- **Outcome:** Implemented a typed, bounded, deterministic issue parser with ambiguity warnings and no external service dependency. No commit or push was made.

### Task 06.4 — Issue-to-diff matching

- **Lifecycle stage:** Design implementation, deterministic analysis, regression testing, documentation, and final review
- **Task description:** Added a pure offline matcher that compares the parsed `IssueUnderstanding` model with normalized `DiffResult` paths and returns structured, explainable findings.
- **Model used:** GPT-6 (session model identification)
- **Reasoning effort used:** Not exposed
- **Reason for selecting that effort:** The task required path-security reasoning, conservative matching thresholds, deterministic identifiers, and regression review; a selectable effort value was not exposed.
- **Changes generated:** Added `src/repo_triage/analysis/issue_diff.py` and `tests/test_issue_diff.py`; adjusted platform-sensitive path-reference extraction in `src/repo_triage/analysis/issue.py`; added issue-diff finding/report types in `src/repo_triage/domain/models.py`; exported `match_issue_to_diff` from `src/repo_triage/analysis/__init__.py`; documented the API and limitations in `README.md`.
- **Implementation decisions:** The matcher keeps Git path spellings intact and performs exact, case-sensitive matching against old/new rename paths. Issue-side backslashes are separators on Windows and remain literal on POSIX; absolute, drive-qualified, NUL-containing, and traversal references are rejected. A diff record with an unsafe rename endpoint is ignored as a whole. Keyword evidence tokenizes snake_case paths, filters common words including `user`, `users`, and `data`, and requires at least two tokens plus a 40% requirement-token ratio. Potentially unrelated detection uses a two-token minimum and Jaccard overlap below 40%. Findings are sorted and deduplicated by stable SHA-256-derived IDs. Path overlap can only produce a low-confidence relevance hint; every requirement remains explicitly unverified. Missing/deleted expected paths are warnings, unsupported requirement evidence is a warning, and possible unrelated paths or relevant-but-unverified requirements are informational.
- **Audit corrections:** Git paths were previously normalized by replacing every backslash with `/`, conflating distinct POSIX filenames. Git paths now retain their spelling; issue references normalize backslashes only on Windows, and issue parsing preserves them on POSIX. Generic `user`, `users`, and `data` tokens are now filtered so common-word overlap cannot create relevance evidence or suppress unrelated-path findings. All token evidence remains explicitly low-confidence and never marks requirements complete.
- **Tests performed:** Focused `python -m pytest tests/test_issue_diff.py tests/test_issue.py -q` passed (37 passed). Final full `python -m pytest -v` passed (172 passed, 2 skipped in 99.89 seconds). `ruff check .` passed; `ruff format --check .` passed (36 files already formatted); `git diff --check` passed.
- **Skipped tests:** Two existing guidance symlink tests were skipped because Windows symlink creation failed with WinError 1314 in the environment. Their mocked platform-independent symlink security tests passed in the same full suite.
- **Independent review:** The audit confirmed the path separator aliasing and generic-token relevance issues; both were fixed with regression tests. Rechecked unsafe old/new rename handling, case-sensitive matching, deterministic sorting and IDs, duplicate suppression, empty/incomplete inputs, and non-conclusive requirement messages.
- **Limitations:** Matching is lexical and path-only. It does not inspect diff hunks or unchanged source, establish semantic relevance or completion, infer that a missing path is a defect, or prove a changed file is unrelated. The 40% thresholds are deterministic heuristics and can miss unusual naming conventions. There is no CLI command for issue matching in this task.
- **Git commit hash:** No commit
- **Outcome:** Implemented and validated the deterministic issue-to-diff matching API. No Git staging, commit, or push was performed.

## Entry template (later entries)

### Phase 2.1 — Security remediation

- **Lifecycle stage:** Security remediation and regression validation.
- **Model and effort:** GPT-6 session identification. Reasoning effort was not exposed.
- **Changes:** Updated Git inspection to use a temporary, independently configured Git directory with a copied index and read-only access to the original object database and working tree. Only validated comparison settings are carried over. Disabled automatic index refresh. Content-based numstat filtering removes stat-only name-status entries without refreshing the index. Updated issue parsing, alignment and draft generation to redact absolute paths from shareable text.
- **Reproduction:** `python -m pytest tests/test_git_repository.py -k "concurrent_original_config or stale_index" -v` exercises configuration injection after snapshot creation and compares index bytes around inspection. `python -m pytest tests/test_pr_template.py -k absolute_path -v` exercises POSIX, drive, UNC and colon-delimited paths in Markdown and JSON. Fixtures use disposable repositories and harmless marker files.
- **Validation:** `./.venv/Scripts/python.exe -m pytest -v` passed with 206 passed and 2 skipped in 213.45 seconds. Native symlink tests were skipped because Windows denied symlink creation (WinError 1314). `./.venv/Scripts/python.exe -m ruff check . --no-cache`, `./.venv/Scripts/python.exe -m ruff format --check . --no-cache` and `git diff --check` passed.
- **Findings:** Filter configuration changes in the original repository do not affect snapshot commands. Stale index stat metadata does not change either index during inspection. Rejected absolute paths are omitted from shareable issue fields. Existing staged selection and review provenance tests also passed.
- **Limitations:** Global attributes and excludes and custom Git settings are omitted. Sparse worktrees are rejected. The live working tree and object database can change during inspection, and another process with access to the temporary directory could alter it. Redaction recognizes common absolute path forms; other sensitive issue text still requires review before sharing.
- **Git commit:** None. No staging, commit or push performed.

### `Task <number> — <short name>`

- **Lifecycle stage:**
- **Task description:**
- **Model used:**
- **Reasoning effort used:**
- **Reason for selecting that effort:**
- **Changes generated:**
- **Tests performed:**
- **Git commit hash:**
- **Outcome:**
