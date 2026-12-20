"""Smoke tests for the package scaffold."""

import repo_triage


def test_package_imports() -> None:
    """The source package is importable and identifies itself correctly."""
    assert repo_triage.__name__ == "repo_triage"
    assert repo_triage.__doc__
