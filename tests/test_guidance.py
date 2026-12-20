"""Tests for local guideline discovery and parsing."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from repo_triage.guidance.discovery import discover_guidelines
from repo_triage.guidance.indexer import build_guideline_snapshot
from repo_triage.guidance.models import GuidelineDocument
from repo_triage.guidance.parser import parse_guideline_document


def _init_repository(path: Path) -> Path:
    path.mkdir(parents=True)
    subprocess.run(
        ["git", "init", "--quiet", str(path)],
        check=True,
        capture_output=True,
        shell=False,
        timeout=10,
    )
    return path


def _document(file_format: str, content: str, path: str = "AGENTS.md") -> GuidelineDocument:
    return GuidelineDocument(
        relative_path=path,
        file_format=file_format,
        size_bytes=len(content.encode("utf-8")),
        content=content,
    )


def test_discovers_supported_root_guidelines_and_configurations(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    (repository / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
    (repository / "CONTRIBUTING.md").write_text("# Contributing\n", encoding="utf-8")
    (repository / "README.md").write_text("# Readme\n", encoding="utf-8")
    (repository / ".github").mkdir()
    (repository / ".github" / "PULL_REQUEST_TEMPLATE.md").write_text(
        "## Summary\n", encoding="utf-8"
    )
    for file_name, content in (
        ("pyproject.toml", "[project]\nname = 'sample'\n"),
        ("package.json", '{"name":"sample"}\n'),
        ("ruff.toml", "line-length = 88\n"),
        (".ruff.toml", "line-length = 99\n"),
        (".eslintrc.json", '{"rules":{"semi":["error","always"]}}\n'),
        ("eslint.config.mjs", "export default [];\n"),
        (".eslintrc.yaml", "rules:\n  semi: error\n"),
    ):
        (repository / file_name).write_text(content, encoding="utf-8")

    result = discover_guidelines(repository)

    actual = {document.relative_path for document in result.documents}
    assert actual == {
        "AGENTS.md",
        "CONTRIBUTING.md",
        "README.md",
        ".github/PULL_REQUEST_TEMPLATE.md",
        "pyproject.toml",
        "package.json",
        "ruff.toml",
        ".ruff.toml",
        ".eslintrc.json",
        "eslint.config.mjs",
        ".eslintrc.yaml",
    }
    assert all(document.file_format for document in result.documents)


def test_discovers_nested_agents_and_skips_generated_directories(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    (repository / "AGENTS.md").write_text("root", encoding="utf-8")
    (repository / "src" / "feature").mkdir(parents=True)
    (repository / "src" / "feature" / "AGENTS.md").write_text("nested", encoding="utf-8")
    for directory in (".git", ".venv", "node_modules", "build", ".ruff_cache"):
        ignored = repository / directory
        ignored.mkdir(parents=True, exist_ok=True)
        (ignored / "AGENTS.md").write_text("ignored", encoding="utf-8")

    result = discover_guidelines(repository)

    assert {document.relative_path for document in result.documents} == {
        "AGENTS.md",
        "src/feature/AGENTS.md",
    }


def test_missing_guidelines_returns_empty_result(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "empty")

    result = discover_guidelines(repository)

    assert result.documents == ()
    assert result.warnings == ()


def test_agents_file_is_discovered_once(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    (repository / "AGENTS.md").write_text("# Instructions\n", encoding="utf-8")

    result = discover_guidelines(repository)

    assert [document.relative_path for document in result.documents] == ["AGENTS.md"]


def test_symlink_escape_is_skipped(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    external_file = tmp_path / "outside" / "AGENTS.md"
    external_file.parent.mkdir()
    external_file.write_text("outside instructions", encoding="utf-8")
    link = repository / "AGENTS.md"
    try:
        link.symlink_to(external_file)
    except OSError as error:
        pytest.skip(f"File symlinks are unavailable in this environment: {error}")

    result = discover_guidelines(repository)

    assert result.documents == ()
    assert any("outside the repository" in warning.message for warning in result.warnings)


def test_external_symlink_directory_is_not_traversed(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    external_directory = tmp_path / "outside"
    external_directory.mkdir()
    (external_directory / "AGENTS.md").write_text("outside", encoding="utf-8")
    link = repository / "linked"
    try:
        link.symlink_to(external_directory, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"Directory symlinks are unavailable in this environment: {error}")

    result = discover_guidelines(repository)

    assert result.documents == ()
    assert any("not traversed" in warning.message for warning in result.warnings)


def test_mocked_external_file_symlink_is_skipped_on_all_platforms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = _init_repository(tmp_path / "repository")
    external_file = tmp_path / "outside" / "AGENTS.md"
    external_file.parent.mkdir()
    external_file.write_text("must not be read", encoding="utf-8")
    candidate = repository / "AGENTS.md"
    candidate.write_text("placeholder", encoding="utf-8")
    original_resolve = Path.resolve

    def resolve_with_external_target(path: Path, *, strict: bool = False) -> Path:
        if path == candidate:
            return external_file
        return original_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_with_external_target)

    result = discover_guidelines(repository)

    assert result.documents == ()
    assert any("outside the repository" in warning.message for warning in result.warnings)


def test_mocked_external_directory_symlink_is_not_traversed_on_all_platforms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = _init_repository(tmp_path / "repository")
    external_directory = tmp_path / "outside"
    external_directory.mkdir()
    (external_directory / "AGENTS.md").write_text("must not be read", encoding="utf-8")
    linked_directory = repository / "linked"
    linked_directory.mkdir()
    (linked_directory / "AGENTS.md").write_text("placeholder", encoding="utf-8")
    original_is_symlink = Path.is_symlink
    original_resolve = Path.resolve

    def is_symlink_with_external_directory(path: Path) -> bool:
        return path == linked_directory or original_is_symlink(path)

    def resolve_with_external_target(path: Path, *, strict: bool = False) -> Path:
        if path == linked_directory:
            return external_directory
        return original_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "is_symlink", is_symlink_with_external_directory)
    monkeypatch.setattr(Path, "resolve", resolve_with_external_target)

    result = discover_guidelines(repository)

    assert result.documents == ()
    assert any("not traversed" in warning.message for warning in result.warnings)


def test_duplicate_resolved_targets_are_only_read_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = _init_repository(tmp_path / "repository")
    primary = repository / "AGENTS.md"
    duplicate = repository / "CONTRIBUTING.md"
    primary.write_text("instructions", encoding="utf-8")
    duplicate.write_text("duplicate", encoding="utf-8")
    original_resolve = Path.resolve

    def resolve_to_primary(path: Path, *, strict: bool = False) -> Path:
        if path == duplicate:
            return primary
        return original_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_to_primary)

    result = discover_guidelines(repository)

    assert [document.relative_path for document in result.documents] == ["AGENTS.md"]
    assert any("Duplicate file target" in warning.message for warning in result.warnings)


def test_file_count_limit_is_enforced(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    for name in ("AGENTS.md", "CONTRIBUTING.md", "README.md"):
        (repository / name).write_text(name, encoding="utf-8")

    result = discover_guidelines(repository, max_files=2)

    assert len(result.documents) == 2
    assert any("file-count limit (2)" in warning.message for warning in result.warnings)


def test_limits_accept_exact_file_count_and_size_boundaries(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    (repository / "AGENTS.md").write_text("1234", encoding="utf-8")
    (repository / "README.md").write_text("readme", encoding="utf-8")

    result = discover_guidelines(repository, max_files=2, max_file_size_bytes=6)

    assert [document.relative_path for document in result.documents] == ["AGENTS.md", "README.md"]
    assert result.warnings == ()


def test_discovery_order_is_stable(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    (repository / "README.md").write_text("readme", encoding="utf-8")
    (repository / "AGENTS.md").write_text("root", encoding="utf-8")
    (repository / "src" / "feature").mkdir(parents=True)
    (repository / "src" / "feature" / "AGENTS.md").write_text("nested", encoding="utf-8")

    first = discover_guidelines(repository)
    second = discover_guidelines(repository)

    first_paths = [document.relative_path for document in first.documents]
    assert first_paths == ["AGENTS.md", "README.md", "src/feature/AGENTS.md"]
    assert [document.relative_path for document in second.documents] == first_paths


def test_individual_file_size_limit_is_enforced(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    (repository / "AGENTS.md").write_text("12345", encoding="utf-8")

    result = discover_guidelines(repository, max_file_size_bytes=4)

    assert result.documents == ()
    assert any("4-byte size limit" in warning.message for warning in result.warnings)


def test_invalid_utf8_is_skipped_with_warning(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    (repository / "AGENTS.md").write_bytes(b"valid prefix\n\xff")

    result = discover_guidelines(repository)

    assert result.documents == ()
    assert any("not valid UTF-8" in warning.message for warning in result.warnings)


def test_unreadable_file_is_skipped_with_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = _init_repository(tmp_path / "repository")
    source = repository / "AGENTS.md"
    source.write_text("instructions", encoding="utf-8")
    original_open = Path.open

    def deny_source(self: Path, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        if self == source:
            raise PermissionError("access denied")
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny_source)

    result = discover_guidelines(repository)

    assert result.documents == ()
    assert any("could not be read" in warning.message for warning in result.warnings)


def test_markdown_heading_hierarchy_and_line_ranges_are_preserved() -> None:
    content = (
        "# Setup\n"
        "Install the tool.\n"
        "\n"
        "## Install\n"
        "Run the installer.\n"
        "### Verify\n"
        "Check the result.\n"
        "## Troubleshooting\n"
        "Read the logs.\n"
    )

    parsed = parse_guideline_document(_document("markdown", content, "docs/AGENTS.md"))

    assert [section.heading for section in parsed.sections] == [
        "Setup",
        "Install",
        "Verify",
        "Troubleshooting",
    ]
    assert parsed.sections[1].heading_hierarchy == ("Setup", "Install")
    assert parsed.sections[2].heading_hierarchy == ("Setup", "Install", "Verify")
    assert parsed.sections[1].content == "Run the installer.\n### Verify\nCheck the result."
    assert (parsed.sections[1].start_line, parsed.sections[1].end_line) == (4, 7)
    assert parsed.sections[2].source_path == "docs/AGENTS.md"
    assert parsed.sections[2].file_format == "markdown"
    assert parsed.sections[2].kind == "instruction"


def test_markdown_ignores_heading_syntax_inside_fenced_code() -> None:
    content = "# Real\n```md\n## Not a heading\n```\n## Also real\nbody\n"

    parsed = parse_guideline_document(_document("markdown", content))

    assert [section.heading for section in parsed.sections] == ["Real", "Also real"]


def test_setext_markdown_heading_is_parsed() -> None:
    parsed = parse_guideline_document(_document("markdown", "Install\n=======\nUse it.\n"))

    assert len(parsed.sections) == 1
    assert parsed.sections[0].heading == "Install"
    assert parsed.sections[0].start_line == 1
    assert parsed.sections[0].end_line == 3
    assert parsed.sections[0].content == "Use it."


def test_empty_markdown_has_no_sections() -> None:
    parsed = parse_guideline_document(_document("markdown", ""))

    assert parsed.sections == ()
    assert parsed.warnings == ()


def test_pyproject_extracts_project_and_tool_metadata_with_lines() -> None:
    content = (
        "[project]\n"
        'name = "sample"\n'
        'requires-python = ">=3.11"\n'
        "\n"
        "[tool.ruff]\n"
        "line-length = 96\n"
        "\n"
        "[tool.ruff.lint]\n"
        'select = ["E", "F"]\n'
        "\n"
        "[tool.pytest.ini_options]\n"
        'testpaths = ["tests"]\n'
    )
    parsed = parse_guideline_document(_document("toml", content, "pyproject.toml"))

    assert parsed.metadata["project"]["name"] == "sample"
    assert parsed.metadata["tools"]["ruff"]["line-length"] == 96
    ruff_section = next(section for section in parsed.sections if section.heading == "tool.ruff")
    assert (ruff_section.start_line, ruff_section.end_line) == (5, 10)
    assert ruff_section.kind == "configuration"
    assert ruff_section.file_format == "toml"


def test_package_json_extracts_scripts_and_eslint_rules_without_execution() -> None:
    content = (
        "{\n"
        '  "name": "sample",\n'
        '  "scripts": {"lint": "eslint ."},\n'
        '  "eslintConfig": {"rules": {"semi": ["error", "always"]}}\n'
        "}\n"
    )
    parsed = parse_guideline_document(_document("json", content, "package.json"))

    assert parsed.metadata["package"]["scripts"]["lint"] == "eslint ."
    assert parsed.metadata["eslint"]["rules"]["semi"] == ["error", "always"]
    assert parsed.sections[0].heading == "ESLint rules in package.json"
    assert parsed.sections[0].kind == "configuration"
    assert parsed.sections[0].source_path == "package.json"


def test_eslint_json_extracts_relevant_rules() -> None:
    parsed = parse_guideline_document(
        _document(
            "eslint-json",
            '{"extends":["recommended"],"rules":{"eqeqeq":"error"}}',
            ".eslintrc.json",
        )
    )

    assert parsed.metadata["eslint"]["extends"] == ["recommended"]
    assert '"eqeqeq"' in parsed.sections[0].content
    assert parsed.sections[0].heading_hierarchy == ("rules",)


def test_unsupported_configuration_is_not_interpreted() -> None:
    parsed = parse_guideline_document(
        _document("eslint-javascript", "export default [{ rules: {} }];", "eslint.config.js")
    )

    assert parsed.sections == ()
    assert parsed.metadata["inspection"] == "inventoried-not-interpreted"
    assert any("not interpreted or executed" in warning.message for warning in parsed.warnings)


def test_unsupported_files_are_not_discovered(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    (repository / "notes.txt").write_text("ordinary file", encoding="utf-8")
    (repository / "config.py").write_text("print('do not execute')", encoding="utf-8")

    result = discover_guidelines(repository)

    assert result.documents == ()


def test_invalid_toml_is_reported_without_aborting(tmp_path: Path) -> None:
    parsed = parse_guideline_document(
        _document("toml", "[project\nname = 'broken'", "pyproject.toml")
    )

    assert parsed.sections == ()
    assert any("Invalid TOML" in warning.message for warning in parsed.warnings)


def test_configuration_parser_recursion_error_is_reported_without_aborting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_with_recursion_error(content: str) -> object:
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr("repo_triage.guidance.parser.json.loads", fail_with_recursion_error)

    parsed = parse_guideline_document(_document("json", "{}", "package.json"))

    assert parsed.sections == ()
    assert parsed.metadata == {}
    assert any("nesting is too deep" in warning.message for warning in parsed.warnings)


def test_in_memory_indexer_combines_discovery_and_parsing(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    (repository / "AGENTS.md").write_text("# Local\nUse tests.\n", encoding="utf-8")

    snapshot = build_guideline_snapshot(repository)

    assert snapshot.repository_root == repository
    assert snapshot.parsed_documents[0].sections[0].heading == "Local"
    assert snapshot.warnings == ()
