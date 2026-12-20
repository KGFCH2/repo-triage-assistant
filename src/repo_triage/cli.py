"""Typer commands for local repository inspection."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from repo_triage import __version__
from repo_triage.git.repository import (
    GitRepository,
    InvalidRepositoryPathError,
    RepositoryError,
)

APP_NAME = "repo-triage"
APP_DESCRIPTION = "A local-first assistant for repository triage and pull request preparation."
EXAMPLES = """Examples:
  repo-triage repo inspect
  repo-triage repo inspect ./path/to/repository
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


def _escape_terminal_controls(value: str) -> str:
    """Escape non-printable characters before displaying repository data."""
    return "".join(
        character if character.isprintable() else repr(character)[1:-1] for character in value
    )
