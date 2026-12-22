"""Deterministic, non-conclusive matching of parsed issues to Git diffs."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import PurePosixPath, PureWindowsPath

from repo_triage.analysis.issue import redact_absolute_paths, shareable_issue_warning
from repo_triage.domain.models import (
    ChangedFile,
    DiffChangeType,
    DiffResult,
    DiffWarning,
    IssueDiffCategory,
    IssueDiffFinding,
    IssueDiffReport,
    IssueDiffSeverity,
    IssueUnderstanding,
)

_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
_STOP_WORDS = frozenset(
    {
        "about",
        "after",
        "again",
        "also",
        "and",
        "are",
        "because",
        "before",
        "being",
        "between",
        "could",
        "does",
        "during",
        "from",
        "have",
        "into",
        "issue",
        "more",
        "need",
        "should",
        "that",
        "their",
        "there",
        "these",
        "they",
        "this",
        "through",
        "user",
        "users",
        "data",
        "when",
        "where",
        "which",
        "while",
        "with",
        "would",
        "file",
        "files",
        "change",
        "changed",
        "changes",
        "expected",
        "actual",
        "behavior",
        "behaviour",
    }
)
_MIN_TOKEN_LENGTH = 4
_MIN_KEYWORD_OVERLAP = 2
_MIN_KEYWORD_COVERAGE = 0.4
_REQUIREMENT_FIELDS = (
    ("expected_behavior", "Expected behavior"),
    ("acceptance_criteria", "Acceptance criterion"),
)


def shareable_diff_warning(warning: DiffWarning) -> str:
    """Summarize a diff limitation without exporting paths or diagnostic text."""
    message = warning.message.casefold()
    if "utf-8" in message or "non-utf-8" in message:
        return "Git reported non-UTF-8 data; some text may not render normally."
    if "untracked file(s) were not included" in message:
        return "Untracked files were excluded from the diff."
    return "Git reported a diff limitation; inspect the local repository for details."


def match_issue_to_diff(issue: IssueUnderstanding, diff: DiffResult) -> IssueDiffReport:
    """Compare explicit issue path/requirement hints to normalized changed paths.

    Path and keyword matches are evidence of possible relevance only. This
    function never marks a requirement implemented or reads files from disk.
    """
    warnings: list[str] = []
    if (
        not issue.problem_statement
        and not issue.expected_behavior
        and not issue.acceptance_criteria
    ):
        warnings.append(
            "Issue has no unambiguous problem, expected behavior, or acceptance criteria."
        )
    warnings.extend(
        f"Issue parser: {shareable_issue_warning(warning)}" for warning in issue.warnings
    )
    if diff.warnings:
        warnings.extend(shareable_diff_warning(warning) for warning in diff.warnings)

    files = tuple(sorted(diff.files, key=_changed_file_key))
    findings: list[IssueDiffFinding] = []
    references = tuple(sorted(set(issue.potentially_affected_files), key=_path_sort_key))
    safe_references: list[str] = []
    for reference in references:
        normalized = _normalize_issue_path(reference)
        if normalized is None:
            warnings.append("Unsafe or non-repository-relative issue path was ignored.")
            continue
        safe_references.append(normalized)

    matched_files: set[int] = set()
    for reference in safe_references:
        matches = [
            (index, changed_file, matched_path)
            for index, changed_file in enumerate(files)
            if (matched_path := _matched_path(reference, changed_file)) is not None
        ]
        if not matches:
            findings.append(
                _finding(
                    "expected_path_missing",
                    "warning",
                    "Issue-referenced path is not present in the selected diff.",
                    requirement=None,
                    issue_path=reference,
                    changed_path=None,
                    change_type=None,
                    evidence="The normalized exact path did not match any old or new diff path.",
                    explanation=(
                        "This identifies a path-level gap only. The issue may be stale, the path "
                        "may have changed, or another file may implement the requested behavior."
                    ),
                )
            )
            continue
        for index, changed_file, matched_path in matches:
            matched_files.add(index)
            if changed_file.change_type == "deleted":
                findings.append(
                    _finding(
                        "expected_path_missing",
                        "warning",
                        "Issue-referenced path was deleted by the selected diff.",
                        requirement=None,
                        issue_path=reference,
                        changed_path=matched_path,
                        change_type=changed_file.change_type,
                        evidence="Git diff metadata marks the referenced old path as deleted.",
                        explanation=(
                            "Deletion may be intentional, but the diff alone cannot show whether "
                            "the requirement was replaced elsewhere."
                        ),
                    )
                )

    requirements = _requirements(issue)
    for requirement_label, requirement_text in requirements:
        tokens = _meaningful_tokens(requirement_text)
        evidence_files = [
            changed_file
            for changed_file in files
            if _safe_changed_paths(changed_file)
            if _tokens_match(tokens, _changed_file_tokens(changed_file))
        ]
        evidence_paths = tuple(dict.fromkeys(changed_file.path for changed_file in evidence_files))
        evidence = (
            "Potential token overlap in changed path(s): " + ", ".join(evidence_paths)
            if evidence_paths
            else "No changed path has sufficient distinctive token overlap."
        )
        findings.append(
            _finding(
                "requirement_unverified",
                "warning" if not evidence_files else "info",
                f"{requirement_label} cannot be verified from diff paths alone.",
                requirement=requirement_text,
                issue_path=None,
                changed_path=evidence_paths[0] if evidence_paths else None,
                change_type=None,
                evidence=evidence,
                explanation=(
                    "A path or keyword overlap can suggest relevance but does not prove behavior "
                    "was implemented. Review changed code and run appropriate tests."
                ),
            )
        )

    issue_tokens = _all_issue_tokens(issue)
    for index, changed_file in enumerate(files):
        if not _safe_changed_paths(changed_file):
            warnings.append("Unsafe or non-repository-relative diff path was ignored.")
            continue
        if index in matched_files:
            continue
        overlap = _overlap_ratio(issue_tokens, _changed_file_tokens(changed_file))
        if overlap >= _MIN_KEYWORD_COVERAGE:
            continue
        findings.append(
            _finding(
                "potentially_unrelated",
                "info",
                "Changed path may be unrelated to the parsed issue.",
                requirement=None,
                issue_path=None,
                changed_path=changed_file.path,
                change_type=changed_file.change_type,
                evidence=(
                    f"Distinctive path-token overlap with issue text: {overlap:.0%}; "
                    "no exact issue path matched."
                ),
                explanation=(
                    "This conservative path heuristic cannot establish relevance or irrelevance; "
                    "inspect the change and issue context."
                ),
            )
        )

    unique_findings = {finding.finding_id: finding for finding in findings}
    ordered = tuple(sorted(unique_findings.values(), key=_finding_key))
    return IssueDiffReport(findings=ordered, warnings=tuple(sorted(set(warnings))))


def _requirements(issue: IssueUnderstanding) -> tuple[tuple[str, str], ...]:
    requirements: set[tuple[str, str]] = set()
    for attribute, label in _REQUIREMENT_FIELDS:
        value = getattr(issue, attribute)
        if value is None:
            continue
        values = (value,) if isinstance(value, str) else value
        for requirement in values:
            normalized = " ".join(redact_absolute_paths(requirement).split())
            if normalized:
                requirements.add((label, normalized))
    return tuple(sorted(requirements, key=lambda item: (item[0], item[1].casefold(), item[1])))


def _normalize_git_path(path: str) -> str | None:
    """Validate Git's slash-separated relative path without rewriting it."""
    windows_path = PureWindowsPath(path)
    if (
        not path
        or "\0" in path
        or windows_path.drive
        or windows_path.root
        or redact_absolute_paths(path) != path
    ):
        return None
    parsed = PurePosixPath(path)
    if parsed.is_absolute():
        return None
    parts = parsed.parts
    if any(part in {".", ".."} for part in parts):
        return None
    normalized = "/".join(parts)
    return normalized or None


