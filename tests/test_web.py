"""Exercise actual multipart requests, the shared engine and draft serialization."""

import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("python_multipart")

from fastapi.testclient import TestClient
from httpx import Response

from repo_triage import web

client = TestClient(web.app)
PATCH = b"""diff --git a/src/cache.py b/src/cache.py
--- a/src/cache.py
+++ b/src/cache.py
@@ -1 +1 @@
-OLD_PRIVATE_LINE
+NEW_PRIVATE_LINE\x20\x20
"""
ISSUE = "## Problem\nRead /home/private/local.py\n## Acceptance criteria\n- Update src/cache.py"


def upload(data: bytes = PATCH, name: str = "test.diff", issue: str = ISSUE) -> Response:
    return client.post("/api/analyze", files={"diff": (name, data)}, data={"issue": issue})


def test_real_report_and_privacy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    response = upload()
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == upload(name="test.patch").json()
    report = response.json()
    assert any(f["rule_id"] == "whitespace.trailing" for f in report["review"])
    assert report["issue"]["files"] == ["src/cache.py"]
    assert report["alignment"]["findings"][0]["category"] == "requirement_unverified"
    assert report["draft"]["schema_version"] == 1
    assert report["draft"]["summary"] == {"changed_files": 1, "additions": 1, "deletions": 1}
    assert "## Changes" in report["markdown"]
    for value in ("PRIVATE_LINE", "local.py", "/home/private", "original", str(tmp_path)):
        assert value not in response.text
    assert not list(tmp_path.iterdir())


def test_no_issue_and_header_like_content() -> None:
    data = PATCH.replace(b"-OLD_PRIVATE_LINE", b"--- old").replace(b"+NEW_PRIVATE_LINE", b"+++ new")
    report = upload(data, issue="").json()
    assert report["issue"] is report["alignment"] is None
    assert report["draft"]["pr_draft"]["files"][0]["new_path"] == "src/cache.py"
    assert report["warnings"]


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"hello",
        b"\xff",
        b"diff --git a/a b/b\n",
        PATCH.replace(b"@@ -1", b"@@ -8,9"),
        PATCH.replace(b"src/cache.py", b"../outside.py"),
        PATCH.replace(b"src/cache.py", b"/private/x.py"),
        b"diff --git a/a b/a\nBinary files a/a and b/a differ\n",
    ],
)
def test_invalid_patch(data: bytes) -> None:
    result = upload(data)
    assert result.status_code == 422
    assert "private" not in result.text


def test_limits_and_missing_fields() -> None:
    assert upload(name="script.exe").status_code == 415
    assert upload(name="../secret.patch").status_code == 422
    assert upload(b"a" * (web.MAX_DIFF + 1)).status_code == 413
    assert upload(issue="i" * (web.MAX_ISSUE + 1)).status_code == 413
    assert client.post("/api/analyze", content=iter([b"a" * web.MAX_BODY, b"x"])).status_code == 413
    assert client.post("/api/analyze").status_code == 422


def test_engine_error_is_private_and_upload_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    from starlette.datastructures import UploadFile

    handles = []
    original = UploadFile.close

    async def close(file: UploadFile) -> None:
        await original(file)
        handles.append(file.file.closed)

    def fail(*args: object) -> None:
        raise RuntimeError("PRIVATE_DIAGNOSTIC")

    monkeypatch.setattr(UploadFile, "close", close)
    monkeypatch.setattr(web, "analyze_diff", fail)
    response = upload()
    assert response.status_code == 500
    assert "PRIVATE_DIAGNOSTIC" not in response.text
    assert handles == [True]


def test_health_docs_and_cors() -> None:
    assert client.get("/health").json()["status"] == "ok"
    assert "/api/analyze" in client.get("/openapi.json").json()["paths"]
    origin = os.getenv("FRONTEND_ORIGIN", "http://127.0.0.1:5173").rstrip("/")
    for value, status in [(origin, 200), ("https://invalid.example", 400)]:
        response = client.options(
            "/api/analyze", headers={"Origin": value, "Access-Control-Request-Method": "POST"}
        )
        assert response.status_code == status


