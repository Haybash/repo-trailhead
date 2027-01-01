"""Render a quiz: put a checked quiz.json bank, the atlas's map.svg and the page template
together into one self-contained quiz.html.

Library only: `trailhead quiz render` checks the bank first (check_quiz.split_problems), drops
the questions that fail (Q16) and calls `write_page` with the rest. Python standard library
only. The page draws 10 questions per session from the bank (Q4, Q6); nothing is generated
while someone takes the quiz.
"""

from __future__ import annotations

import base64
import html
import json
import os
import re
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree

from check_quiz import BOX_ANSWER_KINDS, LEVELS, SESSION_SIZE, map_boxes
from render import pages_links

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "template"
ATLAS_CSS = Path(__file__).resolve().parents[2] / "repo-atlas" / "template" / "map.css"
PLACEHOLDER = re.compile(r"__(TITLE|REPO_NAME|LEVELS|ATLAS_CSS|CSS|JS|DATA)__")
SVG_NS = "{http://www.w3.org/2000/svg}"
DARK_MEDIA = "@media (prefers-color-scheme:dark){"  # how render.py's map.svg opens its dark colours
LEVEL_BLURBS = {
    "newcomer": "The main parts and how they connect.",
    "contributor": "Which part owns which files, and what sits inside each part.",
    "maintainer": "Anything on the map, at any depth.",
}


class QuizRenderError(Exception):
    """The page can't be rendered; the message says why."""


def box_positions(svg_text: str) -> tuple[float, float, dict[str, dict]]:
    """Read map.svg (as render.py writes it): its width and height, and the rectangle of each
    top-screen box, by box id (`<g data-node>`'s first `<rect>`)."""
    try:
        root = ElementTree.fromstring(svg_text)
    except ElementTree.ParseError as err:
        raise QuizRenderError(f"map.svg is not well-formed SVG ({err}); re-draw the atlas with `trailhead render`") from err
    try:
        width, height = float(root.get("width", "")), float(root.get("height", ""))
    except ValueError as err:
        raise QuizRenderError("map.svg has no numeric width and height; re-draw the atlas with `trailhead render`") from err
    boxes = {}
    for group in root.iter(f"{SVG_NS}g"):
        node_id = group.get("data-node")
        rect = group.find(f"{SVG_NS}rect")
        if node_id and rect is not None:
            boxes[node_id] = {key: round(float(rect.get(key, "0")), 1) for key in ("x", "y", "width", "height")}
    if not boxes:
        raise QuizRenderError("map.svg names no boxes (it was drawn by an older repo-atlas); "
                              "re-draw the atlas with `trailhead render`")
    return width, height, boxes


def themed_images(svg_text: str) -> dict[str, str]:
    """The map picture as two `data:` URLs, one with light and one with dark colours, so the
    page's colour switch can pick one (an `<img>` only sees the system setting)."""
    if DARK_MEDIA not in svg_text:
        raise QuizRenderError("map.svg has no dark colours; re-draw the atlas with `trailhead render`")
    light = svg_text.replace(DARK_MEDIA, "@media not all{", 1)
    dark = svg_text.replace(DARK_MEDIA, "@media all{", 1)

    def url(text: str) -> str:
        return "data:image/svg+xml;base64," + base64.b64encode(text.encode("utf-8")).decode("ascii")

    return {"light": url(light), "dark": url(dark)}


def top_boxes(map_data: dict) -> dict[str, str]:
    """Each box id → the top-screen box it sits in (itself for a top-screen box): the box the
    picture can highlight, since map.svg shows the top screen only."""
    found = {}

    def walk(screen: dict, top: str | None) -> None:
        for node in screen.get("nodes", []):
            found[node["id"]] = top or node["id"]
            children = node.get("children") or {}
            if children.get("nodes"):
                walk(children, top or node["id"])

    walk(map_data, None)
    return found


def source_link(path: str, repo_root: Path, out_dir: Path) -> str:
    """The URL from `out_dir` to `path` in `repo_root`, as the atlas page links (D23)."""
    return quote(Path(os.path.relpath(repo_root / path, out_dir)).as_posix())


def source_entry(path: str, repo_root: Path, out_dir: Path, pages: dict[str, str]) -> dict:
    """One source as the page shows it: its path, relative `url` and, when it has one, `pages`."""
    entry = {"path": path, "url": source_link(path, repo_root, out_dir)}
    if path in pages:
        entry["pages"] = pages[path]
    return entry


