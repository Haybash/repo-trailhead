#!/usr/bin/env python3
"""Render every map fixture into a scratch folder and run the line checks and, with --shots,
tools/screenshots.py on each, for people building the tool. Run it after any change to the
layout, template or renderer (AGENTS.md).

For each fixture (tests/fixture_repos.py's MAP_FIXTURES: the fixture folders' maps and the
made-up shapes in tests/fixtures/shapes/), it builds the fixture's git repo, runs
`trailhead scan` and `trailhead render`, and prints one line of measures per view: crossings,
arrows over two bends, short jogs, spacing problems, labels off their arrow, labels nearer
another arrow, arrows through or along a box, band crossings, rows past the widest row and rows
off centre; then, over the view's hover views (each box's arrows as the page shows them while
it is hovered), the measures over their limits, the arrows through or along a box and the band
crossings, each summed. A page whose layout fails the line checks is still drawn
(--draw-anyway), so it can be looked at. A problem a fixture is meant to show (fixture_repos.EXPECTED_LINE_PROBLEMS,
for example the tangle shape's crossings) is printed as "expected" and doesn't fail the run, nor
does any other problem of that fixture (its page is drawn anyway, untidy); if the listed problem
stops showing, that is a failure, so the fixture keeps testing the failure path.

Usage: tools/fixture_maps.py OUT_DIR [--shots] [--only NAME ...] [--extra MAP_HTML ...]
  --extra adds a page rendered elsewhere (for example a real repo's map) to the screenshots.

Exit codes: 0 every fixture passes, 1 a render, line check or screenshot problem, 2 can't run.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "skills" / "repo-atlas" / "scripts"))
import line_checks
from fixture_repos import EXPECTED_LINE_PROBLEMS, MAP_FIXTURES, make_map_fixture

TRAILHEAD = ROOT / "trailhead"
SCREENSHOTS = ROOT / "tools" / "screenshots.py"
COLUMNS = ("crossings", "over_two_bends", "short_jogs", "spacing", "labels_off_line", "labels_near_other",
           "box_overlaps", "band_crossings", "rows_past_widest", "rows_off_centre")
HOVER_COLUMNS = ("hover_over", "hover_boxes", "hover_bands")


def hover_numbers(screen: dict, view: dict) -> tuple[int, int, int]:
    """Over the hover views of `view` (a view of `screen`): measures over their limits, arrows
    through or along a box, and band crossings, each summed."""
    over = boxes = bands = 0
    for indexes in line_checks.focus_sets(screen).values():
        if not indexes:
            continue
        found = line_checks.measure(line_checks.hover_view(view, indexes))
        over += sum(getattr(found, key) > rule.value(found.arrows) for key, rule in line_checks.LIMITS.items())
        boxes += found.box_overlaps
        bands += found.band_crossings
    return over, boxes, bands


def trailhead(*args: object) -> subprocess.CompletedProcess:
    """Run a trailhead subcommand; return the finished process."""
    return subprocess.run([sys.executable, str(TRAILHEAD), *map(str, args)], capture_output=True, text=True, check=False)


def render_fixture(name: str, out: Path) -> tuple[Path | None, list[str]]:
    """Build and render fixture `name` under `out`; return its page (None if not drawn) and
    the problems found."""
    folder = out / name
    folder.mkdir(parents=True)
    repo, map_data = make_map_fixture(name, folder)
    work, page_dir = folder / "work", folder / "page"
    scanned = trailhead("scan", repo, "--work", work)
    if scanned.returncode != 0:
        return None, [f"scan failed: {scanned.stderr.strip()}"]
    facts = json.loads((work / "facts.json").read_text("utf-8"))
    map_data["repo"]["commit"] = facts["repo"]["commit"]
    page_dir.mkdir()
    (page_dir / "map.json").write_text(json.dumps(map_data, indent=1) + "\n", "utf-8")
    rendered = trailhead("render", repo, "--work", work, "--out", page_dir)
    problems = [line for line in rendered.stdout.splitlines() if line.strip()]
    if rendered.returncode == 1 and any(line.startswith("lines: ") for line in problems):
        rendered = trailhead("render", repo, "--work", work, "--out", page_dir, "--draw-anyway")
    if rendered.returncode != 0:
        return None, problems + [f"render failed: {rendered.stderr.strip()}"]
    layout = json.loads((work / "layout.json").read_text("utf-8"))
    screens = line_checks.screens_of(map_data)
    for screen_id, width, level, view in line_checks.views(layout):
        found = line_checks.measure(view)
        numbers = " ".join(f"{getattr(found, key):>2}" for key in COLUMNS)
        hover = " ".join(f"{value:>2}" for value in hover_numbers(screens[screen_id], view))
        print(f"{name:<18} {screen_id:<15} {width:<6} {level:<8} {found.arrows:>3} arrows  {numbers}  hover {hover}")
    return page_dir / "map.html", problems


def unexpected(name: str, problems: list[str]) -> list[str]:
    """Print fixture `name`'s problems, marking those it is meant to show as expected (on a
    fixture meant to fail, every problem: its page is drawn anyway); return the rest."""
    expected = EXPECTED_LINE_PROBLEMS.get(name, ())
    left = []
    for problem in problems:
        known = bool(expected)
        print(f"    {name}: {'expected: ' if known else ''}{problem}")
        if not known:
            left.append(problem)
    return left


def shoot(page: Path, out: Path, name: str) -> list[str]:
    """Run tools/screenshots.py on `page` (it opens every sub-map at every depth itself); print
    its summary and return its problem lines."""
    shot = subprocess.run([sys.executable, str(SCREENSHOTS), str(page), "--out", str(out / name)],
                          capture_output=True, text=True, check=False)
    lines = shot.stderr.splitlines()
    print(f"  {name}: {lines[-1] if lines else 'no output'}")
    return [line for line in lines if line.startswith(("problem:", "skipped", "screenshots:"))]


def missing_expected(name: str, problems: list[str]) -> list[str]:
    """Return a problem line for each problem fixture `name` is meant to show but didn't."""
    return [f"expected problem didn't show: {text}" for text in EXPECTED_LINE_PROBLEMS.get(name, ())
            if not any(text in problem for problem in problems)]


