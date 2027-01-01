"""Render a map: put map.json, layout.json and the Lucide icons it uses into the page
template, giving one self-contained map.html, plus map.svg (the wide Overview of the top
screen, as a still image for READMEs).

Library only: `trailhead render` runs `layout.mjs` first and then calls `write_outputs`.
Python standard library only; ELK never runs here and none of its code reaches the page.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
from datetime import date
from pathlib import Path
from urllib.parse import quote, unquote

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "template"
PLACEHOLDER = re.compile(r"__(TITLE|REPO_NAME|REPO_PURPOSE|QUIZ_LINK|SNAPSHOT|GENERATED|OUTLINE|ICONS|CSS|JS|DATA)__")
ALWAYS_ICONS = {"layers"}  # the "has its own map" badge
PAGE_DATA = re.compile(r'<script type="application/json" id="trailhead-data">(.*?)</script>', re.S)


class RenderError(Exception):
    """The page can't be rendered; the message says what is missing."""


# --- Data the page needs ------------------------------------------------------


def screens(map_data: dict) -> dict[str, dict]:
    """Every screen with boxes: "_root" for the top, else the id of the node owning it."""
    found = {"_root": map_data}

    def walk(screen: dict) -> None:
        for node in screen["nodes"]:
            children = node.get("children") or {}
            if children.get("nodes"):
                found[node["id"]] = children
                walk(children)

    walk(map_data)
    return found


def all_nodes(map_data: dict) -> list[dict]:
    """Every node in the map, sub-maps included, top screen first."""
    return [node for screen in screens(map_data).values() for node in screen["nodes"]]


def link_targets(map_data: dict, repo_root: Path, out_dir: Path) -> dict[str, str]:
    """Map every `sources` path and `quote.source` in the map to the URL the page links to: the
    path from `out_dir`, the folder the page is written to, to the file or folder in
    `repo_root`, even when the repo is on GitHub (D23). A `#heading` on a quote source is kept
    as the URL's fragment. The links hold only while the page stays in `out_dir`.
    """
    paths = set()
    for node in all_nodes(map_data):
        paths.update(node["sources"])
        if node.get("quote"):
            paths.add(node["quote"]["source"])
    links = {}
    for target in sorted(paths):
        path, _, anchor = target.partition("#")
        fragment = f"#{anchor}" if anchor else ""
        relative = os.path.relpath(repo_root / path, out_dir)
        links[target] = quote(Path(relative).as_posix()) + fragment
    return links


def repo_forge(facts_repo: dict) -> dict | None:
    """The repo's forge record from facts.json's `repo`: its `forge` ({"kind": "github" or
    "gitlab", "url": ""}), or, in an older facts.json that has none, its `github_url` as a
    GitHub forge. None when the repo is on neither."""
    forge = facts_repo.get("forge")
    if isinstance(forge, dict) and forge.get("kind") in ("github", "gitlab") and forge.get("url"):
        return forge
    github = facts_repo.get("github_url")
    return {"kind": "github", "url": github} if github else None


def forge_url(forge: dict, kind: str, commit: str, path: str = "") -> str:
    """The address of `path` at `commit` on the forge: `kind` is "blob" (a file), "tree" (a
    folder) or "commit" (the commit itself, with no path). GitLab puts `/-/` before the kind."""
    marker = "/-/" if forge["kind"] == "gitlab" else "/"
    tail = f"/{quote(path)}" if path else ""
    return f"{forge['url']}{marker}{kind}/{quote(commit)}{tail}"


VERSION_QUERY = re.compile(r"\?v=[0-9a-f]{16}")


def page_version(page: Path, repo_root: Path) -> str:
    """Return a query string based on the exact HTML bytes. Refuse links out of the published tree."""
    try:
        docs = repo_root.resolve() / "docs"
        if not page.resolve().is_relative_to(docs):
            raise RenderError(f"can't version {page} outside the repo's docs/ folder")
        return "?v=" + hashlib.sha256(page.read_bytes()).hexdigest()[:16]
    except (OSError, RuntimeError) as err:
        raise RenderError(f"can't read {page} to version its link: {err}") from err


