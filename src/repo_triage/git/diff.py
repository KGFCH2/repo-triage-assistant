"""Parse bounded Git name-status and unified diff output."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from repo_triage.domain.models import (
    ChangedFile,
    DiffChangeType,
    DiffFileMetadata,
    DiffHunk,
    DiffLine,
)

_HUNK_HEADER = re.compile(
    r"^@@ -(?P<old_start>\d+)(?:,(?P<old_count>\d+))? "
    r"\+(?P<new_start>\d+)(?:,(?P<new_count>\d+))? @@(?:.*)$"
)
_BINARY_SECTION = re.compile(r"^(?:literal|delta) (?P<size>\d+)$")
_BINARY_DATA = re.compile(r"^[A-Za-z](?:[!-~]{5}){1,13}$")
_BINARY_FILES_MARKER = re.compile(r"^Binary files .+ and .+ differ$")
_CHANGE_TYPES: dict[str, DiffChangeType] = {
    "A": "added",
    "M": "modified",
    "D": "deleted",
    "R": "renamed",
    "C": "copied",
    "T": "type_changed",
    "U": "unmerged",
}


class DiffParseError(ValueError):
    """Unified diff input is malformed, incomplete, or unsupported."""


@dataclass(frozen=True, slots=True)
class ParsedNameStatus:
    """Git name-status metadata and its user-visible operation count."""

    files: tuple[DiffFileMetadata, ...]


def parse_name_status_z(output: str, *, max_files: int) -> ParsedNameStatus:
    """Parse `git diff --name-status -z` without splitting filenames on whitespace."""
    if max_files <= 0:
        raise ValueError("max_files must be greater than zero")
    files: list[DiffFileMetadata] = []

    def read_field(offset: int) -> tuple[str, int]:
        end = output.find("\0", offset)
        if end < 0:
            return output[offset:], len(output)
        return output[offset:end], end + 1

    offset = 0
    while offset < len(output):
        if len(files) >= max_files:
            raise DiffParseError(f"Diff file-count limit ({max_files}) exceeded.")
        status, offset = read_field(offset)
        if not status or status[0] not in _CHANGE_TYPES:
            raise DiffParseError(f"Unsupported Git name-status record: {status!r}")
        operation = status[0]
        path_count = 2 if operation in {"R", "C"} else 1
        paths: list[str] = []
        for _ in range(path_count):
            if offset >= len(output):
                raise DiffParseError("Truncated Git name-status output.")
            path, offset = read_field(offset)
            paths.append(path)
        if any(not path for path in paths):
            raise DiffParseError("Git name-status output contains an empty path.")
        if operation == "A":
            old_path, new_path = None, paths[0]
        elif operation == "D":
            old_path, new_path = paths[0], None
        elif operation in {"R", "C"}:
            old_path, new_path = paths
        else:
            old_path = new_path = paths[0]
        files.append(
            DiffFileMetadata(
                old_path=old_path,
                new_path=new_path,
                change_type=_CHANGE_TYPES[operation],
            )
        )
    return ParsedNameStatus(tuple(files))


def parse_unified_diff(
    diff_text: str,
    *,
    file_metadata: Sequence[DiffFileMetadata] | None = None,
    strict_headers: bool = False,
    max_bytes: int = 10 * 1024 * 1024,
    max_files: int = 500,
    max_lines: int = 200_000,
) -> tuple[ChangedFile, ...]:
    """Parse Git unified diff text, rejecting malformed and truncated hunks.

    NUL-delimited name-status metadata should be provided for authoritative paths
    when parsing subprocess output. With no metadata, normal `---`/`+++` headers
    are used to infer paths for fixtures and standalone parser use. For uploads,
    strict_headers reconciles standalone text headers and rejects extra records.
    """
    if max_bytes <= 0 or max_files <= 0 or max_lines <= 0:
        raise ValueError("Diff parser limits must be greater than zero")
    if len(diff_text.encode("utf-8", errors="surrogateescape")) > max_bytes:
        raise DiffParseError(f"Diff byte limit ({max_bytes}) exceeded.")
    line_count = diff_text.count("\n") + int(bool(diff_text) and not diff_text.endswith("\n"))
    if line_count > max_lines:
        raise DiffParseError(f"Diff line limit ({max_lines}) exceeded.")
    lines = diff_text.split("\n")
    if lines and lines[-1] == "" and diff_text.endswith("\n"):
        lines.pop()
    blocks: list[list[str]] = []
    for line in lines:
        if line.startswith("diff --git "):
            if len(blocks) >= max_files:
                raise DiffParseError(f"Diff file-count limit ({max_files}) exceeded.")
            blocks.append([line])
        elif blocks:
            blocks[-1].append(line)
        elif line.strip():
            raise DiffParseError("Diff input does not start with a Git file header.")

    if strict_headers and file_metadata is not None:
        raise ValueError("Strict headers require standalone input.")
    if file_metadata is None:
        metadata = tuple(_metadata_from_block(block, strict_headers) for block in blocks)
    else:
        metadata = tuple(file_metadata)
        if len(metadata) != len(blocks):
            raise DiffParseError("Git file headers do not match the NUL-delimited change metadata.")

    parsed: list[ChangedFile] = []
    for block, file_info in zip(blocks, metadata, strict=True):
        hunks, is_binary = _parse_file_block(block, strict_headers)
        if strict_headers:
            if not hunks and not (
                file_info.change_type == "renamed" and block[-1].startswith("rename to ")
            ):
                raise DiffParseError("Expected text hunks or a complete rename.")
            for hunk in hunks:
                if (file_info.old_path is None and hunk.old_count) or (
                    file_info.new_path is None and hunk.new_count
                ):
                    raise DiffParseError("Hunk conflicts with /dev/null.")
        parsed.append(
            ChangedFile(
                old_path=file_info.old_path,
                new_path=file_info.new_path,
                change_type=file_info.change_type,
                hunks=tuple(hunks),
                is_binary=is_binary,
            )
        )
    return tuple(parsed)


def make_untracked_file(
    path: str,
    content: bytes,
    *,
    max_bytes: int = 10 * 1024 * 1024,
    max_lines: int = 200_000,
) -> tuple[ChangedFile, bool]:
    """Normalize one bounded untracked file; return its file and decode warning flag."""
    if len(content) > max_bytes:
        raise DiffParseError(f"Untracked file exceeds the configured diff limits: {path!r}")
    if b"\0" in content:
        return (
            ChangedFile(
                old_path=None,
                new_path=path,
                change_type="added",
                hunks=(),
                is_binary=True,
                is_untracked=True,
            ),
            False,
        )
    text = content.decode("utf-8", errors="surrogateescape")
    decode_warning = _has_surrogateescape(text)
    line_count = text.count("\n") + int(bool(text) and not text.endswith("\n"))
    if line_count > max_lines:
        raise DiffParseError(f"Untracked file exceeds the configured diff limits: {path!r}")
    lines = text.split("\n") if text else []
    if lines and lines[-1] == "" and text.endswith("\n"):
        lines.pop()
    if not lines:
        hunks: tuple[DiffHunk, ...] = ()
    else:
        diff_lines = tuple(
            DiffLine("added", line, None, line_number)
            for line_number, line in enumerate(lines, start=1)
        )
        hunks = (DiffHunk(0, 0, 1, len(lines), diff_lines),)
    return (
        ChangedFile(
            old_path=None,
            new_path=path,
            change_type="added",
            hunks=hunks,
            is_untracked=True,
        ),
        decode_warning,
    )


def _parse_file_block(block: list[str], strict: bool) -> tuple[list[DiffHunk], bool]:
    hunks: list[DiffHunk] = []
    is_binary = False
    has_old_file_header = False
    has_new_file_header = False
    index = 1
    while index < len(block):
        line = block[index]
        if strict and hunks and not line.startswith("@@"):
            raise DiffParseError("Unexpected record after a hunk.")
        if line.startswith("Binary files "):
            if not _BINARY_FILES_MARKER.fullmatch(line):
                raise DiffParseError("Malformed Git binary file marker.")
            is_binary = True
            break
        if line == "GIT binary patch":
            _validate_binary_patch(block, index)
            is_binary = True
            break
        if line.startswith("GIT binary patch"):
            raise DiffParseError("Malformed Git binary patch marker.")
        if line.startswith("@@@"):
            raise DiffParseError("Combined merge diffs are not supported.")
        if line.startswith("@@"):
            if not (has_old_file_header and has_new_file_header):
                raise DiffParseError("Unified diff hunk is missing its old or new file header.")
            match = _HUNK_HEADER.match(line)
            if match is None:
                raise DiffParseError(f"Malformed unified hunk header: {line!r}")
            hunk, index = _parse_hunk(block, index, match, strict)
            hunks.append(hunk)
            continue
        if line.startswith(("--- ", "+++ ")):
            has_old_file_header = has_old_file_header or line.startswith("--- ")
            has_new_file_header = has_new_file_header or line.startswith("+++ ")
            index += 1
            continue
        if line.startswith(("+", "-", " ")):
            raise DiffParseError(f"Unexpected diff line outside a hunk: {line[:80]!r}")
        if line == "\\ No newline at end of file":
            index += 1
            continue
        index += 1
    return hunks, is_binary


def _validate_binary_patch(block: list[str], marker_index: int) -> None:
    """Validate binary patch section framing without interpreting payload bytes."""
    index = marker_index + 1
    sections = 0
    while index < len(block):
        if not block[index]:
            index += 1
            continue
        section = _BINARY_SECTION.fullmatch(block[index])
        if section is None:
            raise DiffParseError("Malformed Git binary patch section header.")
        has_payload = bool(section.group("size").lstrip("0"))
        sections += 1
        index += 1
        data_lines = 0
        while index < len(block) and block[index]:
            if _BINARY_SECTION.fullmatch(block[index]):
                break
            if not _BINARY_DATA.fullmatch(block[index]):
                raise DiffParseError("Malformed Git binary patch data line.")
            payload_length = _binary_line_payload_length(block[index])
            expected_length = 1 + 5 * ((payload_length + 3) // 4)
            if len(block[index]) != expected_length:
                raise DiffParseError("Truncated Git binary patch data line.")
            data_lines += 1
            index += 1
        if has_payload and not data_lines:
            raise DiffParseError("Truncated Git binary patch section.")
    if not sections:
        raise DiffParseError("Git binary patch has no literal or delta section.")


def _binary_line_payload_length(line: str) -> int:
    """Return the raw-byte count represented by a Git base85 line prefix."""
    prefix = line[0]
    if "A" <= prefix <= "Z":
        return ord(prefix) - ord("A") + 1
    return ord(prefix) - ord("a") + 27


def _parse_hunk(
    block: list[str], index: int, header: re.Match[str], strict: bool
) -> tuple[DiffHunk, int]:
    old_start = int(header.group("old_start"))
    old_count = int(header.group("old_count") or "1")
    new_start = int(header.group("new_start"))
    new_count = int(header.group("new_count") or "1")
    old_line = old_start
    new_line = new_start
    old_consumed = 0
    new_consumed = 0
    lines: list[DiffLine] = []
    index += 1

    while old_consumed < old_count or new_consumed < new_count:
        if index >= len(block):
            raise DiffParseError("Truncated unified diff hunk.")
        line = block[index]
        if line.startswith("@@") or line.startswith("diff --git "):
            raise DiffParseError("Truncated unified diff hunk before its declared line counts.")
        if line.startswith("\\ No newline at end of file"):
            if strict and (
                line != "\\ No newline at end of file" or not lines or block[index - 1] == line
            ):
                raise DiffParseError("Misplaced newline marker.")
            index += 1
            continue
        if not line:
            raise DiffParseError("Malformed empty line inside unified diff hunk.")

        marker, content = line[0], line[1:]
        if marker == " ":
            if old_consumed >= old_count or new_consumed >= new_count:
                raise DiffParseError("Unified diff hunk exceeds its declared line counts.")
            lines.append(DiffLine("context", content, old_line, new_line))
            old_line += 1
            new_line += 1
            old_consumed += 1
            new_consumed += 1
        elif marker == "-":
            if old_consumed >= old_count:
                raise DiffParseError("Unified diff hunk exceeds its declared old line count.")
            lines.append(DiffLine("deleted", content, old_line, None))
            old_line += 1
            old_consumed += 1
        elif marker == "+":
            if new_consumed >= new_count:
                raise DiffParseError("Unified diff hunk exceeds its declared new line count.")
            lines.append(DiffLine("added", content, None, new_line))
            new_line += 1
            new_consumed += 1
        else:
            raise DiffParseError(f"Malformed unified diff line: {line[:80]!r}")
        index += 1

    while index < len(block) and block[index].startswith("\\ No newline at end of file"):
        if strict and (
            not lines
            or block[index] != "\\ No newline at end of file"
            or block[index - 1] == block[index]
        ):
            raise DiffParseError("Misplaced newline marker.")
        index += 1
    return DiffHunk(old_start, old_count, new_start, new_count, tuple(lines)), index


def _metadata_from_block(block: list[str], strict: bool) -> DiffFileMetadata:
    rename_from: str | None = None
    rename_to: str | None = None
    old_header: str | None = None
    new_header: str | None = None
    mode = None
    for line in block[1:]:
        if line.startswith(("@@", "GIT binary patch", "Binary files ")):
            break  # Source lines inside a hunk can look like --- and +++ headers.
        if strict and (
            new_header is not None or (old_header is not None and not line.startswith("+++ "))
        ):
            raise DiffParseError("Unexpected record in unified headers.")
        if line.startswith("rename from "):
            if strict and rename_from is not None:
                raise DiffParseError("Duplicate rename source.")
            rename_from = _unquote_git_path(line[len("rename from ") :])
        elif line.startswith("rename to "):
            if strict and (rename_from is None or rename_to is not None):
                raise DiffParseError("Invalid rename destination.")
            rename_to = _unquote_git_path(line[len("rename to ") :])
        elif line.startswith("--- "):
            # Git terminates space-containing paths with a TAB outside any quotes.
            old_header = line[4:].removesuffix("\t")
        elif line.startswith("+++ "):
            if strict and old_header is None:
                raise DiffParseError("Missing old file header.")
            new_header = line[4:].removesuffix("\t")
        elif strict and re.fullmatch(r"(new|deleted) file mode [0-7]{6}", line):
            if mode is not None:
                raise DiffParseError("Conflicting file modes.")
            mode = "added" if line.startswith("new") else "deleted"
        elif strict and not re.fullmatch(
            r"index [0-9a-f]+\.\.[0-9a-f]+(?: [0-7]{6})?|(?:old|new) mode [0-7]{6}"
            r"|(?:dis)?similarity index (?:100|[0-9]{1,2})%",
            line,
        ):
            raise DiffParseError("Unsupported Git metadata.")
    if strict:
        return _checked_metadata(block[0], old_header, new_header, rename_from, rename_to, mode)
    if rename_from is not None or rename_to is not None:
        if rename_from is None or rename_to is None:
            raise DiffParseError("Rename metadata is missing its old or new path.")
        return DiffFileMetadata(rename_from, rename_to, "renamed")
    if old_header is None or new_header is None:
        return _metadata_from_git_header(block[0])
    old_header = _unquote_git_path(old_header)
    new_header = _unquote_git_path(new_header)
    old_path = None if old_header == "/dev/null" else _strip_git_prefix(old_header, "a/")
    new_path = None if new_header == "/dev/null" else _strip_git_prefix(new_header, "b/")
    change_type: DiffChangeType
    if old_path is None:
        change_type = "added"
    elif new_path is None:
        change_type = "deleted"
    elif old_path != new_path:
        change_type = "renamed"
    else:
        change_type = "modified"
    return DiffFileMetadata(old_path, new_path, change_type)


def _checked_metadata(
    header: str,
    old: str | None,
    new: str | None,
    source: str | None,
    destination: str | None,
    mode: str | None,
) -> DiffFileMetadata:
    """Reconcile each path declaration before trusting an uploaded patch."""
    if old is None and new is None:
        if not source or not destination:
            raise DiffParseError("Missing file headers.")
        before, after = source, destination
    else:
        left, right = _unquote_git_path(old or ""), _unquote_git_path(new or "")
        if (left != "/dev/null" and not left.startswith("a/")) or (
            right != "/dev/null" and not right.startswith("b/")
        ):
            raise DiffParseError("Invalid unified path prefix.")
        before = None if left == "/dev/null" else left[2:]
        after = None if right == "/dev/null" else right[2:]
    if not (before or after) or before == "" or after == "":
        raise DiffParseError("Missing file identity.")
    kind: DiffChangeType = "modified"
    if source is not None or destination is not None:
        if (
            not source
            or not destination
            or (source, destination) != (before, after)
            or source == destination
        ):
            raise DiffParseError("Inconsistent rename metadata.")
        kind = "renamed"
    elif before is None:
        kind = "added"
    elif after is None:
        kind = "deleted"
    elif before != after:
        kind = "renamed"
    if mode and mode != kind:
        raise DiffParseError("Inconsistent file mode.")

    # Use known path lengths instead of splitting on spaces or an embedded ' b/'.
    remaining = header.removeprefix("diff --git ")
    for expected, separator in (
        ("a/" + (before or after or ""), " "),
        ("b/" + (after or before or ""), ""),
    ):
        if remaining.startswith('"'):
            token, end = _read_git_path_token(remaining, 0)
            actual = _unquote_git_path(token)
        else:
            end = len(expected)
            actual = remaining[:end]
        if actual != expected or not remaining.startswith(separator, end):
            raise DiffParseError("Conflicting Git file identities.")
        remaining = remaining[end + len(separator) :]
    if remaining:
        raise DiffParseError("Unexpected Git path suffix.")
    return DiffFileMetadata(before, after, kind)


def _metadata_from_git_header(header: str) -> DiffFileMetadata:
    """Infer paths from Git's `diff --git` header when file headers are absent."""
    prefix = "diff --git "
    if not header.startswith(prefix):
        raise DiffParseError("File paths are required when name-status metadata is omitted.")
    remainder = header[len(prefix) :]
    old_token, offset = _read_git_path_token(remainder, 0)
    while offset < len(remainder) and remainder[offset] == " ":
        offset += 1
    new_token, offset = _read_git_path_token(remainder, offset)
    if offset != len(remainder):
        raise DiffParseError("Malformed paths in Git diff header.")
    old_path = _strip_git_prefix(_unquote_git_path(old_token), "a/")
    new_path = _strip_git_prefix(_unquote_git_path(new_token), "b/")
    change_type: DiffChangeType = "renamed" if old_path != new_path else "modified"
    return DiffFileMetadata(old_path, new_path, change_type)


