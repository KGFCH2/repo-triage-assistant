"""Tests for deterministic local diff review rules."""

from __future__ import annotations

from pathlib import Path

from repo_triage.domain.models import (
    ChangedFile,
    DiffChangeType,
    DiffHunk,
    DiffLine,
    DiffLineKind,
    DiffResult,
)
from repo_triage.guidance.models import GuidanceSection
from repo_triage.review import analyze_diff
from repo_triage.review.models import ReviewReport
from repo_triage.review.rules import MAX_DIFF_CHANGED_LINES, MAX_FILE_CHANGED_LINES


def _diff_line(kind: DiffLineKind, content: str, number: int) -> DiffLine:
    if kind == "added":
        return DiffLine("added", content, None, number)
    if kind == "deleted":
        return DiffLine("deleted", content, number, None)
    return DiffLine("context", content, number, number)


def _file(
    path: str,
    lines: tuple[DiffLine, ...] = (),
    *,
    change_type: DiffChangeType = "modified",
    is_binary: bool = False,
    old_path: str | None = None,
) -> ChangedFile:
    old_count = sum(line.kind != "added" for line in lines)
    new_count = sum(line.kind != "deleted" for line in lines)
    hunk = DiffHunk(1, old_count, 1, new_count, lines) if lines else None
    return ChangedFile(
        old_path=old_path or (None if change_type == "added" else path),
        new_path=None if change_type == "deleted" else path,
        change_type=change_type,
        hunks=(hunk,) if hunk else (),
        is_binary=is_binary,
    )


def _diff(root: Path, *files: ChangedFile) -> DiffResult:
    return DiffResult(root, tuple(files), False, None, 0)


def _finding_ids(report: ReviewReport) -> list[str]:
    return [finding.rule_id for finding in report.findings]


def test_empty_diff_has_no_findings(tmp_path: Path) -> None:
    report = analyze_diff(_diff(tmp_path))

    assert report.findings == ()
    assert report.error_count == report.warning_count == report.info_count == 0


def test_trailing_whitespace_rule_reports_added_line_only(tmp_path: Path) -> None:
    file = _file(
        "src/module.py",
        (
            _diff_line("context", "old line ", 1),
            _diff_line("deleted", "removed line ", 2),
            _diff_line("added", "new line \t", 2),
        ),
    )

    report = analyze_diff(_diff(tmp_path, file))
    findings = [item for item in report.findings if item.rule_id == "whitespace.trailing"]

    assert len(findings) == 1
    assert findings[0].severity == "warning"
    assert findings[0].file_path == "src/module.py"
    assert findings[0].line_number == 2
    assert "2 trailing" in findings[0].evidence


def test_trailing_whitespace_rule_accepts_clean_lines_and_crlf(tmp_path: Path) -> None:
    file = _file(
        "module.py",
        (_diff_line("added", "clean line\r", 1), _diff_line("added", "space before CR \r", 2)),
    )

    report = analyze_diff(_diff(tmp_path, file))

    assert sum(item.rule_id == "whitespace.trailing" for item in report.findings) == 1


def test_conflict_marker_rule_detects_added_markers_not_removed_markers(
    tmp_path: Path,
) -> None:
    file = _file(
        "src/conflicted.py",
        (
            _diff_line("deleted", "<<<<<<< old", 1),
            _diff_line("added", "<<<<<<< HEAD", 1),
            _diff_line("added", "=======", 2),
            _diff_line("added", ">>>>>>> branch", 3),
        ),
    )

    report = analyze_diff(_diff(tmp_path, file))
    findings = [item for item in report.findings if item.rule_id == "merge.conflict_marker"]

    assert [item.line_number for item in findings] == [1, 2, 3]
    assert all(item.severity == "error" for item in findings)


def test_conflict_rule_ignores_binary_and_unmarked_equals_lines(tmp_path: Path) -> None:
    text_file = _file("src/code.py", (_diff_line("added", "value = 1", 1),))
    binary_file = _file(
        "assets/blob.bin",
        (_diff_line("added", "<<<<<<< HEAD", 1),),
        is_binary=True,
    )

    report = analyze_diff(_diff(tmp_path, text_file, binary_file))

    assert "merge.conflict_marker" not in _finding_ids(report)


