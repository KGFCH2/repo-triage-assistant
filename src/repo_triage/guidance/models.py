"""Typed models shared by guideline discovery and parsing."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypeAlias

JSONScalar: TypeAlias = str | int | float | bool | None
JSONValue: TypeAlias = JSONScalar | list["JSONValue"] | dict[str, "JSONValue"]
SectionKind: TypeAlias = Literal["instruction", "configuration"]


@dataclass(frozen=True, slots=True)
class GuidanceWarning:
    """A recoverable discovery or parsing issue tied to a source when possible."""

    source_path: str | None
    message: str


@dataclass(frozen=True, slots=True)
class GuidelineDocument:
    """A bounded, decoded guideline document discovered in a repository."""

    relative_path: str
    file_format: str
    size_bytes: int
    content: str


@dataclass(frozen=True, slots=True)
class GuidanceDiscoveryResult:
    """Documents and recoverable warnings from a local repository scan."""

    repository_root: Path
    documents: tuple[GuidelineDocument, ...]
    warnings: tuple[GuidanceWarning, ...]


@dataclass(frozen=True, slots=True)
class GuidanceSection:
    """Source-aware Markdown instruction or structured configuration excerpt."""

    source_path: str
    heading: str | None
    heading_hierarchy: tuple[str, ...]
    content: str
    start_line: int
    end_line: int
    file_format: str
    kind: SectionKind


@dataclass(frozen=True, slots=True)
class ParsedGuidelineDocument:
    """Parsed sections and inert metadata for one discovered document."""

    source_path: str
    file_format: str
    sections: tuple[GuidanceSection, ...]
    metadata: dict[str, JSONValue]
    warnings: tuple[GuidanceWarning, ...]


@dataclass(frozen=True, slots=True)
class GuidelineSnapshot:
    """In-memory discovery and parsing result, before SQLite persistence exists."""

    repository_root: Path
    documents: tuple[GuidelineDocument, ...]
    parsed_documents: tuple[ParsedGuidelineDocument, ...]
    warnings: tuple[GuidanceWarning, ...]
