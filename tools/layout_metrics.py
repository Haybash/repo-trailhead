#!/usr/bin/env python3
"""Print the line checks of a layout.json, for people building the tool: the measures of every
view (each screen, wide and narrow, at every level), then each measure over its limit, then
each balance measure over its limit (reported only: balance never fails a map). The
measuring and the limits live in skills/repo-atlas/scripts/line_checks.py, which
`trailhead render` runs on every map.

Usage: tools/layout_metrics.py LAYOUT_JSON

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


def read_layout(path: Path) -> dict[str, Any]:
    """Read layout.json."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as err:
        raise line_checks.LineCheckError(f"can't read {path}: {err}") from err
    if not isinstance(data, dict):
        raise line_checks.LineCheckError(f"{path} is not a layout.json")
    return data


def main(argv: list[str]) -> int:
    """Print every view's measures and every problem; return the exit code."""
    parser = argparse.ArgumentParser(prog="layout_metrics.py", description="Measure how tidy a map's arrows are.")
    parser.add_argument("layout", type=Path, help="layout.json (in the work folder, .trailhead/ by default)")
    args = parser.parse_args(argv)
    try:
        layout = read_layout(args.layout)
        for screen_id, width, level, view in line_checks.views(layout):
            print(f"{screen_id} {width} {level}: {line_checks.measure(view).summary()}")
        problems = line_checks.layout_problems(layout)
        unbalanced = line_checks.balance_problems(layout)
    except line_checks.LineCheckError as err:
        print(f"layout_metrics: {err}", file=sys.stderr)
        return 2
    for problem in problems:
        print(f"problem: {problem}")
    for problem in unbalanced:
        print(f"balance: {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