def test_conflict_rule_detects_bare_tokens_and_only_contextual_separator(tmp_path: Path) -> None:
    conflict = _file(
        "src/conflict.py",
        (
            _diff_line("added", "<<<<<<<ours", 1),
            _diff_line("added", "=======", 2),
            _diff_line("added", ">>>>>>>theirs", 3),
        ),
    )
    documentation_separator = _file("docs/heading.md", (_diff_line("added", "=======", 1),))

    report = analyze_diff(_diff(tmp_path, conflict, documentation_separator))
    findings = [item for item in report.findings if item.rule_id == "merge.conflict_marker"]

    assert [(item.file_path, item.line_number) for item in findings] == [
        ("src/conflict.py", 1),
        ("src/conflict.py", 2),
        ("src/conflict.py", 3),
    ]


def test_conflict_rule_skips_markdown_fences_comments_and_python_multiline_strings(
    tmp_path: Path,
) -> None:
    markdown = _file(
        "docs/example.md",
        (
            _diff_line("added", "```text", 1),
            _diff_line("added", "<<<<<<< HEAD", 2),
            _diff_line("added", "=======", 3),
            _diff_line("added", ">>>>>>> branch", 4),
            _diff_line("added", "```", 5),
        ),
    )
    commented = _file(
        "src/example.c",
        (
            _diff_line("added", "/*", 1),
            _diff_line("added", "<<<<<<< example", 2),
            _diff_line("added", "*/", 3),
        ),
    )
    string_literal = _file(
        "src/example.py",
        (
            _diff_line("added", 'example = """', 1),
            _diff_line("added", "<<<<<<< HEAD", 2),
            _diff_line("added", '"""', 3),
        ),
    )

    report = analyze_diff(_diff(tmp_path, markdown, commented, string_literal))

    assert "merge.conflict_marker" not in _finding_ids(report)


def test_conflict_rule_tracks_nested_blocks_until_the_outer_close(tmp_path: Path) -> None:
    nested = _file(
        "src/nested_conflict.py",
        (
            _diff_line("added", "<<<<<<< outer", 1),
            _diff_line("added", "<<<<<<< inner", 2),
            _diff_line("added", "=======", 3),
            _diff_line("added", ">>>>>>> inner", 4),
            _diff_line("added", "=======", 5),
            _diff_line("added", ">>>>>>> outer", 6),
        ),
        change_type="added",
    )

    report = analyze_diff(_diff(tmp_path, nested))
    findings = [item for item in report.findings if item.rule_id == "merge.conflict_marker"]

    assert [item.line_number for item in findings] == [1, 2, 3, 4, 5, 6]


def test_conflict_rule_handles_malformed_unclosed_and_orphan_markers(tmp_path: Path) -> None:
    unclosed = _file(
        "src/unclosed.py",
        (_diff_line("added", "<<<<<<< ours", 1), _diff_line("added", "=======", 2)),
        change_type="added",
    )
    orphan_separator = _file(
        "src/orphan_separator.py", (_diff_line("added", "=======", 1),), change_type="added"
    )
    orphan_close = _file(
        "src/orphan_close.py", (_diff_line("added", ">>>>>>> theirs", 1),), change_type="added"
    )

    report = analyze_diff(_diff(tmp_path, unclosed, orphan_separator, orphan_close))
    findings = [item for item in report.findings if item.rule_id == "merge.conflict_marker"]

    assert [(item.file_path, item.line_number, item.evidence) for item in findings] == [
        ("src/orphan_close.py", 1, "Marker: >>>>>>>"),
        ("src/unclosed.py", 1, "Marker: <<<<<<<"),
        ("src/unclosed.py", 2, "Marker: ======="),
    ]


def test_missing_test_indicator_uses_related_changed_test_names(tmp_path: Path) -> None:
    source = _file("src/worker.py", (_diff_line("added", "def run():", 1),), change_type="added")
    matching_test = _file(
        "tests/test_worker.py", (_diff_line("added", "def test_run():", 1),), change_type="added"
    )
    unrelated_test = _file(
        "tests/test_other.py", (_diff_line("added", "def test_other():", 1),), change_type="added"
    )

    report = analyze_diff(_diff(tmp_path, source, unrelated_test))
    with_matching = analyze_diff(_diff(tmp_path, source, matching_test))

    assert "tests.not_changed" in _finding_ids(report)
    assert "tests.not_changed" not in _finding_ids(with_matching)


