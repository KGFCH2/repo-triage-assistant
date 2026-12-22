"""Deterministic parsing of developer-provided issue descriptions."""

from __future__ import annotations

import os
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from repo_triage.domain.models import (
    IssueDescription,
    IssueUnderstanding,
    IssueWarning,
)

MAX_ISSUE_CHARACTERS = 1_000_000
MAX_ISSUE_TITLE_CHARACTERS = 10_000
MAX_ISSUE_LINES = 20_000
MAX_EXTRACTED_REFERENCES = 100
MAX_RELEVANT_KEYWORDS = 30

_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)(?:\[[ xX]\]\s*)?(.*)$")
_FILE_PATH = re.compile(r"(?<![\w])(?:[\w.@+-]+[\\/])*[\w.@+-]+\.[A-Za-z0-9]{1,12}(?![\w])")
_MODULE = re.compile(r"(?<![\w/])(?:[A-Za-z_]\w*\.)+[A-Za-z_]\w*")
_WORD = re.compile(r"[^\W_][\w-]{2,}", re.UNICODE)
_URL = re.compile(r"https?://\S+", re.IGNORECASE)
_CODE_SPAN = re.compile(r"`([^`\n]+)`")
# Match the root before any relative-file search. Keep ordinary internal
# separators (including those in names ending in "_") and HTTP URLs intact.
_ABSOLUTE_PATH = re.compile(
    r"(?<![\w./\\])(?P<emphasis>_{0,3})"
    r"(?<!http:)(?<!https:)(?:[a-z]:|file:)?[\\/]+"
    r"(?=[^\s\\/])[^\r\n]*?"
    r"(?:\.[a-z0-9]{1,12}(?=[*_~]{0,3}[.,;:!?]?(?:[\s)\]}>\"'\x60]|$))"
    r"|(?=[\r\n]|$|[)\]}>\"'\x60,;](?:\s|$)|[*~_]{1,3}(?:\s|$)))",
    re.IGNORECASE,
)
_FILE_EXTENSIONS = frozenset(
    {
        "c",
        "cfg",
        "cpp",
        "cs",
        "css",
        "go",
        "h",
        "hpp",
        "html",
        "ini",
        "java",
        "js",
        "json",
        "jsx",
        "lock",
        "md",
        "py",
        "pyi",
        "rb",
        "rs",
        "sh",
        "sql",
        "swift",
        "toml",
        "ts",
        "tsx",
        "txt",
        "xml",
        "yaml",
        "yml",
    }
)

_FIELD_ALIASES: dict[str, str] = {
    "actual": "actual_behavior",
    "actual behavior": "actual_behavior",
    "actual behaviour": "actual_behavior",
    "actual result": "actual_behavior",
    "current behavior": "actual_behavior",
    "current behaviour": "actual_behavior",
    "observed behavior": "actual_behavior",
    "problem": "problem_statement",
    "problem statement": "problem_statement",
    "description": "problem_statement",
    "issue": "problem_statement",
    "summary": "problem_statement",
    "acceptance criteria": "acceptance_criteria",
    "criteria": "acceptance_criteria",
    "definition of done": "acceptance_criteria",
    "desired behavior": "expected_behavior",
    "expected": "expected_behavior",
    "expected behavior": "expected_behavior",
    "expected behaviour": "expected_behavior",
    "expected result": "expected_behavior",
    "intended behavior": "expected_behavior",
    "intended behaviour": "expected_behavior",
    "how to reproduce": "reproduction_steps",
    "reproduction": "reproduction_steps",
    "reproduction steps": "reproduction_steps",
    "repro steps": "reproduction_steps",
    "steps to reproduce": "reproduction_steps",
}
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
        "when",
        "where",
        "which",
        "while",
        "with",
        "would",
    }
)


@dataclass(slots=True)
class _IssueSection:
    """One parsed, recognized section before conversion to public models."""

    line_number: int
    lines: list[str] = field(default_factory=list)

    @property
    def content(self) -> str:
        return "\n".join(self.lines).strip()


