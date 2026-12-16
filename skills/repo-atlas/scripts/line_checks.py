"""Line checks: how tidy a map's arrows are, measured from the positions in layout.json and
compared with fixed limits. `trailhead render` runs them on every screen of every map it lays
out (the top screen and each sub-map, wide and narrow, at every level); tools/layout_metrics.py
and tools/screenshots.py call this module too.

For one view (one screen at one width and level) it counts:

- crossings: places where two arrows cross;
- bends: corners per arrow; an arrow may have at most MAX_BENDS;
- short jogs: straight pieces next to a corner that are shorter than MIN_JOG;
- spacing: lines running side by side closer than LANE_SPACING, and lanes (the middle pieces
  of arrows) side by side that are not exactly LANE_SPACING apart;
- labels: a label further than LABEL_SLACK from its own arrow, or nearer another arrow than
  LABEL_GAP, or than LABEL_CLEAR more than its own.

Arrow ends along one side of a box are not measured for even spacing: layout.mjs spreads them
evenly, then may move an end by up to 32 px (its PORT_SHIFT) so its arrow runs straight. Only the
LANE_SPACING minimum between lines holds there.

Every limit is in LIMITS, with its reason; no map or repo has settings of its own. The rules,
with the two exceptions, are written out in docs/DESIGN.md, "Line rules".
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterator

LANE_SPACING = 14  # px between lines that run side by side (layout.mjs's LANE_SPACING)
MIN_JOG = 16  # px: twice the 8 px corner radius, so every corner is drawn the same
MAX_BENDS = 2
# A label sits on its arrow. On a phone, a label of a vertical side lane sits 3 px beside the
# lane (layout.mjs's LANE_LABEL_GAP), because a level label can't sit on a vertical line
# without hiding it: LABEL_SLACK allows that.
LABEL_SLACK = 4  # px
LABEL_CLEAR = 3  # px further from every other arrow than from its own, at least
LABEL_GAP = 8  # px from every other arrow, at least, so no line runs along a label's edge
EPS = 0.5  # px of rounding slack

ROOT = "_root"
LEVEL_NAMES = {"compact": "Overview", "details": "Details", "sources": "Sources"}


@dataclass(frozen=True)
class Limit:
    """How many of one measure a view may have: `fixed`, plus one for every `per_arrows`
    arrows the view draws when `per_arrows` is set; the top screen's Overview, the view
    people see first, always gets `fixed`."""

    name: str
    fixed: int
    per_arrows: int | None
    reason: str

    def value(self, arrows: int, top_overview: bool) -> int:
        """The limit for a view that draws `arrows` arrows."""
        if self.per_arrows is None or top_overview:
            return self.fixed
        return self.fixed + arrows // self.per_arrows


# The limits, one per measure, for every screen of every map. Crossings: none on the top
# Overview, the first thing people see. Elsewhere one per 4 arrows a view draws, picked from
# the fixture maps (tests/fixtures/, map_*.json and shapes/): the most any of them draws is 3
# among 14 arrows (the "full" shape at Details, where a spanning group's arrows join the
# others), and one per 5 would refuse it. A disordered layout is far over: the old phone
# layout of the first real map drew 11 crossings among 11 arrows.
LIMITS = {
    "crossings": Limit(
        "crossings", 0, 4,
        "none on the top Overview, elsewhere one per 4 arrows"),
    "over_two_bends": Limit(
        "arrows over two bends", 0, None,
        "an arrow takes at most two corners: out of one row, across a channel, into the next"),
    "short_jogs": Limit(
        "short jogs", 0, None,
        "a piece shorter than 16 px can't hold the 8 px rounded corners at both its ends"),
    "spacing": Limit(
        "lines too close or unevenly spaced", 0, None,
        "lines side by side sit exactly one lane (14 px) apart, never closer"),
    "labels_off_line": Limit(
        "labels off their arrow", 0, None,
        "a label sits on its own arrow, or 3 px beside a phone's vertical side lane"),
    "labels_near_other": Limit(
        "labels nearer another arrow", 0, None,
        "a label keeps 8 px from every other arrow, and is nearer its own"),
}


class LineCheckError(Exception):
    """layout.json can't be measured; the message says why."""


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
    # For each measure, the indexes (into the screen's edges) of the arrows it counted; spacing
    # problems are counted between pieces and name no arrows.
    involved: dict[str, set[int]] = field(default_factory=dict)

    def note(self, measure: str, *indexes: int) -> None:
        """Record arrows that `measure` counted."""
        self.involved.setdefault(measure, set()).update(indexes)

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
        if corners > MAX_BENDS:
            found.over_two_bends += 1
            found.note("over_two_bends", edge["index"])
        own = pieces[edge["index"]]
        jogs = sum(piece.length < MIN_JOG - EPS for piece in own) if len(own) > 1 else 0
        if jogs:
            found.short_jogs += jogs
            found.note("short_jogs", edge["index"])
    indexes = list(pieces)
    for i, a in enumerate(indexes):
        for b in indexes[i + 1:]:
            count = sum(crosses(s, t) for s in pieces[a] for t in pieces[b])
            if count:
                found.crossings += count
                found.note("crossings", a, b)
    found.spacing = spacing_problems([piece for own in pieces.values() for piece in own])
    for edge in edges:
        label = edge.get("label")
        if not label:
            continue
        own = min(rect_distance(label, piece) for piece in pieces[edge["index"]])
        others = [rect_distance(label, piece) for index, mine in pieces.items()
                  if index != edge["index"] for piece in mine]
        if own > LABEL_SLACK:
            found.labels_off_line += 1
            found.note("labels_off_line", edge["index"])
        if others and min(others) < max(own + LABEL_CLEAR, LABEL_GAP):
            found.labels_near_other += 1
            found.note("labels_near_other", edge["index"])
    return found