def pages_links(targets: list[str], repo_root: Path, forge: dict | None, commit: str | None) -> dict[str, str]:
    """Map each target in `targets` (a path, maybe with a `#heading`) that lies outside the
    repo's `docs/` folder to its page on the forge (GitHub or GitLab) at `commit`: `tree` for
    a folder, `blob` for a file (forge_url). Pages serves only `docs/`, so the page uses these in
    place of its relative links when it is served from a web address rather than opened as a
    local file (D24, D25). Empty when the repo is on no known forge or the map names no commit."""
    if not forge or not commit:
        return {}
    links = {}
    for target in sorted(set(targets)):
        path, _, anchor = target.partition("#")
        if not outside_docs(target):
            continue
        kind = "tree" if (repo_root / path).is_dir() else "blob"
        fragment = f"#{anchor}" if anchor else ""
        links[target] = forge_url(forge, kind, commit, path.rstrip("/")) + fragment
    return links


def outside_docs(target: str) -> bool:
    """True when `target` (a repo path, maybe with a `#heading`) lies outside the repo's `docs/`
    folder, so Pages doesn't serve it and the page needs a forge link for it."""
    path = target.partition("#")[0]
    return not (path == "docs" or path.startswith("docs/"))


def page_links(page: str) -> tuple[dict[str, str], dict[str, str]]:
    """The relative links and the forge (Pages) links embedded in `page`, the text of a
    map.html this module wrote (data_json). Raises RenderError when the page holds no readable
    data, for example a page from another tool or a hand-edited one."""
    found = PAGE_DATA.search(page)
    try:
        data = json.loads(found.group(1)) if found else None
    except json.JSONDecodeError as err:
        raise RenderError("the map page's embedded data isn't valid JSON; run `trailhead render` again") from err
    if not isinstance(data, dict) or not isinstance(data.get("links"), dict):
        raise RenderError("the map page holds no link table; run `trailhead render` again")
    pages = data.get("pages") if isinstance(data.get("pages"), dict) else {}
    return data["links"], pages


def missing_pages_links(links: dict[str, str], pages: dict[str, str], forge: dict) -> list[str]:
    """The link targets outside `docs/` that have no forge link in `pages` on `forge`, in
    order: on Pages these fall back to relative paths, which are 404s there. A link to another
    host (the page was drawn before the forge changed) counts as missing."""
    prefix = forge["url"] + ("/-/" if forge["kind"] == "gitlab" else "/")
    return [target for target in sorted(links)
            if outside_docs(target) and not str(pages.get(target, "")).startswith(prefix)]


def broken_links(links: dict[str, str], repo_root: Path, out_dir: Path) -> list[str]:
    """The link targets whose URL, followed from `out_dir`, reaches no file or folder inside
    `repo_root`, in order."""
    root = repo_root.resolve()
    broken = []
    for target, url in sorted(links.items()):
        reached = (out_dir / unquote(url.partition("#")[0])).resolve()
        if not reached.exists() or not reached.is_relative_to(root):
            broken.append(target)
    return broken


def icon_names(map_data: dict) -> set[str]:
    """Lucide icons the page needs: every node's icon plus the sub-map badge."""
    return {node["icon"] for node in all_nodes(map_data)} | ALWAYS_ICONS


def icon_symbols(names: set[str], lucide_dir: Path) -> str:
    """An SVG `<symbol id="i-NAME">` for each icon, read from lucide-static, sorted by name."""
    symbols = []
    for name in sorted(names):
        path = lucide_dir / "icons" / f"{name}.svg"
        try:
            svg = path.read_text(encoding="utf-8")
        except OSError as err:
            raise RenderError(f"icon {name!r} not found at {path}; run `npm ci`") from err
        match = re.search(r"<svg[^>]*>(.*)</svg>", svg, re.S)
        if not match:
            raise RenderError(f"{path} is not an SVG icon")
        inner = re.sub(r"\s+", " ", match.group(1)).strip()
        symbols.append(f'<symbol id="i-{name}" viewBox="0 0 24 24">{inner}</symbol>')
    return "".join(symbols)


