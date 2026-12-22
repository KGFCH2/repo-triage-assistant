"""Pure deterministic review rules over diff and indexed guidance models."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import TypeAlias

from repo_triage.domain.models import ChangedFile, DiffLine, DiffResult
from repo_triage.guidance.models import GuidanceSection
from repo_triage.review.models import ReviewFinding

MAX_DIFF_CHANGED_LINES = 500
MAX_FILE_CHANGED_LINES = 200
MIN_SCOPE_FILES = 12
MIN_PRODUCT_SCOPES = 4
MAX_GUIDANCE_REFERENCES = 5

_SOURCE_SUFFIXES = frozenset(
    {
        ".c",
        ".cc",
        ".cpp",
        ".cs",
        ".go",
        ".h",
        ".hpp",
        ".java",
        ".js",
        ".jsx",
        ".kt",
        ".kts",
        ".php",
        ".py",
        ".pyi",
        ".rb",
        ".rs",
        ".swift",
        ".ts",
        ".tsx",
    }
)
_SUPPORT_SCOPES = frozenset({".github", "docs", "examples", "scripts", "test", "tests"})
_TEST_GROUP_DIRECTORIES = frozenset(
    {"acceptance", "e2e", "end_to_end", "functional", "integration", "smoke", "system", "unit"}
)
_SOURCE_ROOT_DIRECTORIES = frozenset({"app", "lib", "src"})
_SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}

RuleResults: TypeAlias = tuple[ReviewFinding, ...]


def check_trailing_whitespace(diff: DiffResult) -> RuleResults:
    """Report added lines that end in spaces or tabs."""
    findings: list[ReviewFinding] = []
    for changed_file in diff.files:
        if changed_file.is_binary:
            continue
        for line in _added_lines(changed_file):
            content = line.content[:-1] if line.content.endswith("\r") else line.content
            trailing_count = len(content) - len(content.rstrip(" \t"))
            if trailing_count:
                findings.append(
                    ReviewFinding(
                        rule_id="whitespace.trailing",
                        severity="warning",
                        message="Added line has trailing whitespace.",
                        file_path=changed_file.path,
                        line_number=line.new_line_number,
                        evidence=f"{trailing_count} trailing space or tab character(s).",
                        explanation=(
                            "Trailing whitespace creates noisy diffs and can fail repository "
                            "checks."
                        ),
                    )
                )
    return tuple(findings)


def check_conflict_markers(diff: DiffResult) -> RuleResults:
    """Report likely conflict markers, skipping recognizable literal contexts.

    This intentionally uses a small lexical heuristic rather than parsing each
    supported language. Ambiguous marker lines outside recognizable comments,
    strings, or Markdown fences can still be reported.
    """
    findings: list[ReviewFinding] = []
    for changed_file in diff.files:
        if changed_file.is_binary:
            continue
        for hunk in changed_file.hunks:
            context = _ConflictLiteralContext(changed_file.path)
            conflict_depth = 0
            for line in hunk.lines:
                if line.kind == "deleted":
                    continue
                marker = (
                    None
                    if context.is_literal()
                    else _conflict_marker(line.content, in_conflict=conflict_depth > 0)
                )
                if line.kind == "added" and marker is not None:
                    findings.append(
                        ReviewFinding(
                            rule_id="merge.conflict_marker",
                            severity="error",
                            message="Added line contains a merge conflict marker.",
                            file_path=changed_file.path,
                            line_number=line.new_line_number,
                            evidence=f"Marker: {marker}",
                            explanation=(
                                "Unresolved conflict markers usually indicate an incomplete merge "
                                "or rebase. Literal examples in recognizable comment, string, or "
                                "Markdown-fence contexts are skipped."
                            ),
                        )
                    )
                if marker == "<<<<<<<":
                    conflict_depth += 1
                elif marker == ">>>>>>>":
                    conflict_depth = max(0, conflict_depth - 1)
                context.advance(line.content)
    return tuple(findings)


def check_missing_tests(diff: DiffResult) -> RuleResults:
    """Flag changed source files without a similarly named changed test file.

    This is a diff-local indicator: it does not claim that the repository has
    no existing test for the source file.
    """
    test_paths = {
        key
        for changed_file in diff.files
        if changed_file.change_type != "deleted"
        if (key := _test_key(changed_file.path)) is not None
    }
    findings: list[ReviewFinding] = []
    for changed_file in diff.files:
        if changed_file.change_type == "deleted" or changed_file.is_binary:
            continue
        path = PurePosixPath(changed_file.path)
        source_key = _source_key(changed_file.path)
        if path.suffix.casefold() not in _SOURCE_SUFFIXES or source_key is None:
            continue
        if source_key not in test_paths:
            findings.append(
                ReviewFinding(
                    rule_id="tests.not_changed",
                    severity="info",
                    message="No path-matched test file changed alongside this source file.",
                    file_path=changed_file.path,
                    line_number=None,
                    evidence=f"Source module key: {source_key}",
                    explanation=(
                        "This diff-local Python path heuristic does not inspect existing tests "
                        "or prove that coverage is missing."
                    ),
                )
            )
    return tuple(findings)


def check_large_diff(diff: DiffResult) -> RuleResults:
    """Warn when the total changed line count exceeds the fixed MVP threshold."""
    changed_lines = diff.additions + diff.deletions
    if changed_lines <= MAX_DIFF_CHANGED_LINES:
        return ()
    return (
        ReviewFinding(
            rule_id="diff.large",
            severity="warning",
            message="Diff changes an unusually large number of lines.",
            file_path=None,
            line_number=None,
            evidence=(
                f"{diff.additions} additions and {diff.deletions} deletions "
                f"({changed_lines} total)."
            ),
            explanation=(
                f"The configured deterministic threshold is "
                f"{MAX_DIFF_CHANGED_LINES} changed lines; "
                "large diffs are harder to review reliably."
            ),
        ),
    )


def check_large_file_changes(diff: DiffResult) -> RuleResults:
    """Warn when one file's textual change exceeds the fixed MVP threshold."""
    findings = [
        ReviewFinding(
            rule_id="file.large_change",
            severity="warning",
            message="This file has an unusually large textual change.",
            file_path=changed_file.path,
            line_number=None,
            evidence=(
                f"{changed_file.additions} additions and {changed_file.deletions} deletions "
                f"({changed_file.additions + changed_file.deletions} total)."
            ),
            explanation=(
                f"The configured per-file threshold is {MAX_FILE_CHANGED_LINES} changed lines."
            ),
        )
        for changed_file in diff.files
        if not changed_file.is_binary
        and changed_file.additions + changed_file.deletions > MAX_FILE_CHANGED_LINES
    ]
    return tuple(findings)


