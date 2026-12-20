# Local-First Repo Triage & PR Prep Assistant

A local-first CLI for inspecting Git repositories. The first command reports repository identity and working-tree status without modifying repository files or Git state.

## Install

```sh
python -m pip install -e ".[dev]"
```

## Usage

```sh
repo-triage --help
repo-triage --version
repo-triage repo inspect
repo-triage repo inspect PATH
```

Inspection reports the repository root and name, current branch or detached HEAD, short commit hash, and staged, unstaged, and untracked change counts. When `PATH` is nested in a working tree, the command resolves and reports the repository root.
