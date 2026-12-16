"""Turn a folder under tests/fixtures/ into a committed git repo inside a temp folder.

The fixtures are stored as plain folders, because this repo can't hold nested git repos.
Each test copies one into a temp folder and commits it with a fixed author and date.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

TESTS = Path(__file__).resolve().parent
FIXTURES = TESTS / "fixtures"
ROOT = TESTS.parent
FIXTURE_NAMES = ("code-only", "docs-only", "mixed")

# Extra setup per fixture after the commit: a GitHub remote, and a git-ignored file
# that the scanner must never list.
REMOTES = {"mixed": "git@github.com:example-org/weather-digest.git"}
IGNORED_FILES = {"mixed": {"local_config.json": '{"api_token": "not-a-real-token"}\n'}}

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
    "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
}


def git(repo: Path, *args: str) -> str:
    """Run git in `repo` with a fixed identity and no user config; return its output."""
    env = {**os.environ, **GIT_ENV}
    result = subprocess.run(
        ["git", "-C", str(repo), *args], env=env, capture_output=True, text=True, check=True,
    )
    return result.stdout


def make_repo(repo: Path, files: dict[str, str | bytes]) -> Path:
    """Create a git repo at `repo` holding `files` (path → text or bytes), committed."""
    for path, content in files.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding="utf-8")
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", "test")
    return repo


def make_fixture_repo(name: str, parent: Path) -> Path:
    """Copy fixture `name` into `parent`, commit it as a git repo and return the repo path."""
    repo = parent / name
    shutil.copytree(FIXTURES / name, repo)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "fixture")
    if name in REMOTES:
        git(repo, "remote", "add", "origin", REMOTES[name])
    for filename, text in IGNORED_FILES.get(name, {}).items():
        (repo / filename).write_text(text, encoding="utf-8")
    return repo
