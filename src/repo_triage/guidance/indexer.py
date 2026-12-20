"""Incremental local guideline indexing and cache status operations."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from repo_triage.git.repository import GitRepository
from repo_triage.guidance.discovery import (
    DEFAULT_MAX_FILE_SIZE_BYTES,
    DEFAULT_MAX_FILES,
    discover_guidelines,
)
from repo_triage.guidance.models import (
    GuidanceWarning,
    GuidelineDocument,
    GuidelineSnapshot,
)
from repo_triage.guidance.parser import parse_guideline_document
from repo_triage.storage.database import SQLiteDatabase
from repo_triage.storage.repositories import GuidanceRepository, IndexedGuidance


@dataclass(frozen=True, slots=True)
class IndexResult:
    """Summary of one committed index refresh."""

    repository_root: Path
    new_files: tuple[str, ...]
    changed_files: tuple[str, ...]
    unchanged_files: tuple[str, ...]
    deleted_files: tuple[str, ...]
    warnings: tuple[GuidanceWarning, ...]


@dataclass(frozen=True, slots=True)
class GuidanceStatus:
    """Cached counts and files that differ from the current repository."""

    repository_root: Path
    indexed_files: int
    indexed_sections: int
    pending_new: tuple[str, ...]
    pending_modified: tuple[str, ...]
    pending_deleted: tuple[str, ...]
    warnings: tuple[GuidanceWarning, ...]

    @property
    def pending_changes(self) -> int:
        """Return the number of pending additions, modifications, and deletions."""
        return len(self.pending_new) + len(self.pending_modified) + len(self.pending_deleted)


class GuidanceNotIndexedError(Exception):
    """No guidance snapshot has been indexed for the requested repository."""


def build_guideline_snapshot(
    path: Path | str = ".",
    *,
    max_files: int = DEFAULT_MAX_FILES,
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> GuidelineSnapshot:
    """Discover and parse all guidance in memory without persistence."""
    discovery = discover_guidelines(
        path,
        max_files=max_files,
        max_file_size_bytes=max_file_size_bytes,
    )
    parsed_documents = tuple(parse_guideline_document(document) for document in discovery.documents)
    parser_warnings = tuple(
        warning for document in parsed_documents for warning in document.warnings
    )
    return GuidelineSnapshot(
        repository_root=discovery.repository_root,
        documents=discovery.documents,
        parsed_documents=parsed_documents,
        warnings=discovery.warnings + parser_warnings,
    )


def index_guidelines(
    path: Path | str = ".",
    *,
    database_path: Path | str | None = None,
    max_files: int = DEFAULT_MAX_FILES,
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
    force: bool = False,
) -> IndexResult:
    """Discover and persist only new or content-changed guidance documents."""
    discovery = discover_guidelines(
        path,
        max_files=max_files,
        max_file_size_bytes=max_file_size_bytes,
    )
    repository_root = discovery.repository_root
    store = GuidanceRepository(SQLiteDatabase(database_path))
    old_hashes = store.get_hashes(repository_root)
    documents = {document.relative_path: document for document in discovery.documents}
    hashes = {source: _content_hash(document) for source, document in documents.items()}

    new_files = tuple(sorted(set(documents) - set(old_hashes)))
    changed_files = tuple(
        sorted(
            source
            for source in set(documents) & set(old_hashes)
            if hashes[source] != old_hashes[source]
        )
    )
    unchanged_files = tuple(
        sorted(
            source
            for source in set(documents) & set(old_hashes)
            if hashes[source] == old_hashes[source] and not force
        )
    )
    if force:
        changed_files = tuple(sorted(set(changed_files) | (set(documents) & set(old_hashes))))
        unchanged_files = ()

    changed_paths = tuple(sorted(set(new_files) | set(changed_files)))
    changed_documents = tuple(documents[source] for source in changed_paths)
    parsed_documents = {
        source: parse_guideline_document(documents[source]) for source in changed_paths
    }
    parser_warnings = tuple(
        warning for parsed in parsed_documents.values() for warning in parsed.warnings
    )
    deleted_files = _safe_deleted_paths(old_hashes, set(documents), discovery.warnings)
    indexed_at = datetime.now(UTC).isoformat(timespec="seconds")

    store.save_index(
        repository_root,
        display_name=repository_root.name or str(repository_root),
        documents=changed_documents,
        hashes=hashes,
        parsed_documents=parsed_documents,
        deleted_paths=deleted_files,
        indexed_at=indexed_at,
    )
    return IndexResult(
        repository_root=repository_root,
        new_files=new_files,
        changed_files=changed_files,
        unchanged_files=unchanged_files,
        deleted_files=deleted_files,
        warnings=discovery.warnings + parser_warnings,
    )


def get_guidance_status(
    path: Path | str = ".",
    *,
    database_path: Path | str | None = None,
    max_files: int = DEFAULT_MAX_FILES,
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> GuidanceStatus:
    """Compare current discovered hashes with the last persisted index."""
    discovery = discover_guidelines(
        path,
        max_files=max_files,
        max_file_size_bytes=max_file_size_bytes,
    )
    store = GuidanceRepository(SQLiteDatabase(database_path))
    indexed = store.get_index(discovery.repository_root)
    old_hashes = store.get_hashes(discovery.repository_root)
    current_hashes = {
        document.relative_path: _content_hash(document) for document in discovery.documents
    }
    pending_new = tuple(sorted(set(current_hashes) - set(old_hashes)))
    pending_modified = tuple(
        sorted(
            source
            for source in set(current_hashes) & set(old_hashes)
            if current_hashes[source] != old_hashes[source]
        )
    )
    pending_deleted = _safe_deleted_paths(old_hashes, set(current_hashes), discovery.warnings)
    if indexed is None:
        indexed_files = 0
        indexed_sections = 0
    else:
        indexed_files = len(indexed.documents)
        indexed_sections = sum(len(document.sections) for document in indexed.documents)
    return GuidanceStatus(
        repository_root=discovery.repository_root,
        indexed_files=indexed_files,
        indexed_sections=indexed_sections,
        pending_new=pending_new,
        pending_modified=pending_modified,
        pending_deleted=pending_deleted,
        warnings=discovery.warnings,
    )


def get_indexed_guidance(
    path: Path | str = ".", *, database_path: Path | str | None = None
) -> IndexedGuidance:
    """Load an indexed snapshot or report that indexing has not run yet."""
    root = GitRepository().resolve_root(path)
    indexed = GuidanceRepository(SQLiteDatabase(database_path)).get_index(root)
    if indexed is None:
        raise GuidanceNotIndexedError(f"No guidance index exists for repository: {root}")
    return indexed


def _content_hash(document: GuidelineDocument) -> str:
    """Hash the exact decoded UTF-8 content used by the parser."""
    return hashlib.sha256(document.content.encode("utf-8")).hexdigest()


def _safe_deleted_paths(
    old_hashes: dict[str, str], current_paths: set[str], warnings: tuple[GuidanceWarning, ...]
) -> tuple[str, ...]:
    """Avoid treating an incomplete or failed scan as proof of deletion."""
    incomplete_scan = any(
        warning.source_path is None
        or "file-count limit" in warning.message
        or "Directory could not be scanned" in warning.message
        for warning in warnings
    )
    if incomplete_scan:
        return ()
    unavailable_paths = {
        warning.source_path
        for warning in warnings
        if warning.source_path is not None
        and any(
            marker in warning.message
            for marker in (
                "File could not be read",
                "not valid UTF-8",
                "exceeds the",
                "grew beyond",
            )
        )
    }
    return tuple(sorted(set(old_hashes) - current_paths - unavailable_paths))