def outline_html(map_data: dict, links: dict[str, str]) -> str:
    """The map as nested lists, shown when JavaScript is off."""

    def screen_list(screen: dict) -> str:
        items = []
        for group in screen["groups"]:
            members = [node for node in screen["nodes"] if node["group"] == group["id"]]
            if not members:
                continue
            boxes = "".join(node_item(node) for node in members)
            note = f" ({SPANS_NOTE.lower()})" if group.get("spans") == "all" else ""
            items.append(f"<li>{html.escape(group['label'])}{note}<ul>{boxes}</ul></li>")
        return f"<ul>{''.join(items)}</ul>"

    def node_item(node: dict) -> str:
        sources = ", ".join(
            f'<a href="{html.escape(links[path])}">{html.escape(path)}</a>' for path in node["sources"]
        )
        children = node.get("children") or {}
        inner = screen_list(children) if children.get("nodes") else ""
        return (
            f"<li><strong>{html.escape(node['label'])}</strong>"
            f"{' (outside this repo)' if node.get('outside') else ''}: {html.escape(node['purpose'])}"
            f" ({sources}){inner}</li>"
        )

    return screen_list(map_data)


def snapshot_html(map_data: dict, facts: dict) -> str:
    """The footer line naming the commit and the date the map was made."""
    repo = map_data["repo"]
    made = date.fromisoformat(repo["generated_on"])
    when = f"made {made.day} {made.strftime('%b %Y')}"
    commit = repo.get("commit")
    if not commit:
        return f"Snapshot {when}"
    short = html.escape(commit[:7])
    forge = repo_forge(facts["repo"])
    shown = f'<a href="{html.escape(forge_url(forge, "commit", commit))}">{short}</a>' if forge else short
    extra = " plus uncommitted changes" if facts["repo"].get("dirty") else ""
    return f"Snapshot of {shown}{extra}, {when}"


def generated_html(map_data: dict) -> str:
    """The footer line saying which repo-trailhead drew the page (`repo.drawn_by`, set by
    `trailhead render`: a version and commit, or a commit alone before version 0.2.0) and that
    nobody edits it by hand."""
    drawn = map_data["repo"].get("drawn_by")
    if not drawn:
        by = "Drawn by repo-atlas."
    elif drawn.startswith("v"):
        by = f"Drawn by repo-atlas <code>{html.escape(drawn)}</code>."
    else:
        by = f"Drawn by repo-atlas at <code>{html.escape(drawn)}</code>."
    return f"{by} Don't edit this page or its map.json by hand: rerun the skill."


QUIZ_PAGE = Path("docs") / "repo-quiz" / "quiz.html"  # where repo-quiz writes its page (Q2)


def quiz_link(repo_root: Path, out_dir: Path) -> str | None:
    """The link from `out_dir` to the repo's quiz page, or None when the repo has no
    `docs/repo-quiz/quiz.html`, so a link to a missing page is never drawn (Q2)."""
    page = repo_root / QUIZ_PAGE
    if not page.is_file():
        return None
    return quote(Path(os.path.relpath(page, out_dir)).as_posix())


def quiz_link_html(link: str | None) -> str:
    """The "Quiz me" line under the repo's purpose, or "" with no quiz page."""
    if link is None:
        return ""
    return f'\n    <p class="quiz-link"><a href="{html.escape(link)}">Quiz me</a></p>'