@pytest.mark.parametrize("path", ["src/upload.py", "src/uploads/handler.py"])
def test_upload_word_survives_draft(path: str) -> None:
    response = upload(
        PATCH.replace(b"src/cache.py", path.encode()), issue="## Problem\nFile upload fails"
    )
    assert response.status_code == 200
    report = response.json()
    draft = report["draft"]["pr_draft"]
    assert draft["problem_statement"] == "File upload fails"
    assert draft["files"][0]["new_path"] == path
    assert {f["file_path"] for f in report["review"]} == {path}
    assert path.replace(".", r"\.") in report["markdown"]
    assert "File upload fails" in report["markdown"]


def test_native_git_space_and_unicode_headers(tmp_path: Path) -> None:
    # Keep Git configuration and the fixture index independent of the checkout.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def git(*args: str) -> bytes:
        return subprocess.run(
            ["git", "-c", "core.quotePath=true", "-c", "core.autocrlf=false", *args],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            check=True,
            timeout=10,
        ).stdout

    git("init", "-q")
    for path in ("edit file.py", "remove file.py", "café file.py"):
        (tmp_path / path).write_bytes(b"old\n")
    git("add", "--all")
    (tmp_path / "edit file.py").write_bytes(b"new\n")
    (tmp_path / "café file.py").write_bytes(b"new\n")
    (tmp_path / "remove file.py").unlink()
    (tmp_path / "add file.py").write_bytes(b"hello\n")
    git("add", "-N", "--", "add file.py")
    patch = git(
        "diff",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--src-prefix=a/",
        "--dst-prefix=b/",
    )
    assert b"+++ b/edit file.py\t\n" in patch
    assert b'+++ "b/caf' in patch
    response = upload(patch)
    assert response.status_code == 200
    assert {
        (f["old_path"], f["new_path"], f["change_type"])
        for f in response.json()["draft"]["pr_draft"]["files"]
    } == {
        (None, "add file.py", "added"),
        ("edit file.py", "edit file.py", "modified"),
        ("café file.py", "café file.py", "modified"),
        ("remove file.py", None, "deleted"),
    }


RENAME = (
    b"diff --git a/old name b/new name\nsimilarity index 90%\n"
    b"rename from old name\nrename to new name\n"
)
EDIT = b"--- a/old name\t\n+++ b/new name\t\n@@ -1 +1 @@\n-before\n+after\n"


@pytest.mark.parametrize(
    "patch", [RENAME, RENAME + EDIT, RENAME + EDIT + b"\\ No newline at end of file\n"]
)
def test_consistent_rename(patch: bytes) -> None:
    response = upload(patch)
    assert response.status_code == 200
    file = response.json()["draft"]["pr_draft"]["files"][0]
    assert (file["old_path"], file["new_path"], file["change_type"]) == (
        "old name",
        "new name",
        "renamed",
    )


@pytest.mark.parametrize(
    "patch",
    [
        PATCH.replace(b"a/src/cache.py b/src/cache.py", b"a/private b/private"),
        PATCH.replace(b"+++ b/src/cache.py", b"+++ b/private"),
        PATCH.replace(b"--- a/src/cache.py", b"--- /dev/null"),
        PATCH.replace(b"+++ b/src/cache.py", b"+++ /dev/null"),
        PATCH.replace(b"--- a/src/cache.py\n+++ b/src/cache.py", b"--- /dev/null\n+++ /dev/null"),
        PATCH.replace(b"--- ", b"new file mode 100644\n--- "),
        PATCH.replace(b"--- ", b"--- a/private\n--- "),
        PATCH.replace(b"src/cache.py", b"private\tfile"),
        PATCH + b"unexpected private record\n",
        PATCH + b"--- a/private\n+++ b/private\n",
        PATCH + b"\\ No newline at end of file private\n",
        RENAME.replace(b"rename from old name", b"rename from private"),
        RENAME.replace(b"rename to new name\n", b""),
        RENAME + EDIT.replace(b"+++ b/new name", b"+++ b/private"),
        RENAME + b"private\n",
    ],
)
def test_contradictory_or_unsupported_metadata(patch: bytes) -> None:
    response = upload(patch)
    assert response.status_code == 422
    assert "private" not in response.text.lower()
