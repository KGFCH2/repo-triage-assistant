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


@pytest.mark.parametrize("filter_kind", ["clean", "process"])
def test_inspection_and_diff_disable_external_filters(tmp_path: Path, filter_kind: str) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-C", str(repository), *args], check=True, capture_output=True, timeout=10
        )

    git("init", "--quiet")
    git("config", "user.name", "Test User")
    git("config", "user.email", "test@example.invalid")
    tracked = repository / "tracked.txt"
    tracked.write_text("before\n", encoding="utf-8")
    git("add", "tracked.txt")
    git("commit", "--quiet", "-m", "initial")
    marker = tmp_path / "filter-ran"
    script = tmp_path / "filter.py"
    script.write_text(
        "import pathlib, sys\npathlib.Path(sys.argv[1]).write_text('ran')\n"
        "sys.stdout.buffer.write(sys.stdin.buffer.read())\n",
        encoding="utf-8",
    )
    command = subprocess.list2cmdline([sys.executable, str(script), str(marker)])
    git("config", f"filter.probe.{filter_kind}", command)
    git("config", "filter.probe.required", "true")
    (repository / ".gitattributes").write_text("tracked.txt filter=probe\n", encoding="utf-8")
    tracked.write_text("after\n", encoding="utf-8")
    index_before = (repository / ".git" / "index").read_bytes()
    adapter = GitRepository()
    assert adapter.inspect(repository).unstaged_changes == 1
    diff = adapter.diff(repository)
    assert any(file.path == "tracked.txt" and file.additions == 1 for file in diff.files)
    assert not marker.exists()
    assert (repository / ".git" / "index").read_bytes() == index_before


@pytest.mark.parametrize("operation", ["inspect", "diff"])
def test_concurrent_original_config_cannot_enable_filters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-C", str(repository), *args], check=True, capture_output=True, timeout=10
        )

    git("init", "--quiet")
    git("config", "user.name", "Test User")
    git("config", "user.email", "test@example.invalid")
    tracked = repository / "tracked.py"
    tracked.write_text("before\n", encoding="utf-8")
    git("add", "tracked.py")
    git("commit", "--quiet", "-m", "initial")
    marker = tmp_path / "filter-ran"
    tracked.write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('ran')\nprint('filtered')\n",
        encoding="utf-8",
    )
    (repository / ".gitattributes").write_text("tracked.py filter=probe\n", encoding="utf-8")
    original = GitRepository._run_process
    injected = False

    def inject_configuration(
        self: GitRepository, command: list[str], *, cwd: Path, environment: dict[str, str]
    ) -> subprocess.CompletedProcess[str]:
        nonlocal injected
        if "--git-dir" in command and not injected:
            git("config", "filter.probe.clean", Path(sys.executable).as_posix())
            git("config", "filter.probe.required", "true")
            injected = True
        return original(self, command, cwd=cwd, environment=environment)

    monkeypatch.setattr(GitRepository, "_run_process", inject_configuration)
    adapter = GitRepository()
    if operation == "inspect":
        adapter.inspect(repository)
    else:
        assert any(file.path == "tracked.py" for file in adapter.diff(repository).files)
    assert injected
    assert not marker.exists()


def test_inspection_never_refreshes_stale_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()

    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-C", str(repository), *args], check=True, capture_output=True, timeout=10
        )

    git("init", "--quiet")
    git("config", "user.name", "Test User")
    git("config", "user.email", "test@example.invalid")
    tracked = repository / "tracked.txt"
    tracked.write_text("unchanged\n", encoding="utf-8")
    git("add", "tracked.txt")
    git("commit", "--quiet", "-m", "initial")
    # Change only stat metadata so Git would otherwise refresh the index.
    timestamp = tracked.stat().st_mtime + 60
    os.utime(tracked, (timestamp, timestamp))
    index = repository / ".git" / "index"
    before = index.read_bytes()
    original = GitRepository._run_process
    observed: list[str] = []

    def check_snapshot_index(
        self: GitRepository, command: list[str], *, cwd: Path, environment: dict[str, str]
    ) -> subprocess.CompletedProcess[str]:
        if "--git-dir" in command:
            snapshot_index = Path(command[command.index("--git-dir") + 1]) / "index"
            snapshot_before = snapshot_index.read_bytes()
            result = original(self, command, cwd=cwd, environment=environment)
            assert snapshot_index.read_bytes() == snapshot_before
            observed.append(" ".join(command))
            return result
        return original(self, command, cwd=cwd, environment=environment)

    monkeypatch.setattr(GitRepository, "_run_process", check_snapshot_index)
    adapter = GitRepository()
    adapter.inspect(repository)
    assert not adapter.diff(repository).files
    assert index.read_bytes() == before
    assert any("status" in command for command in observed)
    assert any("--name-status" in command for command in observed)
    assert any("--patch" in command for command in observed)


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
    assert observed["env"]["GIT_NO_LAZY_FETCH"] == "1"
    assert observed["env"]["GIT_ALLOW_PROTOCOL"] == ""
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
