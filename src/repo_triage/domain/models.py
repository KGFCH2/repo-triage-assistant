"""Normalized Git diff models independent of Git and CLI adapters."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypeAlias

DiffChangeType: TypeAlias = Literal[
    "added", "modified", "deleted", "renamed", "copied", "type_changed", "unmerged", "unknown"
]
DiffLineKind: TypeAlias = Literal["added", "deleted", "context"]


@dataclass(frozen=True, slots=True)
class DiffLine:
    """One line in a unified diff with its old and new source positions."""

    kind: DiffLineKind
    content: str
    old_line_number: int | None
    new_line_number: int | None


@dataclass(frozen=True, slots=True)
class DiffHunk:
    """One hunk and its parsed line-level changes."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: tuple[DiffLine, ...]

    @property
    def additions(self) -> int:
        """Number of added lines in the hunk."""
        return sum(line.kind == "added" for line in self.lines)

    @property
    def deletions(self) -> int:
        """Number of deleted lines in the hunk."""
        return sum(line.kind == "deleted" for line in self.lines)


@dataclass(frozen=True, slots=True)
class ChangedFile:
    """A normalized changed file and its textual or binary diff details."""

    old_path: str | None
    new_path: str | None
    change_type: DiffChangeType
    hunks: tuple[DiffHunk, ...]
    is_binary: bool = False
    is_untracked: bool = False

    @property
    def path(self) -> str:
        """Return the visible path for this change."""
        return self.new_path or self.old_path or "(unknown path)"

    @property
    def additions(self) -> int:
        """Number of added text lines."""
        return sum(hunk.additions for hunk in self.hunks)

    @property
    def deletions(self) -> int:
        """Number of deleted text lines."""
        return sum(hunk.deletions for hunk in self.hunks)


@dataclass(frozen=True, slots=True)
class DiffFileMetadata:
    """Authoritative paths and change kind from Git's NUL-delimited name status."""

    old_path: str | None
    new_path: str | None
    change_type: DiffChangeType


@dataclass(frozen=True, slots=True)
class DiffWarning:
    """A non-fatal omission or decoding limitation in an extracted diff."""

    path: str | None
    message: str


@dataclass(frozen=True, slots=True)
class DiffResult:
    """A bounded, normalized change set for a local repository."""

    repository_root: Path
    files: tuple[ChangedFile, ...]
    staged_only: bool
    base_reference: str | None
    untracked_count: int
    warnings: tuple[DiffWarning, ...] = ()

    @property
    def additions(self) -> int:
        """Total added lines across non-binary files."""
        return sum(changed_file.additions for changed_file in self.files)

    @property
    def deletions(self) -> int:
        """Total deleted lines across non-binary files."""
        return sum(changed_file.deletions for changed_file in self.files)
