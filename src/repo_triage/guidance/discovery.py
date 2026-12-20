"""Discover bounded, supported guideline and configuration files."""

from __future__ import annotations

import os
from pathlib import Path

from repo_triage.git.repository import GitRepository
from repo_triage.guidance.models import (
    GuidanceDiscoveryResult,
    GuidanceWarning,
    GuidelineDocument,
)

DEFAULT_MAX_FILES = 100
DEFAULT_MAX_FILE_SIZE_BYTES = 256 * 1024

IGNORED_DIRECTORIES = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "env",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        ".nox",
        ".cache",
        "build",
        "dist",
        "target",
        "coverage",
        ".next",
        ".turbo",
        ".parcel-cache",
        ".gradle",
    }
)

_ROOT_MARKDOWN_FILES = frozenset({"agents.md", "contributing.md", "readme.md"})
_ROOT_TOML_FILES = frozenset({"pyproject.toml", "ruff.toml", ".ruff.toml"})
_ROOT_JSON_FILES = frozenset({"package.json"})
_ESLINT_JSON_FILES = frozenset({".eslintrc", ".eslintrc.json", "eslint.config.json"})
_ESLINT_YAML_FILES = frozenset(
    {".eslintrc.yaml", ".eslintrc.yml", "eslint.config.yaml", "eslint.config.yml"}
)
_ESLINT_JAVASCRIPT_FILES = frozenset(
    {
        ".eslintrc.cjs",
        ".eslintrc.js",
        ".eslintrc.mjs",
        ".eslintrc.cts",
        ".eslintrc.mts",
        ".eslintrc.ts",
        "eslint.config.cjs",
        "eslint.config.js",
        "eslint.config.mjs",
        "eslint.config.cts",
        "eslint.config.mts",
        "eslint.config.ts",
    }
)


