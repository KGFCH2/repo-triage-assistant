"""Optional HTTP boundary for analysis of uploaded Git patches."""

import json
import os
from dataclasses import asdict
from pathlib import Path, PureWindowsPath
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from repo_triage import __version__
from repo_triage.analysis import generate_pr_draft, match_issue_to_diff, understand_issue
from repo_triage.analysis.issue import redact_absolute_paths, shareable_issue_warning
from repo_triage.domain.models import DiffResult, IssueDescription
from repo_triage.git.diff import DiffParseError, parse_unified_diff
from repo_triage.output.pr_template import render_pr_draft_json, render_pr_draft_markdown
from repo_triage.review.engine import analyze_diff

MAX_DIFF = 512 * 1024
MAX_BODY = MAX_DIFF + 64 * 1024
MAX_ISSUE = 10_000
LIMITATION = "Uploaded patch only. Repository guidance, Git state and test results are unavailable."


class UploadLimit:
    """Bound the entire stream before multipart parsing, including chunked bodies."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        body = bytearray()
        async for chunk in Request(scope, receive).stream():
            if len(body) + len(chunk) > MAX_BODY:
                response = JSONResponse({"detail": "Upload exceeds the request limit."}, 413)
                return await response(scope, receive, send)
            body.extend(chunk)

        async def replay() -> Message:
            data = bytes(body)
            body.clear()
            return {"type": "http.request", "body": data, "more_body": False}

        await self.app(scope, replay, send)


app = FastAPI(title="Repo Triage Assistant", version=__version__)
app.add_middleware(UploadLimit)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://127.0.0.1:5173").rstrip("/")],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def invalid_form(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse({"detail": "Provide a diff file and optional issue text."}, 422)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = "Invalid multipart upload." if exc.status_code == 400 else exc.detail
    return JSONResponse({"detail": detail}, exc.status_code, headers={"Cache-Control": "no-store"})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


def _check_path(path: str) -> None:
    if (
        not path
        or len(path) > 512
        or not path.isprintable()
        or PureWindowsPath(path).anchor
        or any(part in {"", ".", ".."} for part in path.replace("\\", "/").split("/"))
        or redact_absolute_paths(path) != path
    ):
        raise HTTPException(422, "Only safe repository-relative paths are supported.")


def _parse(data: bytes) -> DiffResult:
    if len(data) > MAX_DIFF:
        raise HTTPException(413, "Diff exceeds 512 KiB.")
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n")
        if not text.startswith("diff --git ") or "\0" in text:
            raise DiffParseError("Invalid patch")
        files = parse_unified_diff(
            text, max_bytes=MAX_DIFF, max_files=100, max_lines=12000, strict_headers=True
        )
    except ValueError:
        raise HTTPException(
            422, "Use a complete UTF-8 Git unified diff with valid hunks."
        ) from None
    for file in files:
        for path in (file.old_path, file.new_path):
            if path is not None:
                _check_path(path)
        if file.is_binary or not (file.hunks or file.change_type == "renamed"):
            raise HTTPException(
                422,
                "Upload text changes or renames only. Binary and empty patches are unsupported.",
            )
    # The draft redactor treats "." as an absent root, never as user content.
    return DiffResult(Path("."), files, False, None, 0)


@app.post("/api/analyze")
def analyze(
    diff: UploadFile, issue: str = Form("", description="Optional issue, up to 10000 characters")
) -> JSONResponse:
    """Analyze a UTF-8 .diff or .patch up to 512 KiB without repository access."""
    name = diff.filename or ""
    _check_path(name)
    if "/" in name or "\\" in name or not name.lower().endswith((".diff", ".patch")):
        raise HTTPException(415, "Choose a .diff or .patch file without a directory.")
    if len(issue) > MAX_ISSUE:
        raise HTTPException(413, "Issue exceeds 10,000 characters.")
    try:
        result = _parse(diff.file.read(MAX_DIFF + 1))
        return _report(result, issue.strip())
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(500, "Analysis failed. Try a smaller, complete patch.") from None


def _report(result: DiffResult, text: str) -> JSONResponse:
    issue = understand_issue(IssueDescription(body=text)) if text else None
    if issue and len(issue.acceptance_criteria) > 100:
        raise HTTPException(413, "Limit the issue to 100 acceptance criteria.")
    review = analyze_diff(result)
    if len(review.findings) > 500:
        raise HTTPException(413, "Too many findings. Split the patch into smaller changes.")
    alignment = match_issue_to_diff(issue, result) if issue else None
    draft = generate_pr_draft(result, issue=issue, review_report=review)
    fields: dict[str, Any] | None = None
    if issue:
        fields = {
            "problem_statement": issue.problem_statement,
            "expected_behavior": issue.expected_behavior,
            "actual_behavior": issue.actual_behavior,
            "reproduction_steps": issue.reproduction_steps,
            "acceptance_criteria": issue.acceptance_criteria,
            "keywords": issue.relevant_keywords,
            "files": issue.potentially_affected_files,
            "modules": issue.potentially_affected_modules,
            "warnings": [shareable_issue_warning(w) for w in issue.warnings],
        }
    return JSONResponse(
        {
            "review": [asdict(f) for f in review.findings],
            "issue": fields,
            "alignment": asdict(alignment) if alignment else None,
            "warnings": [LIMITATION, *draft.warnings],
            "markdown": render_pr_draft_markdown(draft),
            "draft": json.loads(render_pr_draft_json(draft)),
        },
        headers={"Cache-Control": "no-store"},
    )
