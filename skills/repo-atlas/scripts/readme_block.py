"""Plan the trailhead block at the top of a mapped repo's README: bold links to the map and the
quiz, and the map picture.

`trailhead readme <repo>` uses this (D26). It plans, and never writes: the command shows the
change as a diff, asks, and writes the README itself. The block sits between two markers, so a
later run replaces it and nothing else:

    <!-- trailhead:start -->
    **See how this repo's parts fit together: [open the repo map →](docs/repo-atlas/map.html)**

    **Test what you know about this repo: [take the quiz →](docs/repo-quiz/quiz.html)**

    [![Map of this repo](docs/repo-atlas/map.svg)](docs/repo-atlas/map.html)
    <!-- trailhead:end -->

The quiz line is there only when `docs/repo-quiz/quiz.html` exists. Links go to the Pages site
when one is named (or found in the README's current map link), since GitHub and GitLab show a
linked `.html` file as source code; otherwise they are paths from the README's folder. The
picture is always a path, so it shows in the README itself.

Where the block goes: in place of the old block; else in place of the one map picture line the
README already has (`[![...](...map.svg)](...)`); else after the first level-1 heading; else at
the top. A ReadmeError stops the plan, and nothing is changed: no top README, no drawn map, a
marker without its partner, or more than one block or map picture.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import render

START = "<!-- trailhead:start -->"
END = "<!-- trailhead:end -->"
QUIZ_PAGE = Path("docs") / "repo-quiz" / "quiz.html"  # the only quiz the atlas links to (Q2)
README_NAMES = ("readme.md", "readme.markdown")
PICTURE_LINE = re.compile(r"^\[!\[[^\]\n]*\]\(([^)\s]*map\.svg)\)\]\(([^)\s]+)\)[ \t]*(?=\r?$)", re.M)
TITLE_LINE = re.compile(r"^#[ \t]+\S.*$", re.M)
FENCE = re.compile(r"^[ \t]{0,3}(```|~~~)", re.M)


class ReadmeError(Exception):
    """The README block can't be planned; the message says why and what to do. Nothing changed."""


@dataclass
class ReadmePlan:
    """What `trailhead readme` would do: the README's repo path, its text before and after, and
    where the block went ("unchanged" when the README holds it already)."""
    path: str
    old: str
    new: str
    how: str
    map_link: str
    quiz_link: str | None


def find_readme(tracked: list[str]) -> str:
    """The repo's top README in Markdown, from its tracked paths. Raises ReadmeError if none."""
    found = sorted(path for path in tracked if path.lower() in README_NAMES)
    if not found:
        raise ReadmeError("the repo has no tracked README.md at its root, so there is nowhere to add the links")
    return found[0]


def site_of(link: str, atlas_from_docs: str) -> str | None:
    """The Pages address of the repo's docs/ folder, ending in "/", when `link` is a web address
    of the map page, with or without a generated version query, else None."""
    if not re.match(r"https?://", link):
        return None
    path, _, query = link.partition("?")
    if render.VERSION_QUERY.fullmatch("?" + query):
        link = path
    tail = "map.html" if atlas_from_docs == "." else f"{atlas_from_docs}/map.html"
    return link[:-len(tail)] if link.endswith("/" + tail) else None


def plan_readme(repo_root: Path, readme: str, atlas_dir: Path, site: str | None = None,
                version_links: bool = False) -> ReadmePlan:
    """Plan the block in `readme` (a repo path, see find_readme) for the map drawn in
    `atlas_dir`. `site` is the Pages address of the repo's docs/ folder; without it, the one
    in the README's current map link is kept, if any. Only site links get optional HTML
    versions. Raises ReadmeError if the plan or version lookup fails."""
    root = repo_root.resolve()
    atlas = atlas_dir.resolve()
    for name in ("map.html", "map.svg"):
        if not (atlas / name).is_file():
            raise ReadmeError(f"there is no {name} in {atlas_dir}; draw the map with `trailhead render` first")
    path = root / readme
    text = read_readme(path)
    span = _block_span(text)
    pictures = list(PICTURE_LINE.finditer(text[span[0]:span[1]] if span else text))
    docs = (root / "docs").resolve()
    if site is None and pictures and atlas.is_relative_to(docs):
        site = site_of(pictures[0].group(2), quote(atlas.relative_to(docs).as_posix()))
    folder = path.parent
    quiz = root / QUIZ_PAGE
    map_link = _link(atlas / "map.html", folder, docs, site)
    quiz_link = _link(quiz, folder, docs, site) if quiz.is_file() else None
    if version_links and site:
        try:
            map_link += render.page_version(atlas / "map.html", root)
            if quiz_link:
                quiz_link += render.page_version(quiz, root)
        except render.RenderError as err:
            raise ReadmeError(str(err)) from err
    svg_link = quote(Path(os.path.relpath(atlas / "map.svg", folder)).as_posix())
    ending = "\r\n" if "\r\n" in text else "\n"
    block = ending.join(block_lines(map_link, quiz_link, svg_link))
    if span:
        new, how = text[:span[0]] + block + text[span[1]:], "replaced the trailhead block"
    elif len(pictures) > 1:
        raise ReadmeError(f"{readme} has {len(pictures)} map pictures; keep one, or put the markers "
                          f"{START} and {END} around the one to replace")
    elif pictures:
        line = pictures[0]
        new, how = text[:line.start()] + block + text[line.end():], "replaced the map picture"
    else:
        new, how = _insert(text, block, ending), "added the block under the title"
    if new == text:
        how = "unchanged"
    return ReadmePlan(readme, text, new, how, map_link, quiz_link)