def test_missing_test_indicator_matches_python_mirrored_and_nested_test_paths(
    tmp_path: Path,
) -> None:
    sources = (
        _file("src/account/worker.py", change_type="modified"),
        _file("src/billing/invoice.py", change_type="modified"),
        _file("top_level.py", change_type="modified"),
    )
    tests = (
        _file("tests/account/test_worker.py", change_type="added"),
        _file("src/billing/tests/test_invoice.py", change_type="added"),
        _file("tests/test_top_level.py", change_type="added"),
    )

    report = analyze_diff(_diff(tmp_path, *sources, *tests))

    assert "tests.not_changed" not in _finding_ids(report)


def test_missing_test_indicator_normalizes_suite_groups_and_common_source_roots(
    tmp_path: Path,
) -> None:
    sources = (
        _file("app/widget.py", change_type="modified"),
        _file("lib/billing/invoice.py", change_type="modified"),
        _file("src/account/worker.py", change_type="modified"),
    )
    tests = (
        _file("tests/unit/test_widget.py", change_type="added"),
        _file("tests/integration/billing/test_invoice.py", change_type="added"),
        _file("tests/unit/account/test_worker.py", change_type="added"),
    )

    report = analyze_diff(_diff(tmp_path, *sources, *tests))

    assert "tests.not_changed" not in _finding_ids(report)


def test_missing_test_indicator_does_not_match_same_basename_in_another_package(
    tmp_path: Path,
) -> None:
    source = _file("src/account/worker.py", change_type="modified")
    unrelated_test = _file("tests/billing/test_worker.py", change_type="added")

    report = analyze_diff(_diff(tmp_path, source, unrelated_test))
    finding = next(item for item in report.findings if item.rule_id == "tests.not_changed")

    assert finding.file_path == "src/account/worker.py"


def test_missing_test_indicator_handles_renamed_unicode_and_deleted_sources(
    tmp_path: Path,
) -> None:
    renamed = _file(
        "src/naïve.py",
        (_diff_line("added", "value = 1", 1),),
        change_type="renamed",
        old_path="src/old.py",
    )
    deleted = _file("src/gone.py", change_type="deleted")

    report = analyze_diff(_diff(tmp_path, renamed, deleted))
    findings = [item for item in report.findings if item.rule_id == "tests.not_changed"]

    assert len(findings) == 1
    assert findings[0].file_path == "src/naïve.py"


def test_large_diff_and_large_file_rules_use_documented_boundaries(tmp_path: Path) -> None:
    under_large_diff = _file(
        "src/a.py",
        tuple(
            _diff_line("added", f"line {number}", number)
            for number in range(1, MAX_DIFF_CHANGED_LINES + 1)
        ),
    )
    over_large_diff = _file(
        "src/a.py",
        tuple(
            _diff_line("added", f"line {number}", number)
            for number in range(1, MAX_DIFF_CHANGED_LINES + 2)
        ),
    )

    under_report = analyze_diff(_diff(tmp_path, under_large_diff))
    over_report = analyze_diff(_diff(tmp_path, over_large_diff))

    assert "diff.large" not in _finding_ids(under_report)
    assert "file.large_change" in _finding_ids(under_report)
    assert "diff.large" in _finding_ids(over_report)
    assert "file.large_change" in _finding_ids(over_report)


def test_per_file_threshold_does_not_warn_at_exact_boundary(tmp_path: Path) -> None:
    changed = _file(
        "src/a.py",
        tuple(
            _diff_line("added", f"line {number}", number)
            for number in range(1, MAX_FILE_CHANGED_LINES + 1)
        ),
    )

    report = analyze_diff(_diff(tmp_path, changed))

    assert "file.large_change" not in _finding_ids(report)