def _read_git_path_token(header: str, offset: int) -> tuple[str, int]:
    """Read one quoted or unquoted path token from a `diff --git` header."""
    if offset >= len(header):
        raise DiffParseError("Git diff header is missing a path.")
    if header[offset] == '"':
        index = offset + 1
        escaped = False
        while index < len(header):
            character = header[index]
            if character == '"' and not escaped:
                return header[offset : index + 1], index + 1
            if character == "\\" and not escaped:
                escaped = True
            else:
                escaped = False
            index += 1
        raise DiffParseError("Malformed quoted path in Git diff header.")
    separator = header.find(" b/", offset + 2)
    if separator < 0:
        return header[offset:], len(header)
    return header[offset:separator], separator


def _has_surrogateescape(value: str) -> bool:
    """Return whether *value* contains bytes preserved by UTF-8 surrogateescape."""
    return any(0xDC80 <= ord(character) <= 0xDCFF for character in value)


def _strip_git_prefix(path: str, prefix: str) -> str:
    """Remove standard Git a/ or b/ prefixes when present."""
    return path[len(prefix) :] if path.startswith(prefix) else path


def _unquote_git_path(path: str) -> str:
    """Decode Git's C-quoted pathname representation, including octal UTF-8."""
    if not path.startswith('"'):
        return path
    if len(path) < 2 or not path.endswith('"'):
        raise DiffParseError("Malformed quoted path in unified diff header.")
    escapes = {
        "a": 7,
        "b": 8,
        "t": 9,
        "n": 10,
        "v": 11,
        "f": 12,
        "r": 13,
        '"': 34,
        "\\": 92,
    }
    body = path[1:-1]
    decoded = bytearray()
    index = 0
    while index < len(body):
        character = body[index]
        if character != "\\":
            decoded.extend(character.encode("utf-8"))
            index += 1
            continue
        index += 1
        if index >= len(body):
            raise DiffParseError("Malformed escape in quoted diff pathname.")
        escape = body[index]
        if escape in escapes:
            decoded.append(escapes[escape])
            index += 1
        elif escape in "01234567":
            end = index
            while end < min(index + 3, len(body)) and body[end] in "01234567":
                end += 1
            decoded.append(int(body[index:end], 8))
            index = end
        else:
            raise DiffParseError("Unsupported escape in quoted diff pathname.")
    return decoded.decode("utf-8", errors="surrogateescape")