@dataclass(frozen=True)
class LineProblem:
    """One measure over its limit on one view."""

    screen: str  # ROOT, or the id of the box that owns the sub-map
    width: str  # "wide" or "narrow"
    level: str  # "compact", "details" or "sources"
    measure: str  # a key of LIMITS
    value: int
    limit: int
    arrows: tuple[int, ...] = ()  # indexes into the screen's edges of the arrows involved

    def __str__(self) -> str:
        where = "top screen" if self.screen == ROOT else f"sub-map {self.screen}"
        rule = LIMITS[self.measure]
        return (f"{where}, {self.width}, {LEVEL_NAMES.get(self.level, self.level)}: "
                f"{rule.name} {self.value}, limit {self.limit}, {self.value - self.limit} over "
                f"({rule.reason})")


def view_problems(screen: str, width: str, level: str, view: dict[str, Any]) -> list[LineProblem]:
    """Each measure of one view that is over its limit."""
    found = measure(view)
    top_overview = screen == ROOT and level == "compact"
    problems = []
    for key, rule in LIMITS.items():
        limit = rule.value(found.arrows, top_overview)
        if getattr(found, key) > limit:
            problems.append(LineProblem(screen, width, level, key, getattr(found, key), limit,
                                        tuple(sorted(found.involved.get(key, ())))))
    return problems


def views(layout: dict[str, Any]) -> Iterator[tuple[str, str, str, dict[str, Any]]]:
    """(screen, width, level, view) for every view in `layout`, the top screen first."""
    screens = layout.get("screens") if isinstance(layout, dict) else None
    if not isinstance(screens, dict) or ROOT not in screens:
        raise LineCheckError("layout.json has no top screen")
    for screen_id, widths in screens.items():
        for width in ("wide", "narrow"):
            levels = widths.get(width) if isinstance(widths, dict) else None
            if not isinstance(levels, dict) or "compact" not in levels:
                raise LineCheckError(f"layout.json has no {width} Overview for screen {screen_id}")
            for level, view in levels.items():
                if not isinstance(view, dict):
                    raise LineCheckError(f"layout.json's {screen_id} {width} {level} is not a view")
                yield screen_id, width, level, view


def layout_problems(layout: dict[str, Any]) -> list[LineProblem]:
    """Every measure over its limit, on every screen, width and level of `layout`."""
    problems = []
    for screen_id, width, level, view in views(layout):
        problems += view_problems(screen_id, width, level, view)
    return problems
