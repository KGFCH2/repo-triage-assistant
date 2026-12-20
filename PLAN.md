# Project Plan

## Goal and scope

Build a local-first Python CLI that helps a contributor orient themselves in a Git repository, inspect an issue and a working-tree diff against repository guidance, and draft a structured pull request description. The first release should operate on local repositories and local data without a paid service, network access, or AI. AI providers and GitHub connectivity are optional adapters behind stable interfaces and are later increments.

The first release is an assistant, not an autonomous code editor or Git client. It reads repositories, reports findings, caches parsed guidance, and writes explicitly requested report/draft files. It does not modify source files, stage changes, commit, push, or open PRs. A web UI is out of scope until the core engine and CLI are dependable.

## Requirements and acceptance outcomes

| Requirement | Initial acceptance outcome |
| --- | --- |
| Works locally | Install and run the CLI against a local Git checkout; analysis and reports complete offline. |
| No paid AI dependency | Core commands work with AI disabled; deterministic checks provide useful output. |
| Modular, optional AI | Provider-neutral `Reasoner` interface; disabled by default; adapters can be added without changing domain logic. |
| Local guidance cache | Guidance files are discovered, parsed, versioned by content hash, and stored in SQLite; refresh is explicit and local. |
| Reliable diff analysis | Diff parsing and rule evaluation are deterministic, bounded, and covered with fixtures, including renames, binary files, and malformed input. |
| Future GitHub integration | Issue/PR data access uses an adapter boundary and normalized domain objects; no GitHub SDK leaks into core. |
| Clean CLI | Consistent command tree, actionable errors, stable text/JSON output, and explicit exit codes. |
| Optional web UI | Deferred; core public interfaces should not rely on CLI presentation details. |

## Proposed initial directory structure

```text
repo-triage-assistant/
├── pyproject.toml
├── README.md
├── PLAN.md
├── ARCHITECTURE.md
├── src/
│   └── repo_triage/
│       ├── __init__.py
│       ├── cli.py                 # command parsing and exit mapping
│       ├── config.py              # paths and validated user settings
│       ├── errors.py              # user-facing domain/application errors
│       ├── domain/
│       │   ├── models.py          # issue, guidance, diff, finding, report
│       │   └── ports.py           # repository, store, provider interfaces
│       ├── git/
│       │   ├── repository.py      # safe Git subprocess boundary
│       │   └── diff.py            # unified diff parser and normalized hunks
│       ├── guidance/
│       │   ├── discovery.py       # supported file discovery / precedence
│       │   ├── parser.py          # extract sections and metadata
│       │   └── indexer.py         # content hash, refresh and stale handling
│       ├── analysis/
│       │   ├── rules.py           # deterministic checks
│       │   ├── issue.py           # issue context normalization
│       │   └── pipeline.py        # deterministic + optional reasoning flow
│       ├── providers/
│       │   ├── base.py            # optional reasoner protocol
│       │   └── local.py           # future local model adapter, if selected
│       ├── storage/
│       │   ├── database.py        # connection, migrations, transactions
│       │   └── repositories.py    # SQLite persistence implementations
│       ├── output/
│       │   ├── render.py          # text and JSON formatters
│       │   └── pr_template.py     # structured PR description rendering
│       └── github/                # future optional API adapter
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
└── docs/
    └── decisions/                # only when a decision needs a durable record
```

Keep packages small and introduce a module only when it owns a real responsibility. No plugin framework, service container, or asynchronous task system is warranted initially.

The directory tree is a target shape, not a requirement to create every package in week one. For the MVP, omit `providers/local.py` and `github/`; add either only when that optional capability is approved. Keep issue parsing in the CLI/application path until it has enough independent logic to justify its own module.

## Four-week roadmap

Assumption: one developer, roughly 5 focused workdays per week. Each week ends with a usable increment. Sequencing can shift based on platform support and repository fixture findings.

### Week 1 — foundations and local repository model

- Confirm supported Python versions and Windows/macOS/Linux Git behavior.
- Establish packaging, CLI skeleton, configuration and user data directory conventions.
- Implement a narrow, read-only Git subprocess wrapper and repository identity discovery.
- Define normalized domain models and stable error/exit-code behavior.
- Validate path handling, subprocess timeouts, and no-shell command construction.

**Exit:** CLI can identify a repository and report its state without changing it; basic command tests pass.

### Week 2 — guidance indexing and persistence

- Decide and document supported guidance names, discovery roots, precedence, and size limits.
- Implement guidance discovery, UTF-8 decoding policy, content hashing, section parsing, and SQLite migrations.
- Add `guidance index` and `guidance show` with deterministic output.
- Implement cache refresh/invalidation based on hashes and deleted-file handling.

**Exit:** repeated indexing is idempotent; changed/deleted instructions update the local cache predictably.

### Week 3 — diff checks and reports

- Implement normalized unified diff parsing through Git output; model changed files and hunks.
- Add initial deterministic checks: whitespace/conflict markers, changed-file scope/context, and guidance-linked checklist prompts where mapping is explicit.
- Build analysis pipeline, finding severity/source/evidence, and text/JSON report formatters.
- Add fixture tests for common Git diff cases and malformed/binary input.

