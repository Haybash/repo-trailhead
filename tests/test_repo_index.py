"""Tests that docs/REPO_INDEX.md matches this repo's folders and that README.md and AGENTS.md link to it.
They can't judge whether a row's description is true."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
INDEX = "docs/REPO_INDEX.md"


def index_problems(root: Path, files: list[str]) -> list[str]:
    """Compare the index with the links to it and the folders that hold the given files.

    Each folder needs its own row or a row for a folder above it. The root row covers only root files.
    """
    problems = [f"{name} does not link to {INDEX}" for name in ("README.md", "AGENTS.md")
                if f"]({INDEX})" not in (root / name).read_text(encoding="utf-8")]
    folders = {parent for name in files for parent in Path(name).parents}
    listed = set()
    for row in re.findall(r"(?m)^\|(.*)\|$", (root / INDEX).read_text(encoding="utf-8"))[2:]:
        link = re.fullmatch(r"[^|]+\| \[`([^`]+/)`\]\(([^)\s]+)\) \|[^|]+", row)
        if not link:
            problems.append("row needs a group, one folder link and contents:" + row)
            continue
        listed.add(Path(link[1]))
        if Path(os.path.normpath(Path(INDEX).parent / link[2])) != Path(link[1]):
            problems.append(f"link for {link[1]} goes to {link[2]}")
        if Path(link[1]) not in folders:
            problems.append(f"lists missing {link[1]}")
    for folder in {Path(name).parent for name in files}:
        if folder not in listed and not listed & set(folder.parents) - {Path(".")}:
            problems.append(f"misses {folder.as_posix()}/")
    return sorted(problems)


class RepoIndexTest(unittest.TestCase):
    def test_the_index_matches_the_tracked_folders(self):
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, check=True, capture_output=True, text=True)
        self.assertEqual(index_problems(REPO, [name for name in tracked.stdout.split("\0") if name]), [])

    def test_each_problem_is_named(self):
        head = "| Group | Directory | Contents |\n|---|---|---|\n"
        root_row = "| Start | [`./`](../) | Entry points |\n"
        docs_row = "| Guides | [`docs/`](./) | Guides |\n"
        source_row = "| Source | [`src/`](../src/) | Source |\n"
        good = head + root_row + docs_row + source_row
        files = ["README.md", "AGENTS.md", INDEX, "src/app/main.py"]
        link = f"[Repository index]({INDEX})\n"
        cases = (
            ("correct", {}, files, []),
            ("no README link", {"README.md": f"See {INDEX}\n"}, files, [f"README.md does not link to {INDEX}"]),
            ("other AGENTS.md link", {"AGENTS.md": "[map](docs/MAP.md)\n"}, files,
             [f"AGENTS.md does not link to {INDEX}"]),
            ("nested folder without a row", {INDEX: head + root_row + docs_row}, files, ["misses src/app/"]),
            ("root files without a row", {INDEX: head + docs_row + source_row}, files, ["misses ./"]),
            ("new folder", {}, files + ["tools/run.py"], ["misses tools/"]),
            ("removed folder", {}, files[:-1], ["lists missing src/"]),
            ("link not from docs/", {INDEX: good.replace("(../src/)", "(src/)")}, files,
             ["link for src/ goes to src/"]),
            ("row without a link", {INDEX: good + "| Source | src/ | Source |\n"}, files,
             ["row needs a group, one folder link and contents: Source | src/ | Source "]),
        )
        for name, changes, tracked, problems in cases:
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / "docs").mkdir()
                for path, text in {"README.md": link, "AGENTS.md": link, INDEX: good, **changes}.items():
                    (root / path).write_text(text, encoding="utf-8")
                self.assertEqual(index_problems(root, tracked), problems)


if __name__ == "__main__":
    unittest.main()