def _normalize_issue_path(path: str) -> str | None:
    """Normalize a safe issue reference using native Windows separators only."""
    if not path or "\0" in path:
        return None
    windows_path = PureWindowsPath(path)
    if windows_path.is_absolute() or windows_path.drive:
        return None
    native_path = path.replace("\\", "/") if os.name == "nt" else path
    return _normalize_git_path(native_path)


def _matched_path(reference: str, changed_file: ChangedFile) -> str | None:
    if not _safe_changed_paths(changed_file):
        return None
    for candidate in (changed_file.old_path, changed_file.new_path):
        if candidate is None:
            continue
        normalized = _normalize_git_path(candidate)
        if normalized == reference:
            return normalized
    return None


def _meaningful_tokens(text: str) -> frozenset[str]:
    return frozenset(
        token.casefold()
        for token in _TOKEN.findall(text)
        if len(token) >= _MIN_TOKEN_LENGTH and token.casefold() not in _STOP_WORDS
    )


def _changed_file_tokens(changed_file: ChangedFile) -> frozenset[str]:
    paths = tuple(
        normalized
        for path in (changed_file.old_path, changed_file.new_path)
        if path is not None and (normalized := _normalize_git_path(path)) is not None
    )
    return frozenset(token for path in paths for token in _meaningful_tokens(path))


