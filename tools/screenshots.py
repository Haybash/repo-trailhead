#!/usr/bin/env python3
"""Screenshot a rendered repo-atlas map page, for people building the tool.

Takes screenshots at 1280 x 800 and 390 x 844, light and dark: the Overview, Details with no
card open, Details with a card open (and at 1280, the Overview with it open), the first sub-map
opened from its card, and then every sub-map at every depth (sub-maps inside sub-maps too), each
at Overview and Details, opened by its URL hash. Then, at the Overview of every screen, it
hovers each box in turn and takes one screenshot per box (hover/), and puts every hover shot of
the page on one contact sheet (hover-sheet.png). While it does that, it collects problems:
console errors and warnings, page errors, requests for anything but the page itself, box text
that overflows its box, a map wider than a phone screen, a top-level Overview that doesn't fit
the 1280 x 800 screen without scrolling, a level or colour switch the open card covers, a
selected box that the open card hides or that sits partly off screen, and a hovered box that
shows a different number of arrows at full strength than the line checks measure for it. At
1280 px, at Details and at the Overview, it also checks how the map sits beside an open card:
the map must not run under the card, scroll before shrinking to its 0.8 floor, be cut beside a card
that could be narrower or be cut with no fade, nor cut or fade the selected box. It also runs
the line checks (skills/repo-atlas/scripts/line_checks.py) on every screen of the page's
layout, wide and narrow, at every level, and on every hover view, and reports any measure over
its limit.

Playwright is not a dependency of this repo. Install it for your user, outside the
repo: `python3 -m pip install --user playwright` and `python3 -m playwright install
chromium`. Without it the script prints "skipped" and exits 0.

Usage: tools/screenshots.py PAGE [--out DIR] [--card NODE] [--submap NODE]

Exit codes: 0 done with no problems (or skipped), 1 problems found, 2 can't run.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "repo-atlas" / "scripts"))
import line_checks

VIEWPORTS = {"1280": (1280, 800), "390": (390, 844)}
SCHEMES = ("light", "dark")
DATA_PATTERN = re.compile(
    r'<script type="application/json" id="trailhead-data">(.*?)</script>', re.S
)
SKIP_MESSAGE = (
    "skipped: Playwright is not installed, so no screenshots were taken. Install it "
    "outside the repo: python3 -m pip install --user playwright && "
    "python3 -m playwright install chromium"
)

# Runs in the page: names of boxes whose content is taller or wider than the box.
OVERFLOW_JS = """() => Array.from(document.querySelectorAll('.node'))
  .filter(n => n.scrollHeight > n.clientHeight + 1 || n.scrollWidth > n.clientWidth + 1)
  .map(n => n.dataset.id)"""

# Runs in the page: true when the page or the map is wider than the screen.
SIDEWAYS_JS = """() => document.documentElement.scrollWidth > window.innerWidth + 1
  || document.querySelector('.map-scroll').scrollWidth > document.querySelector('.map-scroll').clientWidth + 1"""

# Runs in the page: where the map runs past the screen, if it does. The whole top-level
# Overview must be visible on a 1280 x 800 screen without scrolling.
FIT_JS = """() => {
  const r = document.getElementById('map-canvas').getBoundingClientRect();
  const past = [];
  if (r.bottom > window.innerHeight + 1) past.push('bottom by ' + Math.ceil(r.bottom - window.innerHeight) + ' px');
  if (r.right > window.innerWidth + 1) past.push('right edge by ' + Math.ceil(r.right - window.innerWidth) + ' px');
  if (r.left < -1) past.push('left edge by ' + Math.ceil(-r.left) + ' px');
  return past;
}"""

# Runs in the page: what the open card hides. The level and colour switches count only on wide
# screens (on phones the sheet may cover it); the selected box counts at every width,
# whether the card covers it or it sits partly off screen.
HIDDEN_JS = """([id, wide]) => {
  const card = document.getElementById('card').getBoundingClientRect();
  const overlaps = (r) =>
    r.left < card.right && r.right > card.left && r.top < card.bottom && r.bottom > card.top;
  const offScreen = (r) =>
    r.top < 0 || r.left < 0 || r.bottom > window.innerHeight || r.right > window.innerWidth;
  const hidden = [];
  const control = document.getElementById('depth-switch');
  if (wide && overlaps(control.getBoundingClientRect())) hidden.push('the open card covers the level switch');
  const colours = document.getElementById('theme-switch');
  if (wide && colours && overlaps(colours.getBoundingClientRect())) hidden.push('the open card covers the colour switch');
  const box = document.querySelector('.node[data-id="' + id + '"]').getBoundingClientRect();
  if (overlaps(box)) hidden.push('the open card covers the selected box');
  else if (offScreen(box)) hidden.push('the selected box is not fully on screen');
  return hidden;
}"""


# Runs in the page, with a card open on a wide screen: how the map sits beside it. The map
# shrinks to fit beside the card, down to map.js's MIN_FIT (0.8); only below that does it
# scroll, beside the card's narrowest column, never under the card, faded where it is cut
# (map.css's 32px fade), with the selected box in view and clear of the fades.
CARD_FIT_JS = """([id]) => {
  const s = document.querySelector('.map-scroll');
  const scroller = s.getBoundingClientRect();
  const card = document.getElementById('card').getBoundingClientRect();
  const zoom = parseFloat(document.getElementById('map-canvas').style.zoom || '1');
  const cutLeft = s.scrollLeft > 1, cutRight = s.scrollLeft + s.clientWidth < s.scrollWidth - 1;
  const found = [];
  if (scroller.right > card.left + 1) found.push('the map runs under the open card');
  if ((cutLeft || cutRight) && zoom > 0.8 + 0.001) found.push('the map scrolls beside the card at ' + zoom + ', before shrinking to the 0.8 floor');
  if ((cutLeft || cutRight) && !document.querySelector('.stage').classList.contains('has-narrow-card')) found.push('the map is cut beside a card that could be narrower');
  if ((cutLeft && !s.classList.contains('is-cut-left')) || (cutRight && !s.classList.contains('is-cut-right'))) found.push('the map is cut with no fade, so its boxes look hidden behind the card');
  const box = document.querySelector('.node[data-id="' + id + '"]').getBoundingClientRect();
  const fadeLeft = cutLeft ? 32 : 0, fadeRight = cutRight ? 32 : 0;
  if (box.left < scroller.left + fadeLeft - 1 || box.right > scroller.right - fadeRight + 1) found.push('the selected box is cut off or faded at the edge of the map');
  return found;
}"""


class ScreenshotError(Exception):
    """The page can't be read or doesn't hold the data a map page should."""


def page_data(page: Path) -> dict[str, Any]:
    """Return the data a rendered map page embeds (map and layout).

    Raises ScreenshotError when the file can't be read or holds no valid data block.
    """
    try:
        html = page.read_text(encoding="utf-8")
    except OSError as err:
        raise ScreenshotError(f"can't read {page}: {err}") from err
    match = DATA_PATTERN.search(html)
    if not match:
        raise ScreenshotError(f"{page} has no trailhead-data block; is it a map page?")
    try:
        return json.loads(match.group(1).replace("<\\/", "</"))
    except json.JSONDecodeError as err:
        raise ScreenshotError(f"{page} has a broken trailhead-data block: {err}") from err


def pick_targets(data: dict[str, Any], card: str | None, submap: str | None) -> tuple[str, str | None]:
    """Choose the top-level box to open as a card and the one whose sub-map to open.

    Given ids win when they name a top-level box (with a sub-map, for `submap`).
    Otherwise the card is the first top-level box and the sub-map is the first
    top-level box that has one, or None when no box has one.
    Raises ScreenshotError for an id that doesn't fit, or a map with no boxes.
    """
    nodes = {node["id"]: node for node in data["map"]["nodes"]}
    if not nodes:
        raise ScreenshotError("the map has no boxes on its top screen")
    if card is not None and card not in nodes:
        raise ScreenshotError(f"--card {card!r} is not a box on the top screen")
    with_submap = [node_id for node_id, node in nodes.items() if node.get("children")]
    if submap is not None and submap not in with_submap:
        raise ScreenshotError(f"--submap {submap!r} is not a top-level box with a sub-map")
    return card or next(iter(nodes)), submap or (with_submap[0] if with_submap else None)


def submap_ids(screen: dict[str, Any]) -> list[str]:
    """The ids of every box with a sub-map, at every depth, in reading order."""
    found = []
    for node in screen.get("nodes", []):
        if node.get("children") and node["children"].get("nodes"):
            found.append(node["id"])
            found += submap_ids(node["children"])
    return found


def load_playwright() -> Callable[[], Any] | None:
    """Return Playwright's sync_playwright, or None when it isn't installed."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


