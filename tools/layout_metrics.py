#!/usr/bin/env python3
"""Measure how tidy a map's arrows are, from the positions in layout.json, for people
building the tool. For one screen, at one width and level, it counts:

- crossings: places where two arrows cross;
- bends: corners per arrow; an arrow may have at most MAX_BENDS;
- short jogs: straight pieces next to a corner that are shorter than MIN_JOG;
- spacing: lines running side by side closer than LANE_SPACING, and lanes (the middle pieces
  of arrows) side by side that are not exactly LANE_SPACING apart;
- labels: a label further than LABEL_SLACK from its own arrow, or not at least LABEL_CLEAR
  further from every other arrow than from its own.

The limits apply to the "level-1 map": the top screen's Overview, on wide and narrow screens.
tools/screenshots.py checks them on every page it shoots.

Usage: tools/layout_metrics.py LAYOUT_JSON [--all]
  Prints the measures of the top screen's Overview at both widths, or of every screen and
  level with --all, then any measure of the level-1 map that is over its limit.

Exit codes: 0 within the limits, 1 over a limit, 2 can't run.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LANE_SPACING = 14  # px between lines that run side by side (layout.mjs's LANE_SPACING)
MIN_JOG = 16  # px: twice the 8 px corner radius, so every corner is drawn the same
MAX_BENDS = 2
LABEL_SLACK = 4  # px: a label sits on its arrow, or (phone lanes) 3 px beside it
LABEL_CLEAR = 3  # px further from every other arrow than from its own, at least
EPS = 0.5  # px of rounding slack

# The limits for the level-1 map, from the maps the current layout draws: the four fixture
# maps and the IBKR map score 0 on every measure, at both widths, so every limit is 0. The
# made-up busy map in tests/test_render.py, all 11 of IBKR's arrows with no spanning group,
# still draws 1 crossing wide and 3 on phones: a map that dense marks its rules and tests as
# spanning ("spans": "all"), which leaves their arrows out of the Overview.
LIMITS = {
    "crossings": 0,
    "over_two_bends": 0,
    "short_jogs": 0,
    "spacing": 0,
    "labels_off_line": 0,
    "labels_near_other": 0,
}
LIMIT_REASONS = {
    "crossings": "no fixture map, nor the IBKR map, draws one",
    "over_two_bends": "an arrow takes at most two corners (out of one row, across, into the next)",
    "short_jogs": "a piece shorter than 16 px can't hold the 8 px rounded corners at both ends",
    "spacing": "lines side by side sit exactly one lane apart, never closer",
    "labels_off_line": "a label sits on its own arrow",
    "labels_near_other": "a label is never nearer another arrow than its own",
}


class MetricsError(Exception):
    """A problem that stops the measuring, with a message for the person running it."""


@dataclass(frozen=True)
class Segment:
    """A straight piece of an arrow, with its ends sorted so x1 <= x2 and y1 <= y2."""

    edge: int
    x1: float
    y1: float
    x2: float
    y2: float
    interior: bool  # neither the first nor the last piece: a lane between two corners

    @property
    def horizontal(self) -> bool:
        return abs(self.y1 - self.y2) <= EPS

    @property
    def vertical(self) -> bool:
        return abs(self.x1 - self.x2) <= EPS

    @property
    def length(self) -> float:
        return math.hypot(self.x2 - self.x1, self.y2 - self.y1)


def tidy(points: list[list[float]]) -> list[tuple[float, float]]:
    """`points` without repeats and without points in the middle of a straight run."""
    out: list[tuple[float, float]] = []
    for raw in points:
        point = (float(raw[0]), float(raw[1]))
        if out and abs(out[-1][0] - point[0]) <= EPS and abs(out[-1][1] - point[1]) <= EPS:
            continue
        if len(out) >= 2:
            (ax, ay), (bx, by) = out[-2], out[-1]
            same_x = abs(ax - bx) <= EPS and abs(bx - point[0]) <= EPS
            same_y = abs(ay - by) <= EPS and abs(by - point[1]) <= EPS
            onward = (bx - ax) * (point[0] - bx) + (by - ay) * (point[1] - by) > 0
            if (same_x or same_y) and onward:
                out[-1] = point
                continue
        out.append(point)
    return out


def segments(edge: int, points: list[list[float]]) -> list[Segment]:
    """The straight pieces of an arrow through `points`."""
    clean = tidy(points)
    pieces = []
    for k, ((ax, ay), (bx, by)) in enumerate(zip(clean, clean[1:])):
        pieces.append(Segment(edge, min(ax, bx), min(ay, by), max(ax, bx), max(ay, by),
                              interior=0 < k < len(clean) - 2))
    return pieces


def bends(points: list[list[float]]) -> int:
    """Corners on the arrow through `points`."""
    return max(0, len(tidy(points)) - 2)


def crosses(a: Segment, b: Segment) -> bool:
    """Whether a horizontal and a vertical piece cross inside both, not at an end."""
    if a.horizontal and b.vertical:
        h, v = a, b
    elif a.vertical and b.horizontal:
        h, v = b, a
    else:
        return False
    return h.x1 + EPS < v.x1 < h.x2 - EPS and v.y1 + EPS < h.y1 < v.y2 - EPS


def _line(segment: Segment) -> tuple[str, float, float, float]:
    """(direction, position across, start, end along) of a straight piece."""
    if segment.horizontal:
        return "h", segment.y1, segment.x1, segment.x2
    return "v", segment.x1, segment.y1, segment.y2


def spacing_problems(pieces: list[Segment]) -> int:
    """Pairs of lines from different arrows that run side by side (overlapping, less than two
    lanes apart, nothing between them) and are closer than a lane, or are lanes that are not
    exactly one lane apart."""
    straight = [piece for piece in pieces if piece.horizontal or piece.vertical]
    found = 0
    for i, a in enumerate(straight):
        side_a, at_a, lo_a, hi_a = _line(a)
        for b in straight[i + 1:]:
            side_b, at_b, lo_b, hi_b = _line(b)
            if side_a != side_b or a.edge == b.edge:
                continue
            lo, hi = max(lo_a, lo_b), min(hi_a, hi_b)
            gap = abs(at_a - at_b)
            if hi - lo <= EPS or gap >= 2 * LANE_SPACING - EPS:
                continue
            between = any(
                _line(c)[0] == side_a and min(at_a, at_b) + EPS < _line(c)[1] < max(at_a, at_b) - EPS
                and min(hi, _line(c)[3]) - max(lo, _line(c)[2]) > EPS
                for c in straight if c is not a and c is not b
            )
            if between:
                continue
            if gap < LANE_SPACING - EPS or (a.interior and b.interior and gap > LANE_SPACING + EPS):
                found += 1
    return found


def rect_distance(rect: dict[str, float], piece: Segment) -> float:
    """Distance between a label's box and a straight piece (0 when they touch)."""
    dx = max(0.0, rect["x"] - piece.x2, piece.x1 - (rect["x"] + rect["width"]))
    dy = max(0.0, rect["y"] - piece.y2, piece.y1 - (rect["y"] + rect["height"]))
    return math.hypot(dx, dy)


