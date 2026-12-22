"""Typed review results independent of CLI rendering."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypeAlias

ReviewSeverity: TypeAlias = Literal["error", "warning", "info"]


@dataclass(frozen=True, slots=True)
class ReviewFinding:
    """One deterministic finding with a concise provenance trail."""

    rule_id: str
    severity: ReviewSeverity
    message: str
    file_path: str | None
    line_number: int | None
    evidence: str
    explanation: str


@dataclass(frozen=True, slots=True)
class ReviewReport:
    """Stable findings and non-fatal context warnings for one diff review."""

    repository_root: Path
    findings: tuple[ReviewFinding, ...]
    warnings: tuple[str, ...] = ()
    diff_fingerprint: str | None = None

    @property
    def error_count(self) -> int:
        """Number of error-severity findings."""
        return sum(finding.severity == "error" for finding in self.findings)

    @property
    def warning_count(self) -> int:
        """Number of warning-severity findings."""
        return sum(finding.severity == "warning" for finding in self.findings)

    @property
    def info_count(self) -> int:
        """Number of informational findings."""
        return sum(finding.severity == "info" for finding in self.findings)