def watch(page: Any, tag: str, url: str, problems: list[str]) -> None:
    """Record console errors and warnings, page errors and outside requests."""
    def on_console(message: Any) -> None:
        if message.type in ("error", "warning"):
            problems.append(f"{tag}: console {message.type}: {message.text}")

    def on_request(request: Any) -> None:
        if request.url != url and not request.url.startswith(("data:", url + "#")):
            problems.append(f"{tag}: request for {request.url}")

    page.on("console", on_console)
    page.on("pageerror", lambda error: problems.append(f"{tag}: page error: {error}"))
    page.on("request", on_request)


def check_boxes(page: Any, tag: str, problems: list[str], narrow: bool) -> None:
    """Record every box whose text doesn't fit inside it and, on phones, a map or page
    that scrolls sideways."""
    for node_id in page.evaluate(OVERFLOW_JS):
        problems.append(f"{tag}: text overflows box {node_id!r}")
    if narrow and page.evaluate(SIDEWAYS_JS):
        problems.append(f"{tag}: the map is wider than the screen")


def check_fit(page: Any, tag: str, problems: list[str]) -> None:
    """Record a top-level Overview that runs past the screen, so it needs scrolling."""
    past = page.evaluate(FIT_JS)
    if past:
        problems.append(f"{tag} overview: the map doesn't fit the screen; it runs past the {', '.join(past)}")