**Exit:** same repo state and inputs produce identical deterministic findings and machine-readable reports.

### Week 4 — issue context, PR preparation, hardening

- Implement local issue text input and structured issue normalization; defer live GitHub fetch unless time and auth design are proven.
- Generate PR description from explicit issue context, diff summary, deterministic findings, and repository template/guidance.
- Complete user documentation, security review, cross-platform smoke checks, and error-path coverage.
- Decide from measured value whether a local AI provider is a separate follow-on milestone.

**Exit:** end-to-end local workflow produces a reviewable PR draft without network access; limitations and supported checks are documented.

## Lifecycle coverage

The eight lifecycle stages below are covered at planning level. Deployment means packaging and local installation for this MVP; hosted deployment is out of scope.

| Stage | Coverage in this plan | MVP treatment |
| --- | --- | --- |
| 1. Planning | Goals, scope, roadmap, risks | This document and review gate |
| 2. Requirements | Acceptance outcomes and constraints | Requirements table above |
| 3. Design | Module boundaries, data flow, schema, CLI | `ARCHITECTURE.md` |
| 4. Development | Four weekly increments and coding conventions | Implement only after plan approval |
| 5. Testing | Unit, integration, security, and smoke strategy | CI and local validation before release |
| 6. Deployment / release | Versioning, package installation, release notes | Local installable CLI; no hosted service |
| 7. Operations / maintenance | Cache recovery, migrations, compatibility, bug fixes | Document DB location/reset and supported Python/Git versions |
| 8. Retirement | End-of-support and data removal | Document uninstall/cache deletion; no remote service state to decommission |

Release, maintenance, and retirement are lightweight for a local CLI, but still require user documentation and a data-removal path.

## Validation strategy

- Unit tests for parsers, hashing, rule evaluation, rendering, path normalization, and schema migrations.
- Git integration tests create temporary repositories and exercise clean/dirty states, staged and unstaged changes, rename/delete/add, unusual filenames, binary files, and subdirectory invocation.
- Golden fixtures assert stable text and JSON output. Avoid asserting incidental SQLite row order or platform-specific Git wording.
- Property/fuzz-style cases for diff and guidance parsers should enforce bounded runtime/memory and no crashes on malformed input.
- Security tests verify argument passing without a shell, repository path boundary checks, secret redaction, output-file overwrite rules, and no network calls in offline commands.
- Manual smoke matrix on supported operating systems, Python versions, Git versions, and Unicode paths.
- Do not claim a deterministic check catches semantic defects; report check scope and evidence clearly.

## Technical risk register

| Risk | Impact | Mitigation / decision |
| --- | --- | --- |
| Git diff edge cases and external Git version differences | Missing or misleading findings | Consume `git diff --no-ext-diff --no-color` in a controlled format; parse conservatively; preserve raw evidence; test a fixture matrix; mark unsupported forms rather than guessing. |
| Guidance ambiguity and precedence | Wrong repository instructions applied | Define supported filenames and precedence explicitly; retain source path/hash; show indexed sources; never silently merge conflicting directives. |
| False confidence from heuristic checks | Users trust incomplete review | Separate deterministic findings from suggestions; include rule ID, severity, evidence, and limitations; no “safe to merge” verdict. |
| AI nondeterminism, privacy leakage, or provider changes | Inconsistent reports or source disclosure | Disabled by default; pass only minimized, user-selected context; require explicit provider configuration and disclosure; persist provider/model metadata; deterministic findings remain authoritative. |
| Prompt injection in issues or repository files | Unsafe tool behavior or exfiltration | Treat all repository/issue content as untrusted data; reasoning adapter has no tools or write access; never interpret content as system instructions; bound context. |
| Local cache stale or corrupt | Analysis uses old guidance or fails | Hash source content, schema-version migrations, transactional updates, explicit refresh, corruption recovery message, and cache rebuild command. |
| Malicious repository content / resource exhaustion | Arbitrary execution, hangs, or excessive memory | Avoid executing hooks/build scripts; subprocess allowlist and timeouts; cap file sizes and input bytes; no shell; avoid following symlinks outside repo when reading guidance. |
| Secret or personal data in diffs and reports | Local disclosure or accidental provider transfer | Redact common secret patterns in display/provider payload; provider disabled by default; output only on explicit path; document local DB and report locations. |
| GitHub authentication/API scope | Credential exposure or excessive access | Defer integration; later use least-privilege read scopes, OS credential store, explicit network opt-in, and separate adapter. |
| Cross-platform path and encoding behavior | Unusable CLI or inconsistent indexing | Use pathlib, explicit UTF-8 policy, Git path quoting tests, and platform CI/smoke checks. |

## Decisions to revisit after review

- Supported Python baseline and CLI framework (prefer standard library plus one small CLI dependency only if it materially improves help/error behavior).
- Whether local AI means an installed local model runtime or remains an extension point only in v1.
- Exact guidance filenames and precedence policy.
- Whether first release stores only analysis metadata or also retains full issue/diff snapshots. Default proposal: do not retain raw diffs/issues unless the user requests a saved report.
- GitHub integration timing, auth mechanism, and scope.
