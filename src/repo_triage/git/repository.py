"""Read-only inspection of local Git working trees."""

from __future__ import annotations

import os
import re
import stat
import subprocess
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from threading import Event, Lock, Thread
from time import monotonic
from typing import BinaryIO

from repo_triage.domain.models import DiffFileMetadata, DiffResult, DiffWarning
from repo_triage.git.diff import (
    DiffParseError,
    make_untracked_file,
    parse_name_status_z,
    parse_unified_diff,
)

COMMAND_TIMEOUT_SECONDS = 10
MAX_OUTPUT_BYTES = 10 * 1024 * 1024
MAX_GIT_METADATA_BYTES = 256 * 1024 * 1024
DEFAULT_MAX_DIFF_FILES = 500
DEFAULT_MAX_UNTRACKED_FILE_BYTES = 1024 * 1024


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


class GitDiffLimitError(GitOutputLimitError):
    """Raised when a diff exceeds a file, line, or untracked-content limit."""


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
        self._git_directory: Path | None = None
        self._comparison_settings: tuple[str, ...] = ()

    def inspect(self, path: Path | str = ".") -> RepositoryInspection:
        """Inspect the repository containing *path*."""
        root = self.resolve_root(path)
        with self._isolated_repository(root) as isolated:
            return isolated._inspect_root(root)

    def _inspect_root(self, root: Path) -> RepositoryInspection:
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
            [
                "status",
                "--porcelain=v1",
                "-z",
                "--untracked-files=all",
                "--ignore-submodules=dirty",
            ],
            cwd=root,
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

    def diff(
        self,
        path: Path | str = ".",
        *,
        staged_only: bool = False,
        base_reference: str | None = None,
        include_untracked: bool = False,
        max_files: int = DEFAULT_MAX_DIFF_FILES,
        max_untracked_file_bytes: int = DEFAULT_MAX_UNTRACKED_FILE_BYTES,
    ) -> DiffResult:
        """Extract a bounded read-only diff and normalize it into domain models.

        The default compares the working tree (including staged content) to
        `HEAD`. A base reference compares the merge base of that reference and
        `HEAD` to the current tracked working tree.
        """
        if max_files <= 0:
            raise ValueError("max_files must be greater than zero")
        if max_untracked_file_bytes <= 0:
            raise ValueError("max_untracked_file_bytes must be greater than zero")
        if staged_only and base_reference is not None:
            raise ValueError("staged_only cannot be combined with base_reference")
        if staged_only and include_untracked:
            raise ValueError("staged_only cannot be combined with include_untracked")

        root = self.resolve_root(path)
        base_commit = (
            self._resolve_commit(root, base_reference) if base_reference is not None else None
        )
        with self._isolated_repository(root) as isolated:
            return isolated._diff_root(
                root,
                staged_only=staged_only,
                base_reference=base_reference,
                base_commit=base_commit,
                include_untracked=include_untracked,
                max_files=max_files,
                max_untracked_file_bytes=max_untracked_file_bytes,
            )

    def _diff_root(
        self,
        root: Path,
        *,
        staged_only: bool,
        base_reference: str | None,
        base_commit: str | None,
        include_untracked: bool,
        max_files: int,
        max_untracked_file_bytes: int,
    ) -> DiffResult:
        if base_commit is not None:
            comparison = ["--merge-base", base_commit]
        else:
            head = self._run_git_result(
                ["rev-parse", "--verify", "--quiet", "--end-of-options", "HEAD^{commit}"],
                cwd=root,
            )
            if staged_only and head.returncode == 1:
                comparison = ["--cached"]
            elif head.returncode != 0:
                if staged_only:
                    raise self._command_error("rev-parse HEAD", head)
                raise GitCommandError(
                    "Cannot compare the working tree with HEAD because this repository "
                    "has no commit yet."
                )
            else:
                commit = self._validated_commit_id(head.stdout.strip())
                comparison = ["--cached", commit] if staged_only else [commit]

        common_options = [
            "--find-renames",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
            "--ignore-submodules=dirty",
        ]
        metadata = self._collect_diff_metadata(root, common_options, comparison, max_files)
        warnings: list[DiffWarning] = []
        if any(
            _contains_surrogateescaped_bytes(path)
            for file in metadata
            for path in (file.old_path, file.new_path)
            if path is not None
        ):
            warnings.append(
                DiffWarning(
                    None,
                    "Git returned non-UTF-8 path bytes; their original bytes are preserved "
                    "with surrogate escapes.",
                )
            )
        patch = self._run_git(
            ["diff", *common_options, "--patch", "--unified=3", *comparison, "--"], cwd=root
        )
        patch_metadata = self._collect_diff_metadata(root, common_options, comparison, max_files)
        if patch_metadata != metadata:
            raise GitCommandError(
                "Repository changes while collecting the diff; retry after changes settle."
            )
        if _contains_surrogateescaped_bytes(patch):
            warnings.append(
                DiffWarning(
                    None,
                    "Git diff content contains non-UTF-8 bytes; their original bytes are "
                    "preserved with surrogate escapes.",
                )
            )
        try:
            changed_files = list(
                parse_unified_diff(
                    patch,
                    file_metadata=metadata,
                    max_bytes=self._max_output_bytes,
                    max_files=max_files,
                )
            )
        except DiffParseError as error:
            raise GitCommandError(
                f"Git produced an unsupported or malformed diff: {error}"
            ) from error

        untracked_output = self._run_git(
            ["ls-files", "--others", "--exclude-standard", "--full-name", "-z"], cwd=root
        )
        untracked_count = untracked_output.count("\0") + int(
            bool(untracked_output) and not untracked_output.endswith("\0")
        )
        if include_untracked:
            if len(changed_files) + untracked_count > max_files:
                raise GitDiffLimitError(f"Diff file-count limit ({max_files}) exceeded.")
            untracked_paths = tuple(path for path in untracked_output.split("\0") if path)
            if _contains_surrogateescaped_bytes(untracked_output):
                warnings.append(
                    DiffWarning(
                        None,
                        "Git returned a non-UTF-8 untracked path; its original bytes are "
                        "preserved with surrogate escapes.",
                    )
                )
            additional_bytes = 0
            additional_lines = 0
            tracked_line_count = sum(
                len(hunk.lines) for changed_file in changed_files for hunk in changed_file.hunks
            )
            patch_bytes = len(patch.encode("utf-8", errors="surrogateescape"))
            for relative_path in untracked_paths:
                remaining_bytes = self._max_output_bytes - patch_bytes - additional_bytes
                if remaining_bytes <= 0:
                    raise GitDiffLimitError(
                        f"Combined diff and untracked content exceed the "
                        f"{self._max_output_bytes}-byte limit."
                    )
                file_content, warning = self._read_untracked_file(
                    root,
                    relative_path,
                    min(max_untracked_file_bytes, remaining_bytes),
                )
                if warning is not None:
                    warnings.append(warning)
                    continue
                assert file_content is not None
                additional_bytes += len(file_content)
                if patch_bytes + additional_bytes > self._max_output_bytes:
                    raise GitDiffLimitError(
                        f"Combined diff and untracked content exceed the "
                        f"{self._max_output_bytes}-byte limit."
                    )
                if b"\0" not in file_content:
                    untracked_lines = file_content.count(b"\n") + int(
                        bool(file_content) and not file_content.endswith(b"\n")
                    )
                    if tracked_line_count + additional_lines + untracked_lines > 200_000:
                        raise GitDiffLimitError("Diff line limit (200000) exceeded.")
                try:
                    added_file, decode_warning = make_untracked_file(
                        relative_path,
                        file_content,
                        max_bytes=max_untracked_file_bytes,
                    )
                except DiffParseError as error:
                    raise GitDiffLimitError(str(error)) from error
                additional_lines += sum(len(hunk.lines) for hunk in added_file.hunks)
                changed_files.append(added_file)
                if decode_warning:
                    warnings.append(
                        DiffWarning(
                            relative_path,
                            "Invalid UTF-8 bytes in untracked text were preserved with "
                            "surrogate escapes and may not render as Unicode.",
                        )
                    )
        elif untracked_count:
            warnings.append(
                DiffWarning(
                    None,
                    f"{untracked_count} untracked file(s) were not included; "
                    "request include_untracked to include them.",
                )
            )

        return DiffResult(
            repository_root=root,
            files=tuple(changed_files),
            staged_only=staged_only,
            base_reference=base_reference,
            untracked_count=untracked_count,
            warnings=tuple(warnings),
        )

    def _collect_diff_metadata(
        self,
        root: Path,
        common_options: Sequence[str],
        comparison: Sequence[str],
        max_files: int,
    ) -> tuple[DiffFileMetadata, ...]:
        """Collect bounded file metadata for a consistency check around patch capture."""
        name_status = self._run_git(
            ["diff", *common_options, "--name-status", "-z", *comparison, "--"],
            cwd=root,
        )
        try:
            files = parse_name_status_z(name_status, max_files=max_files).files
            if not files:
                return files
            # With index refresh disabled, name-status can report stat-only
            # changes. Numstat checks content without refreshing the index.
            numstat = self._run_git(
                ["diff", *common_options, "--numstat", "-z", *comparison, "--"], cwd=root
            )
            records = iter(numstat.split("\0"))
            paths: set[tuple[str, str]] = set()
            for record in records:
                if not record:
                    continue
                fields = record.split("\t", 2)
                if len(fields) != 3:
                    raise DiffParseError("Invalid numstat record.")
                if fields[2]:
                    paths.add((fields[2], fields[2]))
                else:
                    old, new = next(records, ""), next(records, "")
                    if not old or not new:
                        raise DiffParseError("Invalid numstat rename record.")
                    paths.add((old, new))
            return tuple(
                file
                for file in files
                if (file.old_path or file.new_path, file.new_path or file.old_path) in paths
            )
        except DiffParseError as error:
            if "file-count limit" in str(error):
                raise GitDiffLimitError(str(error)) from error
            raise GitCommandError(f"Could not parse Git change metadata: {error}") from error

    def _resolve_commit(self, root: Path, reference: str) -> str:
        """Resolve a user-supplied revision to a commit object ID safely."""
        result = self._run_git_result(
            ["rev-parse", "--verify", "--end-of-options", f"{reference}^{{commit}}"], cwd=root
        )
        if result.returncode != 0:
            raise GitCommandError("The supplied base reference does not resolve to a commit.")
        return self._validated_commit_id(result.stdout.strip())

    @staticmethod
    def _validated_commit_id(commit: str) -> str:
        """Reject unexpected output before using a resolved Git object ID."""
        if not commit or any(character not in "0123456789abcdefABCDEF" for character in commit):
            raise GitCommandError("Git returned an invalid commit identifier.")
        return commit

    def _read_untracked_file(
        self, repository_root: Path, relative_path: str, max_file_bytes: int
    ) -> tuple[bytes | None, DiffWarning | None]:
        """Read one untracked regular file without following an external symlink."""
        relative = PurePosixPath(relative_path)
        windows_relative = PureWindowsPath(relative_path)
        if (
            relative.is_absolute()
            or windows_relative.is_absolute()
            or windows_relative.drive
            or ".." in relative.parts
            or ".." in windows_relative.parts
        ):
            return None, DiffWarning(
                relative_path, "Untracked path escapes the repository; skipped."
            )
        candidate = repository_root.joinpath(*relative.parts)
        if candidate.is_symlink():
            try:
                target = os.readlink(candidate).encode("utf-8", errors="surrogateescape")
            except OSError:
                return None, DiffWarning(relative_path, "Untracked symlink could not be read.")
            if len(target) > max_file_bytes:
                raise GitDiffLimitError(
                    f"Untracked file exceeds the {max_file_bytes}-byte limit: {relative_path!r}"
                )
            return target, None
        try:
            resolved_path = candidate.resolve(strict=True)
            if not resolved_path.is_relative_to(repository_root):
                return None, DiffWarning(
                    relative_path, "Untracked path escapes the repository; skipped."
                )
            if not resolved_path.is_file():
                return None, DiffWarning(
                    relative_path, "Untracked path is not a regular file; skipped."
                )
            open_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
            open_flags |= getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(resolved_path, open_flags)
            with os.fdopen(descriptor, "rb") as file_handle:
                opened_stat = os.fstat(file_handle.fileno())
                verified_path = candidate.resolve(strict=True)
                if not verified_path.is_relative_to(repository_root):
                    return None, DiffWarning(
                        relative_path,
                        "Untracked path escaped the repository while opening; skipped.",
                    )
                verified_stat = verified_path.stat()
                if (opened_stat.st_dev, opened_stat.st_ino) != (
                    verified_stat.st_dev,
                    verified_stat.st_ino,
                ):
                    return None, DiffWarning(
                        relative_path, "Untracked path changed while opening; skipped."
                    )
                if not stat.S_ISREG(opened_stat.st_mode):
                    return None, DiffWarning(
                        relative_path, "Untracked path is not a regular file; skipped."
                    )
                if opened_stat.st_size > max_file_bytes:
                    raise GitDiffLimitError(
                        f"Untracked file exceeds the {max_file_bytes}-byte limit: {relative_path!r}"
                    )
                content = file_handle.read(max_file_bytes + 1)
            if len(content) > max_file_bytes:
                raise GitDiffLimitError(
                    f"Untracked file grew beyond the {max_file_bytes}-byte limit: {relative_path!r}"
                )
            return content, None
        except GitDiffLimitError:
            raise
        except (OSError, RuntimeError, ValueError):
            return None, DiffWarning(relative_path, "Untracked file could not be read; skipped.")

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

    @contextmanager
    def _isolated_repository(self, root: Path) -> Iterator[GitRepository]:
        """Inspect a private metadata snapshot with no executable Git configuration.

        The worktree and object database remain read-only. Repository configuration
        is never loaded by commands that can apply filters.
        """

        def git_path(name: str) -> Path:
            value = self._run_git(
                ["rev-parse", "--path-format=absolute", "--git-path", name], cwd=root
            ).rstrip("\r\n")
            if not value or "\n" in value or "\r" in value:
                raise GitCommandError("Git returned an unsupported metadata path.")
            return Path(value)

        object_format = self._run_git(["rev-parse", "--show-object-format"], cwd=root).strip()
        if object_format not in {"sha1", "sha256"}:
            raise GitCommandError("Unsupported Git object format.")
        objects = git_path("objects")
        if any(char in objects.as_posix() for char in "\r\n\0"):
            raise GitCommandError("Unsupported Git object directory path.")
        head = self._run_git_result(["rev-parse", "--verify", "--quiet", "HEAD^{commit}"], cwd=root)
        if head.returncode not in {0, 1}:
            raise GitCommandError("Could not resolve the repository HEAD.")
        symbolic = self._run_git_result(["symbolic-ref", "--quiet", "HEAD"], cwd=root)
        if symbolic.returncode not in {0, 1}:
            raise GitCommandError("Could not resolve the repository branch.")
        branch = symbolic.stdout.rstrip("\r\n") if symbolic.returncode == 0 else None
        if branch is not None and (
            not branch.startswith("refs/")
            or any(part in {"", ".", ".."} for part in branch.split("/"))
            or any(char.isspace() or char in "\\:\0" for char in branch)
        ):
            raise GitCommandError("Unsupported Git reference name.")
        if head.returncode == 1 and branch is None:
            raise GitCommandError("Could not resolve the repository HEAD.")

        # Carry only non-executable settings that affect worktree comparisons.
        config = self._run_git_result(
            [
                "config",
                "--null",
                "--get-regexp",
                r"^core\.(autocrlf|eol|safecrlf|filemode|ignorecase|symlinks|precomposeunicode|quotepath|sparsecheckout)$",
            ],
            cwd=root,
        )
        if config.returncode not in {0, 1}:
            raise GitCommandError("Could not inspect Git comparison settings.")
        settings: list[str] = []
        allowed = {
            "true",
            "false",
            "yes",
            "no",
            "on",
            "off",
            "1",
            "0",
            "input",
            "warn",
            "lf",
            "crlf",
            "native",
        }
        for entry in config.stdout.split("\0"):
            if not entry:
                continue
            key, separator, value = entry.partition("\n")
            value = value.casefold()
            if not separator or value not in allowed or not re.fullmatch(r"core\.[a-z]+", key):
                raise GitCommandError("Unsupported Git comparison setting.")
            if key == "core.sparsecheckout":
                if value not in {"false", "no", "off", "0"}:
                    raise GitCommandError(
                        "Sparse worktrees are not supported for isolated inspection."
                    )
                continue
            settings.append(f"{key}={value}")

        index = git_path("index")
        metadata = [
            (index, "index"),
            (git_path("info/exclude"), "info/exclude"),
            (git_path("info/attributes"), "info/attributes"),
            (git_path("shallow"), "shallow"),
        ]
        shared = sorted(index.parent.glob("sharedindex.*"))
        if len(shared) > 128:
            raise GitCommandError("Too many shared Git index files.")
        metadata.extend((path, path.name) for path in shared)
        try:
            with tempfile.TemporaryDirectory(prefix="repo-triage-git-") as directory:
                git_dir = Path(directory)
                for subdir in ("objects/info", "objects/pack", "refs/heads", "info"):
                    (git_dir / subdir).mkdir(parents=True, exist_ok=True)
                config_text = "[core]\nrepositoryformatversion = "
                config_text += (
                    "1\nbare = false\n[extensions]\nobjectformat = sha256\n"
                    if object_format == "sha256"
                    else "0\nbare = false\n"
                )
                (git_dir / "config").write_bytes(config_text.encode("ascii"))
                (git_dir / "empty").write_bytes(b"")
                (git_dir / "objects/info/alternates").write_bytes(
                    (objects.as_posix() + "\n").encode("utf-8", "surrogateescape")
                )
                oid = (
                    self._validated_commit_id(head.stdout.strip()) if head.returncode == 0 else None
                )
                if branch:
                    (git_dir / "HEAD").write_bytes(
                        f"ref: {branch}\n".encode("utf-8", "surrogateescape")
                    )
                    if oid:
                        ref = git_dir.joinpath(*branch.split("/"))
                        ref.parent.mkdir(parents=True, exist_ok=True)
                        ref.write_bytes((oid + "\n").encode("ascii"))
                else:
                    (git_dir / "HEAD").write_bytes((str(oid) + "\n").encode("ascii"))
                remaining = MAX_GIT_METADATA_BYTES
                for source, destination in metadata:
                    if source.is_symlink():
                        raise GitCommandError("Symbolic Git metadata files are not supported.")
                    if not source.exists():
                        continue
                    if not source.is_file():
                        raise GitCommandError("Unsupported Git metadata file.")
                    target = git_dir / destination
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with source.open("rb") as src, target.open("wb") as dst:
                        index_time = os.fstat(src.fileno()).st_mtime_ns
                        while chunk := src.read(min(65536, remaining + 1)):
                            remaining -= len(chunk)
                            if remaining < 0:
                                raise GitCommandError(
                                    "Git metadata exceeds the snapshot size limit."
                                )
                            dst.write(chunk)
                    # Git uses the index timestamp to recheck same-tick edits.
                    # A fresh copy time can incorrectly mark changed files clean.
                    if destination == "index":
                        os.utime(target, ns=(index_time, index_time))
                isolated = GitRepository(
                    self._git_executable, self._timeout_seconds, self._max_output_bytes
                )
                isolated._git_directory = git_dir
                isolated._comparison_settings = tuple(settings)
                yield isolated
        except OSError as exc:
            raise GitCommandError("Could not create the isolated Git metadata snapshot.") from exc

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
            "-c",
            "diff.autoRefreshIndex=false",
            "-c",
            "core.hooksPath=" + os.devnull,
        ]
        if self._git_directory is not None:
            git_dir = self._git_directory
            command.extend(
                [
                    "--git-dir",
                    str(git_dir),
                    "--work-tree",
                    str(cwd),
                    "-c",
                    f"core.attributesFile={git_dir / 'empty'}",
                    "-c",
                    f"core.excludesFile={git_dir / 'empty'}",
                ]
            )
            for setting in self._comparison_settings:
                command.extend(("-c", setting))
        command.extend(
            [
                "-C",
                str(cwd),
                *arguments,
            ]
        )
        # Git environment variables can redirect configuration, objects, or the index.
        environment = {
            key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")
        }
        environment.update(
            {
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_PAGER": "cat",
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_NO_LAZY_FETCH": "1",
                "GIT_ALLOW_PROTOCOL": "",
                "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_ATTR_NOSYSTEM": "1" if self._git_directory else "0",
                "PAGER": "cat",
                "GIT_EXTERNAL_DIFF": "",
            }
        )
        if self._git_directory is not None:
            empty = str(self._git_directory / "empty")
            environment.update(
                {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_SYSTEM": empty, "GIT_CONFIG_GLOBAL": empty}
            )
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

        stdout = stdout_buffer.decode("utf-8", errors="surrogateescape")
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


def _contains_surrogateescaped_bytes(value: str) -> bool:
    """Detect undecodable bytes preserved by the Git adapter's UTF-8 decoder."""
    return any(0xDC80 <= ord(character) <= 0xDCFF for character in value)
