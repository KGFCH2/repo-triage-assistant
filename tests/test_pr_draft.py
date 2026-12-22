"""Tests for pure, evidence-grounded PR draft assembly."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from repo_triage.analysis.issue import understand_issue
from repo_triage.analysis.pr_draft import ReportedValidation, generate_pr_draft
from repo_triage.domain.models import (
    ChangedFile,
    DiffHunk,
    DiffLine,
    DiffResult,
    IssueDescription,
)
from repo_triage.review.engine import analyze_diff
from repo_triage.review.models import ReviewFinding, ReviewReport


def _diff(*files: ChangedFile) -> DiffResult:
    return DiffResult(Path("/private/repository"), files, False, None, 0)


def _file(old: str | None, new: str | None, kind: str) -> ChangedFile:
    hunk = DiffHunk(
        1,
        1,
        1,
        2,
        (
            DiffLine("context", "secret context", 1, 1),
            DiffLine("added", "secret source", None, 2),
        ),
    )
    return ChangedFile(old, new, kind, (hunk,))  # type: ignore[arg-type]


def test_draft_uses_issue_and_diff_without_claiming_completion() -> None:
    issue = understand_issue(
        IssueDescription(
            title="Cache invalidation",
            body=(
                "## Problem statement\nStale entries remain.\n"
                "## Expected behavior\nCache invalidation removes stale entries.\n"
                "## Acceptance criteria\n- Cache entries expire.\n"
                "## Potentially affected files\n- src/cache.py\n"
            ),
        )
    )
    diff = _diff(
        _file("src/old.py", "src/cache.py", "renamed"), _file("src/deleted.py", None, "deleted")
    )
    draft = generate_pr_draft(
        diff, issue=issue, reported_validation=(ReportedValidation("pytest", "passed"),)
    )
    assert draft.title == "Cache invalidation"
    assert draft.title_source == "issue_title"
    assert draft.problem_statement == "Stale entries remain."
    assert draft.acceptance_criteria == ("Cache entries expire.",)
    assert draft.additions == 2
    assert [(f.old_path, f.new_path) for f in draft.files] == [
        ("src/old.py", "src/cache.py"),
        ("src/deleted.py", None),
    ]
    assert any(f.source == "issue_alignment" for f in draft.findings)
    assert any("guidance checks" in w for w in draft.warnings)
    assert draft.user_reported[0].outcome == "passed"
    assert generate_pr_draft(diff, issue=issue) == generate_pr_draft(diff, issue=issue)


def test_empty_and_ambiguous_issues_stay_unknown() -> None:
    issue = understand_issue(
        IssueDescription(
            body=(
                "## Problem statement\nFirst\n## Problem statement\nSecond\n"
                "## Acceptance criteria\nThis is not a list.\n"
            )
        )
    )
    draft = generate_pr_draft(_diff(), issue=issue)
    assert draft.title == "Pull request draft"
    assert draft.problem_statement is None
    assert draft.acceptance_criteria == ()
    assert draft.warnings
    assert not draft.user_reported


def test_title_fallback_and_unlabelled_body_is_not_copied() -> None:
    issue = understand_issue(IssueDescription(body="Private unlabelled issue text"))
    draft = generate_pr_draft(_diff(_file(None, "src/a.py", "added")), issue=issue)
    assert draft.title_source == "diff_summary"
    assert draft.problem_statement is None
    assert any("omitted" in w for w in draft.warnings)


def test_explicit_problem_can_supply_title_and_summary() -> None:
    issue = understand_issue(IssueDescription(body="## Problem statement\nCache entries persist."))
    draft = generate_pr_draft(_diff(), issue=issue)
    assert draft.title_source == "problem_statement"
    assert draft.title == draft.issue_summary == "Cache entries persist."


def test_review_must_belong_to_diff_and_evidence_is_not_copied() -> None:
    diff = _diff(_file("a.py", "a.py", "modified"))
    with pytest.raises(ValueError, match="same repository"):
        generate_pr_draft(diff, review_report=ReviewReport(Path("/other"), ()))
    finding = ReviewFinding(
        "test.rule",
        "warning",
        "Review this",
        "a.py",
        3,
        "secret raw evidence",
        "secret explanation",
    )
    report = replace(analyze_diff(diff), findings=(finding,))
    draft = generate_pr_draft(diff, review_report=report)
    assert draft.findings[0].line_number == 3
    assert "secret" not in repr(draft)
    assert not any("Default review" in w for w in draft.warnings)


def test_review_provenance_rejects_different_content_and_unbound_reports() -> None:
    first = _diff(_file("src/a.py", "src/a.py", "modified"))
    report = analyze_diff(first)
    assert generate_pr_draft(first, review_report=report).files
    changed = replace(first, files=(replace(first.files[0], hunks=()),))
    with pytest.raises(ValueError, match="provenance"):
        generate_pr_draft(changed, review_report=report)
    with pytest.raises(ValueError, match="provenance"):
        generate_pr_draft(first, review_report=ReviewReport(first.repository_root, ()))


def test_unsafe_paths_omitted_and_root_redacted() -> None:
    diff = _diff(_file("../escape", "/private/repository/secret", "renamed"))
    issue = understand_issue(
        IssueDescription(
            title="Fix /private/repository/cache", body="## Problem statement\nBroken cache."
        )
    )
    draft = generate_pr_draft(diff, issue=issue)
    assert draft.files[0].old_path is None
    assert draft.files[0].new_path is None
    assert "/private/repository" not in repr(draft)
    assert any("unsafe file path" in w for w in draft.warnings)


def test_input_limits_reject_oversized_drafts() -> None:
    with pytest.raises(ValueError, match="validation"):
        generate_pr_draft(_diff(), reported_validation=(ReportedValidation("x" * 501, "passed"),))
    issue = understand_issue(IssueDescription(body="## Problem statement\n" + "x" * 10001))
    with pytest.raises(ValueError, match="field"):
        generate_pr_draft(_diff(), issue=issue)
    with pytest.raises(ValueError, match="file-count"):
        generate_pr_draft(_diff(*(_file(None, f"file{i}", "added") for i in range(501))))


@pytest.mark.parametrize("path", [r"\outside", r"C:\outside", r"src\..\outside", "/outside", "."])
def test_unsafe_path_representations_are_omitted(path: str) -> None:
    draft = generate_pr_draft(_diff(_file(None, path, "added")))
    assert draft.files[0].new_path is None
    assert any("unsafe file path" in warning for warning in draft.warnings)
