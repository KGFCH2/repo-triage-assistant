"""Pure assembly of evidence based pull request drafts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath
from typing import Literal, TypeAlias

from repo_triage.analysis.issue import (
    MAX_ISSUE_CHARACTERS,
    MAX_ISSUE_TITLE_CHARACTERS,
    redact_absolute_paths,
    shareable_issue_warning,
)
from repo_triage.analysis.issue_diff import match_issue_to_diff, shareable_diff_warning
from repo_triage.domain.models import DiffChangeType, DiffResult, IssueUnderstanding
from repo_triage.review.engine import analyze_diff
from repo_triage.review.models import ReviewReport
from repo_triage.review.provenance import diff_fingerprint
from repo_triage.review.rules import sort_findings

TitleSource: TypeAlias = Literal["issue_title", "problem_statement", "diff_summary"]
ReportedOutcome: TypeAlias = Literal["passed", "failed", "unknown"]
MAX_DRAFT_FILES = 500
MAX_DRAFT_FINDINGS = 5000
MAX_DRAFT_CRITERIA = 200
MAX_REPORTED_CHECKS = 100
MAX_DRAFT_FIELD_CHARACTERS = 10_000


@dataclass(frozen=True, slots=True)
class ReportedValidation:
    """A user report, whose command and outcome have not been verified."""

    command: str
    outcome: ReportedOutcome


@dataclass(frozen=True, slots=True)
class DraftFile:
    """File metadata suitable for a draft, excluding source lines."""

    old_path: str | None
    new_path: str | None
    change_type: DiffChangeType
    additions: int
    deletions: int
    is_binary: bool
    is_untracked: bool


@dataclass(frozen=True, slots=True)
class DraftFinding:
    """A reference to a finding, without raw evidence or source content."""

    source: Literal["review", "issue_alignment"]
    id: str
    severity: Literal["error", "warning", "info"]
    message: str
    file_path: str | None
    explanation: str
    line_number: int | None = None
    requirement: str | None = None


@dataclass(frozen=True, slots=True)
class PullRequestDraft:
    """Structured draft data. No test results are independently verified here."""

    repository_name: str
    title: str
    title_source: TitleSource
    issue_summary: str | None
    problem_statement: str | None
    expected_behavior: str | None
    acceptance_criteria: tuple[str, ...]
    files: tuple[DraftFile, ...]
    additions: int
    deletions: int
    findings: tuple[DraftFinding, ...]
    recommendations: tuple[str, ...]
    user_reported: tuple[ReportedValidation, ...]
    warnings: tuple[str, ...]


def generate_pr_draft(
    diff: DiffResult,
    *,
    issue: IssueUnderstanding | None = None,
    review_report: ReviewReport | None = None,
    reported_validation: tuple[ReportedValidation, ...] = (),
) -> PullRequestDraft:
    """Assemble a draft without reading files, running tests or changing Git state."""
    if len(diff.files) > MAX_DRAFT_FILES:
        raise ValueError("PR draft file-count limit exceeded.")
    if len(reported_validation) > MAX_REPORTED_CHECKS or any(
        not item.command.strip()
        or len(item.command) > 500
        or item.outcome not in {"passed", "failed", "unknown"}
        for item in reported_validation
    ):
        raise ValueError("Invalid or oversized user-reported validation.")
    if issue and (
        len(issue.acceptance_criteria) > MAX_DRAFT_CRITERIA
        or len(issue.original.body) > MAX_ISSUE_CHARACTERS
        or (
            issue.original.title is not None
            and len(issue.original.title) > MAX_ISSUE_TITLE_CHARACTERS
        )
    ):
        raise ValueError("Issue exceeds the PR draft input limits.")
    if issue:
        fields = (
            issue.problem_statement,
            issue.expected_behavior,
            *issue.acceptance_criteria,
            *issue.potentially_affected_files,
            *issue.potentially_affected_modules,
            *issue.relevant_keywords,
        )
        if any(len(field) > MAX_DRAFT_FIELD_CHARACTERS for field in fields if field):
            raise ValueError("An issue field exceeds the PR draft size limit.")
    if review_report and len(review_report.findings) > MAX_DRAFT_FINDINGS:
        raise ValueError("PR draft finding-count limit exceeded.")
    warnings: list[str] = [shareable_diff_warning(warning) for warning in diff.warnings]
    if review_report is None:
        review_report = analyze_diff(diff)
        warnings.append("Default review excludes indexed repository guidance checks.")
    elif review_report.repository_root != diff.repository_root:
        raise ValueError("Review report and diff must refer to the same repository root.")
    elif review_report.diff_fingerprint != diff_fingerprint(diff):
        raise ValueError("Review report provenance does not match this exact diff.")
    warnings.extend(_shareable_review_warning(warning) for warning in review_report.warnings)

    def clean(value: str) -> str:
        return _redact_root(redact_absolute_paths(value), str(diff.repository_root))

    def optional(value: str | None) -> str | None:
        return clean(value) if value else None

    def safe_path(value: str | None) -> str | None:
        if value is None:
            return None
        if (
            not value
            or "\0" in value
            or value in {".", ".."}
            or PurePosixPath(value).is_absolute()
            or PureWindowsPath(value).is_absolute()
            or PureWindowsPath(value).drive
            or PureWindowsPath(value).root
            or ".." in PurePosixPath(value.replace("\\", "/")).parts
        ):
            warnings.append("An unsafe file path was omitted from the draft.")
            return None
        return clean(value)

    title_source: TitleSource
    issue_title = optional(issue.original.title) if issue else None
    problem = optional(issue.problem_statement) if issue else None
    if issue:
        warnings.extend(shareable_issue_warning(warning) for warning in issue.warnings)
        if any(warning.code == "unlabeled_content" for warning in issue.warnings):
            problem = None
            warnings.append("Unlabelled issue text was omitted from the shareable draft.")
    else:
        warnings.append("No issue was supplied; issue context and alignment are unavailable.")

    if issue_title and issue_title.strip():
        title, title_source = _title(issue_title), "issue_title"
    elif problem and problem.strip():
        title, title_source = _title(problem), "problem_statement"
    else:
        count = len(diff.files)
        title = (
            f"Update {count} changed file{'s' if count != 1 else ''}"
            if count
            else "Pull request draft"
        )
        title_source = "diff_summary"

    files = tuple(
        DraftFile(
            old_path=safe_path(file.old_path),
            new_path=safe_path(file.new_path),
            change_type=file.change_type,
            additions=file.additions,
            deletions=file.deletions,
            is_binary=file.is_binary,
            is_untracked=file.is_untracked,
        )
        for file in sorted(
            diff.files, key=lambda item: (item.path.casefold(), item.path, item.change_type)
        )
    )
    findings = [
        DraftFinding(
            "review",
            clean(item.rule_id),
            item.severity,
            clean(item.message),
            safe_path(item.file_path),
            "Inspect the referenced change and the deterministic rule before acting.",
            item.line_number,
        )
        for item in sort_findings(review_report.findings)
    ]
    if issue is not None:
        alignment = match_issue_to_diff(issue, diff)
        warnings.extend(alignment.warnings)
        findings.extend(
            DraftFinding(
                "issue_alignment",
                clean(item.finding_id),
                item.severity,
                clean(item.message),
                safe_path(item.changed_path or item.issue_path),
                clean(item.explanation),
                requirement=optional(item.requirement),
            )
            for item in alignment.findings
        )
    if len(findings) > MAX_DRAFT_FINDINGS:
        raise ValueError("PR draft finding-count limit exceeded.")

    return PullRequestDraft(
        repository_name=diff.repository_root.name or "repository",
        title=title,
        title_source=title_source,
        issue_summary=issue_title or problem,
        problem_statement=problem,
        expected_behavior=optional(issue.expected_behavior) if issue else None,
        acceptance_criteria=tuple(clean(item) for item in issue.acceptance_criteria)
        if issue
        else (),
        files=files,
        additions=diff.additions,
        deletions=diff.deletions,
        findings=tuple(findings),
        recommendations=(
            "Run the relevant automated tests for the changed areas.",
            "Review the final diff and applicable repository guidance.",
            "Verify each acceptance criterion against the resulting behavior.",
        ),
        user_reported=tuple(
            sorted(
                (
                    ReportedValidation(clean(item.command), item.outcome)
                    for item in reported_validation
                ),
                key=lambda item: (item.command, item.outcome),
            )
        ),
        warnings=tuple(sorted({clean(warning) for warning in warnings})),
    )


def _title(value: str) -> str:
    """Produce a single line title with a stable length limit."""
    value = " ".join(value.split())
    value = "".join(char if char.isprintable() else " " for char in value)
    return value if len(value) <= 72 else value[:71].rstrip() + "…"


def _shareable_review_warning(warning: str) -> str:
    """Keep known context messages while withholding arbitrary diagnostics."""
    if warning == "Indexed guidance may be stale; the draft does not refresh the index.":
        return warning
    if warning == "No guidance index exists for this repository in the supplied database.":
        return warning
    return "Review reported a limitation; inspect the local review for details."


def _redact_root(value: str, root: str) -> str:
    """Remove local root spellings from shareable text."""
    if not root or root in {".", "/", "\\"}:
        return value
    value = value.replace(repr(root)[1:-1], "[repository]")
    pattern = re.escape(root.replace("\\", "/")).replace("/", r"[\\/]+")
    return re.sub(
        pattern, "[repository]", value, flags=re.IGNORECASE if PureWindowsPath(root).drive else 0
    )