def understand_issue(issue: IssueDescription) -> IssueUnderstanding:
    """Extract explicit issue fields and deterministic candidates from local text.

    The original input is retained exactly in the result. Parsing only recognizes
    common Markdown headings, colon labels, and list syntax; it never reads a
    repository, executes content, or infers that candidate paths exist.
    """
    if not isinstance(issue, IssueDescription):
        raise TypeError("issue must be an IssueDescription")
    if not isinstance(issue.body, str) or (
        issue.title is not None and not isinstance(issue.title, str)
    ):
        raise TypeError("issue title and body must be strings")

    warnings: list[IssueWarning] = []
    title_is_oversized = issue.title is not None and len(issue.title) > MAX_ISSUE_TITLE_CHARACTERS
    if title_is_oversized:
        warnings.append(
            IssueWarning(
                "input_too_large",
                f"Issue title exceeds the {MAX_ISSUE_TITLE_CHARACTERS}-character extraction "
                "limit; it is preserved but excluded from keyword and reference extraction.",
            )
        )
    if len(issue.body) > MAX_ISSUE_CHARACTERS:
        return _empty_understanding(
            issue,
            (
                IssueWarning(
                    "input_too_large",
                    f"Issue body exceeds the {MAX_ISSUE_CHARACTERS}-character parsing limit; "
                    "no fields were extracted.",
                ),
            ),
        )

    normalized, sanitized = _sanitize_for_parsing(issue.body)
    if sanitized:
        warnings.append(
            IssueWarning(
                "sanitized_input",
                "Unsupported control characters were replaced for parsing; original text is "
                "preserved in the result.",
            )
        )
    lines = normalized.splitlines()
    if len(lines) > MAX_ISSUE_LINES:
        return _empty_understanding(
            issue,
            (
                *warnings,
                IssueWarning(
                    "input_too_large",
                    f"Issue body exceeds the {MAX_ISSUE_LINES}-line parsing limit; "
                    "no fields were extracted.",
                ),
            ),
        )

    sections, preamble, warnings = _parse_sections(lines, warnings)
    selected: dict[str, _IssueSection | None] = {}
    ambiguous_fields: set[str] = set()
    for field_name in (
        "problem_statement",
        "expected_behavior",
        "actual_behavior",
        "reproduction_steps",
        "acceptance_criteria",
    ):
        matches = sections.get(field_name, [])
        if len(matches) > 1:
            ambiguous_fields.add(field_name)
            warnings.append(
                IssueWarning(
                    "duplicate_section",
                    f"Found {len(matches)} sections for {field_name}; the field was left unset "
                    "because selecting one would be ambiguous.",
                    matches[1].line_number,
                )
            )
            selected[field_name] = None
        elif matches:
            selected[field_name] = matches[0]
        else:
            selected[field_name] = None

    problem_section = selected["problem_statement"]
    problem = redact_absolute_paths(problem_section.content) if problem_section else None
    if problem_section is None and preamble:
        problem = redact_absolute_paths("\n".join(preamble).strip())
        warnings.append(
            IssueWarning(
                "unlabeled_content",
                "Unlabelled introductory text was copied into problem_statement; no problem "
                "heading was present.",
            )
        )

    for field_name, section in selected.items():
        if section is None and field_name not in ambiguous_fields:
            warnings.append(
                IssueWarning(
                    "missing_section",
                    f"No unambiguous {field_name.replace('_', ' ')} section was found.",
                )
            )
        elif section is not None and not section.content:
            warnings.append(
                IssueWarning(
                    "malformed_section",
                    f"The {field_name.replace('_', ' ')} section is empty.",
                    section.line_number,
                )
            )

    expected = _section_text(selected["expected_behavior"])
    actual = _section_text(selected["actual_behavior"])
    reproduction_steps = _section_list(
        selected["reproduction_steps"], "reproduction_steps", warnings
    )
    acceptance_criteria = _section_list(
        selected["acceptance_criteria"], "acceptance_criteria", warnings
    )

    safe_title = "" if title_is_oversized else issue.title or ""
    safe_title, title_sanitized = _sanitize_for_parsing(safe_title)
    if title_sanitized:
        warnings.append(
            IssueWarning(
                "sanitized_input",
                "Unsupported control characters in the title were replaced for extraction; "
                "the original title is preserved.",
            )
        )
    reference_text = redact_absolute_paths(
        "\n".join(part for part in (safe_title, normalized) if part)
    )
    files, file_limit_hit = _affected_files(reference_text)
    modules, module_limit_hit = _affected_modules(reference_text, files)
    if file_limit_hit or module_limit_hit:
        warnings.append(
            IssueWarning(
                "extraction_limit",
                f"Potential file and module references are limited to "
                f"{MAX_EXTRACTED_REFERENCES} each.",
            )
        )

    keywords = _keywords(reference_text)
    return IssueUnderstanding(
        original=issue,
        problem_statement=problem,
        expected_behavior=expected,
        actual_behavior=actual,
        reproduction_steps=reproduction_steps,
        acceptance_criteria=acceptance_criteria,
        relevant_keywords=keywords,
        potentially_affected_files=files,
        potentially_affected_modules=modules,
        warnings=_ordered_warnings(warnings),
    )