def match_repository_guidance(
    diff: DiffResult, sections: tuple[GuidanceSection, ...]
) -> RuleResults:
    """Surface indexed instruction sections applicable by repository path scope.

    This rule only links relevant guidance; it does not infer whether prose was
    followed or violated.
    """
    # Import lazily because the analysis package also exports the draft generator.
    from repo_triage.analysis.issue import redact_absolute_paths

    instruction_sections = tuple(section for section in sections if section.kind == "instruction")
    findings: list[ReviewFinding] = []
    for changed_file in diff.files:
        changed_paths = tuple(
            dict.fromkeys(
                path for path in (changed_file.old_path, changed_file.new_path) if path is not None
            )
        )
        applicable = tuple(
            section
            for section in instruction_sections
            if any(_guidance_applies(section.source_path, path) for path in changed_paths)
        )
        if not applicable:
            continue
        references = tuple(
            f"{section.source_path}#"
            + (" / ".join(map(redact_absolute_paths, section.heading_hierarchy)) or "(preamble)")
            for section in applicable[:MAX_GUIDANCE_REFERENCES]
        )
        omitted = len(applicable) - len(references)
        evidence = "; ".join(references)
        if omitted:
            evidence += f"; and {omitted} more applicable section(s)"
        findings.append(
            ReviewFinding(
                rule_id="guidance.applicable",
                severity="info",
                message="Indexed repository guidance applies to this changed path.",
                file_path=changed_file.path,
                line_number=None,
                evidence=evidence,
                explanation=(
                    "Guidance is matched against old and new paths for renames, and against the "
                    "available path for other changes. This rule does not claim a prose "
                    "instruction was violated."
                ),
            )
        )
    return tuple(findings)


def detect_scope_spread(diff: DiffResult) -> RuleResults:
    """Return an informational signal when many paths span product areas."""
    scopes = sorted(
        {
            scope
            for changed_file in diff.files
            if (scope := _product_scope(changed_file.path)) is not None
        }
    )
    if len(diff.files) < MIN_SCOPE_FILES or len(scopes) < MIN_PRODUCT_SCOPES:
        return ()
    return (
        ReviewFinding(
            rule_id="scope.spread",
            severity="info",
            message="Changes are distributed across several product areas.",
            file_path=None,
            line_number=None,
            evidence=f"{len(diff.files)} changed files across: {', '.join(scopes)}.",
            explanation=(
                "This path-spread signal has no issue context and does not imply that the work "
                "is unrelated or out of scope."
            ),
        ),
    )


def sort_findings(findings: tuple[ReviewFinding, ...]) -> tuple[ReviewFinding, ...]:
    """Return findings in a stable severity/location/rule order."""
    return tuple(
        sorted(
            findings,
            key=lambda finding: (
                _SEVERITY_ORDER[finding.severity],
                (finding.file_path or "").casefold(),
                finding.line_number if finding.line_number is not None else 0,
                finding.rule_id,
                finding.evidence,
                finding.message,
            ),
        )
    )