def data_json(map_data: dict, layout: dict, links: dict[str, str], pages: dict[str, str] | None = None) -> str:
    """The page's embedded data: `links` are the relative links, `pages` the forge links used
    on Pages (pages_links). Every `<` is escaped, so no text can end the script."""
    text = json.dumps({"map": map_data, "layout": layout, "links": links, "pages": pages or {}},
                      ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c")


def check_layout(map_data: dict, layout: dict) -> None:
    """Fail when layout.json doesn't cover every screen, width, level and node of the map, or
    leaves an arrow with neither a route (two points or more) nor `"hidden": true`."""
    for screen_id, screen in screens(map_data).items():
        widths = layout.get("screens", {}).get(screen_id)
        if not widths:
            raise RenderError(f"layout.json has no screen {screen_id!r}; run the layout step again")
        for width in ("wide", "narrow"):
            for level in ("compact", "details", "sources"):
                view = widths.get(width, {}).get(level, {})
                placed = view.get("nodes", {})
                missing = [node["id"] for node in screen["nodes"] if node["id"] not in placed]
                if missing:
                    raise RenderError(
                        f"layout.json misses {', '.join(missing)} on {screen_id!r} {width} {level}; "
                        "run the layout step again"
                    )
                handled = {edge.get("index") for edge in view.get("edges", [])
                           if edge.get("hidden") is True or len(edge.get("points") or []) >= 2}
                unrouted = [str(index) for index in range(len(screen["edges"])) if index not in handled]
                if unrouted:
                    raise RenderError(
                        f"layout.json has no route for arrow {', '.join(unrouted)} on {screen_id!r} {width} {level}; "
                        "run the layout step again"
                    )


# --- The page ------------------------------------------------------------------


def render_page(map_data: dict, layout: dict, facts: dict, links: dict[str, str],
                lucide_dir: Path, template_dir: Path = TEMPLATE_DIR, quiz: str | None = None,
                pages: dict[str, str] | None = None) -> str:
    """Return the finished map.html text. `quiz` is the link to the repo's quiz page (see
    quiz_link); with None the page has no "Quiz me" link. `pages` holds the links the page uses
    when served from a web address, such as GitHub or GitLab Pages (pages_links)."""
    check_layout(map_data, layout)
    try:
        page = (template_dir / "map.html").read_text(encoding="utf-8")
        css = (template_dir / "map.css").read_text(encoding="utf-8")
        script = (template_dir / "map.js").read_text(encoding="utf-8")
    except OSError as err:
        raise RenderError(f"page template missing: {err}") from err
    repo = map_data["repo"]
    values = {
        "TITLE": html.escape(f"{repo['name']}: repo map"),
        "REPO_NAME": html.escape(repo["name"]),
        "REPO_PURPOSE": html.escape(repo["purpose"]),
        "QUIZ_LINK": quiz_link_html(quiz),
        "SNAPSHOT": snapshot_html(map_data, facts),
        "GENERATED": generated_html(map_data),
        "OUTLINE": outline_html(map_data, links),
        "ICONS": icon_symbols(icon_names(map_data), lucide_dir),
        "CSS": css,
        "JS": script,
        "DATA": data_json(map_data, layout, links, pages),
    }
    # One pass, so text from the repo can never be taken for a placeholder.
    return PLACEHOLDER.sub(lambda match: values[match.group(1)], page)


# --- The still image -------------------------------------------------------------

TONE_HUES = {1: 235, 2: 292, 3: 78, 4: 165, 5: 28, 6: 255}
SVG_FONT = 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif'
SVG_MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
LABEL_CHAR, FOLDER_CHAR = 8.6, 6.8  # px per character, as in layout.mjs; generous on purpose
BAND_LABEL_CHAR = 8.4  # 11 px bold capitals with 0.09em letter spacing
SPANS_NOTE = "Applies to everything below"  # under a spanning group's label, as map.js draws it


# Lightness and chroma per part, light then dark, from map.css. Tone 6 is the quiet grey,
# with its own lower chroma, as in map.css.
TONE_PARTS = {
    "band": ((96.8, 0.018), (21.5, 0.022), 0.008),
    "band_line": ((89, 0.035), (31, 0.035), 0.016),
    "box_line": ((85, 0.04), (38, 0.04), 0.02),
    "ink": ((41, 0.085), (84, 0.07), 0.03),
    "icon_bg": ((94, 0.03), (30, 0.04), 0.012),
}


def _tone_colour(part: str, tone: int, dark: bool) -> str:
    light_value, dark_value, quiet_chroma = TONE_PARTS[part]
    lightness, chroma = dark_value if dark else light_value
    if tone == 6:
        chroma = quiet_chroma
    return f"oklch({lightness}% {chroma} {TONE_HUES[tone]})"


def _tone_css(dark: bool) -> str:
    """Colour rules for the six group tones."""
    rules = []
    for tone in TONE_HUES:
        colour = {part: _tone_colour(part, tone, dark) for part in TONE_PARTS}
        rules.append(
            f".t{tone} .band{{fill:{colour['band']};stroke:{colour['band_line']}}}"
            f".t{tone} .band-chip{{fill:{colour['band']}}}"
            f".t{tone} .band-label,.t{tone} .band-note{{fill:{colour['ink']}}}"
            f".t{tone} .tile-icon{{color:{colour['ink']}}}"
            f".t{tone} .box{{stroke:{colour['box_line']}}}"
            f".t{tone} .tile{{fill:{colour['icon_bg']}}}"
        )
    return "".join(rules)


def _svg_style() -> str:
    light = (
        ":root{color-scheme:light dark}"
        f"text{{font-family:{SVG_FONT}}}"
        ".page{fill:oklch(98.6% 0.004 250)}"
        ".box{fill:oklch(99.6% 0.002 250);stroke-width:1}"
        ".band{stroke-width:1}"
        ".box.outside{fill:none;stroke-dasharray:5 4}"
        f".folder.where{{font-family:{SVG_FONT};font-style:italic}}"
        ".band-label{font-size:11px;font-weight:700;letter-spacing:0.09em}"
        ".band-note{font-size:11px}"
        ".label{font-size:15px;font-weight:600;fill:oklch(25% 0.035 250)}"
        f".folder{{font-family:{SVG_MONO};font-size:11px;fill:oklch(50% 0.02 250)}}"
        ".edge{fill:none;stroke-width:1.5;stroke:oklch(52% 0.035 250)}"
        ".edge.soft{stroke:oklch(64% 0.025 250)}.edge.dashed{stroke-dasharray:5 4}"
        ".head{fill:oklch(52% 0.035 250)}.head.soft{fill:oklch(64% 0.025 250)}"
        ".chip{fill:oklch(98.6% 0.004 250)}"
        ".chip-text{font-size:12px;fill:oklch(40% 0.025 250)}"
        ".tile-icon{fill:none;stroke:currentColor;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round}"
        + _tone_css(dark=False)
    )
    dark = (
        "@media (prefers-color-scheme:dark){"
        ".page{fill:oklch(17.5% 0.012 250)}"
        ".box{fill:oklch(22% 0.014 250)}"
        ".label{fill:oklch(93% 0.008 250)}"
        ".folder{fill:oklch(72% 0.015 250)}"
        ".edge{stroke:oklch(70% 0.03 250)}.edge.soft{stroke:oklch(58% 0.025 250)}"
        ".head{fill:oklch(70% 0.03 250)}.head.soft{fill:oklch(58% 0.025 250)}"
        ".chip{fill:oklch(17.5% 0.012 250)}.chip-text{fill:oklch(82% 0.012 250)}"
        + _tone_css(dark=True) + "}"
    )
    return light + dark


def wrap_words(text: str, char_width: float, width: float) -> list[str]:
    """Break `text` into lines of about `width` px at spaces, and a word longer than a line
    into pieces. Nothing is cut, as on the page, where layout.mjs sizes boxes to fit."""
    per_line = max(1, int(width // char_width))
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if len(candidate) <= per_line:
            current = candidate
            continue
        if current:
            lines.append(current)
        while len(word) > per_line:
            lines.append(word[:per_line])
            word = word[per_line:]
        current = word
    if current:
        lines.append(current)
    return lines


PATH_BREAK = re.compile(r"[^/_.-]*[/_.-]?")


def wrap_path(path: str, char_width: float, width: float) -> list[str]:
    """Break a path into lines of about `width` px as the page does: only after "/", "_", "."
    or "-", and inside a piece only when the piece is longer than a line."""
    per_line = max(1, int(width // char_width))
    lines = [""]
    for piece in (part for part in PATH_BREAK.findall(path) if part):
        if len(lines[-1]) + len(piece) <= per_line:
            lines[-1] += piece
            continue
        if len(piece) <= per_line:
            lines.append(piece)
            continue
        if lines[-1]:
            lines.append("")  # a piece longer than a line starts a line, then breaks inside
        lines[-1] = piece[:per_line]
        rest = piece[per_line:]
        while rest:
            lines.append(rest[:per_line])
            rest = rest[per_line:]
    return lines


def _rounded_path(points: list[list[float]], radius: float = 8) -> str:
    """An SVG path through `points` with rounded corners, as map.js draws it."""
    d = f"M{points[0][0]:.1f} {points[0][1]:.1f}"
    for prev, cur, nxt in zip(points, points[1:], points[2:]):
        in_len = max(1e-6, ((cur[0] - prev[0]) ** 2 + (cur[1] - prev[1]) ** 2) ** 0.5)
        out_len = max(1e-6, ((nxt[0] - cur[0]) ** 2 + (nxt[1] - cur[1]) ** 2) ** 0.5)
        r = min(radius, in_len / 2, out_len / 2)
        ax, ay = cur[0] - (cur[0] - prev[0]) / in_len * r, cur[1] - (cur[1] - prev[1]) / in_len * r
        bx, by = cur[0] + (nxt[0] - cur[0]) / out_len * r, cur[1] + (nxt[1] - cur[1]) / out_len * r
        d += f" L{ax:.1f} {ay:.1f} Q{cur[0]:.1f} {cur[1]:.1f} {bx:.1f} {by:.1f}"
    return d + f" L{points[-1][0]:.1f} {points[-1][1]:.1f}"


def render_svg(map_data: dict, layout: dict, lucide_dir: Path) -> str:
    """Return map.svg: the top screen's wide Overview with bands, boxes, arrows and labels.
    Like the page, it leaves out the arrows of spanning groups and notes their bands. Each box's
    `<g>` carries `data-node="<id>"`, whose first `<rect>` is the box, so repo-quiz can find it."""
    check_layout(map_data, layout)
    view = layout["screens"]["_root"]["wide"]["compact"]
    esc = html.escape
    tones = {group["id"]: group["tone"] for group in map_data["groups"]}
    width, height = round(view["width"]), round(view["height"])
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(map_data["repo"]["name"])}: repo map">',
        f"<title>{esc(map_data['repo']['name'])}: repo map</title>",
        f"<style>{_svg_style()}</style>",
        "<defs>",
        icon_symbols({node["icon"] for node in map_data["nodes"]}, lucide_dir),
        '<marker id="head" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        'markerUnits="userSpaceOnUse" orient="auto"><path class="head" d="M0 0 L10 5 L0 10 z"/></marker>',
        '<marker id="head-soft" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        'markerUnits="userSpaceOnUse" orient="auto"><path class="head soft" d="M0 0 L10 5 L0 10 z"/></marker>',
        "</defs>",
        f'<rect class="page" width="{width}" height="{height}"/>',
    ]
    band_labels = []
    for group in map_data["groups"]:
        box = view["groups"].get(group["id"])
        if not box:
            continue
        parts.append(
            f'<g class="t{group["tone"]}"><rect class="band" x="{box["x"] + 0.5:.1f}" y="{box["y"] + 0.5:.1f}" '
            f'width="{box["width"] - 1:.1f}" height="{box["height"] - 1:.1f}" rx="14"/></g>'
        )
        # Drawn after the arrows, on a chip of the band's colour, as the page does.
        text = group["label"].upper()
        chip_width = len(text) * BAND_LABEL_CHAR + 8
        note = (f'<text class="band-note" x="{box["x"] + 14:.1f}" y="{box["y"] + 36:.1f}">{esc(SPANS_NOTE)}</text>'
                if group.get("spans") == "all" else "")
        band_labels.append(
            f'<g class="t{group["tone"]}"><rect class="band-chip" x="{box["x"] + 10:.1f}" y="{box["y"] + 9:.1f}" '
            f'width="{chip_width:.1f}" height="16" rx="4"/>'
            f'<text class="band-label" x="{box["x"] + 14:.1f}" y="{box["y"] + 21:.1f}">{esc(text)}</text>{note}</g>'
        )
    for edge in view["edges"]:
        if edge.get("hidden"):
            continue  # a spanning group's arrow: the page draws it only on demand
        spec = map_data["edges"][edge["index"]]
        soft = spec["kind"] in ("uses", "optional")
        classes = "edge" + (" soft" if soft else "") + (" dashed" if spec["kind"] == "optional" else "")
        marker = "head-soft" if soft else "head"
        parts.append(f'<path class="{classes}" d="{_rounded_path(edge["points"])}" marker-end="url(#{marker})"/>')
        label = edge["label"]
        parts.append(
            f'<rect class="chip" x="{label["x"]:.1f}" y="{label["y"] + 1:.1f}" width="{label["width"]:.1f}" '
            f'height="{label["height"] - 2:.1f}" rx="4"/>'
            f'<text class="chip-text" x="{label["x"] + label["width"] / 2:.1f}" y="{label["y"] + 13:.1f}" '
            f'text-anchor="middle">{esc(spec["label"])}</text>'
        )
    parts.extend(band_labels)
    for node in map_data["nodes"]:
        box = view["nodes"][node["id"]]
        x, y = box["x"], box["y"]
        text_x = x + 12 + 32 + 10
        text_width = box["width"] - 24 - 42 - (18 if (node.get("children") or {}).get("nodes") else 0)
        lines = wrap_words(node["label"], LABEL_CHAR, text_width)
        texts = "".join(
            f'<text class="label" x="{text_x:.1f}" y="{y + 26 + i * 18.75:.1f}">{esc(line)}</text>'
            for i, line in enumerate(lines)
        )
        folder_top = y + 26 + len(lines) * 18.75 + 2
        if node.get("outside"):
            texts += f'<text class="folder where" x="{text_x:.1f}" y="{folder_top:.1f}">outside this repo</text>'
        elif node.get("folder"):
            texts += "".join(
                f'<text class="folder" x="{text_x:.1f}" y="{folder_top + i * 14.3:.1f}">{esc(line)}</text>'
                for i, line in enumerate(wrap_path(node["folder"], FOLDER_CHAR, text_width))
            )
        parts.append(
            f'<g class="t{tones[node["group"]]}" data-node="{esc(node["id"])}">'
            f'<rect class="{"box outside" if node.get("outside") else "box"}" x="{x + 0.5:.1f}" y="{y + 0.5:.1f}" width="{box["width"] - 1:.1f}" '
            f'height="{box["height"] - 1:.1f}" rx="10"/>'
            f'<rect class="tile" x="{x + 12:.1f}" y="{y + 11:.1f}" width="32" height="32" rx="8"/>'
            f'<use class="tile-icon" href="#i-{node["icon"]}" x="{x + 19:.1f}" y="{y + 18:.1f}" width="18" height="18"/>'
            f"{texts}</g>"
        )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


# --- Writing -----------------------------------------------------------------------


def write_outputs(map_data: dict, layout: dict, facts: dict, repo_root: Path, out_dir: Path,
                  lucide_dir: Path) -> tuple[Path, Path]:
    """Write map.html and map.svg into `out_dir`; return their paths. Every file link is
    worked out from `out_dir`, and nothing is written if one doesn't reach its file there
    (map.svg has no file links). The page links to the repo's quiz page when it exists, and
    carries forge (GitHub or GitLab) links for files outside `docs/` to use on Pages (D24, D25)."""
    links = link_targets(map_data, repo_root, out_dir)
    broken = broken_links(links, repo_root, out_dir)
    if broken:
        raise RenderError(f"{len(broken)} file link(s) don't resolve from {out_dir}: {', '.join(broken)}; "
                          f"check that they are in {repo_root} and on disk")
    pages = pages_links(list(links), repo_root, repo_forge(facts["repo"]), map_data["repo"].get("commit"))
    page = render_page(map_data, layout, facts, links, lucide_dir, quiz=quiz_link(repo_root, out_dir), pages=pages)
    image = render_svg(map_data, layout, lucide_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    page_path, image_path = out_dir / "map.html", out_dir / "map.svg"
    page_path.write_text(page, encoding="utf-8")
    image_path.write_text(image, encoding="utf-8")
    return page_path, image_path