def _safe_changed_paths(changed_file: ChangedFile) -> bool:
    candidates = tuple(path for path in (changed_file.old_path, changed_file.new_path) if path)
    return bool(candidates) and all(_normalize_git_path(path) is not None for path in candidates)


def _all_issue_tokens(issue: IssueUnderstanding) -> frozenset[str]:
    sections = [
        issue.problem_statement or "",
        issue.expected_behavior or "",
        issue.actual_behavior or "",
    ]
    sections.extend(issue.reproduction_steps)
    sections.extend(issue.acceptance_criteria)
    sections.extend(issue.relevant_keywords)
    sections.extend(issue.potentially_affected_modules)
    return _meaningful_tokens(" ".join(sections))


def _tokens_match(requirement_tokens: frozenset[str], path_tokens: frozenset[str]) -> bool:
    if len(requirement_tokens) < _MIN_KEYWORD_OVERLAP:
        return False
    shared = requirement_tokens & path_tokens
    return (
        len(shared) >= _MIN_KEYWORD_OVERLAP
        and len(shared) / len(requirement_tokens) >= _MIN_KEYWORD_COVERAGE
    )


def _overlap_ratio(issue_tokens: frozenset[str], path_tokens: frozenset[str]) -> float:
    if not issue_tokens or not path_tokens:
        return 0.0
    shared = issue_tokens & path_tokens
    if len(shared) < _MIN_KEYWORD_OVERLAP:
        return 0.0
    return len(shared) / len(issue_tokens | path_tokens)


def _changed_file_key(changed_file: ChangedFile) -> tuple[str, str, str]:
    return (
        changed_file.path.casefold(),
        changed_file.path,
        changed_file.change_type,
    )


def _path_sort_key(path: str) -> tuple[str, str]:
    return path.casefold(), path


def _finding(
    category: IssueDiffCategory,
    severity: IssueDiffSeverity,
    message: str,
    *,
    requirement: str | None,
    issue_path: str | None,
    changed_path: str | None,
    change_type: DiffChangeType | None,
    evidence: str,
    explanation: str,
) -> IssueDiffFinding:
    identity = json.dumps(
        (
            category,
            requirement or "",
            issue_path or "",
            changed_path or "",
            change_type or "",
        ),
        ensure_ascii=True,
        separators=(",", ":"),
    )
    finding_id = hashlib.sha256(identity.encode("ascii")).hexdigest()[:16]
    return IssueDiffFinding(
        finding_id=f"issue-diff.{category}.{finding_id}",
        category=category,
        severity=severity,
        message=message,
        requirement=requirement,
        issue_path=issue_path,
        changed_path=changed_path,
        change_type=change_type,
        evidence=evidence,
        explanation=explanation,
    )


def _finding_key(finding: IssueDiffFinding) -> tuple[str, str, str, str, str]:
    return (
        finding.category,
        (finding.changed_path or finding.issue_path or "").casefold(),
        finding.changed_path or finding.issue_path or "",
        finding.requirement or "",
        finding.finding_id,
    )
