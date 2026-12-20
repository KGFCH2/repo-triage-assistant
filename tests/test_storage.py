"""Tests for SQLite guidance persistence and incremental indexing."""

from __future__ import annotations

import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import repo_triage.guidance.indexer as indexer_module
from repo_triage.guidance.indexer import (
    GuidanceNotIndexedError,
    get_guidance_status,
    get_indexed_guidance,
    index_guidelines,
)
from repo_triage.guidance.models import (
    GuidanceSection,
    GuidelineDocument,
    ParsedGuidelineDocument,
)
from repo_triage.storage.database import SQLiteDatabase, StorageError
from repo_triage.storage.repositories import GuidanceRepository


def _init_repository(path: Path, *, content: str = "# Instructions\nUse tests.\n") -> Path:
    path.mkdir(parents=True)
    subprocess.run(
        ["git", "init", "--quiet", str(path)],
        check=True,
        capture_output=True,
        shell=False,
        timeout=10,
    )
    (path / "AGENTS.md").write_text(content, encoding="utf-8")
    return path


def test_database_initializes_schema_and_enables_foreign_keys(tmp_path: Path) -> None:
    database_path = tmp_path / "cache" / "guidance.sqlite3"
    database = SQLiteDatabase(database_path)

    with database.connection() as connection:
        tables = {
            str(row["name"])
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        foreign_keys = int(connection.execute("PRAGMA foreign_keys").fetchone()[0])
        journal_mode = str(connection.execute("PRAGMA journal_mode").fetchone()[0])
        version = int(
            connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
        )

    assert database_path.is_file()
    assert {"repositories", "guidance_documents", "guidance_sections"} <= tables
    assert foreign_keys == 1
    assert journal_mode.casefold() == "wal"
    assert version == 1


def test_initial_and_repeated_indexing_only_parses_changed_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = _init_repository(tmp_path / "repository")
    database = tmp_path / "guidance.sqlite3"
    first = index_guidelines(repository, database_path=database)

    assert first.new_files == ("AGENTS.md",)
    assert first.changed_files == ()
    assert first.unchanged_files == ()
    indexed = get_indexed_guidance(repository, database_path=database)
    assert indexed.documents[0].sections[0].heading == "Instructions"
    assert indexed.documents[0].sections[0].start_line == 1

    def unexpected_parse(document: GuidelineDocument) -> ParsedGuidelineDocument:
        raise AssertionError("unchanged guideline was parsed again")

    monkeypatch.setattr(indexer_module, "parse_guideline_document", unexpected_parse)
    repeated = index_guidelines(repository, database_path=database)

    assert repeated.new_files == ()
    assert repeated.changed_files == ()
    assert repeated.unchanged_files == ("AGENTS.md",)


def test_modified_new_and_deleted_files_refresh_documents_and_sections(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    database = tmp_path / "guidance.sqlite3"
    (repository / "README.md").write_text("# Old\nOld body\n", encoding="utf-8")
    index_guidelines(repository, database_path=database)

    (repository / "AGENTS.md").write_text("# New\nNew body\n## Detail\nInfo\n", encoding="utf-8")
    (repository / "README.md").unlink()
    (repository / "CONTRIBUTING.md").write_text("# Contribute\n", encoding="utf-8")
    result = index_guidelines(repository, database_path=database)

    assert result.new_files == ("CONTRIBUTING.md",)
    assert result.changed_files == ("AGENTS.md",)
    assert result.deleted_files == ("README.md",)
    indexed = get_indexed_guidance(repository, database_path=database)
    assert [document.relative_path for document in indexed.documents] == [
        "AGENTS.md",
        "CONTRIBUTING.md",
    ]
    agents = next(
        document for document in indexed.documents if document.relative_path == "AGENTS.md"
    )
    assert [section.heading for section in agents.sections] == ["New", "Detail"]
    assert agents.sections[1].heading_hierarchy == ("New", "Detail")


def test_status_reports_new_modified_and_deleted_changes_without_parsing(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    database = tmp_path / "guidance.sqlite3"
    (repository / "README.md").write_text("# Readme\n", encoding="utf-8")
    index_guidelines(repository, database_path=database)

    (repository / "AGENTS.md").write_text("# Revised\n", encoding="utf-8")
    (repository / "README.md").unlink()
    (repository / "CONTRIBUTING.md").write_text("# Help\n", encoding="utf-8")
    status = get_guidance_status(repository, database_path=database)

    assert status.indexed_files == 2
    assert status.indexed_sections == 2
    assert status.pending_new == ("CONTRIBUTING.md",)
    assert status.pending_modified == ("AGENTS.md",)
    assert status.pending_deleted == ("README.md",)
    assert status.pending_changes == 3


def test_incomplete_file_count_scan_does_not_delete_omitted_cached_files(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    (repository / "README.md").write_text("# Readme\n", encoding="utf-8")
    (repository / "CONTRIBUTING.md").write_text("# Contributing\n", encoding="utf-8")
    database = tmp_path / "guidance.sqlite3"
    index_guidelines(repository, database_path=database)

    result = index_guidelines(repository, database_path=database, max_files=1)

    assert result.deleted_files == ()
    assert len(get_indexed_guidance(repository, database_path=database).documents) == 3


def test_failed_update_rolls_back_documents_and_sections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = _init_repository(tmp_path / "repository")
    database = tmp_path / "guidance.sqlite3"
    index_guidelines(repository, database_path=database)
    original = get_indexed_guidance(repository, database_path=database)
    (repository / "AGENTS.md").write_text("# Broken update\n", encoding="utf-8")

    def invalid_parse(document: GuidelineDocument) -> ParsedGuidelineDocument:
        source = document.relative_path
        file_format = document.file_format
        return ParsedGuidelineDocument(
            source_path=source,
            file_format=file_format,
            sections=(
                GuidanceSection(
                    source_path=source,
                    heading="invalid",
                    heading_hierarchy=("invalid",),
                    content="invalid range",
                    start_line=4,
                    end_line=2,
                    file_format=file_format,
                    kind="instruction",
                ),
            ),
            metadata={},
            warnings=(),
        )

    monkeypatch.setattr(indexer_module, "parse_guideline_document", invalid_parse)
    with pytest.raises(StorageError):
        index_guidelines(repository, database_path=database)

    after = get_indexed_guidance(repository, database_path=database)
    assert after.documents == original.documents


def test_multiple_repositories_share_database_without_mixing_guidance(tmp_path: Path) -> None:
    database = tmp_path / "guidance.sqlite3"
    first = _init_repository(tmp_path / "first", content="# First\n")
    second = _init_repository(tmp_path / "second", content="# Second\n")

    index_guidelines(first, database_path=database)
    index_guidelines(second, database_path=database)

    first_index = get_indexed_guidance(first, database_path=database)
    second_index = get_indexed_guidance(second, database_path=database)
    assert first_index.documents[0].sections[0].heading == "First"
    assert second_index.documents[0].sections[0].heading == "Second"
    with SQLiteDatabase(database).connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM repositories").fetchone()[0] == 2


def test_concurrent_initial_indexes_are_serialized_without_losing_repositories(
    tmp_path: Path,
) -> None:
    database = tmp_path / "guidance.sqlite3"
    first = _init_repository(tmp_path / "first", content="# First\n")
    second = _init_repository(tmp_path / "second", content="# Second\n")

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(index_guidelines, repository, database_path=database)
            for repository in (first, second)
        ]
        results = [future.result(timeout=20) for future in futures]

    assert all(result.new_files == ("AGENTS.md",) for result in results)
    with SQLiteDatabase(database).connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM repositories").fetchone()[0] == 2
        assert connection.execute("SELECT COUNT(*) FROM guidance_documents").fetchone()[0] == 2


def test_index_persists_across_database_reopen(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    database_path = tmp_path / "guidance.sqlite3"
    index_guidelines(repository, database_path=database_path)

    reopened = GuidanceRepository(SQLiteDatabase(database_path)).get_index(repository)

    assert reopened is not None
    assert reopened.documents[0].relative_path == "AGENTS.md"
    assert reopened.documents[0].sections[0].content == "Use tests."


def test_show_before_indexing_has_actionable_error(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")

    with pytest.raises(GuidanceNotIndexedError, match="No guidance index"):
        get_indexed_guidance(repository, database_path=tmp_path / "guidance.sqlite3")


def test_corrupt_database_is_reported_without_deleting_it(tmp_path: Path) -> None:
    database_path = tmp_path / "corrupt.sqlite3"
    database_path.write_bytes(b"not a sqlite database")

    with pytest.raises(StorageError, match="Could not use the local guidance database"):
        GuidanceRepository(SQLiteDatabase(database_path)).get_hashes(tmp_path)

    assert database_path.read_bytes() == b"not a sqlite database"


def test_foreign_keys_cascade_sections_when_document_is_removed(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    database_path = tmp_path / "guidance.sqlite3"
    index_guidelines(repository, database_path=database_path)
    with SQLiteDatabase(database_path).connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM guidance_sections").fetchone()[0] > 0

    (repository / "AGENTS.md").unlink()
    index_guidelines(repository, database_path=database_path)

    with SQLiteDatabase(database_path).connection() as connection:
        assert connection.execute("SELECT COUNT(*) FROM guidance_documents").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM guidance_sections").fetchone()[0] == 0
