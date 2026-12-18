"""Turn a fixture into a committed git repo inside a temp folder.

Two kinds of fixture:
- a folder under tests/fixtures/ (code-only, docs-only, mixed), with its map in
  tests/fixtures/map_<name>.json; the folders are stored plain, because this repo can't hold
  nested git repos, and each test copies one into a temp folder and commits it;
- a made-up map under tests/fixtures/shapes/ (structure only, no real repo's names or text),
  whose repo is built from the map itself: one file for each path it cites, and each quote
  written into its doc.

Repos are committed with a fixed author and date.
"""

from __future__ import annotations

import json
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


SHAPES = FIXTURES / "shapes"
# Every map fixture: name → (fixture folder, or None for a shape built from its map; map file).
# "code-only-session" is the map a fresh Claude Code session wrote in M5 for code-only.
MAP_FIXTURES: dict[str, tuple[str | None, Path]] = {
    "code-only": ("code-only", FIXTURES / "map_code-only.json"),
    "code-only-session": ("code-only", FIXTURES / "map_code-only-session.json"),
    "docs-only": ("docs-only", FIXTURES / "map_docs-only.json"),
    "mixed": ("mixed", FIXTURES / "map_mixed.json"),
    **{path.stem: (None, path) for path in sorted(SHAPES.glob("*.json"))},
}
# Line-check problems a fixture is meant to show. "tangle" (7 boxes, every pair joined: 21
# arrows, so 5 crossings allowed) needs at least 9 crossings in a phone column, whatever the
# order: a column with lanes on both sides is a two-page drawing, and K7 can't be drawn on two
# pages with fewer. It is the fixture for render's failure path.
EXPECTED_LINE_PROBLEMS: dict[str, tuple[str, ...]] = {
    "tangle": ("lines: top screen, narrow, Overview: crossings 9, limit 5, 4 over",),
}
# Line-check problems a shape shows only when its wide views are forced into the column
# (--fallback-layout); its own layout keeps the line rules. "loop-back" (rows that point left
# beat the column) puts four lanes beside the column's right side, with no room for their
# labels between them: a known gap in the column layout, not in the rows.
FALLBACK_LINE_PROBLEMS: dict[str, str] = {
    "loop-back": "lines: top screen, wide, Overview: labels nearer another arrow 1, limit 0, 1 over",
}


def _screens(screen: dict) -> list[dict]:
    """`screen` and every sub-map below it."""
    found = [screen]
    for node in screen.get("nodes", []):
        if node.get("children"):
            found += _screens(node["children"])
    return found


def map_repo_files(map_data: dict) -> dict[str, str]:
    """The files of a repo that holds what `map_data` cites: each source path (a path whose last
    part has no dot after its first character is a folder, given one file), and each quote
    written into its doc."""
    files: dict[str, str] = {}
    quotes: dict[str, list[str]] = {}
    for screen in _screens(map_data):
        for node in screen["nodes"]:
            for path in node["sources"]:
                last = path.rstrip("/").rsplit("/", 1)[-1]
                if "." in last[1:]:
                    files.setdefault(path, f"# {last}\n\nPart of the made-up {map_data['repo']['name']} repo.\n")
                else:
                    files[f"{path.rstrip('/')}/main.txt"] = "placeholder\n"
            if node.get("quote"):
                doc = node["quote"]["source"].split("#")[0]
                quotes.setdefault(doc, []).append(node["quote"]["text"])
    for item in map_data.get("skipped", []):
        files.setdefault(item["path"], "placeholder\n")
    for doc, texts in quotes.items():
        files[doc] = f"# {doc}\n\n" + "\n\n".join(texts) + "\n"
    return files


def make_map_fixture(name: str, parent: Path) -> tuple[Path, dict]:
    """The repo of map fixture `name`, committed in `parent`, and the fixture's map (its commit
    not yet filled in)."""
    folder, map_path = MAP_FIXTURES[name]
    map_data = json.loads(map_path.read_text("utf-8"))
    if folder is not None:
        return make_fixture_repo(folder, parent), map_data
    return make_repo(parent / name, map_repo_files(map_data)), map_data
