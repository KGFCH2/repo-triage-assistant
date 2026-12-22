"""Tests for the repository inspection CLI."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
from typer.testing import CliRunner

from repo_triage import __version__
from repo_triage import cli as cli_module
from repo_triage.cli import APP_DESCRIPTION, app
from repo_triage.git.repository import GitCommandError, GitRepository

runner = CliRunner()


def _git(repository: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repository), *arguments],
        capture_output=True,
        check=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=10,
    )
    return result.stdout


@pytest.fixture
def git_repository(tmp_path: Path) -> Path:
    """Create an isolated repository with one initial commit."""
    repository = tmp_path / "sample repository"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(repository)],
        capture_output=True,
        check=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=10,
    )
    _git(repository, "config", "user.name", "Test User")
    _git(repository, "config", "user.email", "test@example.invalid")
    (repository / "README.md").write_text("initial\n", encoding="utf-8")
    _git(repository, "add", "README.md")
    _git(repository, "commit", "--quiet", "-m", "initial commit")
    return repository


def test_help_shows_description_commands_and_examples() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert APP_DESCRIPTION in result.output
    assert "repo" in result.output
    assert "repo-triage repo inspect" in result.output


def test_version_shows_installed_package_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.output.strip() == f"repo-triage {__version__}"


def test_inspect_clean_repository(git_repository: Path) -> None:
    result = runner.invoke(app, ["repo", "inspect", str(git_repository)])
    expected_branch = _git(git_repository, "branch", "--show-current").strip()
    expected_head = _git(git_repository, "rev-parse", "--short", "HEAD").strip()

    assert result.exit_code == 0
    assert f"Repository root: {git_repository}" in result.output
    assert "Repository name: sample repository" in result.output
    assert f"Current branch: {expected_branch}" in result.output
    assert f"HEAD commit: {expected_head}" in result.output
    assert "Working-tree state: clean" in result.output
    assert "Staged changes: 0" in result.output
    assert "Unstaged changes: 0" in result.output
    assert "Untracked files: 0" in result.output


def test_inspect_defaults_to_current_directory(
    git_repository: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(git_repository)

    result = runner.invoke(app, ["repo", "inspect"])

    assert result.exit_code == 0
    assert f"Repository root: {git_repository}" in result.output


def test_inspect_from_nested_directory_resolves_repository_root(
    git_repository: Path,
) -> None:
    nested_path = git_repository / "nested" / "directory"
    nested_path.mkdir(parents=True)

    result = runner.invoke(app, ["repo", "inspect", str(nested_path)])

    assert result.exit_code == 0
    assert f"Repository root: {git_repository}" in result.output


def test_inspect_non_git_directory(git_repository: Path, tmp_path: Path) -> None:
    non_repository = tmp_path / "not-a-repository"
    non_repository.mkdir()

    result = runner.invoke(app, ["repo", "inspect", str(non_repository)])

    assert result.exit_code == 3
    assert "Not inside a Git working tree" in result.output


def test_inspect_missing_git_executable_has_actionable_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli_module,
        "GitRepository",
        lambda: GitRepository(git_executable="missing-git-for-cli-test"),
    )

    result = runner.invoke(app, ["repo", "inspect", str(tmp_path)])

    assert result.exit_code == 3
    assert "Git executable was not found" in result.output


def test_inspect_invalid_directory_reports_usage_error(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing"

    result = runner.invoke(app, ["repo", "inspect", str(missing_path)])

    assert result.exit_code == 2
    assert "does not exist" in result.output.lower()
    assert tmp_path.name not in result.output


def test_inspect_error_escapes_surrogateescape_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_inspection(self: GitRepository, path: Path | str = ".") -> None:
        del self, path
        raise GitCommandError("untrusted path bad\udcffname")

    monkeypatch.setattr(GitRepository, "inspect", fail_inspection)

    result = runner.invoke(app, ["repo", "inspect", "."])

    assert result.exit_code == 3
    assert "bad\\udcffname" in result.output
    assert "\udcff" not in result.output


def test_inspect_staged_modification(git_repository: Path) -> None:
    (git_repository / "README.md").write_text("staged change\n", encoding="utf-8")
    _git(git_repository, "add", "README.md")

    result = runner.invoke(app, ["repo", "inspect", str(git_repository)])

    assert result.exit_code == 0
    assert "Working-tree state: staged changes" in result.output
    assert "Staged changes: 1" in result.output
    assert "Unstaged changes: 0" in result.output


def test_inspect_unstaged_modification(git_repository: Path) -> None:
    (git_repository / "README.md").write_text("unstaged change\n", encoding="utf-8")

    result = runner.invoke(app, ["repo", "inspect", str(git_repository)])

    assert result.exit_code == 0
    assert "Working-tree state: unstaged changes" in result.output
    assert "Staged changes: 0" in result.output
    assert "Unstaged changes: 1" in result.output


def test_inspect_untracked_files(git_repository: Path) -> None:
    new_file = git_repository / "nested" / "new file ü.txt"
    new_file.parent.mkdir()
    new_file.write_text("untracked\n", encoding="utf-8")

    result = runner.invoke(app, ["repo", "inspect", str(git_repository)])

    assert result.exit_code == 0
    assert "Working-tree state: untracked files" in result.output
    assert "Untracked files: 1" in result.output


def test_inspect_counts_staged_and_unstaged_changes(git_repository: Path) -> None:
    readme = git_repository / "README.md"
    readme.write_text("staged content\n", encoding="utf-8")
    _git(git_repository, "add", "README.md")
    readme.write_text("unstaged content\n", encoding="utf-8")

    result = runner.invoke(app, ["repo", "inspect", str(git_repository)])

    assert result.exit_code == 0
    assert "Working-tree state: staged and unstaged changes" in result.output
    assert "Staged changes: 1" in result.output
    assert "Unstaged changes: 1" in result.output


def test_inspect_detached_head(git_repository: Path) -> None:
    _git(git_repository, "checkout", "--quiet", "--detach", "HEAD")

    result = runner.invoke(app, ["repo", "inspect", str(git_repository)])

    assert result.exit_code == 0
    assert "Current branch: Detached HEAD" in result.output


def test_inspect_counts_staged_rename_as_one_change(git_repository: Path) -> None:
    _git(git_repository, "mv", "README.md", "RENAMED.md")

    result = runner.invoke(app, ["repo", "inspect", str(git_repository)])

    assert result.exit_code == 0
    assert "Staged changes: 1" in result.output


def test_inspect_repository_without_commits(tmp_path: Path) -> None:
    repository = tmp_path / "empty-repository"
    repository.mkdir()
    subprocess.run(
        ["git", "init", "--quiet", str(repository)],
        capture_output=True,
        check=True,
        shell=False,
        timeout=10,
    )

    result = runner.invoke(app, ["repo", "inspect", str(repository)])

    assert result.exit_code == 0
    assert "HEAD commit: No commits yet" in result.output


def test_diff_analyze_renders_deterministic_findings_and_missing_index_warning(
    git_repository: Path, tmp_path: Path
) -> None:
    source = git_repository / "src" / "module.py"
    source.parent.mkdir()
    source.write_text("value = 1  \n", encoding="utf-8")
    database = tmp_path / "guidance.sqlite3"

    result = runner.invoke(
        app,
        [
            "diff",
            "analyze",
            str(git_repository),
            "--include-untracked",
            "--database",
            str(database),
        ],
    )

    assert result.exit_code == 0
    assert "whitespace.trailing" in result.output
    assert "tests.not_changed" in result.output
    assert "No repository guidance is indexed" in result.output


def test_diff_analyze_uses_the_indexed_repository_guidance(
    git_repository: Path, tmp_path: Path
) -> None:
    (git_repository / "AGENTS.md").write_text(
        "# Instructions\nKeep changes focused.\n", encoding="utf-8"
    )
    database = tmp_path / "guidance.sqlite3"
    index_result = runner.invoke(
        app,
        ["guidance", "index", str(git_repository), "--database", str(database)],
    )
    assert index_result.exit_code == 0

    source = git_repository / "src" / "module.py"
    source.parent.mkdir()
    source.write_text("value = 1\n", encoding="utf-8")
    result = runner.invoke(
        app,
        [
            "diff",
            "analyze",
            str(git_repository),
            "--include-untracked",
            "--database",
            str(database),
        ],
    )

    assert result.exit_code == 0
    assert "guidance.applicable" in result.output
    assert "AGENTS.md#Instructions" in result.output
    assert "pending changes" not in result.output


def test_guidance_index_show_and_status_commands(git_repository: Path, tmp_path: Path) -> None:
    (git_repository / "AGENTS.md").write_text("# Review\nKeep changes small.\n", encoding="utf-8")
    database = tmp_path / "guidance.sqlite3"
    database_option = ["--database", str(database)]

    initial_status = runner.invoke(
        app, ["guidance", "status", str(git_repository), *database_option]
    )
    indexed = runner.invoke(app, ["guidance", "index", str(git_repository), *database_option])
    shown = runner.invoke(app, ["guidance", "show", str(git_repository), *database_option])
    current_status = runner.invoke(
        app, ["guidance", "status", str(git_repository), *database_option]
    )

    assert initial_status.exit_code == 0
    assert "Pending changes: 2" in initial_status.output
    assert indexed.exit_code == 0
    assert "New files indexed: 2" in indexed.output
    assert shown.exit_code == 0
    assert "AGENTS.md" in shown.output
    assert "Keep changes small." in shown.output
    assert current_status.exit_code == 0
    assert "Indexed files: 2" in current_status.output
    assert "Pending changes: 0" in current_status.output


def test_guidance_show_reports_missing_index(git_repository: Path, tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        ["guidance", "show", str(git_repository), "--database", str(tmp_path / "missing.db")],
    )

    assert result.exit_code == 4
    assert "No guidance index exists" in result.output


def test_guidance_command_rejects_non_repository(tmp_path: Path) -> None:
    result = runner.invoke(app, ["guidance", "index", str(tmp_path)])

    assert result.exit_code == 3
    assert "Not inside a Git working tree" in result.output


def test_pr_draft_cli_is_read_only(git_repository: Path, tmp_path: Path) -> None:
    issue = tmp_path / "issue.md"
    issue.write_text(
        "## Problem statement\nCache fails.\n## Acceptance criteria\n- Cache works.\n",
        encoding="utf-8",
    )
    report = tmp_path / "checks.json"
    report.write_text('[{"command":"pytest","outcome":"passed"}]', encoding="utf-8")
    source = git_repository / "README.md"
    source.write_text("changed\n", encoding="utf-8")
    index = git_repository / ".git" / "index"
    before = index.read_bytes()
    output = tmp_path / "draft.json"
    args = [
        "pr",
        "draft",
        str(git_repository),
        "--issue",
        str(issue),
        "--title",
        "Cache fix",
        "--format",
        "json",
        "--validation-report",
        str(report),
        "--out",
        str(output),
    ]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["pr_draft"]["title"] == "Cache fix"
    assert data["pr_draft"]["validation"]["independently_verified"] == []
    assert data["pr_draft"]["validation"]["user_reported"][0]["outcome"] == "passed"
    assert str(git_repository) not in output.read_text(encoding="utf-8")
    assert index.read_bytes() == before
    assert source.read_text(encoding="utf-8") == "changed\n"
    original_output = output.read_bytes()
    repeated = runner.invoke(app, args)
    assert repeated.exit_code == 2
    assert "already exists" in repeated.output
    assert output.name not in repeated.output and tmp_path.name not in repeated.output
    assert output.read_bytes() == original_output


def test_guidance_heading_privacy(git_repository: Path, tmp_path: Path) -> None:
    (git_repository / "AGENTS.md").write_text(
        "# Check src/cache.py and *///home/private/secret.py*\nRules\n"
        "## Inspect ~~C:\\Users\\private\\secret.py~~\nRules\n"
        "### Inspect ~~\\\\server\\share\\secret.py~~\nRules\n",
        encoding="utf-8",
    )
    args = [str(git_repository), "--database", str(tmp_path / "rules.db")]
    assert runner.invoke(app, ["guidance", "index", *args]).exit_code == 0
    shown = runner.invoke(app, ["guidance", "show", *args])
    assert shown.exit_code == 0
    assert "src/cache.py" in shown.output and "secret.py" not in shown.output
    (git_repository / "README.md").write_text("changed\n", encoding="utf-8")
    review = runner.invoke(app, ["diff", "analyze", *args])
    assert review.exit_code == 0
    assert "AGENTS.md#Check src/cache.py" in review.output
    assert review.output.count("[absolute path omitted]") >= 3
    assert "Explanation:" in review.output
    for fmt in ("markdown", "json"):
        draft = runner.invoke(app, ["pr", "draft", *args, "--format", fmt])
        assert draft.exit_code == 0
        assert "guidance" in draft.output
        for token in ("private", "secret", "server"):
            assert token not in review.output + draft.output


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (PermissionError, "writable"),
        (FileNotFoundError, "existing directory"),
        (IsADirectoryError, "existing directory"),
        (OSError, "free space"),
    ],
)
def test_private_output_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: type[OSError], message: str
) -> None:
    from repo_triage.domain.models import DiffResult

    destination = tmp_path / "private-output.json"
    monkeypatch.setattr(Path, "open", Mock(side_effect=error(str(destination))))
    monkeypatch.setattr(
        GitRepository, "diff", lambda *a, **kw: DiffResult(tmp_path, (), False, None, 0)
    )
    result = runner.invoke(app, ["pr", "draft", "--out", str(destination)])
    assert result.exit_code == 2
    assert message in result.output
    assert destination.name not in result.output and tmp_path.name not in result.output


@pytest.mark.parametrize(
    "extra",
    [
        ["--format", "xml"],
        ["--title", "Missing issue"],
        ["--issue", "missing-issue.md"],
    ],
)
def test_pr_draft_rejects_invalid_options(git_repository: Path, extra: list[str]) -> None:
    result = runner.invoke(app, ["pr", "draft", str(git_repository), *extra])
    assert result.exit_code == 2
    assert "Error:" in result.output


def test_pr_draft_rejects_invalid_validation_report(git_repository: Path, tmp_path: Path) -> None:
    report = tmp_path / "report.json"
    for content in (
        '{"command":"pytest"}',
        '[{"command":"pytest","outcome":"verified"}]',
        "x" * 65537,
        "[" * 2000,
    ):
        report.write_text(content, encoding="utf-8")
        result = runner.invoke(
            app, ["pr", "draft", str(git_repository), "--validation-report", str(report)]
        )
        assert result.exit_code == 2
        assert "Error:" in result.output


def test_pr_draft_guidance_database_is_read_only(git_repository: Path, tmp_path: Path) -> None:
    database = tmp_path / "guidance.sqlite3"
    missing = runner.invoke(app, ["pr", "draft", str(git_repository), "--database", str(database)])
    assert missing.exit_code == 4
    assert not database.exists()
    indexed = runner.invoke(
        app, ["guidance", "index", str(git_repository), "--database", str(database)]
    )
    assert indexed.exit_code == 0, indexed.output
    before = database.read_bytes()
    result = runner.invoke(
        app, ["pr", "draft", str(git_repository), "--database", str(database), "--format", "json"]
    )
    assert result.exit_code == 0, result.output
    assert database.read_bytes() == before
    assert any("stale" in warning for warning in json.loads(result.output)["warnings"])


@pytest.mark.parametrize(("group", "command"), [("pr", "draft"), ("diff", "analyze")])
def test_staged_and_untracked_are_incompatible(
    git_repository: Path, group: str, command: str
) -> None:
    result = runner.invoke(
        app, [group, command, str(git_repository), "--staged", "--include-untracked"]
    )
    assert result.exit_code == 2
    assert "staged_only cannot be combined with include_untracked" in result.output