def rest_pointer(page: Any) -> None:
    """Move the pointer off the map, so the shot shows no hovered box and no hover fade."""
    page.mouse.move(0, 0)
    page.wait_for_timeout(250)


def shoot_details(page: Any, tag: str, narrow: bool, out: Path, problems: list[str]) -> Path:
    """Switch to Details, check its boxes and take a full-page screenshot with no card open."""
    page.click('label[for="depth-details"]')
    page.wait_for_timeout(300)
    check_boxes(page, f"{tag} details", problems, narrow)
    path = out / f"{tag}-details.png"
    rest_pointer(page)
    page.screenshot(path=str(path), full_page=True)
    return path


def shoot_card(page: Any, tag: str, card: str, wide: bool, out: Path, problems: list[str]) -> list[Path]:
    """At Details (see shoot_details), open `card`, check what the card hides and, on wide
    screens, how the map fits beside it, and screenshot; then the same at the Overview with the
    card still open (wide screens only)."""
    page.click(f'[data-id="{card}"] .node-hit')
    page.wait_for_selector("#card:not([hidden])")
    page.wait_for_timeout(400)
    paths = []
    for level in ("details", "overview") if wide else ("details",):
        if level == "overview":
            page.click('label[for="depth-overview"]')
            page.wait_for_timeout(400)
        for problem in page.evaluate(HIDDEN_JS, [card, wide]) + (page.evaluate(CARD_FIT_JS, [card]) if wide else []):
            problems.append(f"{tag} {level}: {problem}")
        paths.append(out / (f"{tag}-card.png" if level == "details" else f"{tag}-card-overview.png"))
        rest_pointer(page)
        page.screenshot(path=str(paths[-1]))
    return paths


def shoot_submap(page: Any, tag: str, submap: str, narrow: bool, out: Path, problems: list[str]) -> Path:
    """Open `submap`'s own map from its card and take a full-page screenshot."""
    page.keyboard.press("Escape")
    page.click(f'[data-id="{submap}"] .node-hit')
    page.click("#card-open")
    page.wait_for_selector("#crumbs [aria-current]")
    page.wait_for_timeout(300)
    check_boxes(page, f"{tag} sub-map", problems, narrow)
    path = out / f"{tag}-submap.png"
    rest_pointer(page)
    page.screenshot(path=str(path), full_page=True)
    return path


