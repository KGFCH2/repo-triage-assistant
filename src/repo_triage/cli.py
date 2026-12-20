"""Typer commands for local repository inspection."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, NoReturn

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
from repo_triage.guidance.models import GuidanceWarning
from repo_triage.storage.database import StorageError

APP_NAME = "repo-triage"
APP_DESCRIPTION = "A local-first assistant for repository triage and pull request preparation."
EXAMPLES = """Examples:
  repo-triage repo inspect
  repo-triage repo inspect ./path/to/repository
  repo-triage guidance index ./path/to/repository
  repo-triage guidance status ./path/to/repository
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