def page_questions(questions: list[dict], map_data: dict, repo_root: Path, out_dir: Path,
                   forge: dict | None = None) -> list[dict]:
    """The questions as the page shows them: box options turned into box labels, sources into
    links, and the box to highlight on the picture (the question's box, or the top-screen box
    holding it). A source outside `docs/` in a repo on GitHub or GitLab (`forge`, see
    render.repo_forge) also gets `pages`, its forge link at the map's commit, which the page uses
    when served from a web address, such as Pages (D24, D25)."""
    pages = pages_links([path for q in questions for path in q["sources"]], repo_root, forge,
                        map_data["repo"].get("commit"))
    boxes = map_boxes(map_data)
    tops = top_boxes(map_data)
    shown = []
    for question in questions:
        box = boxes[question["box_id"]]
        top = tops[question["box_id"]]
        options = question["options"]
        if question["kind"] in BOX_ANSWER_KINDS:
            options = [boxes[option].node["label"] for option in options]
        shown.append({
            "id": question["id"],
            "level": question["level"],
            "prompt": question["prompt"],
            "options": options,
            "path_options": question["kind"] not in BOX_ANSWER_KINDS,
            "answer": question["answer"],
            "explain": question["explain"],
            "sources": [source_entry(path, repo_root, out_dir, pages) for path in question["sources"]],
            "box": box.node["label"],
            "highlight": top,
            "inside": boxes[top].node["label"] if top != question["box_id"] else None,
        })
    return shown


def empty_levels(questions: list[dict]) -> list[str]:
    """The levels with no questions; with any, the bank gets no page (Q16)."""
    used = {question["level"] for question in questions}
    return [level for level in LEVELS if level not in used]


def levels_html(questions: list[dict]) -> str:
    """The level pick: one radio per level, with its question count, newcomer checked (Q6)."""
    items = []
    for level in LEVELS:
        count = sum(1 for question in questions if question["level"] == level)
        asked = min(count, SESSION_SIZE)
        checked = " checked" if level == LEVELS[0] else ""
        items.append(
            f'<label class="level"><input type="radio" name="level" value="{level}"{checked}>'
            f'<span class="level-name">{level.capitalize()}</span>'
            f'<span class="level-blurb">{html.escape(LEVEL_BLURBS[level])}</span>'
            f'<span class="level-count">{asked} question{"s" if asked != 1 else ""}</span></label>'
        )
    return "".join(items)


def data_json(questions: list[dict], images: dict[str, str], width: float, height: float,
              boxes: dict[str, dict], atlas_link: str) -> str:
    """The page's embedded data. Every `<` is escaped, so no text can end the script."""
    text = json.dumps({"questions": questions, "images": images, "width": width, "height": height,
                       "boxes": boxes, "session": SESSION_SIZE, "atlas": atlas_link},
                      ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c")


def render_page(questions: list[dict], map_data: dict, svg_text: str, repo_root: Path, out_dir: Path,
                atlas_dir: Path, template_dir: Path = TEMPLATE_DIR, forge: dict | None = None,
                atlas_version: str = "") -> str:
    """Return the finished quiz.html text for `questions`, which passed the check. `forge` is
    the repo's GitHub or GitLab record (render.repo_forge), for the links used on Pages (D24,
    D25). `atlas_version` is the optional query string for the map on Pages. Raises
    QuizRenderError when a level has no questions or map.svg lacks a box they need."""
    empty = empty_levels(questions)
    if empty:
        raise QuizRenderError(f"the {', '.join(empty)} level(s) have no questions, so there is no page to "
                              "write (Q16); add questions for every level and rerun the skill")
    width, height, boxes = box_positions(svg_text)
    shown = page_questions(questions, map_data, repo_root, out_dir, forge)
    missing = sorted({q["highlight"] for q in shown} - set(boxes))
    if missing:
        raise QuizRenderError(f"map.svg has no box for {', '.join(missing)}; re-draw the atlas with `trailhead render`")
    try:
        page = (template_dir / "quiz.html").read_text(encoding="utf-8")
        css = (template_dir / "quiz.css").read_text(encoding="utf-8")
        script = (template_dir / "quiz.js").read_text(encoding="utf-8")
        atlas_css = ATLAS_CSS.read_text(encoding="utf-8")
    except OSError as err:
        raise QuizRenderError(f"page template missing: {err}") from err
    name = map_data["repo"]["name"]
    atlas_link = quote(Path(os.path.relpath(atlas_dir / "map.html", out_dir)).as_posix()) + atlas_version
    values = {
        "TITLE": html.escape(f"{name}: quiz"),
        "REPO_NAME": html.escape(name),
        "LEVELS": levels_html(questions),
        "ATLAS_CSS": atlas_css,
        "CSS": css,
        "JS": script,
        "DATA": data_json(shown, themed_images(svg_text), width, height,
                          {key: boxes[key] for key in sorted({q["highlight"] for q in shown})}, atlas_link),
    }
    # One pass, so text from the repo can never be taken for a placeholder.
    return PLACEHOLDER.sub(lambda match: values[match.group(1)], page)


def write_page(questions: list[dict], map_data: dict, svg_text: str, repo_root: Path, out_dir: Path,
               atlas_dir: Path, forge: dict | None = None, atlas_version: str = "") -> Path:
    """Write quiz.html with the optional map version for Pages. Return its path."""
    page = render_page(questions, map_data, svg_text, repo_root, out_dir, atlas_dir, forge=forge,
                       atlas_version=atlas_version)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "quiz.html"
    path.write_text(page, encoding="utf-8")
    return path
