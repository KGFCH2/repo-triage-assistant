"""In-memory guidance orchestration; persistence is added separately."""

from __future__ import annotations

from pathlib import Path

from repo_triage.guidance.discovery import (
    DEFAULT_MAX_FILE_SIZE_BYTES,
    DEFAULT_MAX_FILES,
    discover_guidelines,
)
from repo_triage.guidance.models import GuidelineSnapshot
from repo_triage.guidance.parser import parse_guideline_document


def build_guideline_snapshot(
    path: Path | str = ".",
    *,
    max_files: int = DEFAULT_MAX_FILES,
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> GuidelineSnapshot:
    """Discover and parse guidance in memory without writing to disk."""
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
