"""Adversarial rendering and privacy checks for PR drafts."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from repo_triage.analysis.issue import understand_issue
from repo_triage.analysis.issue_diff import match_issue_to_diff
from repo_triage.analysis.pr_draft import ReportedValidation, generate_pr_draft
from repo_triage.domain.models import (
    ChangedFile,
    DiffHunk,
    DiffLine,
    DiffResult,
    DiffWarning,
    IssueDescription,
    IssueWarning,
)
from repo_triage.output import render_pr_draft_json, render_pr_draft_markdown
from repo_triage.review.engine import analyze_diff


def test_untrusted_markdown_is_escaped_and_source_is_not_exported() -> None:
    path = "src/a [x] `z`<script>\u001b.py"
    hunk = DiffHunk(0, 0, 1, 1, (DiffLine("added", "SECRET_SOURCE", None, 1),))
    diff = DiffResult(
        Path("/private/repo"), (ChangedFile(None, path, "added", (hunk,)),), False, None, 0
    )
    issue = understand_issue(
        IssueDescription(
            title="# <script>alert(1)</script> [click](javascript:alert) `code` café",
            body=(
                "## Problem statement\n/private/repo is broken.\n"
                "## Acceptance criteria\n- Escape <img src=x> and [link](https://evil.test).\n"
                "## Private notes\nSECRET_BODY\n"
            ),
        )
    )
    draft = generate_pr_draft(
        diff, issue=issue, reported_validation=(ReportedValidation("pytest\n## forged", "passed"),)
    )
    markdown = render_pr_draft_markdown(draft)
    payload = render_pr_draft_json(draft)
    decoded = json.loads(payload)
    assert "<script>" not in markdown
    assert "<img" not in markdown
    assert "](javascript:" not in markdown
    assert "\x1b" not in markdown
    assert "\\u001b" in markdown
    assert "SECRET_SOURCE" not in markdown + payload
    assert "SECRET_BODY" not in markdown + payload
    assert "/private/repo" not in markdown + payload
    assert decoded["schema_version"] == 1
    assert decoded["pr_draft"]["validation"]["independently_verified"] == []
    assert decoded["pr_draft"]["validation"]["user_reported"][0]["outcome"] == "passed"
    assert all(
        item["status"] == "unchecked" for item in decoded["pr_draft"]["validation"]["recommended"]
    )
    assert payload == render_pr_draft_json(draft)
    assert markdown == render_pr_draft_markdown(draft)


def test_unicode_surrogates_and_control_characters_are_safe() -> None:
    path = "src/café-\udcff-\u202e.py"
    diff = DiffResult(Path("/repo"), (ChangedFile(path, path, "modified", ()),), False, None, 0)
    draft = generate_pr_draft(diff)
    markdown = render_pr_draft_markdown(draft)
    markdown.encode("utf-8")
    assert "\\udcff" in markdown
    assert "\\u202e" in markdown
    assert json.loads(render_pr_draft_json(draft))["pr_draft"]["files"][0]["new_path"] == path


def test_render_limit_is_enforced(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("repo_triage.output.pr_template.MAX_RENDER_BYTES", 10)
    draft = generate_pr_draft(DiffResult(Path("."), (), False, None, 0))
    with pytest.raises(ValueError, match="output limit"):
        render_pr_draft_markdown(draft)
    with pytest.raises(ValueError, match="output limit"):
        render_pr_draft_json(draft)


def test_private_diagnostics_and_rejected_paths_never_reach_shareable_output() -> None:
    secret = "PRIVATE_CREDENTIAL_LIKE_HEADING"
    absolute = r"C:\Users\private\secret.txt"
    issue = understand_issue(IssueDescription(body=f"# {secret}\n## Notes\n`{absolute}`"))
    issue = replace(issue, warnings=(*issue.warnings, IssueWarning("missing_section", secret)))
    diff = DiffResult(Path("/repo"), (), False, None, 0, (DiffWarning(absolute, secret),))
    report = replace(analyze_diff(diff), warnings=(secret,))
    alignment = match_issue_to_diff(issue, diff)
    draft = generate_pr_draft(diff, issue=issue, review_report=report)
    output = render_pr_draft_json(draft) + render_pr_draft_markdown(draft)
    assert secret not in output
    assert "secret.txt" not in output
    assert secret not in repr(alignment.warnings)
    assert "secret.txt" not in repr(alignment.warnings)
    assert any("unrecognized" in warning for warning in draft.warnings)


@pytest.mark.parametrize(
    "path",
    [
        "/home/private/secret.py",
        "*/home/private/secret.py*",
        "_/home/private/secret.py_",
        "///home/private/secret.py",
        "Location:///home/private/secret.py",
        "(/home/private folder/secret.py)",
        r"C:\Users\private\secret.py",
        r"~~C:\Users\private\secret.py~~",
        r"\server\share\secret.py",
        r"~~\server\share\secret.py~~",
        r"\\server\share\secret.py",
        r"~~\\server\share\secret.py~~",
        r"**C:/Users/private/secret.py**",
        "\x60/home/private/secret.py\x60",
    ],
)
def test_absolute_paths_are_redacted_from_all_issue_fields(path: str) -> None:
    issue = understand_issue(
        IssueDescription(
            title=f"Fix {path}",
            body=(
                f"# {path}\n## Problem statement\nRead {path} now. Update src/main.py.\n"
                f"## Actual behavior\nSee {path}\n## Steps to reproduce\n- Open {path}\n"
                f"## Expected behavior\nCheck {path}\n"
                f"## Acceptance criteria\n- Inspect {path}, then run tests/test_issue.py\n"
                f"## Notes\n{path}\n`src/cache.py`\n"
            ),
        )
    )
    diff = DiffResult(Path("/repo"), (), False, None, 0)
    draft = generate_pr_draft(diff, issue=issue)
    assert issue.potentially_affected_files == (
        "src/cache.py",
        "src/main.py",
        "tests/test_issue.py",
    )
    assert "now. Update src/main.py." in (issue.problem_statement or "")
    assert "then run tests/test_issue.py" in issue.acceptance_criteria[0]
    extracted = replace(issue, original=IssueDescription(body=""))
    combined = repr((extracted, match_issue_to_diff(issue, diff), draft)).casefold()
    for component in ("secret", "private", "server", "share/", "users/", "home/"):
        assert component not in combined
    for output in (render_pr_draft_json(draft), render_pr_draft_markdown(draft)):
        assert "secret.py" not in output
        assert "private" not in output
        assert "server" not in output
        assert "src" in output and "cache" in output
    assert issue.original.body.endswith("`src/cache.py`\n")
    assert "src/cache.py" in issue.potentially_affected_files
    assert not any("secret.py" in path for path in issue.potentially_affected_files)


def test_colon_delimited_absolute_path_is_redacted_without_damaging_relative_paths() -> None:
    issue = understand_issue(
        IssueDescription(
            body="## Problem statement\nLocation:/home/private/secret.py\n"
            "## Acceptance criteria\n- Update src/cache.py\n"
        )
    )
    draft = generate_pr_draft(DiffResult(Path("/repo"), (), False, None, 0), issue=issue)
    for output in (render_pr_draft_json(draft), render_pr_draft_markdown(draft)):
        assert "secret.py" not in output
        assert "cache" in output
    assert issue.potentially_affected_files == ("src/cache.py",)
