"""Tests for the bounded Git diff extractor and unified diff parser."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path

import pytest

from repo_triage.domain.models import DiffFileMetadata
from repo_triage.git import repository as repository_module
from repo_triage.git.diff import (
    DiffParseError,
    make_untracked_file,
    parse_name_status_z,
    parse_unified_diff,
)
from repo_triage.git.repository import (
    GitCommandError,
    GitDiffLimitError,
    GitOutputLimitError,
    GitRepository,
)


def _git(repository: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repository), *arguments],
        capture_output=True,
        check=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=10,
    )
    return result.stdout


def _init_repository(path: Path, files: dict[str, bytes] | None = None) -> Path:
    path.mkdir(parents=True)
    subprocess.run(
        ["git", "init", "--quiet", str(path)],
        check=True,
        capture_output=True,
        shell=False,
        timeout=10,
    )
    _git(path, "config", "user.name", "Diff Test")
    _git(path, "config", "user.email", "diff-test@example.invalid")
    for relative_path, content in (files or {"tracked.txt": b"before\n"}).items():
        file_path = path / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(content)
    _git(path, "add", "--all")
    _git(path, "commit", "--quiet", "-m", "initial")
    return path


def test_snapshot_preserves_same_timestamp_edits(tmp_path: Path) -> None:
    root = _init_repository(tmp_path / "repo")
    path = root / "tracked.txt"
    index = root / ".git/index"
    stamp = path.stat().st_mtime_ns
    os.utime(index, ns=(stamp, stamp))
    before = index.read_bytes()
    path.write_bytes(b"edited\n")
    os.utime(path, ns=(stamp, stamp))
    adapter = GitRepository()
    with adapter._isolated_repository(root) as snapshot:
        assert snapshot._git_directory is not None
        assert (snapshot._git_directory / "index").stat().st_mtime_ns == index.stat().st_mtime_ns
    assert [file.path for file in adapter.diff(root).files] == ["tracked.txt"]
    assert index.read_bytes() == before


def test_added_modified_and_deleted_files_are_classified(tmp_path: Path) -> None:
    repository = _init_repository(
        tmp_path / "repository", {"modified.txt": b"old\n", "deleted.txt": b"gone\n"}
    )
    (repository / "modified.txt").write_bytes(b"new\n")
    (repository / "deleted.txt").unlink()
    (repository / "added.txt").write_bytes(b"added\n")
    _git(repository, "add", "added.txt")

    result = GitRepository().diff(repository)

    changes = {file.path: file for file in result.files}
    assert changes["modified.txt"].change_type == "modified"
    assert changes["modified.txt"].additions == 1
    assert changes["modified.txt"].deletions == 1
    assert changes["deleted.txt"].change_type == "deleted"
    assert changes["added.txt"].change_type == "added"


def test_renamed_file_is_detected(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository", {"old name.txt": b"same\n"})
    (repository / "old name.txt").rename(repository / "new name.txt")
    _git(repository, "add", "--all")

    result = GitRepository().diff(repository)

    renamed = next(file for file in result.files if file.change_type == "renamed")
    assert renamed.old_path == "old name.txt"
    assert renamed.new_path == "new name.txt"
    assert renamed.additions == renamed.deletions == 0


def test_modified_rename_preserves_both_paths_from_rename_metadata() -> None:
    fixture = (
        'diff --git "a/old \\303\\251 name.txt" "b/new \\303\\251 name.txt"\n'
        "similarity index 75%\n"
        'rename from "old \\303\\251 name.txt"\n'
        'rename to "new \\303\\251 name.txt"\n'
        "--- a/old.txt\n+++ b/new.txt\n@@ -1 +1 @@\n-old\n+new\n"
    )

    changed_file = parse_unified_diff(fixture)[0]

    assert changed_file.change_type == "renamed"
    assert changed_file.old_path == "old é name.txt"
    assert changed_file.new_path == "new é name.txt"
    assert changed_file.additions == changed_file.deletions == 1


def test_git_detects_rename_with_content_modifications(tmp_path: Path) -> None:
    original = "".join(f"line {number}\n" for number in range(40))
    repository = _init_repository(tmp_path / "repository", {"old name.txt": original.encode()})
    renamed_path = repository / "new name é.txt"
    (repository / "old name.txt").rename(renamed_path)
    renamed_path.write_bytes(original.replace("line 20", "changed line 20").encode())
    _git(repository, "add", "--all")

    result = GitRepository().diff(repository)
    renamed = next(file for file in result.files if file.change_type == "renamed")

    assert renamed.old_path == "old name.txt"
    assert renamed.new_path == "new name é.txt"
    assert renamed.additions == renamed.deletions == 1


def test_deleted_file_metadata_has_no_new_path() -> None:
    fixture = "diff --git a/deleted.txt b/deleted.txt\n--- a/deleted.txt\n+++ /dev/null\n"

    changed_file = parse_unified_diff(fixture)[0]

    assert changed_file.change_type == "deleted"
    assert changed_file.old_path == "deleted.txt"
    assert changed_file.new_path is None


def test_deleting_renamed_destination_reports_original_base_path(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository", {"old.txt": b"content\n"})
    (repository / "old.txt").rename(repository / "new.txt")
    (repository / "new.txt").unlink()

    result = GitRepository().diff(repository)

    assert len(result.files) == 1
    assert result.files[0].change_type == "deleted"
    assert result.files[0].old_path == "old.txt"
    assert result.files[0].new_path is None


def test_multiple_hunks_and_line_numbers_are_normalized(tmp_path: Path) -> None:
    original = "".join(f"line {number}\n" for number in range(1, 41))
    repository = _init_repository(tmp_path / "repository", {"source.txt": original.encode()})
    changed = original.replace("line 2\n", "changed two\n").replace(
        "line 39\n", "changed thirty-nine\n"
    )
    (repository / "source.txt").write_bytes(changed.encode("utf-8"))

    result = GitRepository().diff(repository)
    file = result.files[0]

    assert len(file.hunks) == 2
    assert [(hunk.old_start, hunk.new_start) for hunk in file.hunks] == [(1, 1), (36, 36)]
    added = [line for hunk in file.hunks for line in hunk.lines if line.kind == "added"]
    deleted = [line for hunk in file.hunks for line in hunk.lines if line.kind == "deleted"]
    assert [(line.old_line_number, line.new_line_number) for line in added] == [
        (None, 2),
        (None, 39),
    ]
    assert [(line.old_line_number, line.new_line_number) for line in deleted] == [
        (2, None),
        (39, None),
    ]


def test_parser_handles_standalone_fixture_and_context_line_numbers() -> None:
    fixture = (
        "diff --git a/file.txt b/file.txt\n"
        "index 1111111..2222222 100644\n"
        "--- a/file.txt\n"
        "+++ b/file.txt\n"
        "@@ -4,3 +4,4 @@ section title\n"
        " before\n"
        "-old\n"
        "+new\n"
        "+extra\n"
        " after\n"
    )

    file = parse_unified_diff(fixture)[0]

    assert file.old_path == file.new_path == "file.txt"
    assert file.change_type == "modified"
    assert [
        (line.kind, line.old_line_number, line.new_line_number) for line in file.hunks[0].lines
    ] == [
        ("context", 4, 4),
        ("deleted", 5, None),
        ("added", None, 5),
        ("added", None, 6),
        ("context", 6, 7),
    ]


def test_parser_decodes_git_quoted_unicode_path_headers() -> None:
    fixture = (
        'diff --git "a/caf\\303\\251 file.txt" "b/caf\\303\\251 file.txt"\n'
        '--- "a/caf\\303\\251 file.txt"\n'
        '+++ "b/caf\\303\\251 file.txt"\n'
        "@@ -1 +1 @@\n-old\n+new\n"
    )

    file = parse_unified_diff(fixture)[0]

    assert file.old_path == file.new_path == "café file.txt"


def test_standalone_binary_file_marker_uses_diff_git_path_fallback() -> None:
    fixture = (
        'diff --git "a/a space \\303\\251.bin" "b/a space \\303\\251.bin"\n'
        "index 1111111..2222222 100644\n"
        'Binary files "a/a space \\303\\251.bin" and "b/a space \\303\\251.bin" differ\n'
    )

    changed_file = parse_unified_diff(fixture)[0]

    assert changed_file.is_binary is True
    assert changed_file.old_path == changed_file.new_path == "a space é.bin"
    assert changed_file.hunks == ()


def test_standalone_git_binary_patch_is_framed_without_reading_payload() -> None:
    fixture = (
        "diff --git a/blob.bin b/blob.bin\n"
        "index 1111111..2222222 100644\n"
        "GIT binary patch\n"
        "literal 4\n"
        "A00000\n"
    )

    changed_file = parse_unified_diff(fixture)[0]

    assert changed_file.is_binary is True
    assert changed_file.path == "blob.bin"
    assert changed_file.hunks == ()


def test_diff_git_header_fallback_preserves_rename_paths_without_other_metadata() -> None:
    fixture = (
        'diff --git "a/old space.txt" "b/new space.txt"\nGIT binary patch\nliteral 4\nA00000\n'
    )

    changed_file = parse_unified_diff(fixture)[0]

    assert changed_file.change_type == "renamed"
    assert changed_file.old_path == "old space.txt"
    assert changed_file.new_path == "new space.txt"
    assert changed_file.is_binary is True


def test_standalone_parser_accepts_git_generated_binary_patch(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "binary", {"blob.bin": b"old\0binary"})
    (repository / "blob.bin").write_bytes(b"new\0binary")
    fixture = _git(repository, "diff", "--binary")

    changed_file = parse_unified_diff(fixture)[0]

    assert changed_file.is_binary is True
    assert changed_file.path == "blob.bin"
    assert changed_file.hunks == ()


@pytest.mark.parametrize(
    ("fixture", "message"),
    [
        (
            "diff --git a/blob b/blob\nGIT binary patch\nliteral 5\n",
            "Truncated Git binary patch section",
        ),
        (
            "diff --git a/blob b/blob\nGIT binary patch\nliteral 5\nZ00000\n",
            "Truncated Git binary patch data line",
        ),
        (
            "diff --git a/blob b/blob\nGIT binary patch trailing\n",
            "Malformed Git binary patch marker",
        ),
        (
            "diff --git a/blob b/blob\nGIT binary patch\nnot-a-section\n",
            "Malformed Git binary patch section header",
        ),
        (
            "diff --git a/blob b/blob\nBinary files without a valid separator\n",
            "Malformed Git binary file marker",
        ),
    ],
)
def test_malformed_or_truncated_standalone_binary_patch_is_rejected(
    fixture: str, message: str
) -> None:
    with pytest.raises(DiffParseError, match=message):
        parse_unified_diff(fixture)


def test_invalid_utf8_bytes_are_preserved_in_untracked_and_diff_lines() -> None:
    changed_file, warning = make_untracked_file("bad\udcffname.txt", b"line\xff\n")

    assert warning is True
    assert changed_file.new_path == "bad\udcffname.txt"
    assert changed_file.hunks[0].lines[0].content == "line\udcff"
    assert (
        changed_file.hunks[0].lines[0].content.encode("utf-8", errors="surrogateescape")
        == b"line\xff"
    )

    fixture = "diff --git a/bad b/bad\n--- a/bad\n+++ b/bad\n@@ -1 +1 @@\n-old\udcff\n+new\udcff\n"
    parsed = parse_unified_diff(fixture)[0]
    assert [line.content for line in parsed.hunks[0].lines] == ["old\udcff", "new\udcff"]

    metadata = parse_name_status_z("M\0bad\udcffname.txt\0", max_files=1)
    assert metadata.files[0].new_path == "bad\udcffname.txt"
    encoded_json = json.dumps({"path": metadata.files[0].new_path})
    assert json.loads(encoded_json)["path"] == "bad\udcffname.txt"
    assert encoded_json.encode("utf-8").decode("utf-8") == encoded_json


def test_git_subprocess_stdout_preserves_invalid_utf8_bytes() -> None:
    result = GitRepository()._run_process(
        [sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'path\\xff\\n')"],
        cwd=Path.cwd(),
        environment=os.environ.copy(),
    )

    assert result.stdout == "path\udcff\n"
    assert result.stdout.encode("utf-8", errors="surrogateescape") == b"path\xff\n"


def test_diff_result_warns_when_invalid_utf8_git_bytes_are_preserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = _init_repository(tmp_path / "repository")
    patch = "diff --git a/bad b/bad\n--- a/bad\n+++ b/bad\n@@ -1 +1 @@\n-old\udcff\n+new\udcff\n"

    def fake_run_git(
        self: GitRepository,
        arguments: list[str],
        *,
        cwd: Path,
        missing_is_not_repo: bool = False,
    ) -> str:
        del self, cwd, missing_is_not_repo
        if arguments[0] == "rev-parse" and "--show-toplevel" in arguments:
            return str(repository)
        if arguments[0] == "diff" and "--name-status" in arguments:
            return "M\0bad\udcffname.txt\0"
        if arguments[0] == "diff" and "--numstat" in arguments:
            return "1\t1\tbad\udcffname.txt\0"
        if arguments[0] == "diff":
            return patch
        if arguments[0] == "ls-files":
            return ""
        raise AssertionError(f"Unexpected Git command: {arguments!r}")

    def fake_run_git_result(
        self: GitRepository, arguments: list[str], *, cwd: Path
    ) -> subprocess.CompletedProcess[str]:
        del self, arguments, cwd
        return subprocess.CompletedProcess([], 0, "0123456789abcdef\n", "")

    monkeypatch.setattr(GitRepository, "_run_git", fake_run_git)
    monkeypatch.setattr(GitRepository, "_run_git_result", fake_run_git_result)
    monkeypatch.setattr(GitRepository, "_isolated_repository", lambda self, root: nullcontext(self))

    result = GitRepository().diff(repository)

    assert result.files[0].path == "bad\udcffname.txt"
    assert result.files[0].hunks[0].lines[0].content == "old\udcff"
    assert any("non-UTF-8 path bytes" in warning.message for warning in result.warnings)
    assert any("non-UTF-8 bytes" in warning.message for warning in result.warnings)


def test_repository_mutation_during_metadata_and_patch_collection_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = _init_repository(
        tmp_path / "repository", {"first.txt": b"original first\n", "second.txt": b"second\n"}
    )
    first = repository / "first.txt"
    second = repository / "second.txt"
    first.write_bytes(b"changed first\n")
    original_run_git = GitRepository._run_git
    metadata_calls = 0

    def mutating_run_git(
        self: GitRepository,
        arguments: list[str],
        *,
        cwd: Path,
        missing_is_not_repo: bool = False,
    ) -> str:
        nonlocal metadata_calls
        output = original_run_git(self, arguments, cwd=cwd, missing_is_not_repo=missing_is_not_repo)
        if arguments[0] == "diff" and "--name-status" in arguments:
            metadata_calls += 1
            if metadata_calls == 1:
                first.write_bytes(b"original first\n")
                second.write_bytes(b"changed second\n")
        return output

    monkeypatch.setattr(GitRepository, "_run_git", mutating_run_git)

    with pytest.raises(GitCommandError, match="changes while collecting the diff"):
        GitRepository().diff(repository)


def test_staged_only_excludes_unstaged_content(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    target = repository / "tracked.txt"
    target.write_text("staged version\n", encoding="utf-8")
    _git(repository, "add", "tracked.txt")
    target.write_text("unstaged version\n", encoding="utf-8")

    result = GitRepository().diff(repository, staged_only=True)

    assert result.staged_only is True
    assert "staged version" in result.files[0].hunks[0].lines[-1].content
    assert all("unstaged version" not in line.content for line in result.files[0].hunks[0].lines)


def test_default_diff_includes_staged_and_unstaged_working_tree_content(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    target = repository / "tracked.txt"
    target.write_text("staged version\n", encoding="utf-8")
    _git(repository, "add", "tracked.txt")
    target.write_text("final working version\n", encoding="utf-8")

    result = GitRepository().diff(repository)

    assert "final working version" in result.files[0].hunks[0].lines[-1].content


def test_base_reference_compares_merge_base_to_current_working_tree(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    base = _git(repository, "branch", "--show-current").strip()
    _git(repository, "switch", "--quiet", "-c", "feature")
    (repository / "tracked.txt").write_text("feature commit\n", encoding="utf-8")
    _git(repository, "add", "tracked.txt")
    _git(repository, "commit", "--quiet", "-m", "feature change")
    (repository / "tracked.txt").write_text("working change\n", encoding="utf-8")

    result = GitRepository().diff(repository, base_reference=base)

    assert result.base_reference == base
    assert "working change" in result.files[0].hunks[0].lines[-1].content


def test_invalid_base_reference_and_incompatible_options_are_rejected(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")

    with pytest.raises(GitCommandError, match="base reference does not resolve"):
        GitRepository().diff(repository, base_reference="missing-reference")
    with pytest.raises(ValueError, match="cannot be combined"):
        GitRepository().diff(repository, staged_only=True, base_reference="HEAD")


def test_untracked_files_are_reported_and_optional_inclusion_works(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    new_file = repository / "new space Ω.txt"
    new_file.write_text("new content\n", encoding="utf-8")

    excluded = GitRepository().diff(repository)
    included = GitRepository().diff(repository, include_untracked=True)

    assert excluded.files == ()
    assert excluded.untracked_count == 1
    assert "were not included" in excluded.warnings[0].message
    assert included.files[0].path == "new space Ω.txt"
    assert included.files[0].is_untracked is True
    assert included.files[0].additions == 1


def test_empty_untracked_file_has_no_added_lines(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "empty-untracked")
    (repository / "empty.txt").write_bytes(b"")

    result = GitRepository().diff(repository, include_untracked=True)

    assert len(result.files) == 1
    assert result.files[0].new_path == "empty.txt"
    assert result.files[0].additions == 0


def test_binary_tracked_and_untracked_files_are_not_parsed_as_text(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository", {"binary.bin": b"before\0data"})
    (repository / "binary.bin").write_bytes(b"after\0data")
    tracked_result = GitRepository().diff(repository)
    (repository / "new-binary.bin").write_bytes(b"new\0data")
    untracked_result = GitRepository().diff(repository, include_untracked=True)

    tracked = next(file for file in tracked_result.files if file.path == "binary.bin")
    untracked = next(file for file in untracked_result.files if file.path == "new-binary.bin")
    assert tracked.is_binary is True
    assert tracked.hunks == ()
    assert untracked.is_binary is True
    assert untracked.hunks == ()


def test_empty_diff_returns_no_files(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")

    result = GitRepository().diff(repository)

    assert result.files == ()
    assert result.additions == result.deletions == 0


@pytest.mark.parametrize(
    ("diff_text", "message"),
    [
        (
            "diff --git a/a b/a\n--- a/a\n+++ b/a\n@@ malformed @@\n",
            "Malformed unified hunk header",
        ),
        (
            "diff --git a/a b/a\n--- a/a\n+++ b/a\n@@ -1,2 +1,2 @@\n-old\n+new\n",
            "Truncated unified diff hunk",
        ),
        (
            "diff --git a/a b/a\n--- a/a\n+++ b/a\n@@ -1 +1 @@\n-invalid\n",
            "Truncated unified diff hunk",
        ),
    ],
)
def test_malformed_or_truncated_diff_is_rejected(diff_text: str, message: str) -> None:
    with pytest.raises(DiffParseError, match=message):
        parse_unified_diff(diff_text)


def test_parser_enforces_byte_file_and_line_limits() -> None:
    fixture = (
        "diff --git a/a b/a\n--- a/a\n+++ b/a\n@@ -0,0 +1,1 @@\n+x\n"
        "diff --git a/b b/b\n--- a/b\n+++ b/b\n@@ -0,0 +1,1 @@\n+y\n"
    )
    with pytest.raises(DiffParseError, match="byte limit"):
        parse_unified_diff(fixture, max_bytes=10)
    with pytest.raises(DiffParseError, match="file-count limit"):
        parse_unified_diff(fixture, max_files=1)
    with pytest.raises(DiffParseError, match="line limit"):
        parse_unified_diff(fixture, max_lines=3)


def test_git_extractor_enforces_file_output_and_untracked_size_limits(tmp_path: Path) -> None:
    repository = _init_repository(tmp_path / "repository")
    (repository / "first.txt").write_text("first changed\n", encoding="utf-8")
    (repository / "second.txt").write_text("second changed\n", encoding="utf-8")
    _git(repository, "add", "first.txt", "second.txt")

    with pytest.raises(GitDiffLimitError, match="file-count limit"):
        GitRepository().diff(repository, max_files=1)

    large_file_repository = _init_repository(tmp_path / "large", {"large.txt": b"x\n"})
    (large_file_repository / "large.txt").write_bytes(b"x" * 4096)
    with pytest.raises(GitOutputLimitError, match="output limit"):
        GitRepository(max_output_bytes=1024).diff(large_file_repository)

    untracked_repository = _init_repository(tmp_path / "untracked")
    (untracked_repository / "untracked.txt").write_text("too large", encoding="utf-8")
    with pytest.raises(GitDiffLimitError, match="byte limit"):
        GitRepository().diff(
            untracked_repository, include_untracked=True, max_untracked_file_bytes=4
        )


def test_unusual_repository_path_and_paths_do_not_change_git_state(tmp_path: Path) -> None:
    repository = _init_repository(
        tmp_path / "repo with space Ω", {"nested dir/café file.txt": b"before\n"}
    )
    target = repository / "nested dir" / "café file.txt"
    target.write_bytes(b"after\n")
    untracked = repository / "new folder" / "new file Ω.txt"
    untracked.parent.mkdir()
    untracked.write_bytes(b"untracked\n")
    index_file = repository / ".git" / "index"
    before_index = index_file.read_bytes()
    before_target = target.read_bytes()
    before_untracked = untracked.read_bytes()

    result = GitRepository().diff(repository, include_untracked=True)

    assert {file.path for file in result.files} == {
        "nested dir/café file.txt",
        "new folder/new file Ω.txt",
    }
    assert index_file.read_bytes() == before_index
    assert target.read_bytes() == before_target
    assert untracked.read_bytes() == before_untracked


def test_name_status_keeps_spaces_unicode_and_rename_paths_intact() -> None:
    parsed = parse_name_status_z("M\0source Ω name.txt\0R100\0old path\0new path\0", max_files=4)

    assert parsed.files == (
        DiffFileMetadata("source Ω name.txt", "source Ω name.txt", "modified"),
        DiffFileMetadata("old path", "new path", "renamed"),
    )


def test_untracked_path_escape_is_skipped_without_reading_outside_repository(
    tmp_path: Path,
) -> None:
    repository = _init_repository(tmp_path / "repository")
    outside = tmp_path / "outside.txt"
    outside.write_text("private", encoding="utf-8")

    content, warning = GitRepository()._read_untracked_file(
        repository, "../outside.txt", max_file_bytes=100
    )

    assert content is None
    assert warning is not None
    assert "escapes the repository" in warning.message


def test_untracked_symlink_is_read_as_link_text_without_following_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = _init_repository(tmp_path / "repository")
    external_target = tmp_path / "outside.txt"
    external_target.write_text("must not be read", encoding="utf-8")
    link = repository / "link.txt"
    original_is_symlink = Path.is_symlink

    def mocked_is_symlink(path: Path) -> bool:
        return path == link or original_is_symlink(path)

    monkeypatch.setattr(Path, "is_symlink", mocked_is_symlink)
    monkeypatch.setattr(repository_module.os, "readlink", lambda path: str(external_target))

    content, warning = GitRepository()._read_untracked_file(
        repository, "link.txt", max_file_bytes=1000
    )

    assert content == str(external_target).encode("utf-8")
    assert warning is None


def test_untracked_file_replacement_outside_repository_is_detected_before_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = _init_repository(tmp_path / "repository")
    candidate = repository / "new.txt"
    candidate.write_bytes(b"inside")
    outside = tmp_path / "outside.txt"
    outside.write_bytes(b"secret outside contents")
    original_open = os.open

    def replacing_open(path: str | bytes | os.PathLike[str], flags: int, *args: object) -> int:
        if Path(path) == candidate:
            return original_open(outside, flags, *args)
        return original_open(path, flags, *args)

    monkeypatch.setattr(repository_module.os, "open", replacing_open)

    content, warning = GitRepository()._read_untracked_file(
        repository, "new.txt", max_file_bytes=100
    )

    assert content is None
    assert warning is not None
    assert "changed while opening" in warning.message


def test_hunk_without_file_headers_is_rejected() -> None:
    malformed = "diff --git a/file b/file\n@@ -1 +1 @@\n-old\n+new\n"

    with pytest.raises(DiffParseError, match="missing its old or new file header"):
        parse_unified_diff(
            malformed,
            file_metadata=(DiffFileMetadata("file", "file", "modified"),),
        )


def test_staged_diff_supports_repository_without_commits(tmp_path: Path) -> None:
    repository = tmp_path / "empty-repository"
    repository.mkdir()
    subprocess.run(["git", "init", "--quiet", str(repository)], check=True, shell=False, timeout=10)
    (repository / "first.txt").write_text("staged\n", encoding="utf-8")
    _git(repository, "add", "first.txt")

    result = GitRepository().diff(repository, staged_only=True)

    assert result.files[0].change_type == "added"
    with pytest.raises(GitCommandError, match="no commit yet"):
        GitRepository().diff(repository)