def shoot_every_submap(page: Any, tag: str, submaps: list[str], narrow: bool, out: Path,
                       problems: list[str]) -> list[Path]:
    """Open each sub-map in `submaps` by its URL hash, at Overview and at Details, check its
    boxes and take a full-page screenshot of each."""
    shots = []
    page.keyboard.press("Escape")
    for submap in submaps:
        for level in ("overview", "details"):
            page.evaluate("hash => { location.hash = hash; }", f"#{submap}/{level}")
            page.wait_for_selector("#crumbs [aria-current]")
            page.wait_for_timeout(300)
            check_boxes(page, f"{tag} sub-map {submap} {level}", problems, narrow)
            shots.append(out / f"{tag}-submap-{submap}-{level}.png")
            rest_pointer(page)
            page.screenshot(path=str(shots[-1]), full_page=True)
    return shots


# Runs in the page: how many arrows the canvas shows at full strength.
NEAR_JS = "() => document.querySelectorAll('#map-canvas .edge.is-near').length"


def shoot_hovers(page: Any, tag: str, data: dict[str, Any], out: Path, problems: list[str]) -> list[Path]:
    """At the Overview of every screen, hover each box in turn, check it shows its own arrows
    (line_checks.focus_sets) and take a full-page screenshot of each."""
    shots = []
    narrow = tag.startswith("390")
    (out / "hover").mkdir(parents=True, exist_ok=True)
    for screen_id, screen in line_checks.screens_of(data["map"]).items():
        hash_ = "#overview" if screen_id == line_checks.ROOT else f"#{screen_id}/overview"
        page.evaluate("hash => { location.hash = hash; }", hash_)
        page.wait_for_timeout(300)
        view = data["layout"]["screens"][screen_id]["narrow" if narrow else "wide"]["compact"]
        routed = {edge["index"] for edge in view["edges"] if edge.get("reveal" if edge.get("hidden") else "points")}
        for box, indexes in line_checks.focus_sets(screen).items():
            page.hover(f'.node[data-id="{box}"]')
            page.wait_for_timeout(220)
            expected = len([index for index in indexes if index in routed])
            shown = page.evaluate(NEAR_JS)
            if shown != expected:
                problems.append(f"{tag} {screen_id} {box} hovered: {shown} arrows shown, {expected} expected")
            shots.append(out / "hover" / f"{tag}-{screen_id}-{box}.png")
            page.screenshot(path=str(shots[-1]), full_page=True)
        rest_pointer(page)
    return shots


SHEET_STYLE = """body { margin: 16px; font: 13px system-ui, sans-serif; background: #f4f4f2; color: #222; }
h2 { font-size: 15px; margin: 20px 0 8px; } .grid { display: flex; flex-wrap: wrap; gap: 12px; align-items: flex-start; }
figure { margin: 0; background: #fff; padding: 6px; border: 1px solid #ddd; }
figcaption { margin-top: 4px; font-size: 12px; } img.w1280 { width: 420px; } img.w390 { width: 160px; }"""


def contact_sheet(sync_playwright: Callable[[], Any], shots: list[Path], out: Path, title: str) -> Path:
    """Put `shots` (hover/<width>-<scheme>-<screen>-<box>.png) on one page, a section per width
    and scheme, and screenshot it as hover-sheet.png."""
    sections: dict[str, list[Path]] = {}
    for shot in shots:
        sections.setdefault("-".join(shot.stem.split("-")[:2]), []).append(shot)
    parts = [f"<!DOCTYPE html><meta charset='utf-8'><style>{SHEET_STYLE}</style><h1>{html.escape(title)}: hover views</h1>"]
    for name, files in sections.items():
        parts.append(f"<h2>{html.escape(name)}</h2><div class='grid'>")
        for shot in files:
            caption = html.escape(shot.stem.split("-", 2)[2])
            parts.append(f"<figure><img class='w{name.split('-')[0]}' src='hover/{html.escape(shot.name)}'>"
                         f"<figcaption>{caption}</figcaption></figure>")
        parts.append("</div>")
    sheet_page = out / "hover-sheet.html"
    sheet_page.write_text("".join(parts), encoding="utf-8")
    sheet = out / "hover-sheet.png"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1800, "height": 1000})
        page.goto(sheet_page.resolve().as_uri())
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(sheet), full_page=True)
        browser.close()
    return sheet


