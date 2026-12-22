"""Typer commands for local repository inspection."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, NoReturn, cast

import typer

from repo_triage import __version__
from repo_triage.analysis.issue import (
    MAX_ISSUE_CHARACTERS,
    MAX_ISSUE_TITLE_CHARACTERS,
    redact_absolute_paths,
    understand_issue,
)
from repo_triage.analysis.pr_draft import ReportedOutcome, ReportedValidation, generate_pr_draft
from repo_triage.domain.models import DiffResult, IssueDescription
from repo_triage.git.repository import (
    GitRepository,
    InvalidRepositoryPathError,
    RepositoryError,
)
from repo_triage.guidance.indexer import (
    GuidanceNotIndexedError,
    get_guidance_status,
    get_indexed_guidance,
    index_guidelines,
)
from repo_triage.guidance.models import GuidanceSection, GuidanceWarning, SectionKind
from repo_triage.output.pr_template import render_pr_draft_json, render_pr_draft_markdown
from repo_triage.review import analyze_diff as run_deterministic_review
from repo_triage.review.models import ReviewReport
from repo_triage.storage.database import SCHEMA_VERSION, SQLiteDatabase, StorageError
from repo_triage.storage.repositories import GuidanceRepository, IndexedGuidance

APP_NAME = "repo-triage"
APP_DESCRIPTION = "A local-first assistant for repository triage and pull request preparation."
EXAMPLES = """Examples:
  repo-triage repo inspect
  repo-triage repo inspect ./path/to/repository
  repo-triage guidance index ./path/to/repository
  repo-triage guidance status ./path/to/repository
  repo-triage diff analyze ./path/to/repository --include-untracked
  repo-triage pr draft ./path/to/repository --issue issue.md
