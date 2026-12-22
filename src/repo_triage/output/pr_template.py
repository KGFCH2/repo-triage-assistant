"""Render a pull request draft as Markdown or versioned JSON."""

from __future__ import annotations

import html
import json
import re
import unicodedata
from dataclasses import asdict

from repo_triage.analysis.pr_draft import DraftFinding, PullRequestDraft

MAX_RENDER_BYTES = 10 * 1024 * 1024
_MARKDOWN_PUNCTUATION = re.compile(r"([\\`*_{}\[\]()#+\-.!|~:])")


def render_pr_draft_markdown(draft: PullRequestDraft) -> str:
    """Render untrusted draft content as escaped Markdown."""
    lines = ["# " + _escape(draft.title), "", "## Summary", ""]
    lines.extend(_paragraph(draft.issue_summary or "Issue summary not provided."))
    lines.extend(["", "## Problem statement", ""])
    lines.extend(
        _paragraph(draft.problem_statement or "No unambiguous problem statement provided.")
    )
    if draft.expected_behavior:
        lines.extend(["", "## Expected behavior", ""])
        lines.extend(_paragraph(draft.expected_behavior))
    lines.extend(["", "## Acceptance criteria", ""])
    lines.extend(
        ["- [ ] " + _inline(item) for item in draft.acceptance_criteria]
        or ["No unambiguous acceptance criteria provided."]
    )
    lines.extend(
        [
            "",
            "## Changes",
            "",
            f"{len(draft.files)} file(s), +{draft.additions}/-{draft.deletions} text lines.",
            "",
        ]
    )
    for file in draft.files:
        paths = " → ".join(_inline(path) for path in (file.old_path, file.new_path) if path)
        if file.old_path == file.new_path and file.new_path:
            paths = _inline(file.new_path)
        details = "binary" if file.is_binary else f"+{file.additions}/-{file.deletions}"
        if file.is_untracked:
            details += ", untracked"
        lines.append(f"- {file.change_type}: {paths or 'path omitted'} ({details})")
    lines.extend(["", "## Review findings", ""])
    review = [finding for finding in draft.findings if finding.source == "review"]
    alignment = [finding for finding in draft.findings if finding.source == "issue_alignment"]
    lines.extend(_finding_lines(review) or ["No review findings were supplied or generated."])
    lines.extend(["", "## Issue alignment", ""])
    lines.extend(_finding_lines(alignment) or ["No issue alignment findings available."])
    lines.extend(["", "## Testing and validation", "", "### Recommended checks", ""])
    lines.extend("- [ ] " + _inline(item) for item in draft.recommendations)
    lines.extend(["", "### User-reported results (unverified)", ""])
    lines.extend(
        [f"- {_inline(item.command)} — {_inline(item.outcome)}" for item in draft.user_reported]
        or ["No user-reported results supplied."]
    )
    lines.extend(
        [
            "",
            "### Independently verified results",
            "",
            "No independently verified results available.",
        ]
    )
    if draft.warnings:
        lines.extend(["", "## Warnings", ""])
        lines.extend("- " + _inline(warning) for warning in draft.warnings)
    return _bounded("\n".join(lines) + "\n")


def render_pr_draft_json(draft: PullRequestDraft) -> str:
    """Serialize only explicit draft fields in a stable, versioned envelope."""
    payload = {
        "schema_version": 1,
        "repository": {"name": draft.repository_name},
        "summary": {
            "changed_files": len(draft.files),
            "additions": draft.additions,
            "deletions": draft.deletions,
        },
        "findings": [asdict(item) for item in draft.findings],
        "pr_draft": {
            "title": draft.title,
            "title_source": draft.title_source,
            "issue_summary": draft.issue_summary,
            "problem_statement": draft.problem_statement,
            "expected_behavior": draft.expected_behavior,
            "acceptance_criteria": draft.acceptance_criteria,
            "files": [asdict(item) for item in draft.files],
            "validation": {
                "recommended": [
                    {"check": item, "status": "unchecked"} for item in draft.recommendations
                ],
                "user_reported": [asdict(item) for item in draft.user_reported],
                "independently_verified": [],
            },
        },
        "provenance": {"independent_verification": "unavailable"},
        "warnings": draft.warnings,
    }
    return _bounded(json.dumps(payload, ensure_ascii=True, sort_keys=True, indent=2) + "\n")


def _visible(value: str, *, multiline: bool = False) -> str:
    return "".join(
        char
        if (char == "\n" and multiline) or unicodedata.category(char) not in {"Cc", "Cf", "Cs"}
        else f"\\u{ord(char):04x}"
        for char in value
    )


def _escape(value: str) -> str:
    return html.escape(_MARKDOWN_PUNCTUATION.sub(r"\\\1", value), quote=False)


def _inline(value: str) -> str:
    return _escape(_visible(value))


def _paragraph(value: str) -> list[str]:
    return ["> " + _escape(line) for line in _visible(value, multiline=True).split("\n")]


def _finding_lines(findings: list[DraftFinding]) -> list[str]:
    result = []
    for item in findings:
        location = _inline(item.file_path) if item.file_path else ""
        if location and item.line_number is not None:
            location += f":{item.line_number}"
        requirement = f" — {_inline(item.requirement)}" if item.requirement else ""
        line = f"- [{item.severity}] {_inline(item.id)}: {_inline(item.message)}"
        result.append(f"{line} {location}{requirement}".rstrip())
        result.append(f"  {_inline(item.explanation)}")
    return result


def _bounded(value: str) -> str:
    if len(value.encode("utf-8", errors="surrogatepass")) > MAX_RENDER_BYTES:
        raise ValueError("Rendered PR draft exceeds the 10 MiB output limit.")
    return value