def _added_lines(changed_file: ChangedFile) -> tuple[DiffLine, ...]:
    return tuple(line for hunk in changed_file.hunks for line in hunk.lines if line.kind == "added")


def _conflict_marker(content: str, *, in_conflict: bool) -> str | None:
    stripped = content.lstrip()
    if stripped.startswith("<<<<<<<"):
        return "<<<<<<<"
    if stripped.startswith(">>>>>>>"):
        return ">>>>>>>"
    if stripped.startswith("|||||||"):
        return "|||||||"
    if in_conflict and stripped.startswith("=======") and set(stripped.strip()) == {"="}:
        return "======="
    return None


class _ConflictLiteralContext:
    """Track a few common literal contexts without parsing source languages."""

    def __init__(self, path: str) -> None:
        self.is_markdown = PurePosixPath(path).suffix.casefold() in {".md", ".markdown", ".mdx"}
        self.fence: tuple[str, int] | None = None
        self.block_comment: str | None = None
        self.triple_quote: str | None = None

    def is_literal(self) -> bool:
        return (
            self.fence is not None
            or self.block_comment is not None
            or self.triple_quote is not None
        )

    def advance(self, line: str) -> None:
        stripped = line.lstrip()
        if self.is_markdown:
            if self.fence is None:
                if stripped.startswith("```") or stripped.startswith("~~~"):
                    marker = stripped[0]
                    width = len(stripped) - len(stripped.lstrip(marker))
                    self.fence = (marker, width)
                return
            marker, width = self.fence
            if stripped.startswith(marker * width) and not stripped.lstrip(marker).strip():
                self.fence = None
            return

        if self.block_comment is not None:
            if self.block_comment in line:
                self.block_comment = None
            return
        for opener, closer in (("/*", "*/"), ("<!--", "-->")):
            if opener in line and closer not in line[line.index(opener) + len(opener) :]:
                self.block_comment = closer
                return
        if self.triple_quote is not None:
            if self.triple_quote in line:
                self.triple_quote = None
            return
        for quote in ('"""', "'''", "```"):
            if quote in line and line.count(quote) % 2:
                self.triple_quote = quote
                return


def _test_key(path: str) -> str | None:
    parsed = PurePosixPath(path)
    parts = [part.casefold() for part in parsed.parts]
    filename = parsed.name.casefold()
    stem = parsed.stem.casefold()
    test_dir = next(
        (index for index, part in enumerate(parts[:-1]) if part in {"test", "tests"}), None
    )
    if test_dir is None and not (
        filename.startswith("test_")
        or stem.endswith("_test")
        or stem.endswith(".test")
        or stem.endswith(".spec")
    ):
        return None
    module = stem
    if module.startswith("test_"):
        module = module[len("test_") :]
    elif module.endswith("_test"):
        module = module[: -len("_test")]
    elif module.endswith((".test", ".spec")):
        module = module.rsplit(".", maxsplit=1)[0]
    if test_dir is not None:
        prefix = _without_source_root(parts[:test_dir])
        suffix = parts[test_dir + 1 : -1]
        if suffix and suffix[0] in _TEST_GROUP_DIRECTORIES:
            suffix = suffix[1:]
        parts = [*prefix, *suffix]
    else:
        parts = parts[:-1]
        parts = _without_source_root(parts)
    return "/".join((*parts, module)) or None


def _source_key(path: str) -> str | None:
    parsed = PurePosixPath(path)
    parts = [part.casefold() for part in parsed.parts[:-1]]
    if any(part in {"test", "tests"} for part in parts) or _test_key(path) is not None:
        return None
    return "/".join((*_without_source_root(parts), parsed.stem.casefold())) or None


def _without_source_root(parts: list[str]) -> list[str]:
    if parts and parts[0] in _SOURCE_ROOT_DIRECTORIES:
        return parts[1:]
    return parts


def _guidance_applies(source_path: str, changed_path: str) -> bool:
    source = PurePosixPath(source_path)
    if source.name.casefold() == "agents.md":
        scope = source.parent.as_posix()
        return scope == "." or changed_path.startswith(f"{scope}/") or changed_path == scope
    return True


def _product_scope(path: str) -> str | None:
    parts = PurePosixPath(path).parts
    if len(parts) < 2:
        return None
    first = parts[0].casefold()
    if first in _SUPPORT_SCOPES:
        return None
    if first == "src":
        return parts[1] if len(parts) > 2 else None
    if first in {"apps", "modules", "packages", "services"}:
        return f"{parts[0]}/{parts[1]}"
    return parts[0]