@dataclass
class Measures:
    """What `measure` found on one view."""

    arrows: int = 0
    crossings: int = 0
    max_bends: int = 0
    over_two_bends: int = 0
    short_jogs: int = 0
    spacing: int = 0
    labels_off_line: int = 0
    labels_near_other: int = 0

    def summary(self) -> str:
        return (f"{self.arrows} arrows, {self.crossings} crossings, bends at most {self.max_bends} "
                f"({self.over_two_bends} arrows over {MAX_BENDS}), {self.short_jogs} short jogs, "
                f"{self.spacing} spacing problems, labels: {self.labels_off_line} off their arrow, "
                f"{self.labels_near_other} nearer another arrow")


def drawn_edges(view: dict[str, Any]) -> list[dict[str, Any]]:
    """The arrows a view draws: those with a route of two points or more."""
    return [edge for edge in view.get("edges", []) if len(edge.get("points") or []) >= 2]


def measure(view: dict[str, Any]) -> Measures:
    """Measure the arrows of one layout view (one screen at one width and level)."""
    edges = drawn_edges(view)
    pieces = {edge["index"]: segments(edge["index"], edge["points"]) for edge in edges}
    found = Measures(arrows=len(edges))
    for edge in edges:
        corners = bends(edge["points"])
        found.max_bends = max(found.max_bends, corners)
        found.over_two_bends += corners > MAX_BENDS
        own = pieces[edge["index"]]
        if len(own) > 1:
            found.short_jogs += sum(piece.length < MIN_JOG - EPS for piece in own)
    indexes = list(pieces)
    for i, a in enumerate(indexes):
        for b in indexes[i + 1:]:
            found.crossings += sum(crosses(s, t) for s in pieces[a] for t in pieces[b])
    found.spacing = spacing_problems([piece for own in pieces.values() for piece in own])
    for edge in edges:
        label = edge.get("label")
        if not label:
            continue
        own = min(rect_distance(label, piece) for piece in pieces[edge["index"]])
        others = [rect_distance(label, piece) for index, mine in pieces.items()
                  if index != edge["index"] for piece in mine]
        found.labels_off_line += own > LABEL_SLACK
        found.labels_near_other += bool(others) and min(others) < own + LABEL_CLEAR
    return found


def over_limits(found: Measures) -> list[str]:
    """Each measure of `found` that is over its limit, as "name: value (limit N: reason)"."""
    return [f"{name.replace('_', ' ')}: {getattr(found, name)} (limit {limit}: {LIMIT_REASONS[name]})"
            for name, limit in LIMITS.items() if getattr(found, name) > limit]


def level_one_problems(layout: dict[str, Any]) -> list[str]:
    """Problems of the level-1 map (the top screen's Overview, wide and narrow) in `layout`."""
    problems = []
    for width in ("wide", "narrow"):
        try:
            view = layout["screens"]["_root"][width]["compact"]
        except KeyError as err:
            raise MetricsError(f"layout has no top-screen {width} Overview ({err})") from err
        problems += [f"{width} Overview: {problem}" for problem in over_limits(measure(view))]
    return problems


def read_layout(path: Path) -> dict[str, Any]:
    """Read layout.json."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as err:
        raise MetricsError(f"can't read {path}: {err}") from err
    if not isinstance(data, dict) or not isinstance(data.get("screens"), dict):
        raise MetricsError(f"{path} is not a layout.json (no screens)")
    return data


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="layout_metrics.py", description="Measure how tidy a map's arrows are.")
    parser.add_argument("layout", type=Path, help="layout.json (in the work folder, .trailhead/ by default)")
    parser.add_argument("--all", action="store_true", help="measure every screen and level, not only the level-1 map")
    args = parser.parse_args(argv)
    try:
        layout = read_layout(args.layout)
        views = [(screen_id, width, level) for screen_id, widths in layout["screens"].items()
                 for width, levels in widths.items() for level in levels]
        if not args.all:
            views = [(screen_id, width, level) for screen_id, width, level in views
                     if screen_id == "_root" and level == "compact"]
        for screen_id, width, level in views:
            print(f"{screen_id} {width} {level}: {measure(layout['screens'][screen_id][width][level]).summary()}")
        problems = level_one_problems(layout)
    except MetricsError as err:
        print(f"layout_metrics: {err}", file=sys.stderr)
        return 2
    for problem in problems:
        print(f"problem: {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