def _parse_sections(
    lines: list[str], initial_warnings: list[IssueWarning]
) -> tuple[dict[str, list[_IssueSection]], list[str], list[IssueWarning]]:
    sections: dict[str, list[_IssueSection]] = {}
    preamble: list[str] = []
    warnings = list(initial_warnings)
    current: _IssueSection | None = None
    saw_heading = False
    fence: tuple[str, int] | None = None

    for number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if fence is not None:
            marker, width = fence
            if stripped.startswith(marker * width) and not stripped.lstrip(marker).strip():
                fence = None
            elif current is not None:
                current.lines.append(line)
            elif not saw_heading:
                preamble.append(line)
            continue
        if stripped.startswith("```") or stripped.startswith("~~~"):
            marker = stripped[0]
            fence = (marker, len(stripped) - len(stripped.lstrip(marker)))
            if current is not None:
                current.lines.append(line)
            elif not saw_heading:
                preamble.append(line)
            continue

        heading_match = _HEADING.match(line)
        if heading_match:
            saw_heading = True
            field_name = _canonical_field(heading_match.group(1))
            current = None
            if field_name is None:
                warnings.append(
                    IssueWarning(
                        "unrecognized_section",
                        "An unrecognized heading was not assigned to an issue field.",
                        number,
                    )
                )
            else:
                current = _IssueSection(number)
                sections.setdefault(field_name, []).append(current)
            continue

        label_field, inline_value = _label_field(line)
        if label_field is not None:
            saw_heading = True
            current = _IssueSection(number)
            if inline_value:
                current.lines.append(inline_value)
            sections.setdefault(label_field, []).append(current)
            continue

        if current is not None:
            current.lines.append(line)
        elif not saw_heading:
            preamble.append(line)
    return sections, preamble, warnings


def _canonical_field(value: str) -> str | None:
    normalized = re.sub(r"[`*_]", "", value).strip().rstrip(":").strip().casefold()
    return _FIELD_ALIASES.get(normalized)


def shareable_issue_warning(warning: IssueWarning) -> str:
    """Describe a warning without copying potentially private source text."""
    messages = {
        "duplicate_section": "Duplicate issue sections were left unset.",
        "extraction_limit": "Some issue references exceeded the extraction limit.",
        "input_too_large": "Issue input exceeded a parsing limit.",
        "malformed_section": "A malformed issue section could not be fully extracted.",
        "missing_section": "An expected issue section was missing.",
        "sanitized_input": "Unsupported issue characters were replaced for parsing.",
        "unrecognized_section": "An unrecognized issue heading was ignored.",
        "unlabeled_content": "Unlabelled introductory issue text was found.",
    }
    message = messages.get(warning.code, "An issue parsing limitation was reported.")
    if warning.code in {"duplicate_section", "missing_section", "malformed_section"}:
        normalized = warning.message.casefold().replace("_", " ")
        for field_name in (
            "problem statement",
            "expected behavior",
            "actual behavior",
            "reproduction steps",
            "acceptance criteria",
        ):
            if field_name in normalized:
                message += f" Field: {field_name}."
                break
    return f"{message} (line {warning.line_number})" if warning.line_number else message


def _label_field(line: str) -> tuple[str | None, str]:
    if ":" not in line:
        return None, ""
    label, value = line.split(":", maxsplit=1)
    field_name = _canonical_field(label)
    return field_name, value.strip()


def _section_text(section: _IssueSection | None) -> str | None:
    if section is None:
        return None
    content = section.content
    if not content:
        return None
    return redact_absolute_paths(content)