def discover_guidelines(
    path: Path | str = ".",
    *,
    max_files: int = DEFAULT_MAX_FILES,
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> GuidanceDiscoveryResult:
    """Discover supported files beneath a repository, without executing them.

    ``max_files`` limits supported candidate documents examined. Symlinked
    directories are never traversed; file symlinks are read only when their
    resolved target stays within the repository root.
    """
    if max_files <= 0:
        raise ValueError("max_files must be greater than zero")
    if max_file_size_bytes <= 0:
        raise ValueError("max_file_size_bytes must be greater than zero")

    repository_root = GitRepository().resolve_root(path)
    documents: list[GuidelineDocument] = []
    warnings: list[GuidanceWarning] = []
    seen_relative_paths: set[str] = set()
    seen_resolved_paths: set[str] = set()
    candidate_count = 0
    count_limit_reached = False

    def on_walk_error(error: OSError) -> None:
        source_path = (
            _relative_path(repository_root, Path(error.filename)) if error.filename else None
        )
        warnings.append(
            GuidanceWarning(
                source_path, f"Directory could not be scanned: {error.strerror or error}"
            )
        )

    for current_root, directory_names, file_names in os.walk(
        repository_root,
        topdown=True,
        onerror=on_walk_error,
        followlinks=False,
    ):
        current_path = Path(current_root)
        kept_directories: list[str] = []
        for directory_name in directory_names:
            if directory_name.casefold() in IGNORED_DIRECTORIES:
                continue
            directory_path = current_path / directory_name
            if directory_path.is_symlink():
                _warn_if_symlink_escapes(repository_root, directory_path, warnings)
                continue
            kept_directories.append(directory_name)
        directory_names[:] = sorted(kept_directories, key=lambda name: (name.casefold(), name))

        for file_name in sorted(file_names, key=lambda name: (name.casefold(), name)):
            candidate_path = current_path / file_name
            relative_path = _relative_path(repository_root, candidate_path)
            file_format = _supported_format(relative_path)
            if file_format is None:
                continue

            normalized_relative = os.path.normcase(relative_path).casefold()
            if normalized_relative in seen_relative_paths:
                continue
            seen_relative_paths.add(normalized_relative)
            if candidate_count >= max_files:
                warnings.append(
                    GuidanceWarning(
                        relative_path,
                        f"Guideline file-count limit ({max_files}) reached; "
                        "remaining candidates were skipped.",
                    )
                )
                count_limit_reached = True
                break
            candidate_count += 1

            try:
                resolved_path = candidate_path.resolve(strict=True)
                if not resolved_path.is_relative_to(repository_root):
                    warnings.append(
                        GuidanceWarning(
                            relative_path, "File symlink target is outside the repository; skipped."
                        )
                    )
                    continue
                if not resolved_path.is_file():
                    warnings.append(
                        GuidanceWarning(
                            relative_path, "Supported path is not a regular file; skipped."
                        )
                    )
                    continue
                resolved_key = os.path.normcase(str(resolved_path)).casefold()
                if resolved_key in seen_resolved_paths:
                    warnings.append(
                        GuidanceWarning(relative_path, "Duplicate file target; skipped.")
                    )
                    continue
                seen_resolved_paths.add(resolved_key)

                size_bytes = resolved_path.stat().st_size
                if size_bytes > max_file_size_bytes:
                    warnings.append(
                        GuidanceWarning(
                            relative_path,
                            f"File exceeds the {max_file_size_bytes}-byte size limit; skipped.",
                        )
                    )
                    continue
                with resolved_path.open("rb") as file_handle:
                    content_bytes = file_handle.read(max_file_size_bytes + 1)
                if len(content_bytes) > max_file_size_bytes:
                    warnings.append(
                        GuidanceWarning(
                            relative_path,
                            f"File grew beyond the {max_file_size_bytes}-byte size limit "
                            "while reading; skipped.",
                        )
                    )
                    continue
                try:
                    content = content_bytes.decode("utf-8-sig", errors="strict")
                except UnicodeDecodeError:
                    warnings.append(
                        GuidanceWarning(relative_path, "File is not valid UTF-8; skipped safely.")
                    )
                    continue
            except (OSError, RuntimeError, ValueError) as error:
                warnings.append(
                    GuidanceWarning(
                        relative_path,
                        f"File could not be read: {getattr(error, 'strerror', None) or error}",
                    )
                )
                continue

            documents.append(
                GuidelineDocument(
                    relative_path=relative_path,
                    file_format=file_format,
                    size_bytes=len(content_bytes),
                    content=content,
                )
            )

        if count_limit_reached:
            break

    return GuidanceDiscoveryResult(
        repository_root=repository_root,
        documents=tuple(documents),
        warnings=tuple(warnings),
    )


def _relative_path(repository_root: Path, path: Path) -> str:
    """Return a repository-relative path using stable POSIX separators."""
    try:
        return path.relative_to(repository_root).as_posix()
    except ValueError:
        return path.as_posix()


def _warn_if_symlink_escapes(
    repository_root: Path, path: Path, warnings: list[GuidanceWarning]
) -> None:
    """Record an escape attempt without following a directory symlink."""
    try:
        resolved_path = path.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return
    if not resolved_path.is_relative_to(repository_root):
        warnings.append(
            GuidanceWarning(
                _relative_path(repository_root, path),
                "Directory symlink target is outside the repository; not traversed.",
            )
        )


def _supported_format(relative_path: str) -> str | None:
    """Map one relative path to a parser format if it is supported."""
    parts = tuple(part.casefold() for part in Path(relative_path).parts)
    if not parts:
        return None
    name = parts[-1]

    if name == "agents.md":
        return "markdown"
    if len(parts) == 1 and name in _ROOT_MARKDOWN_FILES:
        return "markdown"
    if parts == (".github", "pull_request_template.md"):
        return "markdown"
    if len(parts) == 1 and name in _ROOT_TOML_FILES:
        return "toml"
    if len(parts) == 1 and name in _ROOT_JSON_FILES:
        return "json"
    if len(parts) == 1 and name in _ESLINT_JSON_FILES:
        return "eslint-json"
    if len(parts) == 1 and name in _ESLINT_YAML_FILES:
        return "eslint-yaml"
    if len(parts) == 1 and name in _ESLINT_JAVASCRIPT_FILES:
        return "eslint-javascript"
    return None
