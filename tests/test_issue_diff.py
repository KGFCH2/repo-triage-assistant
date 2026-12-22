"""Tests for deterministic issue-to-diff matching."""

from __future__ import annotations

import os
from pathlib import Path

from repo_triage.analysis.issue import understand_issue
from repo_triage.analysis.issue_diff import match_issue_to_diff
from repo_triage.domain.models import (
    ChangedFile,
    DiffResult,
    IssueDescription,
    IssueUnderstanding,
    IssueWarning,
)


def _issue(
    *,
    expected: str | None = "The cache invalidation must complete reliably.",
    criteria: tuple[str, ...] = (),
    paths: tuple[str, ...] = (),
    problem: str | None = "Cache invalidation fails for stale entries.",
    warnings: tuple[IssueWarning, ...] = (),
) -> IssueUnderstanding:
    return IssueUnderstanding(
        original=IssueDescription(body="original issue"),
        problem_statement=problem,
        expected_behavior=expected,
        actual_behavior=None,
        reproduction_steps=(),
        acceptance_criteria=criteria,
        relevant_keywords=(),
        potentially_affected_files=paths,
        potentially_affected_modules=(),
        warnings=warnings,
    )


def _file(
    path: str,
    change_type: str = "modified",
    *,
    old_path: str | None = None,
    new_path: str | None = None,
) -> ChangedFile:
    return ChangedFile(
        old_path=old_path if old_path is not None else (None if change_type == "added" else path),
        new_path=new_path if new_path is not None else (None if change_type == "deleted" else path),
        change_type=change_type,  # type: ignore[arg-type]
        hunks=(),
    )


def _diff(*files: ChangedFile) -> DiffResult:
    return DiffResult(Path("."), tuple(files), False, None, 0)


def test_explicit_existing_path_and_requirement_are_never_marked_complete() -> None:
    report = match_issue_to_diff(
        _issue(paths=("src/cache/invalidation.py",)),
        _diff(_file("src/cache/invalidation.py")),
    )

    assert not any(item.category == "expected_path_missing" for item in report.findings)
    requirement = next(
        item for item in report.findings if item.category == "requirement_unverified"
    )
    assert requirement.severity == "info"
    assert requirement.requirement == "The cache invalidation must complete reliably."
    assert "does not prove behavior" in requirement.explanation


def test_missing_explicit_paths_are_reported_exactly_and_case_sensitively() -> None:
    report = match_issue_to_diff(
        _issue(paths=("src/Cache.py",)),
        _diff(_file("src/cache.py")),
    )

    missing = [item for item in report.findings if item.category == "expected_path_missing"]
    assert len(missing) == 1
    assert missing[0].issue_path == "src/Cache.py"
    assert missing[0].changed_path is None


def test_unicode_repository_path_matches_exactly() -> None:
    path = "src/café/cache.py"
    report = match_issue_to_diff(_issue(paths=(path,)), _diff(_file(path)))

    assert not [item for item in report.findings if item.category == "expected_path_missing"]


def test_literal_git_backslash_does_not_alias_slash_separated_reference() -> None:
    report = match_issue_to_diff(
        _issue(paths=("src/cache.py",)),
        _diff(_file(r"src\cache.py")),
    )

    missing = [item for item in report.findings if item.category == "expected_path_missing"]
    assert len(missing) == 1
    assert missing[0].issue_path == "src/cache.py"


def test_issue_parser_normalizes_backslash_only_for_native_windows_paths() -> None:
    issue = understand_issue(IssueDescription(body=r"Potentially affected files: `src\cache.py`"))

    expected_path = "src/cache.py" if os.name == "nt" else r"src\cache.py"
    assert issue.potentially_affected_files == (expected_path,)


def test_issue_backslash_reference_uses_native_platform_path_semantics() -> None:
    issue_path = r"src\cache.py"
    git_path = "src/cache.py" if os.name == "nt" else issue_path
    report = match_issue_to_diff(_issue(paths=(issue_path,)), _diff(_file(git_path)))

    assert not [item for item in report.findings if item.category == "expected_path_missing"]