def take_screenshots(sync_playwright: Callable[[], Any], page_path: Path, out: Path,
                     card: str, submap: str | None, submaps: list[str] | None = None,
                     data: dict[str, Any] | None = None) -> tuple[list[Path], list[str]]:
    """Take every screenshot (`submaps`: every sub-map to open by hash; `data`: the page's data,
    for the hover shots and their contact sheet); return the files written and the problems
    seen."""
    url = page_path.resolve().as_uri()
    shots: list[Path] = []
    hovers: list[Path] = []
    problems: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        for width, (vw, vh) in VIEWPORTS.items():
            narrow = vw < 640
            for scheme in SCHEMES:
                tag = f"{width}-{scheme}"
                context = browser.new_context(
                    viewport={"width": vw, "height": vh}, color_scheme=scheme,
                    device_scale_factor=2 if narrow else 1, is_mobile=narrow, has_touch=narrow,
                )
                page = context.new_page()
                watch(page, tag, url, problems)
                page.goto(url)
                page.wait_for_load_state("networkidle")
                check_boxes(page, f"{tag} overview", problems, narrow)
                if not narrow:
                    check_fit(page, tag, problems)
                shots.append(out / f"{tag}-overview.png")
                rest_pointer(page)
                page.screenshot(path=str(shots[-1]), full_page=True)
                shots.append(shoot_details(page, tag, narrow, out, problems))
                shots += shoot_card(page, tag, card, not narrow, out, problems)
                if submap:
                    shots.append(shoot_submap(page, tag, submap, narrow, out, problems))
                shots += shoot_every_submap(page, tag, submaps or [], narrow, out, problems)
                if data is not None:
                    hovers += shoot_hovers(page, tag, data, out, problems)
                context.close()
        browser.close()
    if hovers:
        shots += hovers + [contact_sheet(sync_playwright, hovers, out, page_path.parent.name or page_path.name)]
    return shots, problems


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(description="Screenshot a rendered repo-atlas map page.")
    parser.add_argument("page", type=Path, help="the map.html file to screenshot")
    parser.add_argument("--out", type=Path, help="folder for the screenshots (default: a new temp folder)")
    parser.add_argument("--card", help="id of the top-level box to open as a card")
    parser.add_argument("--submap", help="id of the top-level box whose sub-map to open")
    return parser.parse_args(argv)


def line_report(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The arrow measures of the top screen's Overview (wide and narrow), and the problems:
    each measure over its limit (line_checks.LIMITS) on any screen, width, level or hover view."""
    try:
        layout = data["layout"]
        summaries = [f"lines {width}: {line_checks.measure(layout['screens']['_root'][width]['compact']).summary()}"
                     for width in ("wide", "narrow")]
        problems = [f"lines: {problem}" for problem in line_checks.layout_problems(layout, data.get("map"))]
    except (KeyError, TypeError, line_checks.LineCheckError) as err:
        raise ScreenshotError(f"the page's layout can't be measured: {err}") from err
    return summaries, problems


def main(argv: list[str]) -> int:
    """Run the command; return its exit code."""
    args = parse_args(argv)
    try:
        data = page_data(args.page)
        card, submap = pick_targets(data, args.card, args.submap)
    except ScreenshotError as err:
        print(f"screenshots: {err}", file=sys.stderr)
        return 2
    sync_playwright = load_playwright()
    if sync_playwright is None:
        print(SKIP_MESSAGE, file=sys.stderr)
        return 0
    try:
        summaries, line_problems = line_report(data)
    except ScreenshotError as err:
        print(f"screenshots: {err}", file=sys.stderr)
        return 2
    out = args.out or Path(tempfile.mkdtemp(prefix="trailhead-shots-"))
    out.mkdir(parents=True, exist_ok=True)
    submaps = submap_ids(data["map"])
    print(f"card: {card}; sub-maps: {', '.join(submaps) or 'none on this map'}", file=sys.stderr)
    shots, problems = take_screenshots(sync_playwright, args.page, out, card, submap, submaps, data)
    problems += line_problems
    for shot in shots:
        print(shot)
    for summary in summaries:
        print(summary, file=sys.stderr)
    for problem in problems:
        print(f"problem: {problem}", file=sys.stderr)
    print(f"{len(shots)} screenshots, {len(problems)} problems", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