"""

app = typer.Typer(
    name=APP_NAME,
    help=f"{APP_DESCRIPTION}\n\n{EXAMPLES}",
    no_args_is_help=True,
    invoke_without_command=True,
    add_completion=False,
)
repo_app = typer.Typer(
    name="repo",
    help="Inspect local Git repositories.",
    no_args_is_help=True,
)
app.add_typer(repo_app, name="repo")
guidance_app = typer.Typer(
    name="guidance",
    help="Index and inspect local repository guidance.",
    no_args_is_help=True,
)
app.add_typer(guidance_app, name="guidance")
diff_app = typer.Typer(
    name="diff",
    help="Analyze local Git changes with deterministic review rules.",
    no_args_is_help=True,
)
app.add_typer(diff_app, name="diff")
pr_app = typer.Typer(name="pr", help="Prepare local pull request drafts.", no_args_is_help=True)
app.add_typer(pr_app, name="pr")


@app.callback()
def main(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option("--version", help="Show the installed application version and exit."),
    ] = False,
) -> None:
    """Inspect repositories and prepare for code review."""
    if version:
        typer.echo(f"{APP_NAME} {__version__}")
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())
        raise typer.Exit()


@repo_app.command("inspect")
def inspect_repository(
    path: Annotated[
        Path | None,
        typer.Argument(
            help="A directory inside the repository (defaults to the current directory).",
        ),
    ] = None,
) -> None:
    """Display repository identity and working-tree state."""
    try:
        inspection = GitRepository().inspect(path if path is not None else Path.cwd())
    except InvalidRepositoryPathError as exc:
        _guidance_error(str(exc), code=2)
    except RepositoryError as exc:
        _guidance_error(str(exc), code=3)

    typer.echo(f"Repository root: {_escape_terminal_controls(str(inspection.root))}")
    typer.echo(f"Repository name: {_escape_terminal_controls(inspection.name)}")
    typer.echo(f"Current branch: {_escape_terminal_controls(inspection.branch)}")
    typer.echo(f"HEAD commit: {_escape_terminal_controls(inspection.head)}")
    typer.echo(f"Working-tree state: {inspection.working_tree_state}")
    typer.echo(f"Staged changes: {inspection.staged_changes}")
    typer.echo(f"Unstaged changes: {inspection.unstaged_changes}")
    typer.echo(f"Untracked files: {inspection.untracked_files}")


@guidance_app.command("index")
def index_guidance(
    path: Annotated[
        Path | None,
        typer.Argument(
            help="A directory inside the repository (defaults to the current directory)."
        ),
    ] = None,
    database: Annotated[
        Path | None,
        typer.Option("--database", help="Use this SQLite database instead of the user cache."),
    ] = None,
    force: Annotated[
        bool, typer.Option("--force", help="Reparse all discovered guidance files.")
    ] = False,
) -> None:
    """Discover, parse, and persist repository guidelines locally."""
    try:
        result = index_guidelines(
            path if path is not None else Path.cwd(),
            database_path=database,
            force=force,
        )
    except InvalidRepositoryPathError as exc:
        _guidance_error(str(exc), code=2)
    except RepositoryError as exc:
        _guidance_error(str(exc), code=3)
    except StorageError as exc:
        _guidance_error(str(exc), code=4)

    typer.echo(f"Repository root: {_escape_terminal_controls(str(result.repository_root))}")
    typer.echo(f"New files indexed: {len(result.new_files)}")
    typer.echo(f"Changed files indexed: {len(result.changed_files)}")
    typer.echo(f"Unchanged files: {len(result.unchanged_files)}")
    typer.echo(f"Deleted files removed: {len(result.deleted_files)}")
    for source in result.new_files + result.changed_files + result.deleted_files:
        typer.echo(f"  {_escape_terminal_controls(source)}")
    _print_guidance_warnings(result.warnings)


@guidance_app.command("show")
def show_guidance(
    path: Annotated[
        Path | None,
        typer.Argument(
            help="A directory inside the repository (defaults to the current directory)."
        ),
    ] = None,
    database: Annotated[
        Path | None,
        typer.Option("--database", help="Use this SQLite database instead of the user cache."),
    ] = None,
) -> None:
    """Display the last indexed guidance snapshot."""
    try:
        indexed = get_indexed_guidance(
            path if path is not None else Path.cwd(), database_path=database
        )
    except GuidanceNotIndexedError as exc:
        _guidance_error(str(exc), code=4)
    except InvalidRepositoryPathError as exc:
        _guidance_error(str(exc), code=2)
    except RepositoryError as exc:
        _guidance_error(str(exc), code=3)
    except StorageError as exc:
        _guidance_error(str(exc), code=4)

    typer.echo(f"Repository root: {_escape_terminal_controls(str(indexed.repository_root))}")
    typer.echo(f"Indexed guideline files: {len(indexed.documents)}")
    if not indexed.documents:
        typer.echo("No supported guideline files were indexed.")
    for document in indexed.documents:
        typer.echo(
            f"\n{_escape_terminal_controls(document.relative_path)} "
            f"[{document.file_format}; sha256 {document.content_hash}]"
        )
        if not document.sections:
            typer.echo("  No parsed sections.")
        for section in document.sections:
            heading = " / ".join(map(redact_absolute_paths, section.heading_hierarchy))
            heading = heading or "(preamble)"
            typer.echo(
                f"  Lines {section.start_line}-{section.end_line} "
                f"[{section.kind}] {_escape_terminal_controls(heading)}"
            )
            if section.content:
                for line in section.content.splitlines():
                    typer.echo(f"    {_escape_terminal_controls(redact_absolute_paths(line))}")


@guidance_app.command("status")
def guidance_status(
    path: Annotated[
        Path | None,
        typer.Argument(
            help="A directory inside the repository (defaults to the current directory)."
        ),
    ] = None,
    database: Annotated[
        Path | None,
        typer.Option("--database", help="Use this SQLite database instead of the user cache."),
    ] = None,
) -> None:
    """Show cached guidance counts and changes since the last index."""
    try:
        status = get_guidance_status(
            path if path is not None else Path.cwd(), database_path=database
        )
    except InvalidRepositoryPathError as exc:
        _guidance_error(str(exc), code=2)
    except RepositoryError as exc:
        _guidance_error(str(exc), code=3)
    except StorageError as exc:
        _guidance_error(str(exc), code=4)

    typer.echo(f"Repository root: {_escape_terminal_controls(str(status.repository_root))}")
    typer.echo(f"Indexed files: {status.indexed_files}")
    typer.echo(f"Indexed sections: {status.indexed_sections}")
    typer.echo(f"Pending changes: {status.pending_changes}")
    for label, sources in (
        ("New", status.pending_new),
        ("Modified", status.pending_modified),
        ("Deleted", status.pending_deleted),
    ):
        for source in sources:
            typer.echo(f"  {label}: {_escape_terminal_controls(source)}")
    _print_guidance_warnings(status.warnings)


@diff_app.command("analyze")
def analyze_repository_diff(
    path: Annotated[
        Path | None,
        typer.Argument(
            help="A directory inside the repository (defaults to the current directory)."
        ),
    ] = None,
    staged: Annotated[bool, typer.Option("--staged", help="Review staged changes only.")] = False,
    base: Annotated[
        str | None,
        typer.Option("--base", help="Compare the merge base with this Git commit or reference."),
    ] = None,
    include_untracked: Annotated[
        bool, typer.Option("--include-untracked", help="Include bounded untracked file contents.")
    ] = False,
    database: Annotated[
        Path | None,
        typer.Option("--database", help="Use this SQLite database for indexed guidance."),
    ] = None,
) -> None:
    """Run deterministic review rules on the selected local Git diff."""
    try:
        diff = GitRepository().diff(
            path if path is not None else Path.cwd(),
            staged_only=staged,
            base_reference=base,
            include_untracked=include_untracked,
        )
    except ValueError as exc:
        _guidance_error(str(exc), code=2)
    except InvalidRepositoryPathError as exc:
        _guidance_error(str(exc), code=2)
    except RepositoryError as exc:
        _guidance_error(str(exc), code=3)

    report = _review_with_guidance(diff, database)
    typer.echo(
        f"Review complete: {len(report.findings)} finding(s) "
        f"({report.error_count} error, {report.warning_count} warning, {report.info_count} info)."
    )
    if not report.findings:
        typer.echo("No deterministic findings.")
    for finding in report.findings:
        typer.echo(f"\n[{finding.severity.upper()}] {finding.rule_id}: {finding.message}")
        if finding.file_path is not None:
            location = _escape_terminal_controls(finding.file_path)
            if finding.line_number is not None:
                location += f":{finding.line_number}"
            typer.echo(f"  Location: {location}")
        typer.echo(f"  Evidence: {_escape_terminal_controls(finding.evidence)}")
        typer.echo(f"  Explanation: {_escape_terminal_controls(finding.explanation)}")
    for warning in report.warnings:
        typer.echo(
            f"Warning: {_escape_terminal_controls(redact_absolute_paths(warning))}", err=True
        )


def _review_with_guidance(diff: DiffResult, database: Path | None) -> ReviewReport:
    warnings = [
        f"{warning.path}: {warning.message}" if warning.path else warning.message
        for warning in diff.warnings
    ]
    sections: list[GuidanceSection] = []
    try:
        status = get_guidance_status(diff.repository_root, database_path=database)
        if status.pending_changes:
            warnings.append(
                "The guidance index has pending changes; run 'repo-triage guidance index' "
                "before relying on guidance matches."
            )
        indexed = get_indexed_guidance(diff.repository_root, database_path=database)
        sections.extend(_guidance_sections(indexed))
    except GuidanceNotIndexedError:
        warnings.append(
            "No repository guidance is indexed; run 'repo-triage guidance index' to enable "
            "guidance matching."
        )
    except StorageError as exc:
        _guidance_error(str(exc), code=4)
    except RepositoryError as exc:
        _guidance_error(str(exc), code=3)

    return run_deterministic_review(diff, guidance_sections=sections, warnings=warnings)


def _guidance_sections(indexed: IndexedGuidance) -> list[GuidanceSection]:
    return [
        GuidanceSection(
            source_path=document.relative_path,
            heading=section.heading,
            heading_hierarchy=section.heading_hierarchy,
            content=section.content,
            start_line=section.start_line,
            end_line=section.end_line,
            file_format=section.file_format,
            kind=cast(SectionKind, section.kind),
        )
        for document in indexed.documents
        for section in document.sections
        if section.kind in {"instruction", "configuration"}
    ]


class _ReadOnlyDatabase(SQLiteDatabase):
    """Open an existing guidance database without initialization or migrations."""

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = None
        try:
            uri = self.path.resolve().as_uri() + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True, timeout=self.timeout_seconds)
            connection.row_factory = sqlite3.Row
            row = connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
            if row[0] != SCHEMA_VERSION:
                raise StorageError("Unsupported guidance database schema version.")
            yield connection
        except (sqlite3.Error, OSError) as exc:
            raise StorageError("Could not read the supplied guidance database.") from exc
        finally:
            if connection is not None:
                connection.close()


def _draft_review(diff: DiffResult, database: Path) -> ReviewReport:
    try:
        indexed = GuidanceRepository(_ReadOnlyDatabase(database)).get_index(diff.repository_root)
    except StorageError as exc:
        _guidance_error(str(exc), code=4)
    if indexed is None:
        return run_deterministic_review(
            diff,
            warnings=("No guidance index exists for this repository in the supplied database.",),
        )
    return run_deterministic_review(
        diff,
        guidance_sections=_guidance_sections(indexed),
        warnings=("Indexed guidance may be stale; the draft does not refresh the index.",),
    )


@pr_app.command("draft")
def draft_pull_request(
    path: Annotated[Path | None, typer.Argument(help="Directory in the Git repository.")] = None,
    issue: Annotated[
        Path | None, typer.Option("--issue", help="UTF-8 issue description file.")
    ] = None,
    title: Annotated[
        str | None, typer.Option("--title", help="Title of the supplied issue.")
    ] = None,
    format_: Annotated[
        str, typer.Option("--format", help="Output format: markdown or json.")
    ] = "markdown",
    out: Annotated[Path | None, typer.Option("--out", help="Create a new output file.")] = None,
    staged: Annotated[bool, typer.Option("--staged", help="Use staged changes only.")] = False,
    base: Annotated[
        str | None, typer.Option("--base", help="Compare with this Git reference.")
    ] = None,
    include_untracked: Annotated[bool, typer.Option("--include-untracked")] = False,
    database: Annotated[
        Path | None, typer.Option("--database", help="Indexed guidance database.")
    ] = None,
    validation_report: Annotated[
        Path | None,
        typer.Option("--validation-report", help="JSON file with user-reported checks."),
    ] = None,
) -> None:
    """Generate a local draft without executing checks or changing Git state."""
    if format_ not in {"markdown", "json"}:
        _guidance_error("Format must be markdown or json.", code=2)
    if title and not issue:
        _guidance_error("--title requires --issue.", code=2)
    if title and len(title) > MAX_ISSUE_TITLE_CHARACTERS:
        _guidance_error("Issue title exceeds the size limit.", code=2)
    try:
        parsed = None
        if issue:
            body = _read_bounded_text(issue, MAX_ISSUE_CHARACTERS * 4)
            if len(body) > MAX_ISSUE_CHARACTERS:
                raise ValueError("Issue description exceeds the size limit.")
            parsed = understand_issue(IssueDescription(body=body, title=title))
        reported = _read_reported_validation(validation_report) if validation_report else ()
    except OSError:
        _guidance_error("Cannot read input. Check the file and read permissions.", code=2)
    except ValueError as exc:
        _guidance_error(str(exc), code=2)
    try:
        diff = GitRepository().diff(
            path if path is not None else Path.cwd(),
            staged_only=staged,
            base_reference=base,
            include_untracked=include_untracked,
        )
    except (ValueError, InvalidRepositoryPathError) as exc:
        _guidance_error(str(exc), code=2)
    except RepositoryError as exc:
        _guidance_error(str(exc), code=3)
    # Without an explicit database, avoid opening or creating any local cache.
    review = _draft_review(diff, database) if database else None
    try:
        draft = generate_pr_draft(
            diff, issue=parsed, review_report=review, reported_validation=reported
        )
        rendered = (
            render_pr_draft_json(draft) if format_ == "json" else render_pr_draft_markdown(draft)
        )
        if out:
            with out.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(rendered)
        else:
            typer.echo(rendered, nl=False)
    except FileExistsError:
        _guidance_error("Output already exists. Choose a new filename.", code=2)
    except PermissionError:
        _guidance_error("Permission denied. Choose a writable output directory.", code=2)
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        _guidance_error("Choose a new output file in an existing directory.", code=2)
    except OSError:
        _guidance_error("Cannot write draft. Check the output destination and free space.", code=2)
    except ValueError as exc:
        _guidance_error(str(exc), code=2)


def _read_bounded_text(path: Path, max_bytes: int) -> str:
    if not path.is_file():
        raise ValueError("Input must be an existing regular file.")
    with path.open("rb") as stream:
        data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("Input file exceeds the size limit.")
    return data.decode("utf-8")


def _read_reported_validation(path: Path) -> tuple[ReportedValidation, ...]:
    try:
        data = json.loads(_read_bounded_text(path, 65536))
    except RecursionError as exc:
        raise ValueError("Validation report is nested too deeply.") from exc
    if not isinstance(data, list) or len(data) > 100:
        raise ValueError("Validation report must be a JSON array of at most 100 entries.")
    result = []
    for item in data:
        if (
            not isinstance(item, dict)
            or set(item) != {"command", "outcome"}
            or not isinstance(item["command"], str)
            or not item["command"].strip()
            or len(item["command"]) > 500
            or item["outcome"] not in ("passed", "failed", "unknown")
        ):
            raise ValueError(
                "Each validation entry needs a command and passed, failed, or unknown outcome."
            )
        result.append(ReportedValidation(item["command"], cast(ReportedOutcome, item["outcome"])))
    return tuple(result)


def _guidance_error(message: str, *, code: int) -> NoReturn:
    typer.echo(f"Error: {_escape_terminal_controls(redact_absolute_paths(message))}", err=True)
    raise typer.Exit(code=code)


def _print_guidance_warnings(warnings: tuple[GuidanceWarning, ...]) -> None:
    for warning in warnings:
        source_path = warning.source_path
        prefix = f"{source_path}: " if source_path else ""
        message = redact_absolute_paths(prefix + warning.message)
        typer.echo(
            f"Warning: {_escape_terminal_controls(message)}",
            err=True,
        )


def _escape_terminal_controls(value: str) -> str:
    """Escape non-printable characters before displaying repository data."""
    return "".join(
        character if character.isprintable() else repr(character)[1:-1] for character in value
    )