def test_guideline_matching_observes_root_and_nested_agents_scope(
    tmp_path: Path,
) -> None:
    root_guidance = GuidanceSection(
        "AGENTS.md",
        "General",
        ("General",),
        "general instructions",
        1,
        2,
        "markdown",
        "instruction",
    )
    nested_guidance = GuidanceSection(
        "src/pkg/AGENTS.md",
        "Package",
        ("Package",),
        "package instructions",
        1,
        2,
        "markdown",
        "instruction",
    )
    config = GuidanceSection(
        "pyproject.toml", "Tool", ("Tool",), "rule settings", 1, 2, "toml", "configuration"
    )
    package_file = _file("src/pkg/module.py")
    outside_file = _file("src/other/module.py")

    report = analyze_diff(
        _diff(tmp_path, package_file, outside_file),
        guidance_sections=(root_guidance, nested_guidance, config),
    )
    findings = [item for item in report.findings if item.rule_id == "guidance.applicable"]

    assert len(findings) == 2
    by_path = {finding.file_path: finding.evidence for finding in findings}
    assert "src/pkg/AGENTS.md#Package" in by_path["src/pkg/module.py"]
    assert "src/pkg/AGENTS.md#Package" not in by_path["src/other/module.py"]
    assert all("AGENTS.md#General" in item.evidence for item in findings)
    assert all("pyproject.toml" not in item.evidence for item in findings)


def test_guideline_matching_for_rename_uses_both_old_and_new_scopes(tmp_path: Path) -> None:
    old_scope = GuidanceSection(
        "src/account/AGENTS.md", None, (), "account rules", 1, 1, "markdown", "instruction"
    )
    new_scope = GuidanceSection(
        "src/billing/AGENTS.md", None, (), "billing rules", 1, 1, "markdown", "instruction"
    )
    renamed = _file(
        "src/billing/worker.py",
        change_type="renamed",
        old_path="src/account/worker.py",
    )

    report = analyze_diff(_diff(tmp_path, renamed), guidance_sections=(old_scope, new_scope))
    finding = next(item for item in report.findings if item.rule_id == "guidance.applicable")

    assert finding.file_path == "src/billing/worker.py"
    assert "src/account/AGENTS.md" in finding.evidence
    assert "src/billing/AGENTS.md" in finding.evidence


def test_scope_spread_is_an_informational_signal_for_broad_changes(tmp_path: Path) -> None:
    files = tuple(
        _file(f"packages/pkg{package}/src/module{module}.py")
        for package in range(4)
        for module in range(3)
    )

    report = analyze_diff(_diff(tmp_path, *files))
    seven_files = analyze_diff(_diff(tmp_path, *files[:-1]))
    focused = tuple(
        _file(f"packages/pkg{package}/src/module{module}.py")
        for package in range(2)
        for module in range(6)
    )
    focused_report = analyze_diff(_diff(tmp_path, *focused))

    assert "scope.spread" in _finding_ids(report)
    assert "scope.spread" not in _finding_ids(seven_files)
    assert "scope.spread" not in _finding_ids(focused_report)
    finding = next(item for item in report.findings if item.rule_id == "scope.spread")
    assert finding.severity == "info"
    assert "does not imply" in finding.explanation


def test_findings_are_stably_sorted_and_multiple_rules_can_match(tmp_path: Path) -> None:
    files = (
        _file(
            "src/worker.py",
            (
                _diff_line("added", "<<<<<<< HEAD ", 1),
                _diff_line("added", "new value ", 2),
            ),
            change_type="added",
        ),
        _file("src/other.py", (_diff_line("added", "changed", 1),)),
    )

    first = analyze_diff(_diff(tmp_path, *files))
    second = analyze_diff(_diff(tmp_path, *files))

    assert first == second
    assert {"merge.conflict_marker", "whitespace.trailing", "tests.not_changed"} <= set(
        _finding_ids(first)
    )
    assert list(first.findings) == sorted(
        first.findings,
        key=lambda item: (
            {"error": 0, "warning": 1, "info": 2}[item.severity],
            (item.file_path or "").casefold(),
            item.line_number or 0,
            item.rule_id,
            item.evidence,
            item.message,
        ),
    )


def test_malformed_missing_line_numbers_do_not_crash_review(tmp_path: Path) -> None:
    file = _file("src/module.py", (DiffLine("added", "line ", None, None),))

    report = analyze_diff(_diff(tmp_path, file))
    whitespace = next(item for item in report.findings if item.rule_id == "whitespace.trailing")

    assert whitespace.line_number is None
