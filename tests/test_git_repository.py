"""Tests for the read-only Git subprocess adapter."""

import os
import subprocess
import sys
from pathlib import Path
from threading import enumerate as enumerate_threads

import pytest

from repo_triage.git import repository as repository_module
from repo_triage.git.repository import (
    GitCommandError,
    GitExecutableNotFoundError,
    GitOutputLimitError,
    GitRepository,
    InvalidRepositoryPathError,
)


def test_inspect_rejects_file_path(tmp_path: Path) -> None:
    file_path = tmp_path / "file.txt"
    file_path.write_text("not a directory", encoding="utf-8")

    with pytest.raises(InvalidRepositoryPathError, match="Path is not a directory"):
        GitRepository().inspect(file_path)


def test_inspect_rejects_unresolvable_path() -> None:
    with pytest.raises(InvalidRepositoryPathError, match="cannot be resolved"):
        GitRepository().inspect("\0")


def test_inspection_does_not_modify_git_index(tmp_path: Path) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()
    subprocess.run(["git", "init", "--quiet", str(repository)], check=True, shell=False, timeout=10)
    subprocess.run(
        ["git", "-C", str(repository), "config", "user.name", "Test User"],
        check=True,
        shell=False,
        timeout=10,
    )
    subprocess.run(
        ["git", "-C", str(repository), "config", "user.email", "test@example.invalid"],
        check=True,
        shell=False,
        timeout=10,
    )
    tracked_file = repository / "tracked.txt"
    tracked_file.write_text("committed\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(repository), "add", "tracked.txt"],
        check=True,
        shell=False,
        timeout=10,
    )
    subprocess.run(
        ["git", "-C", str(repository), "commit", "--quiet", "-m", "initial"],
        check=True,
        shell=False,
        timeout=10,
    )
    tracked_file.write_text("working tree change\n", encoding="utf-8")
    index_path = repository / ".git" / "index"
    index_before = index_path.read_bytes()

    GitRepository().inspect(repository)

    assert index_path.read_bytes() == index_before


def test_inspect_reports_missing_git_executable(tmp_path: Path) -> None:
    with pytest.raises(GitExecutableNotFoundError, match="Git executable was not found"):
        GitRepository(git_executable="missing-git-executable-for-test").inspect(tmp_path)


def test_git_subprocess_is_bounded_and_never_uses_a_shell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    observed: dict[str, object] = {}

    real_popen = repository_module.subprocess.Popen

    def observe_popen(command: list[str], **kwargs: object) -> subprocess.Popen[bytes]:
        observed["command"] = command
        observed.update(kwargs)
        return real_popen(command, **kwargs)

    monkeypatch.setattr(repository_module.subprocess, "Popen", observe_popen)

    GitRepository(timeout_seconds=4)._run_git_result(["--version"], cwd=tmp_path)

    assert observed["shell"] is False
    assert observed["stdout"] == subprocess.PIPE
    assert observed["stderr"] == subprocess.PIPE
    assert "--no-pager" in observed["command"]
    assert "diff.external=" in observed["command"]
    assert observed["env"]["GIT_OPTIONAL_LOCKS"] == "0"
    assert observed["env"]["GIT_PAGER"] == "cat"
    assert observed["env"]["GIT_EXTERNAL_DIFF"] == ""


def _python_command(source: str) -> list[str]:
    return [sys.executable, "-c", source]


def _assert_reader_threads_stopped(process_id: int) -> None:
    prefix = f"repo-triage-git-{process_id}-"
    assert not any(thread.name.startswith(prefix) for thread in enumerate_threads())


@pytest.mark.parametrize("output", ["four", "12345678"])
def test_bounded_process_accepts_output_at_or_below_limit(tmp_path: Path, output: str) -> None:
    source = f"import sys; sys.stdout.write({output!r})"
    result = GitRepository(max_output_bytes=8)._run_process(
        _python_command(source), cwd=tmp_path, environment=os.environ.copy()
    )

    assert result.stdout == output
    assert result.stderr == ""


def test_bounded_process_rejects_output_over_limit(tmp_path: Path) -> None:
    source = "import sys; sys.stdout.write('123456789'); sys.stdout.flush()"

    with pytest.raises(GitOutputLimitError, match="exceeded the 8-byte output limit"):
        GitRepository(max_output_bytes=8)._run_process(
            _python_command(source), cwd=tmp_path, environment=os.environ.copy()
        )


def test_bounded_process_terminates_child_after_limit_exceeded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    children: list[subprocess.Popen[bytes]] = []
    real_popen = repository_module.subprocess.Popen

    def track_child(command: list[str], **kwargs: object) -> subprocess.Popen[bytes]:
        child = real_popen(command, **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(repository_module.subprocess, "Popen", track_child)
    source = "import sys, time; sys.stdout.write('x' * 100000); sys.stdout.flush(); time.sleep(10)"

    with pytest.raises(GitOutputLimitError):
        GitRepository(timeout_seconds=5, max_output_bytes=8)._run_process(
            _python_command(source), cwd=tmp_path, environment=os.environ.copy()
        )

    assert children
    assert children[0].poll() is not None
    _assert_reader_threads_stopped(children[0].pid)


def test_bounded_process_captures_useful_stderr(tmp_path: Path) -> None:
    source = "import sys; sys.stderr.write('useful Git error'); sys.exit(2)"
    result = GitRepository(max_output_bytes=64)._run_process(
        _python_command(source), cwd=tmp_path, environment=os.environ.copy()
    )

    assert result.returncode == 2
    assert result.stderr == "useful Git error"


def test_bounded_process_limits_combined_stdout_and_stderr(tmp_path: Path) -> None:
    source = "import sys; sys.stdout.write('12345'); sys.stderr.write('678901')"

    with pytest.raises(GitOutputLimitError, match="10-byte output limit"):
        GitRepository(max_output_bytes=10)._run_process(
            _python_command(source), cwd=tmp_path, environment=os.environ.copy()
        )


def test_bounded_process_timeout_terminates_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    children: list[subprocess.Popen[bytes]] = []
    real_popen = repository_module.subprocess.Popen

    def track_child(command: list[str], **kwargs: object) -> subprocess.Popen[bytes]:
        child = real_popen(command, **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(repository_module.subprocess, "Popen", track_child)
    source = "import time; time.sleep(10)"

    with pytest.raises(GitCommandError, match="timed out after 0.1 seconds"):
        GitRepository(timeout_seconds=0.1)._run_process(
            _python_command(source), cwd=tmp_path, environment=os.environ.copy()
        )

    assert children
    assert children[0].poll() is not None
    _assert_reader_threads_stopped(children[0].pid)


def test_git_trace_environment_is_not_inherited(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    observed_environment: dict[str, str] = {}
    real_popen = repository_module.subprocess.Popen

    def observe_popen(command: list[str], **kwargs: object) -> subprocess.Popen[bytes]:
        observed_environment.update(kwargs["env"])
        return real_popen(command, **kwargs)

    monkeypatch.setenv("GIT_TRACE", str(tmp_path / "trace.log"))
    monkeypatch.setenv("GIT_EXTERNAL_DIFF", "external-diff-command")
    monkeypatch.setattr(repository_module.subprocess, "Popen", observe_popen)

    GitRepository()._run_git_result(["--version"], cwd=tmp_path)

    assert "GIT_TRACE" not in observed_environment
    assert observed_environment["GIT_EXTERNAL_DIFF"] == ""
