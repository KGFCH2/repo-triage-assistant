"""SQLite connection setup and schema migrations."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_VERSION = 1


class StorageError(Exception):
    """A local database could not be initialized or used safely."""


def default_database_path() -> Path:
    """Return the per-user database location outside a repository checkout."""
    if os.name == "nt":
        data_root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys_platform_is_macos():
        data_root = Path.home() / "Library" / "Application Support"
    else:
        data_root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return data_root / "repo-triage-assistant" / "guidance.sqlite3"


def sys_platform_is_macos() -> bool:
    """Check for macOS without importing platform state at module import time."""
    import sys

    return sys.platform == "darwin"


class SQLiteDatabase:
    """Open a local SQLite database and apply explicit schema migrations."""

    def __init__(self, path: Path | str | None = None, *, timeout_seconds: float = 5.0) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")
        self.path = Path(path) if path is not None else default_database_path()
        self.timeout_seconds = timeout_seconds

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield an initialized connection with foreign keys enforced."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(
                self.path,
                timeout=self.timeout_seconds,
                isolation_level=None,
            )
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            try:
                connection.execute("PRAGMA journal_mode = WAL")
            except sqlite3.OperationalError:
                # Some filesystems cannot create WAL sidecar files; SQLite's
                # current journal mode remains usable in that case.
                pass
            self._initialize(connection)
            yield connection
        except sqlite3.DatabaseError as error:
            raise StorageError(
                f"Could not use the local guidance database at {self.path}: {error}"
            ) from error
        except OSError as error:
            raise StorageError(
                f"Could not access the local guidance database at {self.path}: {error}"
            ) from error
        finally:
            if "connection" in locals():
                connection.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run an all-or-nothing database update."""
        with self.connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    def _initialize(self, connection: sqlite3.Connection) -> None:
        try:
            rows = connection.execute("SELECT version FROM schema_migrations").fetchall()
        except sqlite3.OperationalError as error:
            if "no such table" not in str(error).lower():
                raise
            rows = []
        current_version = max((int(row["version"]) for row in rows), default=0)
        if current_version > SCHEMA_VERSION:
            raise StorageError(
                f"Database schema version {current_version} is newer than supported "
                f"version {SCHEMA_VERSION}. Update repo-triage."
            )
        if current_version == SCHEMA_VERSION:
            return

        connection.execute("BEGIN IMMEDIATE")
        try:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            rows = connection.execute("SELECT version FROM schema_migrations").fetchall()
            current_version = max((int(row["version"]) for row in rows), default=0)
            if current_version > SCHEMA_VERSION:
                raise StorageError(
                    f"Database schema version {current_version} is newer than supported "
                    f"version {SCHEMA_VERSION}. Update repo-triage."
                )
            if current_version < 1:
                self._create_v1(connection)
            connection.commit()
        except BaseException:
            connection.rollback()
            raise

    @staticmethod
    def _create_v1(connection: sqlite3.Connection) -> None:
        connection.execute(
            "CREATE TABLE repositories ("
            "id TEXT PRIMARY KEY, canonical_root TEXT NOT NULL UNIQUE, "
            "display_name TEXT NOT NULL, remote_url TEXT, default_branch TEXT, "
            "created_at TEXT NOT NULL, last_seen_at TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE guidance_documents ("
            "id INTEGER PRIMARY KEY, repository_id TEXT NOT NULL "
            "REFERENCES repositories(id) ON DELETE CASCADE, "
            "relative_path TEXT NOT NULL, content_hash TEXT NOT NULL, "
            "file_format TEXT NOT NULL, byte_size INTEGER NOT NULL CHECK(byte_size >= 0), "
            "indexed_at TEXT NOT NULL, parser_version INTEGER NOT NULL, "
            "UNIQUE(repository_id, relative_path))"
        )
        connection.execute(
            "CREATE TABLE guidance_sections ("
            "id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL "
            "REFERENCES guidance_documents(id) ON DELETE CASCADE, ordinal INTEGER NOT NULL, "
            "heading TEXT, heading_hierarchy TEXT NOT NULL, body TEXT NOT NULL, "
            "start_line INTEGER NOT NULL CHECK(start_line >= 1), "
            "end_line INTEGER NOT NULL CHECK(end_line >= start_line), "
            "file_format TEXT NOT NULL, kind TEXT NOT NULL, UNIQUE(document_id, ordinal))"
        )
        connection.execute(
            "CREATE INDEX idx_guidance_documents_repository ON guidance_documents(repository_id)"
        )
        connection.execute(
            "CREATE INDEX idx_guidance_sections_document ON guidance_sections(document_id, ordinal)"
        )
        connection.execute(
            "INSERT INTO schema_migrations(version, applied_at) "
            "VALUES (1, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))"
        )