def _section_list(
    section: _IssueSection | None, field_name: str, warnings: list[IssueWarning]
) -> tuple[str, ...]:
    if section is None or not section.content:
        return ()
    items: list[str] = []
    for line in section.content.splitlines():
        if not line.strip():
            continue
        match = _LIST_ITEM.match(line)
        if match:
            item = match.group(1).strip()
            if not item:
                warnings.append(
                    IssueWarning(
                        "malformed_section",
                        f"The {field_name.replace('_', ' ')} section contains an empty list item.",
                        section.line_number,
                    )
                )
            else:
                items.append(item)
        elif items:
            items[-1] = f"{items[-1]} {line.strip()}"
        else:
            warnings.append(
                IssueWarning(
                    "malformed_section",
                    f"The {field_name.replace('_', ' ')} section must use bullet or numbered "
                    "list items; its text was not converted into a step or criterion.",
                    section.line_number,
                )
            )
            return ()
    if not items:
        warnings.append(
            IssueWarning(
                "malformed_section",
                f"The {field_name.replace('_', ' ')} section contains no usable list items.",
                section.line_number,
            )
        )
    return tuple(redact_absolute_paths(item) for item in items)


def redact_absolute_paths(text: str) -> str:
    """Redact through a filename or closing delimiter, conservatively to EOL otherwise."""
    return _ABSOLUTE_PATH.sub(r"\g<emphasis>[absolute path omitted]", text)


def _affected_files(text: str) -> tuple[tuple[str, ...], bool]:
    without_urls = _URL.sub("", redact_absolute_paths(text))
    candidates = {
        path
        for path in _FILE_PATH.findall(_CODE_SPAN.sub(" ", without_urls))
        if PurePosixPath(_normalize_reference_separators(path)).suffix.casefold().lstrip(".")
        in _FILE_EXTENSIONS
    }
    for code_span in _CODE_SPAN.findall(without_urls):
        candidate = _normalize_reference_separators(code_span.strip())
        suffix = PurePosixPath(candidate).suffix.casefold().lstrip(".")
        if "\n" not in candidate and ("/" in candidate or suffix in _FILE_EXTENSIONS):
            candidates.add(candidate)
    normalized = sorted(
        (_normalize_reference_separators(candidate).removeprefix("./") for candidate in candidates),
        key=lambda value: (value.casefold(), value),
    )
    return tuple(normalized[:MAX_EXTRACTED_REFERENCES]), len(normalized) > MAX_EXTRACTED_REFERENCES


def _normalize_reference_separators(path: str) -> str:
    """Treat backslashes as path separators only on Windows hosts."""
    return path.replace("\\", "/") if os.name == "nt" else path


def _affected_modules(text: str, files: tuple[str, ...]) -> tuple[tuple[str, ...], bool]:
    file_names = {PurePosixPath(path).name.casefold() for path in files}
    candidates = {
        candidate
        for candidate in _MODULE.findall(_URL.sub("", text))
        if candidate.casefold() not in file_names
        and candidate.rsplit(".", maxsplit=1)[-1].casefold() not in _FILE_EXTENSIONS
    }
    ordered = sorted(candidates, key=lambda value: (value.casefold(), value))
    return tuple(ordered[:MAX_EXTRACTED_REFERENCES]), len(ordered) > MAX_EXTRACTED_REFERENCES


def _keywords(text: str) -> tuple[str, ...]:
    counts = Counter(
        match.casefold()
        for match in _WORD.findall(_URL.sub("", text))
        if match.casefold() not in _STOP_WORDS
    )
    return tuple(
        word
        for word, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[
            :MAX_RELEVANT_KEYWORDS
        ]
    )


def _sanitize_for_parsing(text: str) -> tuple[str, bool]:
    sanitized = False
    characters: list[str] = []
    for character in text.replace("\r\n", "\n").replace("\r", "\n"):
        codepoint = ord(character)
        if (codepoint < 32 and character not in {"\n", "\t"}) or codepoint == 127:
            characters.append(" ")
            sanitized = True
        else:
            characters.append(character)
    return "".join(characters), sanitized


def _ordered_warnings(warnings: list[IssueWarning]) -> tuple[IssueWarning, ...]:
    return tuple(
        sorted(
            warnings,
            key=lambda warning: (
                warning.line_number if warning.line_number is not None else MAX_ISSUE_LINES + 1,
                warning.code,
                warning.message,
            ),
        )
    )


def _empty_understanding(
    issue: IssueDescription, warnings: tuple[IssueWarning, ...]
) -> IssueUnderstanding:
    return IssueUnderstanding(
        original=issue,
        problem_statement=None,
        expected_behavior=None,
        actual_behavior=None,
        reproduction_steps=(),
        acceptance_criteria=(),
        relevant_keywords=(),
        potentially_affected_files=(),
        potentially_affected_modules=(),
        warnings=warnings,
    )
