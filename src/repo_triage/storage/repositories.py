"""Parameterized SQLite persistence for repositories and parsed guidance."""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from repo_triage.guidance.models import GuidelineDocument, ParsedGuidelineDocument
from repo_triage.storage.database import SQLiteDatabase, StorageError

PARSER_VERSION = 1


@dataclass(frozen=True, slots=True)
class IndexedSection:
    """One persisted source-aware guidance section."""

    ordinal: int
    heading: str | None
    heading_hierarchy: tuple[str, ...]
    content: str
    start_line: int
    end_line: int
    file_format: str
    kind: str


@dataclass(frozen=True, slots=True)
class IndexedDocument:
    """A persisted guideline document and its ordered parsed sections."""

    relative_path: str
    content_hash: str
    file_format: str
    byte_size: int
    indexed_at: str
    sections: tuple[IndexedSection, ...]


@dataclass(frozen=True, slots=True)
class IndexedGuidance:
    """The cached guidance state for one canonical repository root."""

    repository_root: Path
    display_name: str
    last_seen_at: str
    documents: tuple[IndexedDocument, ...]


class GuidanceRepository:
    """Store and retrieve the current guidance snapshot in SQLite."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    def get_hashes(self, repository_root: Path) -> dict[str, str]:
        """Return cached content hashes keyed by relative source path."""
        canonical_root = str(repository_root.resolve())
        with self.database.connection() as connection:
            repository = self._find_repository(connection, canonical_root)
            if repository is None:
                return {}
            rows = connection.execute(
                "SELECT relative_path, content_hash FROM guidance_documents "
                "WHERE repository_id = ? ORDER BY relative_path",
                (repository["id"],),
            ).fetchall()
        return {str(row["relative_path"]): str(row["content_hash"]) for row in rows}

    def save_index(
        self,
        repository_root: Path,
        *,
        display_name: str,
        documents: tuple[GuidelineDocument, ...],
        hashes: dict[str, str],
        parsed_documents: dict[str, ParsedGuidelineDocument],
        deleted_paths: tuple[str, ...],
        indexed_at: str,
    ) -> None:
        """Persist a complete incremental index update atomically."""
        canonical_root = str(repository_root.resolve())
        with self.database.transaction() as connection:
            self._upsert_repository(connection, canonical_root, display_name, indexed_at)
            repository = self._find_repository(connection, canonical_root)
            if repository is None:
                raise RuntimeError("Repository upsert did not produce a row")
            repository_id = str(repository["id"])

            for relative_path in deleted_paths:
                connection.execute(
                    "DELETE FROM guidance_documents WHERE repository_id = ? AND relative_path = ?",
                    (repository_id, relative_path),
                )

            for document in documents:
                parsed = parsed_documents[document.relative_path]
                row = connection.execute(
                    "SELECT id FROM guidance_documents WHERE repository_id = ? "
                    "AND relative_path = ?",
                    (repository_id, document.relative_path),
                ).fetchone()
                if row is None:
                    cursor = connection.execute(
                        "INSERT INTO guidance_documents(repository_id, relative_path, "
                        "content_hash, file_format, byte_size, indexed_at, parser_version) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            repository_id,
                            document.relative_path,
                            hashes[document.relative_path],
                            document.file_format,
                            document.size_bytes,
                            indexed_at,
                            PARSER_VERSION,
                        ),
                    )
                    document_id = int(cursor.lastrowid)
                else:
                    document_id = int(row["id"])
                    connection.execute(
                        "UPDATE guidance_documents SET content_hash = ?, file_format = ?, "
                        "byte_size = ?, indexed_at = ?, parser_version = ? WHERE id = ?",
                        (
                            hashes[document.relative_path],
                            document.file_format,
                            document.size_bytes,
                            indexed_at,
                            PARSER_VERSION,
                            document_id,
                        ),
                    )
                    connection.execute(
                        "DELETE FROM guidance_sections WHERE document_id = ?", (document_id,)
                    )

                self._insert_sections(connection, document_id, parsed)

    def get_index(self, repository_root: Path) -> IndexedGuidance | None:
        """Load the persisted files and parsed sections for a repository."""
        canonical_root = str(repository_root.resolve())
        with self.database.connection() as connection:
            repository = self._find_repository(connection, canonical_root)
            if repository is None:
                return None
            document_rows = connection.execute(
                "SELECT id, relative_path, content_hash, file_format, byte_size, indexed_at "
                "FROM guidance_documents WHERE repository_id = ? ORDER BY relative_path",
                (repository["id"],),
            ).fetchall()
            documents: list[IndexedDocument] = []
            for document_row in document_rows:
                section_rows = connection.execute(
                    "SELECT ordinal, heading, heading_hierarchy, body, start_line, end_line, "
                    "file_format, kind FROM guidance_sections WHERE document_id = ? "
                    "ORDER BY ordinal",
                    (document_row["id"],),
                ).fetchall()
                sections = tuple(
                    IndexedSection(
                        ordinal=int(row["ordinal"]),
                        heading=cast(str | None, row["heading"]),
                        heading_hierarchy=_decode_hierarchy(str(row["heading_hierarchy"])),
                        content=str(row["body"]),
                        start_line=int(row["start_line"]),
                        end_line=int(row["end_line"]),
                        file_format=str(row["file_format"]),
                        kind=str(row["kind"]),
                    )
                    for row in section_rows
                )
                documents.append(
                    IndexedDocument(
                        relative_path=str(document_row["relative_path"]),
                        content_hash=str(document_row["content_hash"]),
                        file_format=str(document_row["file_format"]),
                        byte_size=int(document_row["byte_size"]),
                        indexed_at=str(document_row["indexed_at"]),
                        sections=sections,
                    )
                )
        return IndexedGuidance(
            repository_root=repository_root,
            display_name=str(repository["display_name"]),
            last_seen_at=str(repository["last_seen_at"]),
            documents=tuple(documents),
        )

    @staticmethod
    def _find_repository(connection: sqlite3.Connection, canonical_root: str) -> sqlite3.Row | None:
        return connection.execute(
            "SELECT id, display_name, last_seen_at FROM repositories WHERE canonical_root = ?",
            (canonical_root,),
        ).fetchone()

    @staticmethod
    def _upsert_repository(
        connection: sqlite3.Connection,
        canonical_root: str,
        display_name: str,
        indexed_at: str,
    ) -> None:
        connection.execute(
            "INSERT INTO repositories(id, canonical_root, display_name, created_at, last_seen_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(canonical_root) DO UPDATE SET "
            "display_name = excluded.display_name, last_seen_at = excluded.last_seen_at",
            (str(uuid.uuid4()), canonical_root, display_name, indexed_at, indexed_at),
        )

    @staticmethod
    def _insert_sections(
        connection: sqlite3.Connection,
        document_id: int,
        parsed: ParsedGuidelineDocument,
    ) -> None:
        connection.executemany(
            "INSERT INTO guidance_sections(document_id, ordinal, heading, heading_hierarchy, "
            "body, start_line, end_line, file_format, kind) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                (
                    document_id,
                    ordinal,
                    section.heading,
                    json.dumps(section.heading_hierarchy, ensure_ascii=False),
                    section.content,
                    section.start_line,
                    section.end_line,
                    section.file_format,
                    section.kind,
                )
                for ordinal, section in enumerate(parsed.sections)
            ),
        )


def _decode_hierarchy(encoded: str) -> tuple[str, ...]:
    """Decode hierarchy JSON and surface damaged cache rows clearly."""
    try:
        value = json.loads(encoded)
    except (json.JSONDecodeError, RecursionError) as error:
        raise StorageError(
            "The local guidance database contains invalid section metadata."
        ) from error
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise StorageError("The local guidance database contains invalid section metadata.")
    return tuple(value)
