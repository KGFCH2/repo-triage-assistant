"""Read-only inspection of local Git working trees."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic
from typing import BinaryIO

COMMAND_TIMEOUT_SECONDS = 10
MAX_OUTPUT_BYTES = 10 * 1024 * 1024


class RepositoryError(Exception):
    """Base class for repository inspection errors."""


class GitExecutableNotFoundError(RepositoryError):
    """Raised when the Git executable cannot be started."""


class InvalidRepositoryPathError(RepositoryError):
    """Raised when the requested path is invalid or is not a directory."""


class NotGitRepositoryError(RepositoryError):
    """Raised when a path is not inside a Git working tree."""


class GitCommandError(RepositoryError):
    """Raised when Git fails while inspecting a working tree."""


class GitOutputLimitError(GitCommandError):
    """Raised when Git produces more combined output than allowed."""


@dataclass(frozen=True, slots=True)
class RepositoryInspection:
    """A read-only summary of a Git working tree."""

    root: Path
    name: str
    branch: str
    head: str
    staged_changes: int
    unstaged_changes: int
    untracked_files: int

    @property
    def working_tree_state(self) -> str:
        """Return a stable human-readable summary of the working-tree state."""
        staged = self.staged_changes > 0
        unstaged = self.unstaged_changes > 0
        untracked = self.untracked_files > 0
        if not (staged or unstaged or untracked):
            return "clean"
        if staged and unstaged:
            return "staged and unstaged changes"
        if staged:
            return "staged changes"
        if unstaged:
            return "unstaged changes"
        return "untracked files"


class GitRepository:
    """Inspect a Git repository using bounded, read-only Git commands."""

    def __init__(
        self,
        git_executable: str = "git",
        timeout_seconds: float = COMMAND_TIMEOUT_SECONDS,
        max_output_bytes: int = MAX_OUTPUT_BYTES,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")
        if max_output_bytes <= 0:
            raise ValueError("max_output_bytes must be greater than zero")
        self._git_executable = git_executable
        self._timeout_seconds = timeout_seconds
        self._max_output_bytes = max_output_bytes

    def inspect(self, path: Path | str = ".") -> RepositoryInspection:
        """Inspect the repository containing *path*."""
        root = self.resolve_root(path)

        branch_result = self._run_git_result(
            ["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=root
        )
        if branch_result.returncode == 0:
            branch = branch_result.stdout.strip()
        elif branch_result.returncode == 1:
            branch = "Detached HEAD"
        else:
            raise self._command_error("symbolic-ref", branch_result)

        head_result = self._run_git_result(["rev-parse", "--short", "HEAD"], cwd=root)
        if head_result.returncode == 0:
            head = head_result.stdout.strip()
        else:
            # A newly initialized repository has a valid branch but no commit yet.
            verify_result = self._run_git_result(
                ["rev-parse", "--verify", "--quiet", "HEAD"], cwd=root
            )
            if verify_result.returncode == 1:
                head = "No commits yet"
            else:
                raise self._command_error("rev-parse HEAD", head_result)

        status_output = self._run_git(
            ["status", "--porcelain=v1", "-z", "--untracked-files=all"], cwd=root
        )
        staged, unstaged, untracked = self._count_status_entries(status_output)

        return RepositoryInspection(
            root=root,
            name=root.name or str(root),
            branch=branch or "(unknown)",
            head=head or "(unknown)",
            staged_changes=staged,
            unstaged_changes=unstaged,
            untracked_files=untracked,
        )

    def resolve_root(self, path: Path | str = ".") -> Path:
        """Resolve a path to its containing Git working-tree root."""
        requested_path = Path(path).expanduser()
        try:
            resolved_path = requested_path.resolve(strict=True)
        except (OSError, RuntimeError, ValueError) as exc:
            raise InvalidRepositoryPathError(
                f"Path does not exist or cannot be resolved: {requested_path}"
            ) from exc
        if not resolved_path.is_dir():
            raise InvalidRepositoryPathError(f"Path is not a directory: {resolved_path}")

        root_output = self._run_git(
            ["rev-parse", "--show-toplevel"], cwd=resolved_path, missing_is_not_repo=True
        )
        return Path(root_output.rstrip("\r\n")).resolve()

    def _run_git(
        self,
        arguments: Sequence[str],
        *,
        cwd: Path,
        missing_is_not_repo: bool = False,
    ) -> str:
        result = self._run_git_result(arguments, cwd=cwd)
        if result.returncode != 0:
            if missing_is_not_repo:
                raise NotGitRepositoryError(f"Not inside a Git working tree: {cwd}")
            raise self._command_error(" ".join(arguments), result)
        return result.stdout

    def _run_git_result(
        self, arguments: Sequence[str], *, cwd: Path
    ) -> subprocess.CompletedProcess[str]:
        command = [
            self._git_executable,
            "--no-pager",
            "-c",
            "core.pager=cat",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.untrackedCache=false",
            "-c",
            "diff.external=",
            "-C",
            str(cwd),
            *arguments,
        ]
        environment = os.environ.copy()
        environment.update(
            {
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_PAGER": "cat",
                "GIT_TERMINAL_PROMPT": "0",
                "PAGER": "cat",
                "GIT_EXTERNAL_DIFF": "",
            }
        )
        ignored_variables = {
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_INDEX_FILE",
            "GIT_COMMON_DIR",
            "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES",
            "GIT_CEILING_DIRECTORIES",
            "GIT_DISCOVERY_ACROSS_FILESYSTEM",
            "GIT_NAMESPACE",
            "GIT_PREFIX",
        }
        for variable in tuple(environment):
            if variable in ignored_variables or variable.startswith("GIT_TRACE"):
                environment.pop(variable, None)

        return self._run_process(command, cwd=cwd, environment=environment)

    def _run_process(
        self,
        command: Sequence[str],
        *,
        cwd: Path,
        environment: dict[str, str],
    ) -> subprocess.CompletedProcess[str]:
        """Run one child with bounded, concurrently drained stdout and stderr."""
        try:
            process = subprocess.Popen(
                list(command),
                cwd=cwd,
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                shell=False,
            )
        except FileNotFoundError as exc:
            raise GitExecutableNotFoundError(
                f"Git executable was not found: {self._git_executable}"
            ) from exc
        except OSError as exc:
            raise GitCommandError(f"Could not run Git: {exc}") from exc

        stdout_buffer = bytearray()
        stderr_buffer = bytearray()
        output_limit_exceeded = Event()
        output_lock = Lock()
        reader_errors: list[OSError] = []
        captured_bytes = 0

        def drain(stream: BinaryIO, buffer: bytearray) -> None:
            nonlocal captured_bytes
            try:
                while chunk := stream.read(64 * 1024):
                    with output_lock:
                        available = max(0, self._max_output_bytes - captured_bytes)
                        kept = min(len(chunk), available)
                        if kept:
                            buffer.extend(chunk[:kept])
                            captured_bytes += kept
                        if kept < len(chunk):
                            output_limit_exceeded.set()
            except OSError as exc:
                with output_lock:
                    reader_errors.append(exc)

        assert process.stdout is not None
        assert process.stderr is not None
        stdout_thread = Thread(
            target=drain,
            args=(process.stdout, stdout_buffer),
            daemon=True,
            name=f"repo-triage-git-{process.pid}-stdout",
        )
        stderr_thread = Thread(
            target=drain,
            args=(process.stderr, stderr_buffer),
            daemon=True,
            name=f"repo-triage-git-{process.pid}-stderr",
        )
        started_threads: list[Thread] = []
        try:
            for thread in (stdout_thread, stderr_thread):
                thread.start()
                started_threads.append(thread)
        except BaseException:
            self._terminate_process(process)
            for thread in started_threads:
                thread.join(timeout=2)
            process.stdout.close()
            process.stderr.close()
            raise

        deadline = monotonic() + self._timeout_seconds
        timed_out = False
        try:
            while True:
                if output_limit_exceeded.is_set():
                    self._terminate_process(process)
                    break
                remaining = deadline - monotonic()
                if remaining <= 0:
                    timed_out = True
                    self._terminate_process(process)
                    break
                try:
                    process.wait(timeout=min(remaining, 0.05))
                    break
                except subprocess.TimeoutExpired:
                    continue
        except BaseException:
            self._terminate_process(process)
            raise
        finally:
            stdout_thread.join(timeout=2)
            stderr_thread.join(timeout=2)
            if process.stdout is not None:
                process.stdout.close()
            if process.stderr is not None:
                process.stderr.close()

        if stdout_thread.is_alive() or stderr_thread.is_alive():
            self._terminate_process(process)
            raise GitCommandError("Git output streams did not close after process exit.")
        if reader_errors:
            raise GitCommandError(f"Could not read Git output: {reader_errors[0]}")

        stdout = stdout_buffer.decode("utf-8", errors="replace")
        stderr = stderr_buffer.decode("utf-8", errors="replace")
        # The parent-observed deadline wins if it expires before overflow is observed.
        if timed_out:
            detail = self._bounded_stderr(stderr)
            message = f"Git command timed out after {self._timeout_seconds:g} seconds."
            if detail:
                message = f"{message} {detail}"
            raise GitCommandError(message)
        if output_limit_exceeded.is_set():
            detail = self._bounded_stderr(stderr)
            message = f"Git command exceeded the {self._max_output_bytes}-byte output limit."
            if detail:
                message = f"{message} {detail}"
            raise GitOutputLimitError(message)

        return subprocess.CompletedProcess(list(command), process.returncode, stdout, stderr)

    @staticmethod
    def _terminate_process(process: subprocess.Popen[bytes]) -> None:
        """Terminate promptly, escalating to kill if the child does not exit."""
        if process.poll() is not None:
            return
        try:
            process.terminate()
        except OSError:
            pass
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except OSError:
                pass
            process.wait()

    @staticmethod
    def _bounded_stderr(stderr: str) -> str:
        """Keep useful stderr while limiting error-message size."""
        return stderr.strip()[:1000]

    @staticmethod
    def _command_error(operation: str, result: subprocess.CompletedProcess[str]) -> GitCommandError:
        detail = result.stderr.strip()[:1000] or f"exit status {result.returncode}"
        return GitCommandError(f"Git {operation} failed: {detail}")

    @staticmethod
    def _count_status_entries(status_output: str) -> tuple[int, int, int]:
        staged = 0
        unstaged = 0
        untracked = 0
        entries = status_output.split("\0")
        index = 0
        while index < len(entries):
            entry = entries[index]
            index += 1
            if not entry:
                continue
            if len(entry) < 3:
                continue
            index_status, worktree_status = entry[0], entry[1]
            if index_status == "?" and worktree_status == "?":
                untracked += 1
                continue
            if index_status != " ":
                staged += 1
            if worktree_status != " ":
                unstaged += 1
            if index_status in {"R", "C"} or worktree_status in {"R", "C"}:
                # Porcelain v1 -z emits the original path as a following NUL field.
                if index < len(entries):
                    index += 1
        return staged, unstaged, untracked