def test_renamed_file_matches_old_or_new_path_without_contradictory_missing_finding() -> None:
    report = match_issue_to_diff(
        _issue(paths=("src/old_cache.py", "src/new_cache.py")),
        _diff(
            _file(
                "src/new_cache.py",
                "renamed",
                old_path="src/old_cache.py",
                new_path="src/new_cache.py",
            )
        ),
    )

    assert not [item for item in report.findings if item.category == "expected_path_missing"]


def test_deleted_referenced_path_gets_one_deletion_finding() -> None:
    report = match_issue_to_diff(
        _issue(paths=("src/cache.py",)), _diff(_file("src/cache.py", "deleted"))
    )

    missing = [item for item in report.findings if item.category == "expected_path_missing"]
    assert len(missing) == 1
    assert missing[0].change_type == "deleted"
    assert "deleted" in missing[0].message


def test_added_and_modified_files_can_be_related_by_distinctive_path_tokens() -> None:
    issue = _issue(
        expected="Cache invalidation.",
        paths=(),
    )
    report = match_issue_to_diff(
        issue,
        _diff(_file("src/cache/invalidation.py", "added"), _file("src/cache/eviction.py")),
    )

    requirement = next(
        item for item in report.findings if item.category == "requirement_unverified"
    )
    assert requirement.severity == "info"
    assert requirement.changed_path is not None
    assert "suggest" in requirement.explanation


def test_unrelated_paths_are_informational_and_generic_overlap_is_ignored() -> None:
    report = match_issue_to_diff(
        _issue(),
        _diff(_file("docs/readme.md"), _file("src/network/adapter.py")),
    )

    unrelated = [item for item in report.findings if item.category == "potentially_unrelated"]
    assert {item.changed_path for item in unrelated} == {"docs/readme.md", "src/network/adapter.py"}
    assert all(item.severity == "info" for item in unrelated)


def test_generic_user_data_tokens_do_not_create_requirement_relevance() -> None:
    issue = _issue(
        expected="User data should be available.",
        problem="Users need their data to be available.",
        paths=(),
    )
    changed_path = "src/user_data.py"
    report = match_issue_to_diff(issue, _diff(_file(changed_path)))

    requirement = next(
        item for item in report.findings if item.category == "requirement_unverified"
    )
    assert requirement.severity == "warning"
    assert requirement.changed_path is None
    unrelated = [item for item in report.findings if item.category == "potentially_unrelated"]
    assert [item.changed_path for item in unrelated] == [changed_path]


def test_snake_case_tokens_match_without_treating_sparse_overlap_as_relevance() -> None:
    issue = _issue(
        expected="Cache invalidation.",
        problem=(
            "Cache invalidation fails when stale entries remain; users observe repeated "
            "responses after a refresh and the application does not remove obsolete values."
        ),
    )
    report = match_issue_to_diff(
        issue,
        _diff(_file("src/cache_invalidation.py"), _file("src/values.py")),
    )

    unrelated = [
        item.changed_path for item in report.findings if item.category == "potentially_unrelated"
    ]
    assert "src/values.py" in unrelated
    requirement = next(
        item for item in report.findings if item.category == "requirement_unverified"
    )
    assert requirement.changed_path == "src/cache_invalidation.py"


def test_path_traversal_and_absolute_issue_references_are_rejected() -> None:
    report = match_issue_to_diff(
        _issue(paths=("../outside.py", "C:\\outside.py", "/etc/passwd", "src/../x.py")),
        _diff(_file("safe.py")),
    )

    assert not [item for item in report.findings if item.category == "expected_path_missing"]
    assert sum("Unsafe" in warning for warning in report.warnings) == 1