def main(argv: list[str]) -> int:
    """Render, measure and (with --shots) screenshot every fixture; return the exit code."""
    parser = argparse.ArgumentParser(prog="fixture_maps.py", description="Render and check every map fixture.")
    parser.add_argument("out", type=Path, help="an empty scratch folder (outside the repo)")
    parser.add_argument("--shots", action="store_true", help="also run tools/screenshots.py on each page")
    parser.add_argument("--only", nargs="+", choices=sorted(MAP_FIXTURES), help="these fixtures only")
    parser.add_argument("--extra", nargs="+", type=Path, default=[], help="more map.html pages to screenshot")
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        print(f"fixture_maps: {args.out} is not empty", file=sys.stderr)
        return 2
    print(f"{'fixture':<18} {'screen':<15} {'width':<6} {'level':<8} arrows   " + " ".join(COLUMNS) + "  " + " ".join(HOVER_COLUMNS))
    failed = False
    pages = []
    for name in args.only or sorted(MAP_FIXTURES):
        page, problems = render_fixture(name, args.out)
        missing = missing_expected(name, problems)
        for problem in missing:
            print(f"    {name}: {problem}")
        failed |= bool(unexpected(name, problems) + missing) or page is None
        if page is not None:
            pages.append((name, page))
    if args.shots:
        pages += [(f"extra-{k + 1}", page) for k, page in enumerate(args.extra)]
        for name, page in pages:
            problems = shoot(page, args.out / "shots", name)
            failed |= any(not line.startswith("skipped") for line in unexpected(name, problems))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
