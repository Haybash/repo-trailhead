#!/usr/bin/env python3
"""Print the line checks of a layout.json, for people building the tool: the measures of every
view (each screen, wide and narrow, at every level), then each measure over its limit, then
each scored measure over its limit (band crossings and balance: reported only, they never
fail a map). With --map (the map.json the layout was made from) it measures every hover view
too: each box's own arrows, as the page shows them while the box is hovered. The measuring
and the limits live in skills/repo-atlas/scripts/line_checks.py, which `trailhead render`
runs on every map.

Usage: tools/layout_metrics.py LAYOUT_JSON [--map MAP_JSON]

Exit codes: 0 within the limits, 1 over a limit, 2 can't run.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "repo-atlas" / "scripts"))
import line_checks


def read_json(path: Path, kind: str) -> dict[str, Any]:
    """Read a layout.json or map.json (`kind` names it in errors)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as err:
        raise line_checks.LineCheckError(f"can't read {path}: {err}") from err
    if not isinstance(data, dict):
        raise line_checks.LineCheckError(f"{path} is not a {kind}")
    return data


def main(argv: list[str]) -> int:
    """Print every view's measures and every problem; return the exit code."""
    parser = argparse.ArgumentParser(prog="layout_metrics.py", description="Measure how tidy a map's arrows are.")
    parser.add_argument("layout", type=Path, help="layout.json (in the work folder, .trailhead/ by default)")
    parser.add_argument("--map", type=Path, help="the map.json it was made from, to measure the hover views too")
    args = parser.parse_args(argv)
    try:
        layout = read_json(args.layout, "layout.json")
        map_data = read_json(args.map, "map.json") if args.map else None
        for screen_id, width, level, view in line_checks.views(layout):
            print(f"{screen_id} {width} {level}: {line_checks.measure(view).summary()}")
        if map_data is not None:
            for screen_id, width, level, box, view in line_checks.hover_views(layout, map_data):
                print(f"{screen_id} {width} {level}, {box} hovered: {line_checks.measure(view).summary()}")
        problems = line_checks.layout_problems(layout, map_data)
        scored = line_checks.scored_problems(layout, map_data)
    except line_checks.LineCheckError as err:
        print(f"layout_metrics: {err}", file=sys.stderr)
        return 2
    for problem in problems:
        print(f"problem: {problem}")
    for problem in scored:
        print(f"scored: {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
