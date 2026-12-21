"""Typer commands for local repository inspection."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, NoReturn, cast

import typer

from repo_triage import __version__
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
from repo_triage.review import analyze_diff as run_deterministic_review
from repo_triage.storage.database import StorageError

APP_NAME = "repo-triage"
APP_DESCRIPTION = "A local-first assistant for repository triage and pull request preparation."
EXAMPLES = """Examples:
  repo-triage repo inspect
  repo-triage repo inspect ./path/to/repository
  repo-triage guidance index ./path/to/repository
  repo-triage guidance status ./path/to/repository
  repo-triage diff analyze ./path/to/repository --include-untracked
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
        typer.echo(f"Error: {_escape_terminal_controls(str(exc))}", err=True)
        raise typer.Exit(code=2) from exc
    except RepositoryError as exc:
        typer.echo(f"Error: {_escape_terminal_controls(str(exc))}", err=True)
        raise typer.Exit(code=3) from exc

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
            heading = " / ".join(section.heading_hierarchy) or "(preamble)"
            typer.echo(
                f"  Lines {section.start_line}-{section.end_line} "
                f"[{section.kind}] {_escape_terminal_controls(heading)}"
            )
            if section.content:
                for line in section.content.splitlines():
                    typer.echo(f"    {_escape_terminal_controls(line)}")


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
        for document in indexed.documents:
            for section in document.sections:
                if section.kind not in {"instruction", "configuration"}:
                    continue
                sections.append(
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
                )
    except GuidanceNotIndexedError:
        warnings.append(
            "No repository guidance is indexed; run 'repo-triage guidance index' to enable "
            "guidance matching."
        )
    except StorageError as exc:
        _guidance_error(str(exc), code=4)
    except RepositoryError as exc:
        _guidance_error(str(exc), code=3)

    report = run_deterministic_review(diff, guidance_sections=sections, warnings=warnings)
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
        typer.echo(f"Warning: {_escape_terminal_controls(warning)}", err=True)


def _guidance_error(message: str, *, code: int) -> NoReturn:
    typer.echo(f"Error: {_escape_terminal_controls(message)}", err=True)
    raise typer.Exit(code=code)


def _print_guidance_warnings(warnings: tuple[GuidanceWarning, ...]) -> None:
    for warning in warnings:
        source_path = warning.source_path
        prefix = f"{source_path}: " if source_path else ""
        typer.echo(
            f"Warning: {_escape_terminal_controls(prefix + warning.message)}",
            err=True,
        )


def _escape_terminal_controls(value: str) -> str:
    """Escape non-printable characters before displaying repository data."""
    return "".join(
        character if character.isprintable() else repr(character)[1:-1] for character in value
    )
