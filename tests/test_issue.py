"""Tests for deterministic local issue-description understanding."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from repo_triage.analysis.issue import (
    MAX_ISSUE_CHARACTERS,
    MAX_ISSUE_LINES,
    MAX_ISSUE_TITLE_CHARACTERS,
    understand_issue,
)
from repo_triage.domain.models import IssueDescription


@pytest.mark.parametrize(
    "path", ["/home/private/secret.py", r"C:\Users\private\secret.py", r"\\server\share\secret.py"]
)
def test_recognized_problem_redacts_local_paths(path: str) -> None:
    body = f"## Problem statement\nCheck src/cache.py before reading {path} today.\nLocation:{path}"
    parsed = understand_issue(IssueDescription(body=body))
    assert parsed.original.body == body
    assert parsed.problem_statement == (
        "Check src/cache.py before reading [absolute path omitted] today.\n"
        "Location:[absolute path omitted]"
    )
    assert parsed.potentially_affected_files == ("src/cache.py",)
    assert "secret" not in parsed.relevant_keywords


def test_understands_a_complete_issue_and_preserves_original_text() -> None:
    description = IssueDescription(
        title=(
            "Cache refresh times out in `src/repo_triage/analysis/issue.py` and "
            "`repo_triage.analysis.issue`"
        ),
        body=(
            "## Problem statement\nThe cache refresh hangs for large indexes.\n\n"
            "## Expected behavior\nRefresh should finish within the configured timeout.\n"
            "## Actual behavior\nThe command hangs until interrupted.\n"
            "## Steps to reproduce\n1. Create a large local index.\n"
            "2. Run `repo-triage guidance index`.\n"
            "## Acceptance criteria\n- [ ] Refresh returns or times out.\n"
            "- [x] No network access is used.\n"
        ),
    )

    result = understand_issue(description)

    assert result.original is description
    assert result.problem_statement == "The cache refresh hangs for large indexes."
    assert result.expected_behavior == "Refresh should finish within the configured timeout."
    assert result.actual_behavior == "The command hangs until interrupted."
    assert result.reproduction_steps == (
        "Create a large local index.",
        "Run `repo-triage guidance index`.",
    )
    assert result.acceptance_criteria == (
        "Refresh returns or times out.",
        "No network access is used.",
    )
    assert "cache" in result.relevant_keywords
    assert "src/repo_triage/analysis/issue.py" in result.potentially_affected_files
    assert "repo_triage.analysis.issue" in result.potentially_affected_modules
    assert result.warnings == ()


def test_understands_inline_labels_and_common_heading_aliases() -> None:
    issue = IssueDescription(
        body=(
            "Problem: Upload fails for Unicode names.\n"
            "Desired behavior: Upload should preserve the original name.\n"
            "Observed behavior: The filename is changed.\n"
            "How to reproduce:\n- Upload `naïve.txt`.\n"
            "Definition of done:\n- The stored name matches the input.\n"
        )
    )

    result = understand_issue(issue)

    assert result.problem_statement == "Upload fails for Unicode names."
    assert result.expected_behavior == "Upload should preserve the original name."
    assert result.actual_behavior == "The filename is changed."
    assert result.reproduction_steps == ("Upload `naïve.txt`.",)
    assert result.acceptance_criteria == ("The stored name matches the input.",)
    assert result.potentially_affected_files == ("naïve.txt",)


def test_unlabelled_body_is_copied_as_problem_with_explicit_warning() -> None:
    issue = IssueDescription(body="The CLI exits before it prints the status report.")

    result = understand_issue(issue)

    assert result.problem_statement == issue.body
    assert any(warning.code == "unlabeled_content" for warning in result.warnings)
    assert any(
        warning.code == "missing_section" and "expected behavior" in warning.message
        for warning in result.warnings
    )


def test_empty_issue_has_typed_empty_fields_and_missing_section_warnings() -> None:
    result = understand_issue(IssueDescription(body=""))

    assert result.problem_statement is None
    assert result.expected_behavior is None
    assert result.actual_behavior is None
    assert result.reproduction_steps == ()
    assert result.acceptance_criteria == ()
    assert {warning.code for warning in result.warnings} == {"missing_section"}
    assert len(result.warnings) == 5


def test_duplicate_sections_are_not_silently_selected() -> None:
    issue = IssueDescription(
        body=(
            "## Expected behavior\nReturn cached results.\n"
            "### Expected behavior\nFetch fresh results.\n"
        )
    )

    result = understand_issue(issue)

    assert result.expected_behavior is None
    assert sum(warning.code == "duplicate_section" for warning in result.warnings) == 1


def test_malformed_list_sections_are_not_converted_into_guessed_steps() -> None:
    issue = IssueDescription(
        body="## Steps to reproduce\nOpen the app and click save.\n## Acceptance criteria\n-\n"
    )

    result = understand_issue(issue)

    assert result.reproduction_steps == ()
    assert result.acceptance_criteria == ()
    assert sum(warning.code == "malformed_section" for warning in result.warnings) >= 1


def test_unrecognized_headings_and_fenced_heading_examples_are_not_misclassified() -> None:
    issue = IssueDescription(
        body=(
            "## Environment\nPython 3.11\n"
            "```markdown\n## Expected behavior\nThis is an example only.\n```\n"
        )
    )

    result = understand_issue(issue)

    assert result.expected_behavior is None
    assert any(warning.code == "unrecognized_section" for warning in result.warnings)
    assert not any(warning.code == "duplicate_section" for warning in result.warnings)


def test_original_unicode_crlf_and_control_characters_are_preserved() -> None:
    body = "## Problem statement\r\nThe naïve path fails.\x00\r\n"
    issue = IssueDescription(title="Unicode issue", body=body)

    result = understand_issue(issue)

    assert result.original.title == issue.title
    assert result.original.body == body
    assert result.problem_statement == "The naïve path fails."
    assert any(warning.code == "sanitized_input" for warning in result.warnings)


def test_file_and_module_candidates_are_deterministic_and_unverified() -> None:
    issue = IssueDescription(
        body=(
            "The missing handler may involve `src/does_not_exist.py`, "
            "`src/my module.py`, and `repo_triage.analysis.issue`."
        )
    )

    first = understand_issue(issue)
    second = understand_issue(issue)

    assert first == second
    assert first.potentially_affected_files == (
        "src/does_not_exist.py",
        "src/my module.py",
    )
    assert "repo_triage.analysis.issue" in first.potentially_affected_modules


def test_oversized_input_is_preserved_but_not_partially_interpreted() -> None:
    issue = IssueDescription(body="x" * (MAX_ISSUE_CHARACTERS + 1))

    result = understand_issue(issue)

    assert result.original is issue
    assert result.problem_statement is None
    assert result.relevant_keywords == ()
    assert result.warnings[0].code == "input_too_large"


def test_excessive_line_count_is_bounded_and_original_is_retained() -> None:
    issue = IssueDescription(body="line\n" * (MAX_ISSUE_LINES + 1))

    result = understand_issue(issue)

    assert result.original.body == issue.body
    assert result.problem_statement is None
    assert result.warnings[-1].code == "input_too_large"


def test_oversized_title_is_preserved_but_excluded_from_extraction() -> None:
    title = "x" * (MAX_ISSUE_TITLE_CHARACTERS + 1)
    issue = IssueDescription(title=title, body="## Problem\nThe request fails.")

    result = understand_issue(issue)

    assert result.original.title == title
    assert result.problem_statement == "The request fails."
    assert any(warning.code == "input_too_large" for warning in result.warnings)


def test_extracted_reference_count_is_bounded() -> None:
    body = "\n".join(f"Mention `src/module_{index}.py`." for index in range(101))

    result = understand_issue(IssueDescription(body=body))

    assert len(result.potentially_affected_files) == 100
    assert any(warning.code == "extraction_limit" for warning in result.warnings)


def test_invalid_api_input_fails_with_a_clear_type_error() -> None:
    with pytest.raises(TypeError, match="IssueDescription"):
        understand_issue("raw string")  # type: ignore[arg-type]


def test_parsing_does_not_modify_repository_files_or_git_state(tmp_path: Path) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repository, check=True, shell=False, timeout=10)
    source = repository / "README.md"
    source.write_text("unchanged\n", encoding="utf-8")
    before = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        shell=False,
        timeout=10,
    ).stdout

    understand_issue(IssueDescription(body="## Problem\nRead `README.md`.\n"))

    after = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        shell=False,
        timeout=10,
    ).stdout
    assert source.read_text(encoding="utf-8") == "unchanged\n"
    assert after == before
