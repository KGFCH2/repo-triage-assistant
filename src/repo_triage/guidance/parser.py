"""Parse Markdown instructions and inert, structured configuration metadata."""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import TypeAlias

from repo_triage.guidance.models import (
    GuidanceSection,
    GuidanceWarning,
    GuidelineDocument,
    JSONValue,
    ParsedGuidelineDocument,
)

_ATX_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+|$)(.*?)\s*$")
_SETEXT_HEADING = re.compile(r"^ {0,3}(=+|-+)\s*$")
_FENCE_START = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_TOML_TABLE = re.compile(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$")
_JSON_KEY = re.compile(r'^\s*"([^"]+)"\s*:', re.MULTILINE)
_PROJECT_METADATA_KEYS = (
    "name",
    "version",
    "description",
    "requires-python",
    "readme",
    "license",
    "authors",
    "urls",
)
_PYPROJECT_TOOL_TABLES = (
    "ruff",
    "pytest.ini_options",
    "black",
    "mypy",
    "isort",
)
_PACKAGE_METADATA_KEYS = (
    "name",
    "version",
    "description",
    "private",
    "engines",
    "packageManager",
    "scripts",
)

JSONScalar: TypeAlias = str | int | float | bool | None


@dataclass(frozen=True, slots=True)
class _MarkdownHeading:
    start_index: int
    content_start_index: int
    level: int
    title: str


def parse_guideline_document(document: GuidelineDocument) -> ParsedGuidelineDocument:
    """Parse one discovered document without executing its contents."""
    try:
        return _parse_guideline_document(document)
    except RecursionError:
        warning = GuidanceWarning(
            document.relative_path,
            "Configuration nesting is too deep to parse safely; content was skipped.",
        )
        return ParsedGuidelineDocument(
            document.relative_path,
            document.file_format,
            (),
            {},
            (warning,),
        )


def _parse_guideline_document(document: GuidelineDocument) -> ParsedGuidelineDocument:
    if document.file_format == "markdown":
        sections = _parse_markdown(document)
        return ParsedGuidelineDocument(
            document.relative_path,
            document.file_format,
            sections,
            {},
            (),
        )
    if document.file_format == "toml":
        return _parse_toml(document)
    if document.file_format == "json":
        return _parse_package_json(document)
    if document.file_format == "eslint-json":
        return _parse_eslint_json(document)
    if document.file_format in {"eslint-yaml", "eslint-javascript"}:
        extension = "YAML" if document.file_format == "eslint-yaml" else "JavaScript/TypeScript"
        warning = GuidanceWarning(
            document.relative_path,
            f"{extension} ESLint configuration was inventoried but not interpreted or executed.",
        )
        return ParsedGuidelineDocument(
            document.relative_path,
            document.file_format,
            (),
            {"inspection": "inventoried-not-interpreted"},
            (warning,),
        )

    warning = GuidanceWarning(
        document.relative_path,
        f"Unsupported guideline format {document.file_format!r}; no content was interpreted.",
    )
    return ParsedGuidelineDocument(
        document.relative_path,
        document.file_format,
        (),
        {},
        (warning,),
    )


def _parse_markdown(document: GuidelineDocument) -> tuple[GuidanceSection, ...]:
    lines = document.content.splitlines()
    headings = _find_markdown_headings(lines)
    if not headings:
        if not document.content.strip():
            return ()
        return (
            GuidanceSection(
                source_path=document.relative_path,
                heading=None,
                heading_hierarchy=(),
                content=document.content,
                start_line=1,
                end_line=len(lines),
                file_format=document.file_format,
                kind="instruction",
            ),
        )

    sections: list[GuidanceSection] = []
    first_heading = headings[0]
    if first_heading.start_index > 0:
        preamble_lines = lines[: first_heading.start_index]
        if any(line.strip() for line in preamble_lines):
            sections.append(
                GuidanceSection(
                    source_path=document.relative_path,
                    heading=None,
                    heading_hierarchy=(),
                    content="\n".join(preamble_lines),
                    start_line=1,
                    end_line=first_heading.start_index,
                    file_format=document.file_format,
                    kind="instruction",
                )
            )

    heading_paths: list[tuple[str, ...]] = []
    end_indices = [len(lines)] * len(headings)
    stack: list[tuple[int, int, str]] = []
    for heading_index, heading in enumerate(headings):
        while stack and stack[-1][0] >= heading.level:
            _, previous_index, _ = stack.pop()
            end_indices[previous_index] = heading.start_index
        heading_path = tuple(title for _, _, title in stack) + (heading.title,)
        heading_paths.append(heading_path)
        stack.append((heading.level, heading_index, heading.title))

    for index, heading in enumerate(headings):
        end_exclusive = end_indices[index]
        end_line = max(heading.start_index + 1, end_exclusive)
        sections.append(
            GuidanceSection(
                source_path=document.relative_path,
                heading=heading.title,
                heading_hierarchy=heading_paths[index],
                content="\n".join(lines[heading.content_start_index : end_exclusive]),
                start_line=heading.start_index + 1,
                end_line=end_line,
                file_format=document.file_format,
                kind="instruction",
            )
        )
    return tuple(sections)


def _find_markdown_headings(lines: list[str]) -> list[_MarkdownHeading]:
    headings: list[_MarkdownHeading] = []
    fenced_character: str | None = None
    fenced_length = 0
    heading_start_indices: set[int] = set()

    for index, line in enumerate(lines):
        fence_match = _FENCE_START.match(line)
        if fenced_character is not None:
            if fence_match:
                marker = fence_match.group(1)
                if marker[0] == fenced_character and len(marker) >= fenced_length:
                    fenced_character = None
                    fenced_length = 0
            continue
        if fence_match:
            marker = fence_match.group(1)
            fenced_character = marker[0]
            fenced_length = len(marker)
            continue

        atx_match = _ATX_HEADING.match(line)
        if atx_match:
            title = atx_match.group(2).strip()
            title = re.sub(r"[ \t]+#+[ \t]*$", "", title).strip()
            headings.append(_MarkdownHeading(index, index + 1, len(atx_match.group(1)), title))
            heading_start_indices.add(index)
            continue

        setext_match = _SETEXT_HEADING.match(line)
        if (
            setext_match
            and index > 0
            and index - 1 not in heading_start_indices
            and lines[index - 1].strip()
        ):
            title = lines[index - 1].strip()
            headings.append(
                _MarkdownHeading(
                    index - 1,
                    index + 1,
                    1 if setext_match.group(1).startswith("=") else 2,
                    title,
                )
            )
            heading_start_indices.add(index - 1)

    return sorted(headings, key=lambda heading: heading.start_index)


def _parse_toml(document: GuidelineDocument) -> ParsedGuidelineDocument:
    warnings: list[GuidanceWarning] = []
    try:
        raw_config = tomllib.loads(document.content)
    except tomllib.TOMLDecodeError as error:
        warning = GuidanceWarning(document.relative_path, f"Invalid TOML configuration: {error}")
        return ParsedGuidelineDocument(
            document.relative_path, document.file_format, (), {}, (warning,)
        )

    metadata: dict[str, JSONValue] = {}
    sections: list[GuidanceSection] = []
    line_count = len(document.content.splitlines())

    if document.relative_path.casefold() == "pyproject.toml":
        project = raw_config.get("project")
        if isinstance(project, dict):
            selected_project = _select_keys(project, _PROJECT_METADATA_KEYS)
            metadata["project"] = selected_project
            if selected_project:
                start_line, end_line = _toml_table_span(document.content, "project")
                sections.append(
                    _config_section(
                        document,
                        "Python project metadata",
                        selected_project,
                        start_line,
                        end_line,
                        ("project",),
                    )
                )

        tool_config = raw_config.get("tool")
        selected_tools: dict[str, JSONValue] = {}
        if isinstance(tool_config, dict):
            for tool_path in _PYPROJECT_TOOL_TABLES:
                value = _mapping_path(tool_config, tool_path.split("."))
                if value is None:
                    continue
                normalized = _to_json_value(value)
                selected_tools[tool_path] = normalized
                table_path = f"tool.{tool_path}"
                start_line, end_line = _toml_table_span(document.content, table_path)
                sections.append(
                    _config_section(
                        document,
                        table_path,
                        normalized,
                        start_line,
                        end_line,
                        tuple(table_path.split(".")),
                    )
                )
        if selected_tools:
            metadata["tools"] = selected_tools
    else:
        normalized_config = _to_json_value(raw_config)
        metadata["configuration"] = normalized_config
        sections.append(
            _config_section(
                document,
                "Ruff configuration"
                if Path(document.relative_path).name.casefold() in {"ruff.toml", ".ruff.toml"}
                else "TOML configuration",
                normalized_config,
                1,
                line_count,
                (),
            )
        )

    return ParsedGuidelineDocument(
        document.relative_path,
        document.file_format,
        tuple(sections),
        metadata,
        tuple(warnings),
    )


def _parse_package_json(document: GuidelineDocument) -> ParsedGuidelineDocument:
    try:
        raw_config = json.loads(document.content)
    except json.JSONDecodeError as error:
        warning = GuidanceWarning(document.relative_path, f"Invalid JSON configuration: {error}")
        return ParsedGuidelineDocument(
            document.relative_path, document.file_format, (), {}, (warning,)
        )
    if not isinstance(raw_config, dict):
        warning = GuidanceWarning(
            document.relative_path, "package.json must contain a JSON object."
        )
        return ParsedGuidelineDocument(
            document.relative_path, document.file_format, (), {}, (warning,)
        )

    metadata: dict[str, JSONValue] = {"package": _select_keys(raw_config, _PACKAGE_METADATA_KEYS)}
    sections: list[GuidanceSection] = []
    eslint_config = raw_config.get("eslintConfig")
    if isinstance(eslint_config, dict):
        normalized_eslint = _to_json_value(eslint_config)
        metadata["eslint"] = normalized_eslint
        rules = eslint_config.get("rules")
        if isinstance(rules, dict):
            sections.append(
                _config_section(
                    document,
                    "ESLint rules in package.json",
                    _to_json_value(rules),
                    _json_key_line(document.content, "eslintConfig"),
                    len(document.content.splitlines()),
                    ("eslintConfig", "rules"),
                )
            )
    prettier = raw_config.get("prettier")
    if isinstance(prettier, dict):
        normalized_prettier = _to_json_value(prettier)
        metadata["prettier"] = normalized_prettier
        sections.append(
            _config_section(
                document,
                "Prettier configuration in package.json",
                normalized_prettier,
                _json_key_line(document.content, "prettier"),
                len(document.content.splitlines()),
                ("prettier",),
            )
        )
    return ParsedGuidelineDocument(
        document.relative_path,
        document.file_format,
        tuple(sections),
        metadata,
        (),
    )


def _parse_eslint_json(document: GuidelineDocument) -> ParsedGuidelineDocument:
    try:
        raw_config = json.loads(document.content)
    except json.JSONDecodeError as error:
        warning = GuidanceWarning(
            document.relative_path,
            f"ESLint configuration was not valid JSON and was not interpreted: {error}",
        )
        return ParsedGuidelineDocument(
            document.relative_path, document.file_format, (), {}, (warning,)
        )
    if not isinstance(raw_config, dict):
        warning = GuidanceWarning(
            document.relative_path, "ESLint JSON configuration must be an object."
        )
        return ParsedGuidelineDocument(
            document.relative_path, document.file_format, (), {}, (warning,)
        )

    selected = _select_keys(
        raw_config, ("root", "extends", "plugins", "parser", "env", "rules", "overrides")
    )
    sections: tuple[GuidanceSection, ...] = ()
    rules = raw_config.get("rules")
    if isinstance(rules, dict):
        sections = (
            _config_section(
                document,
                "ESLint rules",
                _to_json_value(rules),
                _json_key_line(document.content, "rules"),
                len(document.content.splitlines()),
                ("rules",),
            ),
        )
    return ParsedGuidelineDocument(
        document.relative_path,
        document.file_format,
        sections,
        {"eslint": selected},
        (),
    )


def _config_section(
    document: GuidelineDocument,
    heading: str,
    value: JSONValue,
    start_line: int,
    end_line: int,
    heading_hierarchy: tuple[str, ...],
) -> GuidanceSection:
    return GuidanceSection(
        source_path=document.relative_path,
        heading=heading,
        heading_hierarchy=heading_hierarchy,
        content=json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2),
        start_line=max(1, start_line),
        end_line=max(max(1, start_line), end_line),
        file_format=document.file_format,
        kind="configuration",
    )


