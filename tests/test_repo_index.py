"""Tests that docs/REPO_INDEX.md matches this repo's folders and that README.md and AGENTS.md link to it.
They can't judge whether a row's description is true."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote

REPO = Path(__file__).resolve().parents[1]
INDEX = "docs/REPO_INDEX.md"
ROADMAP = "docs/ROADMAP.md"


def visible(text: str) -> str:
    """Return the text without HTML comments and code blocks, where a reader sees no table or link."""
    return re.sub(r"(?ms)<!--.*?-->|^ *(```|~~~).*?^ *\1", "", text)


def local_links(text: str) -> list[str]:
    """Return the local Markdown link targets a reader can click, without titles and anchors."""
    prose = re.sub(r"`[^`\n]*`", "code", visible(text))
    targets = re.findall(r'(?<!!)\[[^]]+\]\(([^)\s]+)(?: +"[^"]*")?\)', prose)
    return [os.path.normpath(unquote(target.partition("#")[0])) for target in targets if ":" not in target]


def table_cells(line: str) -> list[str]:
    """Return the cells of a table row that starts and ends with a pipe."""
    return [cell.strip() for cell in line.split("|")][1:-1]


def index_problems(root: Path, files: list[str]) -> list[str]:
    """Compare the index with the links to it and the folders that hold the given files.

    Each folder needs its own row or a row for a folder above it. The root row covers only root files.
    """
    problems = [f"{name} does not link to {INDEX}" for name in ("README.md", "AGENTS.md")
                if INDEX not in local_links((root / name).read_text(encoding="utf-8"))]
    if ROADMAP not in files:
        problems.append(f"missing {ROADMAP}")
    if "ROADMAP.md" in files:
        problems.append("a second roadmap in the root")
    folders = {parent for name in files for parent in Path(name).parents}
    listed, text = set(), []
    for block in re.split(r"\n\s*\n", visible((root / INDEX).read_text(encoding="utf-8"))):
        lines = [line.strip() for line in block.strip().splitlines()]
        if not lines or not lines[0].startswith("|"):
            text.append(block)
            continue
        if table_cells(lines[0]) != ["Group", "Directory", "Contents"] or \
                not re.fullmatch(r"\|( *:?-+:? *\|){3}", "".join(lines[1:2])):
            problems.append("table needs Group, Directory and Contents headings: " + lines[0])
        for row in lines[2:]:
            cells = table_cells(row)
            name = len(cells) == 3 and all(cells) and re.fullmatch(r"\[`([^`]+/)`\]\([^)]+\)", cells[1])
            if not name:
                problems.append("row needs a group, one folder link and contents: " + row)
                continue
            folder = Path(name[1])
            listed.add(folder)
            text.append(cells[2])
            if local_links(cells[1]) != [os.path.relpath(folder, Path(INDEX).parent)]:
                problems.append(f"link for {name[1]} goes elsewhere: {cells[1]}")
            if folder not in folders:
                problems.append(f"lists missing {name[1]}")
    problems += [f"links to missing {target}" for target in local_links("\n\n".join(text))
                 if not (root / INDEX).parent.joinpath(target).exists()]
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
        files = ["README.md", "AGENTS.md", INDEX, ROADMAP, "src/app/main.py"]
        link = f"[Repository index]({INDEX})\n"
        cases = (
            ("correct", {}, files, []),
            ("no README link", {"README.md": f"See {INDEX}\n"}, files, [f"README.md does not link to {INDEX}"]),
            ("other AGENTS.md link", {"AGENTS.md": "[map](docs/MAP.md)\n"}, files,
             [f"AGENTS.md does not link to {INDEX}"]),
            ("hidden link", {"AGENTS.md": f"<!-- {link} -->\n"}, files, [f"AGENTS.md does not link to {INDEX}"]),
            ("link in a code block", {"AGENTS.md": f"~~~\n{link}~~~\n"}, files,
             [f"AGENTS.md does not link to {INDEX}"]),
            ("link without words", {"AGENTS.md": f"[]({INDEX})\n"}, files, [f"AGENTS.md does not link to {INDEX}"]),
            ("same link written another way", {"README.md": f'[Index](./{INDEX}#folders "Folders")\n'}, files, []),
            ("no roadmap", {}, [name for name in files if name != ROADMAP], [f"missing {ROADMAP}"]),
            ("two roadmaps", {}, files + ["ROADMAP.md"], ["a second roadmap in the root"]),
            ("hidden index", {INDEX: f"<!--\n\n{good}\n-->\n"}, files,
             ["misses ./", "misses docs/", "misses src/app/"]),
            ("padded headings", {INDEX: good.replace("| Directory |", "| Directory  |")}, files, []),
            ("nested folder without a row", {INDEX: head + root_row + docs_row}, files, ["misses src/app/"]),
            ("root files without a row", {INDEX: head + docs_row + source_row}, files, ["misses ./"]),
            ("new folder", {}, files + ["tools/run.py"], ["misses tools/"]),
            ("removed folder", {}, files[:-1], ["lists missing src/"]),
            ("link to another folder", {INDEX: good.replace("(../src/)", "(src/)")}, files,
             ["link for src/ goes elsewhere: [`src/`](src/)"]),
            ("folder name with a space", {INDEX: good + "| A | [`my notes/`](../my%20notes/) | B |\n"},
             files + ["my notes/a.md"], []),
            ("row without a link", {INDEX: good + "| Source | src/ | Source |\n"}, files,
             ["row needs a group, one folder link and contents: | Source | src/ | Source |"]),
            ("broken link with a space after the row", {INDEX: good + "| Source | [`src/app/`] | App | \n"}, files,
             ["row needs a group, one folder link and contents: | Source | [`src/app/`] | App |"]),
            ("row without a group", {INDEX: good + "| | [`src/app/`](../src/app/) | App |\n"}, files,
             ["row needs a group, one folder link and contents: | | [`src/app/`](../src/app/) | App |"]),
            ("row without contents", {INDEX: good + "| Source | [`src/app/`](../src/app/) |  |\n"}, files,
             ["row needs a group, one folder link and contents: | Source | [`src/app/`](../src/app/) |  |"]),
            ("row with a fourth cell", {INDEX: good + "|| Source | [`src/app/`](../src/app/) | App |\n"}, files,
             ["row needs a group, one folder link and contents: || Source | [`src/app/`](../src/app/) | App |"]),
            ("broken line under the headings", {INDEX: good.replace("|---|---|---|", "|broken|")}, files,
             ["table needs Group, Directory and Contents headings: | Group | Directory | Contents |"]),
            ("broken link in the contents", {INDEX: good.replace("| Guides |\n", "| [Guide](gone.md) |\n")}, files,
             ["links to missing gone.md"]),
            ("broken link in the text", {INDEX: "See the [guide](gone.md).\n\n" + good}, files,
             ["links to missing gone.md"]),
            ("two tables", {INDEX: head + root_row + docs_row + "\n## Source\n\n" + head + source_row}, files, []),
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
