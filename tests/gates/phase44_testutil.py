"""Shared hermetic helpers for the Phase 44 tests (no network, no private evidence)."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import List


def git(repo: Path, *args: str) -> str:
    """Run git in a test repository with an argument list and return stdout text."""
    done = subprocess.run(["git"] + list(args), cwd=str(repo), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=True, timeout=60)
    return done.stdout.decode("utf-8")


def make_temp_repo(path: Path) -> Path:
    """Create an empty repository at path with repo-local identity and signing disabled.

    Only the test repository's own config is touched; global config, hooks and signing of
    the host are never read or changed beyond a repo-local override.
    """
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q")
    git(path, "config", "user.name", "Phase 44 Test")
    git(path, "config", "user.email", "test@example.com")
    git(path, "config", "commit.gpgsign", "false")
    git(path, "config", "core.hooksPath", str(path / ".no-hooks"))
    return path


def commit_files(repo: Path, files: List[str], message: str) -> str:
    """Write each relative file with fixed text, commit them and return the full hash."""
    for name in files:
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("content of %s for %s\n" % (name, message))
        git(repo, "add", "--", name)
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()