def test_unsafe_diff_paths_are_ignored_for_keyword_matching() -> None:
    issue = _issue(expected="Cache invalidation.", paths=())
    report = match_issue_to_diff(
        issue,
        _diff(_file("../cache/invalidation.py"), _file("src/cache/invalidation.py")),
    )

    requirement = next(
        item for item in report.findings if item.category == "requirement_unverified"
    )
    assert requirement.changed_path == "src/cache/invalidation.py"
    assert any("Unsafe or non-repository-relative diff path" in item for item in report.warnings)
    assert not any(item.changed_path == "../cache/invalidation.py" for item in report.findings)


def test_rename_with_unsafe_endpoint_is_not_partially_matched() -> None:
    report = match_issue_to_diff(
        _issue(paths=("src/cache.py",)),
        _diff(
            _file(
                "src/cache.py",
                "renamed",
                old_path="../outside.py",
                new_path="src/cache.py",
            )
        ),
    )

    assert any("Unsafe or non-repository-relative diff path" in item for item in report.warnings)
    assert any(item.category == "expected_path_missing" for item in report.findings)


def test_empty_diff_reports_referenced_paths_and_unverified_requirements() -> None:
    report = match_issue_to_diff(_issue(paths=("src/cache.py",)), _diff())

    assert {item.category for item in report.findings} == {
        "expected_path_missing",
        "requirement_unverified",
    }


def test_incomplete_ambiguous_issue_is_reported_as_warning() -> None:
    report = match_issue_to_diff(
        _issue(
            expected=None,
            criteria=(),
            problem=None,
            warnings=(IssueWarning("duplicate_section", "duplicate expected fields"),),
        ),
        _diff(_file("misc/file.py")),
    )

    assert any("no unambiguous" in warning for warning in report.warnings)
    assert any("Duplicate issue sections" in warning for warning in report.warnings)
    assert not any("duplicate expected fields" in warning for warning in report.warnings)


def test_optional_requirement_field_none_does_not_raise() -> None:
    report = match_issue_to_diff(
        _issue(expected=None, criteria=(), problem=None),
        _diff(_file("misc/file.py")),
    )

    assert report.findings
    assert any("no unambiguous" in warning for warning in report.warnings)


def test_duplicate_paths_and_requirements_do_not_duplicate_findings() -> None:
    requirement = "The cache invalidation must complete reliably."
    report = match_issue_to_diff(
        _issue(paths=("src/cache.py", "src/cache.py"), criteria=(requirement, requirement)),
        _diff(_file("src/cache.py"), _file("src/cache.py")),
    )

    ids = [finding.finding_id for finding in report.findings]
    assert len(ids) == len(set(ids))


def test_same_finding_identity_is_emitted_once_for_duplicate_diff_records() -> None:
    report = match_issue_to_diff(
        _issue(paths=("src/missing.py",)),
        _diff(_file("src/other.py"), _file("src/other.py")),
    )

    unrelated = [item for item in report.findings if item.category == "potentially_unrelated"]
    assert len(unrelated) == 1
    assert len({item.finding_id for item in report.findings}) == len(report.findings)


def test_findings_and_ids_are_deterministic() -> None:
    issue = _issue(paths=("src/cache.py", "src/missing.py"))
    diff = _diff(_file("src/cache.py"), _file("src/other.py"))

    first = match_issue_to_diff(issue, diff)
    second = match_issue_to_diff(issue, diff)

    assert first == second
    assert [finding.finding_id for finding in first.findings] == [
        finding.finding_id for finding in second.findings
    ]


def test_renamed_old_path_is_considered_related_for_unrelated_detection() -> None:
    report = match_issue_to_diff(
        _issue(paths=("src/old_cache.py",)),
        _diff(
            _file(
                "src/new_name.py",
                "renamed",
                old_path="src/old_cache.py",
                new_path="src/new_name.py",
            )
        ),
    )

    assert not [item for item in report.findings if item.category == "potentially_unrelated"]