def _select_keys(mapping: dict[str, object], keys: tuple[str, ...]) -> dict[str, JSONValue]:
    return {key: _to_json_value(mapping[key]) for key in keys if key in mapping}


def _mapping_path(mapping: dict[str, object], path: list[str]) -> object | None:
    value: object = mapping
    for component in path:
        if not isinstance(value, dict):
            return None
        value = value.get(component)
        if value is None:
            return None
    return value


def _to_json_value(value: object) -> JSONValue:
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, list):
        return [_to_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _to_json_value(item) for key, item in value.items()}
    return str(value)


def _toml_table_span(content: str, table_path: str) -> tuple[int, int]:
    lines = content.splitlines()
    target = table_path.casefold()
    headers: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        match = _TOML_TABLE.match(line)
        if match:
            headers.append((index, match.group(1).strip().casefold()))
    for header_index, header_path in headers:
        if header_path != target:
            continue
        for next_index, next_path in headers:
            if next_index <= header_index:
                continue
            if next_path.startswith(f"{target}."):
                continue
            return header_index + 1, next_index
        return header_index + 1, max(header_index + 1, len(lines))
    return 1, max(1, len(lines))


def _json_key_line(content: str, key: str) -> int:
    for line_number, line in enumerate(content.splitlines(), start=1):
        match = _JSON_KEY.match(line)
        if match and match.group(1) == key:
            return line_number
    return 1