def read_readme(path: Path) -> str:
    """The README's text with its line endings as they are (CRLF stays CRLF)."""
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            return handle.read()
    except (OSError, UnicodeDecodeError) as err:
        raise ReadmeError(f"can't read {path}: {err}") from err


def write_readme(path: Path, text: str) -> None:
    """Write `text` to the README as it is, line endings included."""
    try:
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write(text)
    except OSError as err:
        raise ReadmeError(f"can't write {path}: {err}") from err


def block_lines(map_link: str, quiz_link: str | None, svg_link: str) -> list[str]:
    """The block's lines, markers included: the map line, the quiz line (with a quiz), the picture."""
    lines = [START, f"**See how this repo's parts fit together: [open the repo map →]({map_link})**", ""]
    if quiz_link:
        lines += [f"**Test what you know about this repo: [take the quiz →]({quiz_link})**", ""]
    return lines + [f"[![Map of this repo]({svg_link})]({map_link})", END]


def only_block_changed(before: str, after: str) -> bool:
    """True for an inserted or updated generated block with no edits to the surrounding text."""
    try:
        old, new = _block_span(before), _block_span(after)
    except ReadmeError:
        return False
    if not new:
        return False
    block = after[new[0]:new[1]]
    if not _generated_block(block):
        return False
    if not old:
        return _insert(before, block, "\n") == after
    return (_generated_block(before[old[0]:old[1]]) and
            before[:old[0]] + block + before[old[1]:] == after)


def _generated_block(block: str) -> bool:
    picture = PICTURE_LINE.search(block)
    if not picture:
        return False
    svg, page = picture.groups()
    if not re.search(rf"(?:^|/)map\.html(?:{render.VERSION_QUERY.pattern})?$", page):
        return False
    quiz = re.search(rf"\]\(([^)\s]+/quiz\.html(?:{render.VERSION_QUERY.pattern})?)\)", block)
    return block == "\n".join(block_lines(page, quiz.group(1) if quiz else None, svg))


def _link(page: Path, folder: Path, docs: Path, site: str | None) -> str:
    """A link to `page`: on the Pages site when `site` is given, else a path from `folder`."""
    if site is None:
        return quote(Path(os.path.relpath(page, folder)).as_posix())
    if not page.is_relative_to(docs):
        raise ReadmeError(f"Pages serves only docs/, but {page} is outside it; leave out the site address")
    return (site if site.endswith("/") else site + "/") + quote(page.relative_to(docs).as_posix())


def _block_span(text: str) -> tuple[int, int] | None:
    """Where the block is in `text`, from its start marker to the end of its end marker, or None
    when there is none. Raises ReadmeError for a lone marker or more than one block."""
    starts, ends = text.count(START), text.count(END)
    if starts == ends == 0:
        return None
    if starts != 1 or ends != 1 or text.index(START) > text.index(END):
        raise ReadmeError(f"the README should hold one {START} and, after it, one {END}; it has {starts} "
                          f"and {ends}. Fix the markers by hand, or remove both to start again")
    return text.index(START), text.index(END) + len(END)


def _insert(text: str, block: str, ending: str) -> str:
    """`text` with `block` after its first level-1 heading outside a code block, or at the top."""
    for title in TITLE_LINE.finditer(text):
        if len(FENCE.findall(text[:title.start()])) % 2 == 0:
            head, rest = text[:title.end()].rstrip("\r"), text[title.end():].lstrip("\r\n")
            return f"{head}{ending}{ending}{block}{ending}{ending}{rest}"
    return f"{block}{ending}{ending}{text.lstrip(chr(13) + chr(10))}"
