"""Deterministic review rule execution and report assembly."""

from __future__ import annotations

from collections.abc import Sequence

from repo_triage.domain.models import DiffResult
from repo_triage.guidance.models import GuidanceSection
from repo_triage.review.models import ReviewFinding, ReviewReport
from repo_triage.review.provenance import diff_fingerprint
from repo_triage.review.rules import (
    check_conflict_markers,
    check_large_diff,
    check_large_file_changes,
    check_missing_tests,
    check_trailing_whitespace,
    detect_scope_spread,
    match_repository_guidance,
    sort_findings,
)


def analyze_diff(
    diff: DiffResult,
    *,
    guidance_sections: Sequence[GuidanceSection] = (),
    warnings: Sequence[str] = (),
) -> ReviewReport:
    """Run the deterministic MVP rules and return stable findings."""
    findings: tuple[ReviewFinding, ...] = (
        *check_trailing_whitespace(diff),
        *check_conflict_markers(diff),
        *check_missing_tests(diff),
        *check_large_diff(diff),
        *check_large_file_changes(diff),
        *match_repository_guidance(diff, tuple(guidance_sections)),
        *detect_scope_spread(diff),
    )
    return ReviewReport(
        repository_root=diff.repository_root,
        findings=sort_findings(findings),
        warnings=tuple(sorted(set(warnings))),
        diff_fingerprint=diff_fingerprint(diff),
    )
