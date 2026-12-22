"""Deterministic identity for the complete normalized diff supplied to review."""

from __future__ import annotations

import hashlib
import json

from repo_triage.domain.models import DiffResult


def diff_fingerprint(diff: DiffResult) -> str:
    """Hash all diff inputs, including line content, without retaining source text."""
    digest = hashlib.sha256()

    def add(value: object) -> None:
        encoded = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        digest.update(encoded)
        digest.update(b"\n")

    add(
        (
            "diff-v1",
            str(diff.repository_root),
            diff.staged_only,
            diff.base_reference,
            diff.untracked_count,
            len(diff.files),
            len(diff.warnings),
        )
    )
    for warning in diff.warnings:
        add(("warning", warning.path, warning.message))
    for file in diff.files:
        add(
            (
                "file",
                file.old_path,
                file.new_path,
                file.change_type,
                file.is_binary,
                file.is_untracked,
                len(file.hunks),
            )
        )
        for hunk in file.hunks:
            add(
                (
                    "hunk",
                    hunk.old_start,
                    hunk.old_count,
                    hunk.new_start,
                    hunk.new_count,
                    len(hunk.lines),
                )
            )
            for line in hunk.lines:
                add(("line", line.kind, line.old_line_number, line.new_line_number, line.content))
    return digest.hexdigest()
