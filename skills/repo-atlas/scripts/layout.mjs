#!/usr/bin/env node
/* layout.mjs: compute where every box, group band, arrow and arrow label sits, for every
   screen of a map.json (sub-maps included), at two widths and three depth levels.

   Usage: node layout.mjs [--fallback] <map.json> <layout.json>
   --fallback lays out every screen's wide views with the column fallback (the phone column
   at wide box width) instead of the searched rows layout.

   Output (layout.json):
     {"screens": {"_root" | <node id with a sub-map>: {"wide" | "narrow": {
        "compact" | "details" | "sources": {
          "width", "height",
          "groups": {<group id>: {x, y, width, height}},
          "nodes":  {<node id>: {x, y, width, height}},
          "edges":  [{"index", "points": [[x, y], ...], "label": {x, y, width, height, align?, lines?}}
                     or {"index", "hidden": true, "reveal": [[x, y], ...], "label": {x, y, width, height}}]}}}}}
   "compact" is the Overview level. Edge "index" is the edge's position in its screen's list.
   A label's text is centred in its box, or pushed to the right edge when align is "end" or
   the left edge when it is "start". "lines": 2 marks a phone lane label wrapped onto two lines.
   An edge is "hidden" at every level when one of its boxes is in a spanning group ("spans":
   "all", see "Spanning groups"): the page draws its "reveal" route only while a box of that
   group is hovered, focused or open in the card, with its label, and the card lists it (see
   "Reveal routes"). The line checks measure reveal routes in their hover views.

   Wide ("rows and channels", see that section): each group is one row of boxes, rows sit in
   tiers top to bottom as the arrows run (spanning groups on top), and this script orders,
   places and routes them itself. The order is searched (see "Search"): candidates are drawn
   at every level, with their phone views, and scored with the line checks (line_checks.mjs,
   the same counts as line_checks.py). When the best still breaks a line rule, or a row is too
   wide for the page even with its arrows in lanes, the wide views use the column fallback
   (see "One screen") if it breaks fewer; a note on stderr says so.
   Narrow (328 px or less, to fit a 360 px phone): the groups stacked top to bottom in the
   wide layout's tier order, one column of boxes each, reordered within tiers to cut
   crossings; an arrow to anything but the box just below takes a side lane, LANE_SPACING
   apart.

   Box heights follow rows: boxes side by side in one row share the tallest one's height, and
   a box alone in its row (every box on narrow) keeps its own. Heights come from estimated text
   lines, so the numbers below mirror map.css; change both together.

   Exit codes: 0 written, 2 can't run (bad input), with the reason on stderr. */

import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { hoverViews, screensOf, viewScore } from "./line_checks.mjs";

const ROOT = "_root";
const LEVELS = ["compact", "details", "sources"];
const BOX_WIDTH = {
  wide: { compact: 216, details: 248, sources: 248 },
  narrow: { compact: 240, details: 240, sources: 240 },
};

/* From map.css (.node and its parts). Character widths are generous averages for system
   fonts, so estimates lean tall rather than short. Nothing in a box is cut: labels, folders,
   purposes, quotes and source paths wrap, and the box is sized to hold all of it. */
const BOX = { padY: 10, padX: 12, border: 1, gap: 6, icon: 32, iconGap: 10, badge: 18 };
const LABEL = { charWidth: 8.6, lineHeight: 18.75 };
const FOLDER = { charWidth: 6.8, lineHeight: 14.3, top: 2 }; // 11 px mono
const SMALL = { charWidth: 7.1, lineHeight: 18.2 };
const SOURCES = { charWidth: 7.0, lineHeight: 15.6, gap: 3, max: 3 }; // 11.5 px mono
const EDGE_LABEL = { charWidth: 6.8, padX: 16, height: 18, wrapHeight: 34 }; // wrapHeight: two lines
const GROUP_PAD = { top: 34, side: 16, bottom: 16 };
const BAND_LABEL_CHAR = 8.4; // 11 px bold capitals with 0.09em letter spacing
/* A spanning group's note, "Applies to everything below" (map.js), on its own line under the
   band label: 11 px regular; the width is a generous estimate. */
const BAND_NOTE = { width: 176, height: 14 };

/* Narrow stacking: 272 px bands plus up to three side lanes fit the 328 px a 360 px phone
   leaves after the page's 16 px side padding; with more lanes the boxes get narrower. */
const STACK = { nodeGap: 36, groupGap: 28 };
const NARROW_ROOM = 328 - 4; // the layout adds 4 px to its width
const LANE_LABEL_GAP = 3;
const ROW_CLEAR = 16; // px between two labels in one row (over two characters), so they read as two
const JOINT_LIMIT = 5000; // most box orders improveColumn tries at once (about 0.02 ms each)

/* --- Spanning groups -------------------------------------------------------
   A group marked "spans": "all" applies to most of its screen (rules, guides, tests). Its band
   sits on top with a note under its label, and no level draws its arrows, so the main path
   stays easy to follow. Each of its arrows gets a reveal route, drawn only on demand. */

const spansAll = (group) => group.spans === "all";

/** px from a band's top to its boxes: room for its label, and for a spanning band's note. */
const bandTop = (group) => GROUP_PAD.top + (spansAll(group) ? BAND_NOTE.height : 0);

/** Indexes of the arrows `screen` doesn't draw, at any level: every arrow to or from a box in
    a spanning group. */
function hiddenEdges(screen) {
  const spanning = new Set(screen.groups.filter(spansAll).map((group) => group.id));
  const groupOf = Object.fromEntries(screen.nodes.map((node) => [node.id, node.group]));
  return new Set(screen.edges.flatMap((edge, index) => (
    spanning.has(groupOf[edge.from]) || spanning.has(groupOf[edge.to]) ? [index] : [])));
}

const segments = (points) => points.slice(1).map((point, i) => [points[i], point]);

/* --- Reveal routes ------------------------------------------------------------
   A spanning group's arrows are drawn only on demand: while one of its boxes is hovered,
   focused or open, the page shows that box's reveal routes at full strength and fades every
   other arrow (map.js's focusArrows). Those routes make a view of their own for the line
   checks (line_checks.py's hover views). Each route is tried in every shape with at most two
   corners, between any side of one of its boxes and any side of the other, and the first of
   these wins, in order:
   1. it never passes through, or within BOX_CLEAR of, a box it doesn't connect to;
   2. it keeps the line rules with the routes shown with it (no crossings, lines a lane apart,
      no short jogs, clear of their labels), keeps a lane from every drawn (faded) arrow
      running alongside it, and its ends a lane from other ends on the same side;
   3. it crosses the fewest bands that hold neither of its boxes: it goes around through empty
      space, or through a gap between boxes where it must cross;
   4. it passes under the fewest labels (the drawn arrows' and the bands'; a band's label is
      drawn over the arrows) and runs along the fewest band borders closer than BOX_CLEAR;
   5. then it takes fewer corners, crosses fewer drawn arrows, stays inside the view and is
      shorter; and its label finds a clear spot (ROUTE_TRIES routes are tried for one).
   In a column (phones, and the column fallback) a route may take a lane outside the drawn
   ones, on either side, while the view stays within its widest (a phone's 328 px); the view
   grows to hold it. Routes for different boxes are never shown together, so they may share
   lanes. */

const BOX_CLEAR = 8; // px a line keeps from every box it doesn't connect to (line_checks.py's BOX_CLEAR)
const PORT_MARGIN = 10; // px between a reveal route's end and its box's corner
const OUTSIDE_LANES = 8; // lane places tried outside the bands, on each side
const ROUTE_TRIES = 400; // most routes tried for one arrow while looking for a clear label spot
const PHONE_WIDTH = NARROW_ROOM + 4; // the widest a phone view may grow

/** A box's four sides: where a route may leave or enter it (`at`, between `lo` and `hi`
    along the side), and whether its first piece runs up and down (`upright`). */
function sidesOf(box) {
  const [right, bottom] = [box.x + box.width, box.y + box.height];
  return [
    { upright: true, at: box.y, lo: box.x, hi: right, out: -1 },
    { upright: true, at: bottom, lo: box.x, hi: right, out: 1 },
    { upright: false, at: box.x, lo: box.y, hi: bottom, out: -1 },
    { upright: false, at: right, lo: box.y, hi: bottom, out: 1 },
  ];
}

/** Where along `side` a route may end: a lane apart from its middle, and at each of `places`
    (the coordinates tried for lanes) that falls on it, PORT_MARGIN from its corners. */
function portsOn(side, places) {
  const [lo, hi] = [side.lo + PORT_MARGIN, side.hi - PORT_MARGIN];
  const middle = (side.lo + side.hi) / 2;
  if (lo > hi) return [middle];
  const ports = new Set();
  for (let k = 0; middle - k * LANE_SPACING >= lo; k += 1) {
    ports.add(middle - k * LANE_SPACING);
    if (middle + k * LANE_SPACING <= hi) ports.add(middle + k * LANE_SPACING);
  }
  for (const place of places) if (place >= lo && place <= hi) ports.add(place);
  return [...ports];
}

/** Straight pieces of `points` as {a, b, upright, at, lo, hi, interior}. */
function piecesOf(points) {
  return points.slice(1).map((b, i) => {
    const a = points[i];
    const upright = Math.abs(a[0] - b[0]) < 0.5;
    return {
      a, b, upright, at: upright ? a[0] : a[1],
      lo: upright ? Math.min(a[1], b[1]) : Math.min(a[0], b[0]),
      hi: upright ? Math.max(a[1], b[1]) : Math.max(a[0], b[0]),
      interior: i > 0 && i < points.length - 2,
    };
  });
}

/** Whether two pieces cross inside both (line_checks.py's crosses). */
function piecesCross(p, q) {
  if (p.upright === q.upright) return false;
  const [v, h] = p.upright ? [p, q] : [q, p];
  return h.lo + 0.5 < v.at && v.at < h.hi - 0.5 && v.lo + 0.5 < h.at && h.at < v.hi - 0.5;
}

/** Whether two parallel pieces run side by side closer than the line rules allow: closer than
    a lane, or (both between corners) neither one lane nor two or more apart. */
function tooClose(p, q, lanes) {
  if (p.upright !== q.upright || Math.min(p.hi, q.hi) - Math.max(p.lo, q.lo) <= 0.5) return false;
  const gap = Math.abs(p.at - q.at);
  if (gap >= 2 * LANE_SPACING - 0.5) return false;
  return gap < LANE_SPACING - 0.5 || (lanes && p.interior && q.interior && gap > LANE_SPACING + 0.5);
}

/** Whether a piece runs inside `band` (not just along or up to its border). */
const runsThrough = (piece, band) => {
  const [x1, x2] = piece.upright ? [piece.at, piece.at] : [piece.lo, piece.hi];
  const [y1, y2] = piece.upright ? [piece.lo, piece.hi] : [piece.at, piece.at];
  return x1 < band.x + band.width - 0.5 && x2 > band.x + 0.5 && y1 < band.y + band.height - 0.5 && y2 > band.y + 0.5;
};

/** Every route from `a` to `b` with at most two corners whose pieces are at least MIN_JOG
    long, leave `a` and enter `b` square to their sides from outside, and pass no other box
    (`boxes`: [id, box] pairs; `ends`: the two ids) within BOX_CLEAR; middle pieces at `xs`
    and `ys`, and every point inside `bounds`. */
function routesBetween(a, b, ends, boxes, xs, ys, bounds) {
  const routes = [];
  const inX = (x) => x >= bounds.x0 && x <= bounds.x1;
  const inY = (y) => y >= bounds.y0 && y <= bounds.y1;
  const clear = (p, q, skip) => boxes.every(([id, box]) => skip.includes(id) || rectLineDistance(box, [p, q]) >= BOX_CLEAR - 0.5);
  /* Where a line across at `at` (`upright`: a line up and down at x = at) may not run: the
     boxes it passes, widened by BOX_CLEAR. */
  const blockedAlong = (upright, at) => boxes.map(([, box]) => (upright
    ? [box.x, box.x + box.width, box.y, box.y + box.height] : [box.y, box.y + box.height, box.x, box.x + box.width]))
    .filter(([lo, hi]) => lo - BOX_CLEAR < at && at < hi + BOX_CLEAR).map(([, , lo, hi]) => [lo - BOX_CLEAR, hi + BOX_CLEAR]);
  for (const s of sidesOf(a)) {
    for (const t of sidesOf(b)) {
      const from = portsOn(s, s.upright ? xs : ys).filter(s.upright ? inX : inY);
      const to = portsOn(t, t.upright ? xs : ys).filter(t.upright ? inX : inY);
      const start = (p) => (s.upright ? [p, s.at] : [s.at, p]);
      const end = (q) => (t.upright ? [q, t.at] : [t.at, q]);
      const mid = (p, m) => (s.upright ? [p, m] : [m, p]);
      if (s.upright === t.upright) {
        /* Straight across, when the sides face each other. */
        if ((t.at - s.at) * s.out > 0 && (s.at - t.at) * t.out > 0) {
          for (const p of from) if (to.some((q) => Math.abs(p - q) < 0.5) && clear(start(p), end(p), ends)) routes.push([start(p), end(p)]);
        }
        /* Out, across at m, and in. */
        for (const m of s.upright ? ys : xs) {
          if (!(s.upright ? inY(m) : inX(m)) || (m - s.at) * s.out < MIN_JOG - 0.5 || (m - t.at) * t.out < MIN_JOG - 0.5) continue;
          const outs = from.filter((p) => clear(start(p), mid(p, m), [ends[0]]));
          if (!outs.length) continue;
          const ins = to.filter((q) => clear(mid(q, m), end(q), [ends[1]]));
          const blocked = blockedAlong(!s.upright, m);
          for (const p of outs) {
            for (const q of ins) {
              const [lo, hi] = [Math.min(p, q), Math.max(p, q)];
              if (hi - lo < MIN_JOG - 0.5 || blocked.some(([l, h]) => lo < h && hi > l)) continue;
              routes.push([start(p), mid(p, m), mid(q, m), end(q)]);
            }
          }
        }
      } else {
        /* Out and into the other box's side, with one corner. */
        for (const p of from) {
          for (const q of to) {
            const corner = s.upright ? [p, q] : [q, p];
            const [first, second] = s.upright ? [q - s.at, corner[0] - t.at] : [q - s.at, corner[1] - t.at];
            if (first * s.out < MIN_JOG - 0.5 || second * t.out < MIN_JOG - 0.5) continue;
            if (clear(start(p), corner, [ends[0]]) && clear(corner, end(q), [ends[1]])) routes.push([start(p), corner, end(q)]);
          }
        }
      }
    }
  }
  return routes;
}

/** The coordinates tried for a reveal route's middle pieces: lanes outside every band and
    box, the middle of each band's padding and of each gap between boxes, and a lane either
    side of every drawn line. */
function routePlaces(view, drawn) {
  const xs = new Set();
  const ys = new Set();
  for (const band of Object.values(view.groups)) {
    for (let k = 0; k < OUTSIDE_LANES; k += 1) {
      xs.add(band.x - TRACK_PAD - k * LANE_SPACING).add(band.x + band.width + TRACK_PAD + k * LANE_SPACING);
      ys.add(band.y - BOX_CLEAR - k * LANE_SPACING).add(band.y + band.height + BOX_CLEAR + k * LANE_SPACING);
    }
    xs.add(band.x + GROUP_PAD.side / 2).add(band.x + band.width - GROUP_PAD.side / 2);
    ys.add(band.y + band.height - GROUP_PAD.bottom / 2);
  }
  const boxes = Object.values(view.nodes);
  for (const box of boxes) {
    for (let k = 0; k < 3; k += 1) {
      xs.add(box.x - BOX_CLEAR - k * LANE_SPACING).add(box.x + box.width + BOX_CLEAR + k * LANE_SPACING);
      ys.add(box.y - BOX_CLEAR - k * LANE_SPACING).add(box.y + box.height + BOX_CLEAR + k * LANE_SPACING);
    }
    for (const other of boxes) {
      const sideBySide = box.y < other.y + other.height && other.y < box.y + box.height;
      if (sideBySide && other.x > box.x + box.width) xs.add((box.x + box.width + other.x) / 2);
      const stacked = box.x < other.x + other.width && other.x < box.x + box.width;
      if (stacked && other.y > box.y + box.height) ys.add((box.y + box.height + other.y) / 2);
    }
  }
  for (const piece of drawn) {
    for (const step of [-2, -1, 1, 2]) (piece.upright ? xs : ys).add(piece.at + step * LANE_SPACING);
  }
  return { xs: [...xs], ys: [...ys] };
}

/** Whether a piece runs alongside a border of `band` closer than BOX_CLEAR, so it seems to
    trace it. */
function tracesBorder(piece, band) {
  const [edges, lo, hi] = piece.upright
    ? [[band.x, band.x + band.width], band.y, band.y + band.height]
    : [[band.y, band.y + band.height], band.x, band.x + band.width];
  return edges.some((edge) => Math.abs(edge - piece.at) < BOX_CLEAR - 0.5) && Math.min(hi, piece.hi) - Math.max(lo, piece.lo) > MIN_JOG;
}

/** The parts of a reveal route's rank that don't depend on the routes shown with it: line
    rules broken with the drawn arrows (running alongside closer than a lane, ends within a
    lane of theirs), labels and band borders it passes, bands crossed, corners, drawn arrows
    crossed, and length. */
function fixedRank(points, pieces, fixed) {
  let rules = 0;
  let labels = 0;
  for (const piece of pieces) {
    const line = [piece.a, piece.b];
    for (const other of fixed.drawn) rules += Number(tooClose(piece, other, false));
    for (const rect of fixed.labels) labels += Number(rectLineDistance(rect, line) < 2);
    for (const band of fixed.allBands) labels += Number(tracesBorder(piece, band));
  }
  rules += endClashes(points, fixed.ends);
  const bands = fixed.bands.filter((band) => pieces.some((piece) => runsThrough(piece, band))).length;
  const crossed = pieces.reduce((sum, piece) => sum + fixed.drawn.filter((other) => piecesCross(piece, other)).length, 0);
  const length = pieces.reduce((sum, piece) => sum + piece.hi - piece.lo, 0);
  return { rules, labels, bands, bends: pieces.length - 1, crossed, length };
}

/** Ends of `points` within a lane of one of `ends` on the same side of a box. */
const endClashes = (points, ends) => [points[0], points[points.length - 1]].reduce((sum, end) => sum + ends.filter((other) =>
  (Math.abs(other[0] - end[0]) < 0.5 && Math.abs(other[1] - end[1]) < LANE_SPACING - 0.5)
  || (Math.abs(other[1] - end[1]) < 0.5 && Math.abs(other[0] - end[0]) < LANE_SPACING - 0.5)).length, 0);

/** How a reveal route ranks (lower first; see the section comment): [line rules broken (with
    the routes shown with it too: crossings, lines closer than the rules allow, passing their
    labels, ends within a lane of theirs), bands crossed, labels and band borders passed,
    corners, drawn arrows crossed, px outside the view, length]. */
function routeRank(candidate, context) {
  let rules = candidate.fixed.rules + endClashes(candidate.points, context.ends);
  for (const piece of candidate.pieces) {
    const line = [piece.a, piece.b];
    for (const other of context.shown) rules += Number(piecesCross(piece, other)) + Number(tooClose(piece, other, true));
    for (const rect of context.shownLabels) rules += Number(rectLineDistance(rect, line) < LABEL_GAP + 0.5);
  }
  const outside = Math.max(0, context.extent.lo - candidate.lo) + Math.max(0, candidate.hi - context.extent.hi);
  const { labels, bands, bends, crossed, length } = candidate.fixed;
  return [rules, bands, labels, bends, crossed, outside, length];
}

const ORDER_TRIES = 4; // arrows shown together whose every routing order is tried (4! = 24 orders)

/** Every order of `list` when it has at most ORDER_TRIES items, else as it is and reversed. */
const routingOrders = (list) => (list.length <= ORDER_TRIES ? reorders(list) : [list, list.slice().reverse()]);

/** {view, broken}: `view` with a reveal route and label on each hidden arrow (see the section
    comment), and how many of rule 2's counts the routes still break (a label with no clear
    spot counts one). `column` for a column view, which may grow sideways up to `widest` px. */
function withReveals(screen, view, column, widest = view.width) {
  const hiddenRoutes = view.edges.filter((route) => route.hidden);
  if (!hiddenRoutes.length) return { view, broken: 0 };
  const groupOf = Object.fromEntries(screen.nodes.map((node) => [node.id, node.group]));
  const spanning = new Set(screen.groups.filter(spansAll).map((group) => group.id));
  const boxes = Object.entries(view.nodes);
  const drawnRoutes = view.edges.filter((route) => route.points);
  const drawn = drawnRoutes.flatMap((route) => piecesOf(route.points));
  const drawnLines = drawn.map((piece) => [piece.a, piece.b]);
  const drawnEnds = drawnRoutes.flatMap((route) => [route.points[0], route.points[route.points.length - 1]]);
  const bandLabels = screen.groups.filter((group) => view.groups[group.id]).map((group) => bandLabelRect(group, view.groups[group.id]));
  const drawnLabels = drawnRoutes.filter((route) => route.label).map((route) => route.label);
  const { xs, ys } = routePlaces(view, drawn);
  const content = [...Object.values(view.groups), ...drawnLabels];
  const extent = {
    lo: Math.min(...content.map((shape) => shape.x), ...drawn.map((piece) => (piece.upright ? piece.at : piece.lo))),
    hi: Math.max(...content.map((shape) => shape.x + shape.width), ...drawn.map((piece) => (piece.upright ? piece.at : piece.hi))),
  };
  const span = widest - 2 * SIDE_MARGIN; // the widest the content may spread, in a column
  const bounds = column
    ? { x0: extent.hi - span, x1: extent.lo + span, y0: MARGIN, y1: view.height - MARGIN }
    : { x0: MARGIN, x1: view.width - MARGIN, y0: MARGIN, y1: view.height - MARGIN };

  const shownBy = (edge) => [edge.from, edge.to].filter((id) => spanning.has(groupOf[id]));
  const centre = (id) => [view.nodes[id].x + view.nodes[id].width / 2, view.nodes[id].y + view.nodes[id].height / 2];
  const reach = (edge) => Math.abs(centre(edge.from)[0] - centre(edge.to)[0]) + Math.abs(centre(edge.from)[1] - centre(edge.to)[1]);
  const candidates = new Map(hiddenRoutes.map((route) => {
    const edge = screen.edges[route.index];
    const fed = [groupOf[edge.from], groupOf[edge.to]].map((id) => view.groups[id]);
    const fixed = {
      drawn, ends: drawnEnds, labels: [...drawnLabels, ...bandLabels], allBands: Object.values(view.groups),
      bands: Object.values(view.groups).filter((band) => !fed.includes(band)),
    };
    return [route.index, routesBetween(view.nodes[edge.from], view.nodes[edge.to], [edge.from, edge.to], boxes, xs, ys, bounds)
      .map((points) => {
        const pieces = piecesOf(points);
        const xsUsed = points.map((point) => point[0]);
        return { points, pieces, lo: Math.min(...xsUsed), hi: Math.max(...xsUsed), fixed: fixedRank(points, pieces, fixed) };
      })];
  }));

  /* Routes one arrow against those already `placed` that are shown with it; returns its route,
     label and rank, the rank's first count raised by one when its label found no clear spot. */
  const routeOne = (index, placed, used) => {
    const edge = screen.edges[index];
    const sets = shownBy(edge);
    const together = [...placed].filter(([other]) => shownBy(screen.edges[other]).some((id) => sets.includes(id))).map(([, route]) => route);
    const context = {
      shown: together.flatMap((route) => piecesOf(route.points)),
      shownLabels: together.map((route) => route.label),
      ends: together.flatMap((route) => [route.points[0], route.points[route.points.length - 1]]),
      extent: used,
    };
    const fits = (lo, hi) => !column || Math.max(used.hi, hi) - Math.min(used.lo, lo) <= span;
    const ranked = candidates.get(index).filter((candidate) => fits(candidate.lo, candidate.hi))
      .map((candidate) => ({ points: candidate.points, rank: routeRank(candidate, context) }))
      .sort((p, q) => (lexLess(p.rank, q.rank) ? -1 : lexLess(q.rank, p.rank) ? 1 : 0));
    if (!ranked.length) throw new Error(`no reveal route for the arrow ${edge.from} → ${edge.to}`);
    const blocked = [...Object.values(view.nodes), ...drawnLabels.map(padded), ...bandLabels, ...together.map((route) => padded(route.label))];
    const shownLines = context.shown.map((piece) => [piece.a, piece.b]);
    const allowed = column ? { lo: used.hi - span, hi: used.lo + span } : { lo: bounds.x0, hi: bounds.x1 };
    for (const { points, rank } of ranked.slice(0, ROUTE_TRIES)) {
      const label = revealLabel(points, edgeLabelWidth(edge.label), allowed, blocked, shownLines, drawnLines);
      if (label && fits(label.x, label.x + label.width)) return { points, label, rank };
    }
    const { points, rank } = ranked[0];
    return { points, label: centredLabel(points, edgeLabelWidth(edge.label)), rank: [rank[0] + 1, ...rank.slice(1)] };
  };

  /* Arrows shown by two boxes first; then each box's arrows, in the routing order whose ranks
     add up lowest (the first such order, shortest arrows first, on a tie). */
  const byReach = (list) => list.slice().sort((i, j) => (reach(screen.edges[i]) - reach(screen.edges[j])) || (i - j));
  const hiddenIndexes = hiddenRoutes.map((route) => route.index);
  const batches = [byReach(hiddenIndexes.filter((index) => shownBy(screen.edges[index]).length > 1)).map((index) => [index])];
  for (const node of screen.nodes) {
    const own = hiddenIndexes.filter((index) => { const ids = shownBy(screen.edges[index]); return ids.length === 1 && ids[0] === node.id; });
    if (own.length) batches.push([byReach(own)]);
  }
  let placed = new Map();
  let used = { ...extent };
  for (const batch of batches.flat()) {
    let best = null;
    for (const order of batch.length > 1 ? routingOrders(batch) : [batch]) {
      const trial = new Map(placed);
      const grown = { ...used };
      const total = [0, 0, 0, 0, 0, 0, 0];
      for (const index of order) {
        const route = routeOne(index, trial, grown);
        trial.set(index, route);
        route.rank.forEach((value, k) => { total[k] += value; });
        for (const x of [...route.points.map((point) => point[0]), route.label.x, route.label.x + route.label.width]) {
          grown.lo = Math.min(grown.lo, x);
          grown.hi = Math.max(grown.hi, x);
        }
      }
      if (!best || lexLess(total, best.total)) best = { trial, grown, total };
    }
    placed = best.trial;
    used = best.grown;
  }
  const edges = view.edges.map((route) => (route.hidden
    ? { index: route.index, hidden: true, reveal: placed.get(route.index).points, label: placed.get(route.index).label }
    : route));
  const result = { ...view, edges };
  /* A column grows sideways to hold lanes outside its drawn ones. */
  if (column) {
    const dx = used.lo < extent.lo ? Math.max(0, Math.ceil(SIDE_MARGIN - used.lo)) : 0;
    if (dx) shiftView(result, dx);
    result.width = Math.max(view.width + dx, Math.ceil(used.hi + dx + SIDE_MARGIN));
  }
  return { view: result, broken: [...placed.values()].reduce((sum, route) => sum + route.rank[0], 0) };
}

const padded = (rect) => ({ x: rect.x - 4, y: rect.y - 4, width: rect.width + 8, height: rect.height + 8 });

/** Moves everything in `view` `dx` px right, in place. */
function shiftView(view, dx) {
  for (const shape of [...Object.values(view.groups), ...Object.values(view.nodes)]) shape.x += dx;
  view.edges = view.edges.map((route) => {
    const moved = { ...route };
    for (const key of ["points", "reveal"]) if (route[key]) moved[key] = route[key].map(([x, y]) => [x + dx, y]);
    if (route.label) moved.label = { ...route.label, x: route.label.x + dx };
    return moved;
  });
}

/** Where a reveal route's `width` px label goes: on the route (labelSpot), or else just beside
    one of its vertical pieces (a phone's lane runs close to the boxes), clear of every
    rectangle in `blocked`, between `allowed.lo` and `allowed.hi` across, and more than
    LABEL_GAP from every line in `hard` (the routes shown with it); spots also clear of the
    drawn arrows' `lines` come first. Null when no spot is clear. */
function revealLabel(points, width, allowed, blocked, hard, lines) {
  const height = EDGE_LABEL.height;
  const inside = (spot) => spot && spot.x >= allowed.lo && spot.x + spot.width <= allowed.hi;
  const beside = (clear) => {
    for (const [a, b] of segments(points)) {
      if (a[0] !== b[0]) continue;
      const [top, bottom] = [Math.min(a[1], b[1]) + 8, Math.max(a[1], b[1]) - 8];
      const middle = (top + bottom) / 2;
      for (let step = 0; step <= (bottom - top - height) / 2; step += 2) {
        for (const centre of step ? [middle + step, middle - step] : [middle]) {
          for (const x of [a[0] - LANE_LABEL_GAP - width, a[0] + LANE_LABEL_GAP]) {
            const spot = { x, y: centre - height / 2, width, height };
            if (inside(spot) && !clashes(spot, blocked) && clear.every((line) => rectLineDistance(spot, line) >= LABEL_GAP + 1)) return spot;
          }
        }
      }
    }
    return null;
  };
  for (const clear of [hard.concat(lines), hard]) {
    const on = spotOn(points, width, blocked, clear);
    if (inside(on)) return on;
    const side = beside(clear);
    if (side) return side;
  }
  return null;
}

/* --- Text estimates ------------------------------------------------------- */

/** Lines `text` takes at `width` px, wrapping at spaces and inside long words. */
export function lineCount(text, charWidth, width) {
  const perLine = Math.max(1, Math.floor(width / charWidth));
  let lines = 1;
  let used = 0;
  for (const word of String(text).split(/\s+/).filter(Boolean)) {
    if (used === 0) used = word.length;
    else if (used + 1 + word.length <= perLine) used += 1 + word.length;
    else {
      lines += 1;
      used = word.length;
    }
    while (used > perLine) {
      lines += 1;
      used -= perLine;
    }
  }
  return lines;
}

/** Lines a path takes at `width` px. The page breaks a path only after "/", "_", "." or "-"
    (map.js's pathText), and inside a piece only when the piece is longer than a line. */
export function pathLines(path, charWidth, width) {
  const perLine = Math.max(1, Math.floor(width / charWidth));
  const pieces = String(path).match(/[^/_.-]*[/_.-]?/g).filter(Boolean);
  let lines = 1;
  let used = 0;
  for (const piece of pieces) {
    if (used + piece.length <= perLine) {
      used += piece.length;
    } else if (piece.length <= perLine) {
      lines += 1;
      used = piece.length;
    } else {
      if (used > 0) lines += 1; // a piece longer than a line starts a line, then breaks inside
      lines += Math.ceil(piece.length / perLine) - 1;
      used = piece.length % perLine || perLine;
    }
  }
  return lines;
}

/** Estimated height of `node`'s box at `level` when the box is `width` px wide. */
export function boxHeight(node, width, level) {
  const inner = width - 2 * BOX.padX - 2 * BOX.border;
  const labelWidth = inner - BOX.icon - BOX.iconGap - (node.children ? BOX.badge : 0);
  /* An outside box says so on the folder's line. */
  const folderLines = node.outside ? lineCount("outside this repo", FOLDER.charWidth, labelWidth)
    : node.folder ? pathLines(node.folder, FOLDER.charWidth, labelWidth) : 0;
  const head = lineCount(node.label, LABEL.charWidth, labelWidth) * LABEL.lineHeight
    + (folderLines ? FOLDER.top + folderLines * FOLDER.lineHeight : 0) + 1;
  let height = 2 * BOX.padY + 2 * BOX.border + Math.max(BOX.icon, head);
  if (level === "details") {
    height += BOX.gap + lineCount(node.purpose, SMALL.charWidth, inner) * SMALL.lineHeight;
    if (node.quote) {
      const quote = `“${node.quote.text}”`;
      height += BOX.gap + lineCount(quote, SMALL.charWidth, inner) * SMALL.lineHeight;
    }
  } else if (level === "sources") {
    const shown = node.sources.slice(0, SOURCES.max);
    const lines = shown.reduce((sum, path) => sum + pathLines(path, SOURCES.charWidth, inner), 0)
      + (node.sources.length > SOURCES.max ? 1 : 0); // "+N more"
    const items = shown.length + (node.sources.length > SOURCES.max ? 1 : 0);
    height += BOX.gap + lines * SOURCES.lineHeight + (items - 1) * SOURCES.gap;
  }
  return Math.ceil(height);
}

function edgeLabelWidth(text) {
  return Math.ceil(String(text).length * EDGE_LABEL.charWidth + EDGE_LABEL.padX);
}

/** The width of `text` wrapped onto two lines at the space that makes the longer line
    shortest, or null when it has no space. */
function wrappedLabelWidth(text) {
  const words = String(text).split(" ");
  if (words.length < 2) return null;
  let best = Infinity;
  for (let k = 1; k < words.length; k += 1) {
    best = Math.min(best, Math.max(words.slice(0, k).join(" ").length, words.slice(k).join(" ").length));
  }
  return Math.ceil(best * EDGE_LABEL.charWidth + EDGE_LABEL.padX);
}

/* --- Wide: rows and channels ----------------------------------------------
   Each group is one row of boxes (a band). Bands sit in tiers, top to bottom: a band sits
   below the bands its arrows come from, and bands with no arrows between them share a tier
   when they fit side by side. ELK can't keep a group in one row while it lays out and routes
   the whole graph (PLAN D18), so this code lays the rows out itself, in four steps:
   1. Order (see "Search"): the layering of the bands, the boxes in each row and the bands
      and corridors in each tier: the candidate that best meets the line rules.
   2. Place (placeTiers): boxes slide sideways, never closer than their gaps, until as many
      arrows as possible run straight down.
   3. Route (drawRows): an arrow between neighbours in a row runs straight across at
      mid-height. Any other leaves the bottom of its box and enters the top of the other, and
      runs its horizontal piece on a track in the channel between two tiers. Tracks are
      LANE_SPACING apart and stacked to cut crossings; a channel is as tall as its tracks
      need. An arrow that skips a tier runs down a corridor beside the bands in between.
   4. Label (labelSpot): each label is centred on the longest straight piece of its own
      arrow, or slid along it, clear of every box, label and other line. */

const LANE_SPACING = 14; // px between lines side by side, on wide and narrow screens
const TRACK_PAD = 16; // px between a band and the nearest track or corridor
const BAND_GAP = 32; // px between bands side by side
const BOX_GAP = 40; // px between neighbours in a row with no arrow between them
const LABEL_PAD = 16; // px each side of the label on an arrow between neighbours
const CHANNEL = { empty: 28, used: 48 }; // px between tiers, without and with arrows
const LABEL_GAP = 8; // px a label keeps from every line but its own (line_checks.py's LABEL_GAP)
const MIN_JOG = 16; // px: the shortest piece between two corners, twice map.js's 8 px radius
const PORT_SHIFT = 32; // px an arrow end may move from its evenly spaced spot to run straight
const MARGIN = 4; // px around the layout
/* The widest row the page can still shrink (never below map.js's MIN_FIT, 0.8) into the
   1216 px a 1280 px screen leaves for the map. A wider row moves its arrows to lanes, and
   a screen with a row still too wide uses the column fallback. */
const MAX_ROW_WIDTH = Math.floor(1216 / 0.8);
const PACK_PULL = { row: 0.3, tier: 0.15 }; // how hard neighbours pull together; an arrow pulls 1
const CORRIDOR_PULL = 1000; // a corridor sits under its arrow's upper end: the bands beside it make room
const EXTRA_BENDS_COST = 6; // in orderCost: an arrow whose corridors sit under neither of its boxes bends 4 times

const bandLabelWidth = (group) => group.label.length * BAND_LABEL_CHAR + 8;
/** The widest line of a band's head: its label, or a spanning band's note. */
const bandHeadWidth = (group) => Math.max(bandLabelWidth(group), spansAll(group) ? BAND_NOTE.width : 0);
/** The band's own label, and a spanning band's note, top left: arrow labels keep clear of it. */
const bandLabelRect = (group, band) => ({
  x: band.x + 10, y: band.y + 9, width: bandHeadWidth(group), height: 16 + (spansAll(group) ? BAND_NOTE.height : 0),
});

/** The space between two neighbours in a row: room for the label of the arrow between them. */
const rowGap = (edge) => (edge ? Math.max(BOX_GAP, edgeLabelWidth(edge.label) + 2 * LABEL_PAD) : BOX_GAP);

/** `ids` (in map order) sorted so that arrows inside the row run left to right where they
    can; ties keep map order. */
function rowOrder(ids, inside) {
  const incoming = Object.fromEntries(ids.map((id) => [id, 0]));
  for (const edge of inside) if (edge.from !== edge.to) incoming[edge.to] += 1;
  const order = [];
  const left = new Set(ids);
  while (left.size) {
    const ready = ids.filter((id) => left.has(id) && incoming[id] === 0);
    const next = ready.length ? ready[0] : ids.find((id) => left.has(id));
    order.push(next);
    left.delete(next);
    for (const edge of inside) if (edge.from === next && left.has(edge.to)) incoming[edge.to] -= 1;
  }
  return order;
}

/** For each pair of neighbours in a row, keyed by the left one's place, the arrow drawn
    straight across between them: the first in map order that joins them, either way round,
    unless it is in `lanes` (arrows moved to a lane to keep the row narrow). */
function straightPairs(order, inside, lanes) {
  const place = Object.fromEntries(order.map((id, k) => [id, k]));
  const pairs = new Map();
  for (const edge of inside) {
    const [a, b] = [place[edge.from], place[edge.to]];
    if (Math.abs(a - b) === 1 && !lanes.has(edge.index) && !pairs.has(Math.min(a, b))) pairs.set(Math.min(a, b), edge);
  }
  return pairs;
}

function refreshStraight(plan, b) {
  plan.straight[b] = straightPairs(plan.orders[b], plan.inside[b], plan.lanes);
  plan.straightSet = new Set(plan.straight.flatMap((pairs) => (pairs ? [...pairs.values()] : []).map((edge) => edge.index)));
}

/** Band `b`'s width with `boxWidth` px boxes: boxes, gaps and side padding, and at least
    room for the band's own label (and note). */
function rowWidth(plan, b, boxWidth) {
  const order = plan.orders[b];
  const gaps = order.slice(1).reduce((sum, _, k) => sum + rowGap(plan.straight[b].get(k)), 0);
  return Math.max(order.length * boxWidth + gaps + 2 * GROUP_PAD.side, bandHeadWidth(plan.bands[b].group) + 20);
}

/** Each band's layer: below every band its arrows come from (a loop of arrows is cut at
    the arrow that closes it, in map order). A band no arrow points to may move down, as far
    as the layer of the highest band it points to: there an arrow to the next layer down costs
    nothing, one that skips a layer 3, and one to its own layer 4 (a lane under the row crosses
    every arrow leaving the boxes it passes); it takes the cheapest layer that still fits
    MAX_ROW_WIDTH (`widths` are the bands' widths). Layers count from 0. */
function bandLayers(edges, bandOf, count, widths) {
  const next = Array.from({ length: count }, () => new Set());
  for (const edge of edges) {
    const [a, b] = [bandOf[edge.from], bandOf[edge.to]];
    if (a !== b) next[a].add(b);
  }
  const state = new Array(count).fill(0); // 0 not seen, 1 on the path, 2 done
  const kept = Array.from({ length: count }, () => []);
  const visit = (a) => {
    state[a] = 1;
    for (const b of [...next[a]].sort((p, q) => p - q)) {
      if (state[b] === 1) continue; // closes a loop
      kept[a].push(b);
      if (state[b] === 0) visit(b);
    }
    state[a] = 2;
  };
  for (let a = 0; a < count; a += 1) if (state[a] === 0) visit(a);
  const layer = new Array(count).fill(0);
  for (let round = 0; round < count; round += 1) {
    for (let a = 0; a < count; a += 1) for (const b of kept[a]) layer[b] = Math.max(layer[b], layer[a] + 1);
  }
  const fed = new Set(kept.flat());
  const cost = (from, to) => (to - from === 1 ? 0 : to === from ? 4 : 3);
  const room = (l, a) => layer.reduce((sum, m, b) => sum + (m === l && b !== a ? widths[b] + BAND_GAP : 0), widths[a]) <= MAX_ROW_WIDTH;
  for (let a = 0; a < count; a += 1) {
    if (fed.has(a) || !kept[a].length) continue;
    let best = layer[a];
    for (let l = layer[a]; l <= Math.min(...kept[a].map((b) => layer[b])); l += 1) {
      const total = (at) => kept[a].reduce((sum, b) => sum + cost(at, layer[b]), 0);
      if (room(l, a) && total(l) < total(best)) best = l;
    }
    layer[a] = best;
  }
  const used = [...new Set(layer)].sort((p, q) => p - q);
  return layer.map((l) => used.indexOf(l));
}

/** Bands grouped into tiers: one layer's bands side by side in map order, starting a new
    tier when the next band would make the tier wider than MAX_ROW_WIDTH. */
function tiersOf(layers, widths) {
  const tiers = [];
  for (let layer = 0; layer <= Math.max(...layers); layer += 1) {
    let tier = [];
    let width = 0;
    layers.forEach((l, b) => {
      if (l !== layer) return;
      if (tier.length && width + BAND_GAP + widths[b] > MAX_ROW_WIDTH) {
        tiers.push(tier);
        tier = [];
        width = 0;
      }
      width += (tier.length ? BAND_GAP : 0) + widths[b];
      tier.push(b);
    });
    if (tier.length) tiers.push(tier);
  }
  return tiers;
}

/** "row" (straight between neighbours), "lane" (both ends in one tier: a track under it),
    "down" or "up" (between tiers). */
function arrowKind(plan, edge) {
  if (plan.straightSet.has(edge.index)) return "row";
  const [a, b] = [plan.tierOf[edge.from], plan.tierOf[edge.to]];
  if (a === b) return "lane";
  return a < b ? "down" : "up";
}

/** The points an arrow between tiers passes, top to bottom: the upper box's end, a corridor
    in each tier it skips, the lower box's end. An arrow going up runs the same way reversed. */
function chainOf(plan, edge) {
  const down = plan.tierOf[edge.from] < plan.tierOf[edge.to];
  const [top, bottom] = down ? ["from", "to"] : ["to", "from"];
  return [{ node: edge[top], key: `${edge.index}:${top}` },
    ...plan.dummies[edge.index].map((key) => ({ dummy: key })),
    { node: edge[bottom], key: `${edge.index}:${bottom}` }];
}

/** Space between two items side by side in a tier, band edge to band edge. */
const itemGap = (a, b) => (a.dummy && b.dummy ? LANE_SPACING : a.dummy || b.dummy ? TRACK_PAD : BAND_GAP);

/** Centre x of every box and corridor with each tier packed in its order and centred:
    the positions orderCost compares. */
function packedCentres(plan) {
  const width = BOX_WIDTH.wide.compact;
  const x = {};
  for (const items of plan.tiers) {
    let cursor = 0;
    const keys = [];
    items.forEach((item, i) => {
      if (i > 0) cursor += itemGap(items[i - 1], item);
      if (item.dummy) {
        x[item.dummy] = cursor;
        keys.push(item.dummy);
        return;
      }
      cursor += GROUP_PAD.side;
      const gates = gatesIn(plan, item.band, null);
      plan.orders[item.band].forEach((id, k) => {
        if (k > 0 && gates.has(k - 1)) {
          const { lead, total } = gateSpace(gates.get(k - 1).length);
          gates.get(k - 1).forEach((key, i) => { x[key] = cursor + lead + i * LANE_SPACING; keys.push(key); });
          cursor += total;
        } else if (k > 0) cursor += rowGap(plan.straight[item.band].get(k - 1));
        x[id] = cursor + width / 2;
        cursor += width;
        keys.push(id);
      });
      cursor += GROUP_PAD.side;
    });
    for (const key of keys) x[key] -= cursor / 2;
  }
  return x;
}

/** How untidy an order is: 1 per crossing between tiers, 2 per arrow in a lane, a little
    for an arrow pointing left along a row (more in higher tiers, so the flow starts at the
    top left), and a little per px arrows run sideways (ten times as much into a corridor,
    which should sit under the arrow's upper end). */
function orderCost(plan) {
  const x = packedCentres(plan);
  const at = (point) => x[point.dummy || point.node];
  const pieces = plan.tiers.map(() => []);
  const tiers = plan.tiers.length;
  let cost = 0;
  for (const edge of plan.edges) {
    const kind = arrowKind(plan, edge);
    if (kind === "row") cost += x[edge.to] < x[edge.from] ? 0.25 + 0.05 * (tiers - plan.tierOf[edge.from]) : 0;
    else if (kind === "lane") cost += 2 + Math.abs(x[edge.to] - x[edge.from]) / 2000;
    else {
      const chain = chainOf(plan, edge);
      const top = plan.tierOf[chain[0].node];
      for (let k = 0; k + 1 < chain.length; k += 1) {
        pieces[top + k].push([at(chain[k]), at(chain[k + 1]), Boolean(chain[k + 1].dummy)]);
      }
      /* Its corridors line up under one of its boxes, or it takes more than two bends. */
      if (chain.length > 2) {
        const under = (point) => chain.slice(1, -1).every((c) => Math.abs(at(c) - at(point)) <= BOX_WIDTH.wide.compact / 2 - MIN_JOG);
        if (!under(chain[0]) && !under(chain[chain.length - 1])) cost += EXTRA_BENDS_COST;
      }
    }
  }
  for (const list of pieces) {
    list.forEach(([a1, b1, corridor], i) => {
      cost += Math.abs(a1 - b1) / (corridor ? 200 : 2000);
      for (const [a2, b2] of list.slice(i + 1)) if ((a1 - a2) * (b1 - b2) < 0) cost += 1;
    });
  }
  return cost;
}

/** Every order of `list`, the list itself first; past 7 items, the list and each order with
    two neighbours swapped. */
function reorders(list) {
  if (list.length > 7) {
    return [list, ...list.slice(1).map((_, k) => {
      const copy = list.slice();
      [copy[k], copy[k + 1]] = [copy[k + 1], copy[k]];
      return copy;
    })];
  }
  const out = [];
  const walk = (prefix, rest) => {
    if (!rest.length) out.push(prefix);
    rest.forEach((item, k) => walk([...prefix, item], [...rest.slice(0, k), ...rest.slice(k + 1)]));
  };
  walk([], list);
  return out;
}

/** Improves `plan`'s orders, tier by tier, down then up: each row takes the allowed order
    (plan.rowOptions) and each tier the order of its items with the lowest orderCost, until
    nothing improves. For a screen with too many orders to try them all (see wideCandidates). */
function improveOrder(plan) {
  let best = orderCost(plan);
  const pick = (options, apply) => {
    let chosen = options[0];
    for (const option of options) {
      apply(option);
      const cost = orderCost(plan);
      if (cost < best - 1e-9) {
        best = cost;
        chosen = option;
      }
    }
    apply(chosen);
    return chosen !== options[0];
  };
  for (let round = 0; round < 6; round += 1) {
    let changed = false;
    const sweep = plan.tiers.map((_, t) => t);
    if (round % 2) sweep.reverse();
    for (const t of sweep) {
      for (const item of plan.tiers[t]) {
        if (item.dummy) continue;
        changed = pick([plan.orders[item.band], ...plan.rowOptions[item.band]], (order) => {
          plan.orders[item.band] = order;
          refreshStraight(plan, item.band);
        }) || changed;
      }
      changed = pick(reorders(plan.tiers[t]), (items) => { plan.tiers[t] = items; }) || changed;
    }
    if (!changed) break;
  }
}

/* --- Search ------------------------------------------------------------------
   A screen is small (at most 9 boxes, plus 3 outside), so the wide layout is searched, not
   guessed. The candidates: every layering of the bands into layers (the one the arrows give,
   and each band moved to each other layer), and for each, every order of the boxes in each
   row and of the items in each tier, when there are at most ORDER_LIMIT; past that, the best
   order a local search finds. Each is ranked by orderCost, and the first SEARCH_BUDGET are
   drawn at every level, with the phone views that follow from them, and measured with the line
   checks (line_checks.mjs): the one with the fewest counts past their limits wins, then the
   fewest counts in all (an arrow that points up counted with them), then the fewest bends,
   then the best balance (rows past the widest row or off centre), then the lowest orderCost.
   The budget counts candidates, not time, so one map.json always gives one layout.

   Row orders follow the flow: an arrow inside a row runs left to right, a box with only
   arrows out (a source, such as a data feed) starts its row and a box with only arrows in (a
   sink, such as a host) ends it. Only when no order does all that (a loop inside the row) is
   the rule relaxed. When no candidate whose rows follow the flow keeps the line rules, the
   search runs a second time with rows whose arrows may point left (sources still first and
   sinks last), each such arrow counting against a candidate like one that points up; only
   when that fails too do the wide views take the column fallback. */

const ORDER_LIMIT = 2000; // most orders ranked by orderCost for one layering
const SEARCH_BUDGET = 60; // most candidates drawn and measured for one screen

/** The orders band `ids` may take in its row: the flow orders (see "Search"), or only the map
    order for a band no drawn arrow touches. `inside` are the drawn arrows inside the band,
    `edges` every drawn arrow on the screen. With `leftward`, arrows inside the row may also
    point left: the orders keep sources first and sinks last, those whose arrows all point
    right come first. */
function flowOrders(ids, inside, edges, leftward = false) {
  const into = Object.fromEntries(ids.map((id) => [id, 0]));
  const out = Object.fromEntries(ids.map((id) => [id, 0]));
  for (const edge of edges) {
    if (edge.from === edge.to) continue;
    if (edge.to in into) into[edge.to] += 1;
    if (edge.from in out) out[edge.from] += 1;
  }
  if (ids.every((id) => !into[id] && !out[id])) return [ids];
  const rank = (id) => (out[id] && !into[id] ? 0 : into[id] && !out[id] ? 2 : 1);
  const ranked = (order) => order.every((id, k) => k === 0 || rank(order[k - 1]) <= rank(id));
  const forward = (order) => inside.every((edge) => edge.from === edge.to || order.indexOf(edge.from) < order.indexOf(edge.to));
  const canonical = rowOrder(ids.slice().sort((a, b) => rank(a) - rank(b)), inside);
  const all = [canonical, ...reorders(ids).filter((order) => order.join() !== canonical.join())];
  if (leftward) {
    const options = all.filter(ranked);
    return options.length ? [...options.filter(forward), ...options.filter((o) => !forward(o))] : all;
  }
  for (const keep of [(o) => ranked(o) && forward(o), ranked]) {
    const options = all.filter(keep);
    if (options.length) return options;
  }
  return all;
}

/** What every wide candidate of `screen` shares: its bands (groups with boxes, in map order),
    the arrows it draws, those inside each band, each band's row options (see flowOrders for
    `leftward`) and whether it spans. */
function screenBase(screen, leftward = false) {
  const bands = screen.groups
    .map((group) => ({ group, ids: screen.nodes.filter((node) => node.group === group.id).map((node) => node.id) }))
    .filter((band) => band.ids.length);
  const bandOf = {};
  bands.forEach((band, b) => { for (const id of band.ids) bandOf[id] = b; });
  const hidden = hiddenEdges(screen);
  const edges = screen.edges.map((edge, index) => ({ ...edge, index })).filter((edge) => !hidden.has(edge.index));
  const inside = bands.map((_, b) => edges.filter((edge) => bandOf[edge.from] === b && bandOf[edge.to] === b));
  return {
    screen, bands, bandOf, edges, inside,
    rowOptions: bands.map((band, b) => flowOrders(band.ids, inside[b], edges, leftward)),
    spanning: bands.map((band) => spansAll(band.group)),
  };
}

/** A plan with each band in `orders` and no tiers yet. */
function newPlan(base, orders) {
  const plan = { ...base, orders: orders.map((order) => order.slice()), lanes: new Set(), straight: [], straightSet: new Set(), gates: new Map() };
  base.bands.forEach((_, b) => refreshStraight(plan, b));
  return plan;
}

/** `plan` with its bands in tiers by `layers` (spanning bands in layer 0), each tier's bands
    in map order, and a corridor for each arrow that skips a tier. */
function withTiers(plan, layers, widths) {
  plan.layers = layers;
  plan.widths = widths;
  plan.tiers = tiersOf(layers, widths).map((tier) => tier.map((b) => ({ band: b })));
  plan.tierOf = {};
  plan.tiers.forEach((items, t) => { for (const { band } of items) for (const id of plan.bands[band].ids) plan.tierOf[id] = t; });
  plan.dummies = {};
  for (const edge of plan.edges) {
    const [a, b] = [plan.tierOf[edge.from], plan.tierOf[edge.to]].sort((p, q) => p - q);
    plan.dummies[edge.index] = [];
    for (let t = a + 1; t < b; t += 1) {
      const key = `corridor:${edge.index}:${t}`;
      plan.dummies[edge.index].push(key);
      plan.tiers[t].push({ dummy: key, edge: edge.index });
    }
  }
  return plan;
}

/** The layerings to try: the one bandLayers gives (spanning bands on top), then each other band
    moved to each other layer, numbered from the top with no empty layer between. */
function layeringsOf(base, widths) {
  const { bands, bandOf, edges, spanning } = base;
  const first = bandLayers(edges, bandOf, bands.length, widths).map((layer, b) => (spanning[b] ? 0 : layer + 1));
  const top = Math.max(...first);
  const found = new Map();
  const add = (layers) => {
    const used = [...new Set(layers.filter((_, b) => !spanning[b]))].sort((p, q) => p - q);
    const packed = layers.map((l, b) => (spanning[b] ? 0 : used.indexOf(l) + 1));
    const key = packed.join();
    if (!found.has(key)) found.set(key, packed);
  };
  add(first);
  bands.forEach((_, b) => {
    if (spanning[b]) return;
    for (let l = 1; l <= top + 1; l += 1) if (l !== first[b]) add(first.map((m, k) => (k === b ? l : m)));
  });
  return [...found.values()];
}

/** Every combination of row orders and tier orders for `plan`, each with its orderCost, or
    null when there are more than ORDER_LIMIT. */
function allOrders(plan) {
  const choices = [
    ...plan.bands.map((_, b) => ({ band: b, options: plan.rowOptions[b] })),
    ...plan.tiers.map((items, t) => ({ tier: t, options: reorders(items) })),
  ];
  if (choices.reduce((n, choice) => n * choice.options.length, 1) > ORDER_LIMIT) return null;
  const out = [];
  const walk = (k) => {
    if (k === choices.length) {
      out.push({ orders: plan.orders.map((o) => o.slice()), tiers: plan.tiers.map((items) => items.slice()), cost: orderCost(plan) });
      return;
    }
    const choice = choices[k];
    for (const option of choice.options) {
      if (choice.tier === undefined) {
        plan.orders[choice.band] = option;
        refreshStraight(plan, choice.band);
      } else plan.tiers[choice.tier] = option;
      walk(k + 1);
    }
  };
  walk(0);
  return out;
}

/** The wide candidates of a screen, best orderCost first (see "Search"): {layers, widths,
    orders, tiers, cost}. */
function wideCandidates(base) {
  const start = newPlan(base, base.rowOptions.map((options) => options[0]));
  const widths = base.bands.map((_, b) => rowWidth(start, b, BOX_WIDTH.wide.compact));
  const found = [];
  layeringsOf(base, widths).forEach((layers, rank) => {
    const plan = withTiers(newPlan(base, start.orders), layers, widths);
    let orders = allOrders(plan);
    if (!orders) {
      improveOrder(plan);
      orders = [{ orders: plan.orders.map((o) => o.slice()), tiers: plan.tiers.map((items) => items.slice()), cost: orderCost(plan) }];
    }
    for (const option of orders) found.push({ layers, widths, rank, ...option });
  });
  /* Layerings that split into the same tiers give the same candidates: keep the first. */
  const seen = new Set();
  return found.sort((a, b) => (a.cost - b.cost) || (a.rank - b.rank)).filter((candidate) => {
    const key = JSON.stringify([candidate.orders, candidate.tiers.map((items) => items.map((item) => item.dummy || item.band))]);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/** The plan of one candidate, ready to draw: arrows between neighbours moved to lanes while a
    row is too wide for MAX_ROW_WIDTH, and gates opened. Null when a row is too wide even with
    every arrow in a lane. */
function candidatePlan(base, candidate) {
  const plan = withTiers(newPlan(base, candidate.orders), candidate.layers, candidate.widths);
  plan.tiers = candidate.tiers.map((items) => items.slice());
  const overview = BOX_WIDTH.wide.compact;
  for (let b = 0; b < plan.bands.length; b += 1) {
    while (rowWidth(plan, b, overview) > MAX_ROW_WIDTH) {
      const pairs = [...plan.straight[b].values()];
      if (!pairs.length) return null;
      const longest = pairs.reduce((p, q) => (edgeLabelWidth(q.label) > edgeLabelWidth(p.label) ? q : p));
      plan.lanes.add(longest.index);
      refreshStraight(plan, b);
    }
  }
  openGates(plan);
  return plan;
}

/* --- Gates -------------------------------------------------------------------
   An arrow that skips a tier runs down a corridor beside the bands in between. When no such
   corridor can sit under either of its boxes, it would bend four times; a gate lets the
   corridor pass through a band instead, between two neighbouring boxes with no arrow between
   them, and the band slides until the gate sits under the arrow's upper end. */

/** For band `b`, the corridors in its gates: place k (the gate after the band's k-th box)
    → corridor keys, only those of arrows in `shown` (every arrow when null). */
function gatesIn(plan, b, shown) {
  const out = new Map();
  for (const [key, gate] of plan.gates) {
    if (gate.band !== b || (shown && !shown.has(gate.edge))) continue;
    if (!out.has(gate.after)) out.set(gate.after, []);
    out.get(gate.after).push(key);
  }
  return out;
}

/** The room a gate of `count` corridors takes between two boxes, and where its first
    corridor sits in it: TRACK_PAD from each box, LANE_SPACING apart, at least BOX_GAP. */
function gateSpace(count) {
  const total = Math.max(BOX_GAP, 2 * TRACK_PAD + (count - 1) * LANE_SPACING);
  return { total, lead: (total - (count - 1) * LANE_SPACING) / 2 };
}

/** The arrows that bend more than twice at Details, where every arrow is drawn. */
function overBent(plan) {
  const width = BOX_WIDTH.wide.details;
  const x = placeTiers(plan, width, plan.edges);
  const ports = portsOf(plan, x, width, plan.edges);
  straightenEnds(plan, plan.edges, x, ports, width);
  const bent = new Set();
  for (const edge of plan.edges) {
    const kind = arrowKind(plan, edge);
    if (kind !== "down" && kind !== "up") continue;
    const xs = chainOf(plan, edge).map((point) => (point.dummy ? x[point.dummy] : x[ports[point.key].id] + ports[point.key].offset));
    const turns = xs.slice(1).filter((value, k) => Math.abs(value - xs[k]) > 0.5).length;
    if (2 * turns > 2) bent.add(edge.index);
  }
  return bent;
}

/** Moves corridors into gates, one at a time, where that leaves fewer arrows bending more
    than twice, the lowest orderCost breaking ties. A gate needs two neighbouring boxes with
    no arrow straight between them, and clears the band's label. */
function openGates(plan) {
  let bent = overBent(plan);
  for (const index of [...bent]) {
    for (const key of plan.dummies[index]) {
      if (!bent.has(index)) break;
      const t = plan.tiers.findIndex((items) => items.some((item) => item.dummy === key));
      const at = plan.tiers[t].findIndex((item) => item.dummy === key);
      const [item] = plan.tiers[t].splice(at, 1);
      const options = [];
      for (const { band: b } of plan.tiers[t].filter((other) => !other.dummy)) {
        const order = plan.orders[b];
        for (let k = 0; k + 1 < order.length; k += 1) {
          const clearsHead = k > 0 || bandHeadWidth(plan.bands[b].group) + 14 <= GROUP_PAD.side + BOX_WIDTH.wide.compact;
          if (!plan.straight[b].has(k) && clearsHead) options.push({ band: b, after: k, edge: index });
        }
      }
      let best = { bent: bent.size, cost: orderCost(plan), gate: null };
      plan.tiers[t].splice(at, 0, item);
      best.cost = orderCost(plan);
      plan.tiers[t].splice(at, 1);
      for (const gate of options) {
        plan.gates.set(key, gate);
        const now = overBent(plan);
        const cost = orderCost(plan);
        if (now.size < best.bent || (now.size === best.bent && best.gate && cost < best.cost - 1e-9)) best = { bent: now.size, cost, gate };
        plan.gates.delete(key);
      }
      if (best.gate) plan.gates.set(key, best.gate);
      else plan.tiers[t].splice(at, 0, item);
      bent = overBent(plan);
    }
  }
}

/** One tier as a list of slots, left to right: its boxes (`width` px) and the corridors of
    the arrows in `shown` (0 px), each with the least space after it before the next slot.
    `lead` is the space before the first slot, inside its band. */
function slotsOf(plan, items, width, shown) {
  const kept = items.filter((item) => !item.dummy || shown.has(item.edge));
  const gapAfter = (b, k) => {
    const edge = plan.straight[b].get(k);
    return rowGap(edge && shown.has(edge.index) ? edge : null);
  };
  const slots = [];
  kept.forEach((item, i) => {
    const next = kept[i + 1];
    const after = next ? itemGap(item, next) + (next.dummy ? 0 : GROUP_PAD.side) : 0;
    if (item.dummy) {
      slots.push({ key: item.dummy, dummy: true, width: 0, gap: after });
      return;
    }
    const order = plan.orders[item.band];
    const gates = gatesIn(plan, item.band, shown);
    const between = (k) => (gates.has(k) ? gateSpace(gates.get(k).length).total : gapAfter(item.band, k));
    const content = order.length * width + order.slice(1).reduce((sum, _, k) => sum + between(k), 0);
    const extra = Math.max(0, Math.ceil(bandHeadWidth(plan.bands[item.band].group) + 20 - content - 2 * GROUP_PAD.side));
    order.forEach((id, k) => {
      if (k < order.length - 1 && gates.has(k)) {
        const keys = gates.get(k);
        const { lead, total } = gateSpace(keys.length);
        slots.push({ key: id, node: id, band: item.band, width, gap: lead });
        keys.forEach((key, i) => slots.push({ key, dummy: true, width: 0,
          gap: i < keys.length - 1 ? LANE_SPACING : total - lead - (keys.length - 1) * LANE_SPACING }));
        return;
      }
      const gap = k < order.length - 1 ? gapAfter(item.band, k) : GROUP_PAD.side + extra + after;
      slots.push({ key: id, node: id, band: item.band, width, gap });
    });
  });
  slots.lead = kept.length && !kept[0].dummy ? GROUP_PAD.side : 0;
  return slots;
}

/** Where each arrow end meets its box: "<index>:from" or "<index>:to" → {id, side, offset}
    (px from the box's left edge). The ends on one side of a box are spread evenly along it,
    ordered by where their arrows head so they don't cross. A lane's end sits on the side of
    its box that faces the lane's other end, beyond the box's other ends, so the lane's track
    passes under none of them; of two lanes there, the longer sits further in, so it runs
    outside the shorter. */
const LANE_END_FAR = 1e6; // sorts a lane's end past every other end on its box's side

function portsOf(plan, x, width, visible) {
  const sides = {};
  const add = (id, side, key, toward, index) => {
    sides[id] = sides[id] || { top: [], bottom: [] };
    sides[id][side].push({ key, toward, index });
  };
  const centre = (id) => x[id] + width / 2;
  for (const edge of visible) {
    const kind = arrowKind(plan, edge);
    if (kind === "lane") {
      const reach = Math.abs(centre(edge.to) - centre(edge.from));
      const facing = (id, other) => (centre(other) > centre(id) ? LANE_END_FAR - reach : reach - LANE_END_FAR);
      add(edge.from, "bottom", `${edge.index}:from`, facing(edge.from, edge.to), edge.index);
      add(edge.to, "bottom", `${edge.index}:to`, facing(edge.to, edge.from), edge.index);
    } else if (kind !== "row") {
      const chain = chainOf(plan, edge);
      const at = (point) => (point.dummy ? x[point.dummy] : centre(point.node));
      const last = chain.length - 1;
      add(chain[0].node, "bottom", chain[0].key, at(chain[1]), edge.index);
      add(chain[last].node, "top", chain[last].key, at(chain[last - 1]), edge.index);
    }
  }
  const ports = {};
  for (const [id, both] of Object.entries(sides)) {
    for (const [side, list] of Object.entries(both)) {
      list.sort((a, b) => (a.toward - b.toward) || (a.index - b.index));
      list.forEach(({ key }, k) => { ports[key] = { id, side, offset: Math.round((width * (k + 1)) / (list.length + 1)) }; });
    }
  }
  return ports;
}

/** Where each slot is pulled: by the arrows that leave or enter it (weight 1), and by its
    neighbours in the tier, which keep a row together unless arrows pull it apart. An arrow
    that skips tiers runs straight down its corridors from its upper end and turns once,
    above its lower end: its corridors follow the upper end (CORRIDOR_PULL, so the bands
    beside them make room), the upper end leans toward them (weight 2), and the lower end is free. */
function pullsOf(plan, tiers, x, ports, visible) {
  const pulls = {};
  const add = (key, value, weight) => (pulls[key] = pulls[key] || []).push({ value, weight });
  const offset = (point) => (point.dummy ? 0 : ports[point.key].offset);
  const at = (point) => (point.dummy ? x[point.dummy] : x[point.node] + offset(point));
  for (const edge of visible) {
    const kind = arrowKind(plan, edge);
    if (kind !== "down" && kind !== "up") continue;
    const chain = chainOf(plan, edge);
    const long = chain.length > 2;
    for (let k = 0; k + 1 < chain.length; k += 1) {
      const [p, q] = [chain[k], chain[k + 1]];
      if (long && !q.dummy) continue;
      add(p.dummy || p.node, at(q) - offset(p), long ? 2 : 1);
      add(q.dummy || q.node, at(p) - offset(q), long ? CORRIDOR_PULL : 1);
    }
  }
  for (const slots of tiers) {
    slots.forEach((slot, k) => {
      const next = slots[k + 1];
      if (!next || slot.dummy || next.dummy) return;
      const weight = slot.band === next.band ? PACK_PULL.row : PACK_PULL.tier;
      add(slot.key, x[next.key] - slot.gap - slot.width, weight);
      add(next.key, x[slot.key] + slot.width + slot.gap, weight);
    });
  }
  return pulls;
}

/** The value with half the total weight on each side (the lower one on a tie). */
function weightedMedian(values) {
  const sorted = values.slice().sort((a, b) => a.value - b.value);
  const half = sorted.reduce((sum, { weight }) => sum + weight, 0) / 2;
  let sum = 0;
  for (const { value, weight } of sorted) {
    sum += weight;
    if (sum >= half - 1e-9) return value;
  }
  return sorted[sorted.length - 1].value;
}

/** New x for one tier's slots: each at least its gap after the slot before it, inside
    [0, frame] (band padding included), and together as near their pulls as they can get
    (least total weighted distance). Slots that would collide move as one block to the
    weighted median of their pulls. */
function settle(slots, pulls, x, frame) {
  const offsets = [];
  let offset = 0;
  for (const slot of slots) {
    offsets.push(offset);
    offset += slot.width + slot.gap;
  }
  const blocks = [];
  slots.forEach((slot, k) => {
    const values = (pulls[slot.key] || []).map(({ value, weight }) => ({ value: value - offsets[k], weight }));
    let block = { size: 1, values, at: values.length ? weightedMedian(values) : x[slot.key] - offsets[k] };
    while (blocks.length && blocks[blocks.length - 1].at > block.at) {
      const before = blocks.pop();
      const values2 = before.values.concat(block.values);
      block = { size: before.size + block.size, values: values2, at: values2.length ? weightedMedian(values2) : before.at };
    }
    blocks.push(block);
  });
  /* In this frame of reference every slot shares one bound, so clamping keeps the order. */
  const last = slots[slots.length - 1];
  const [low, high] = [slots.lead, frame - offsets[slots.length - 1] - last.width - last.gap];
  const out = [];
  for (const block of blocks) {
    const at = Math.min(Math.max(block.at, low), Math.max(low, high));
    for (let i = 0; i < block.size; i += 1) out.push(at + offsets[out.length]);
  }
  return out;
}

const SPAN_CLEAR = 18; // px a spanning row's outer box reaches past the edge of a band below it

/** x of every box's left edge and every corridor, at `width` px boxes (settleTiers), with the
    spanning row spread out where needed (spanShortfall): when its outer box ends within
    SPAN_CLEAR px of the edge of a band below, on either side, the gaps between its boxes widen
    until it reaches SPAN_CLEAR px past it, so the box's hover arrows (reveal routes) can run
    down outside that band instead of just inside its edge. It takes at most 4 rounds and keeps
    the last spread whose row is no wider than MAX_ROW_WIDTH, so a shortfall can remain. */
function placeTiers(plan, width, visible) {
  let x = settleTiers(plan, width, visible, 0);
  const top = plan.tiers[0] ? plan.tiers[0].filter((item) => !item.dummy) : [];
  if (!top.some((item) => spansAll(plan.bands[item.band].group))) return x;
  const ids = top.flatMap((item) => plan.orders[item.band]);
  if (ids.length < 2) return x;
  let widen = 0;
  for (let round = 0; round < 4; round += 1) {
    const need = spanShortfall(plan, x, width);
    if (need <= 0) break;
    widen += Math.ceil((2 * need) / (ids.length - 1));
    const next = settleTiers(plan, width, visible, widen);
    const xs = ids.map((id) => next[id]);
    if (Math.max(...xs) - Math.min(...xs) + width + 2 * GROUP_PAD.side > MAX_ROW_WIDTH) break;
    x = next;
  }
  return x;
}

/** [left, right] of band `b`, from its boxes' x, as drawRows draws it. */
function bandEdges(plan, b, x, width) {
  const order = plan.orders[b];
  const left = x[order[0]] - GROUP_PAD.side;
  return [left, Math.max(x[order[order.length - 1]] + width + GROUP_PAD.side, left + bandHeadWidth(plan.bands[b].group) + 20)];
}

/** How many px the top row's outer boxes fall short of SPAN_CLEAR past the nearest band edge
    below them that they end within SPAN_CLEAR px of, on the worse side; 0 when none does. */
function spanShortfall(plan, x, width) {
  const ids = plan.tiers[0].filter((item) => !item.dummy).flatMap((item) => plan.orders[item.band]);
  const outer = [Math.min(...ids.map((id) => x[id])), Math.max(...ids.map((id) => x[id])) + width];
  let need = 0;
  plan.tiers.slice(1).forEach((items) => {
    for (const item of items) {
      if (item.dummy) continue;
      const [left, right] = bandEdges(plan, item.band, x, width);
      for (const past of [left - outer[0], outer[1] - right]) {
        if (past > -SPAN_CLEAR && past < SPAN_CLEAR) need = Math.max(need, SPAN_CLEAR - past);
      }
    }
  });
  return need;
}

/** x of every box's left edge and every corridor, at `width` px boxes, with the gaps in the
    top row `widen` px wider: tiers packed and centred, then settled tier by tier, down and up,
    until nothing moves, then balanced (balanceTiers). Settling keeps every tier inside the
    widest tier, so lining arrows up never makes the drawing wider than its widest row. */
function settleTiers(plan, width, visible, widen) {
  const shown = new Set(visible.map((edge) => edge.index));
  const tiers = plan.tiers.map((items) => slotsOf(plan, items, width, shown));
  if (widen && tiers.length) tiers[0].slice(0, -1).forEach((slot) => { slot.gap += widen; });
  const spans = tiers.map((slots) => slots.lead + slots.reduce((sum, slot) => sum + slot.width + slot.gap, 0));
  const widest = Math.max(...spans);
  const frame = widest;
  const x = {};
  tiers.forEach((slots, t) => {
    let cursor = Math.round((widest - spans[t]) / 2) + slots.lead;
    for (const slot of slots) {
      x[slot.key] = cursor;
      cursor += slot.width + slot.gap;
    }
  });
  for (let round = 0; round < 40; round += 1) {
    let moved = 0;
    const sweep = tiers.map((_, t) => t);
    if (round % 2) sweep.reverse();
    for (const t of sweep) {
      const pulls = pullsOf(plan, tiers, x, portsOf(plan, x, width, visible), visible);
      settle(tiers[t], pulls, x, frame).forEach((at, k) => {
        moved += Math.abs(at - x[tiers[t][k].key]);
        x[tiers[t][k].key] = at;
      });
    }
    if (moved < 0.5) break;
  }
  return balanceTiers(plan, tiers, x, widest, width, visible);
}

const CENTRE_SLACK = 8; // px a tier may sit off the centre and still count as centred
const BALANCE_TIERS = 6; // most off-centre tiers whose every centring is tried

/** `x` with tiers moved back to the centre of the widest tier wherever that bends no more
    arrow pieces. Every combination of off-centre tiers is tried, each tier centred on its own
    and, so tiers an arrow runs straight between can keep it straight, all of them moved by one
    shift that centres them together. The fewest bent pieces win, then the fewest tiers
    left off centre, then the least offset. */
function balanceTiers(plan, tiers, x, widest, width, visible) {
  const extent = (t) => {
    const slots = tiers[t];
    const last = slots[slots.length - 1];
    return [x[slots[0].key] - slots.lead, x[last.key] + last.width + last.gap];
  };
  const centring = (lo, hi) => Math.max(-lo, Math.min(widest - hi, Math.round(widest / 2 - (lo + hi) / 2)));
  const offCentre = (t) => Math.abs(centring(...extent(t))) > CENTRE_SLACK;
  const off = tiers.map((_, t) => t).filter((t) => tiers[t].length && offCentre(t));
  if (!off.length || off.length > BALANCE_TIERS) return x;
  let best = null;
  const consider = (shifts) => {
    const at = { ...x };
    off.forEach((t, i) => { for (const slot of tiers[t]) at[slot.key] += shifts[i]; });
    const left = off.filter((t, i) => Math.abs(centring(extent(t)[0] + shifts[i], extent(t)[1] + shifts[i])) > CENTRE_SLACK);
    const score = [bentPieces(plan, at, width, visible), left.length, left.reduce((sum, t) => sum + Math.abs(centring(...extent(t))), 0)];
    if (!best || lexLess(score, best.score)) best = { at, score };
  };
  for (let mask = 0; mask < 1 << off.length; mask += 1) {
    const chosen = off.map((_, i) => Boolean(mask & (1 << i)));
    consider(off.map((t, i) => (chosen[i] ? centring(...extent(t)) : 0)));
    if (chosen.filter(Boolean).length > 1) {
      const spans = off.filter((_, i) => chosen[i]).map(extent);
      const together = centring(Math.min(...spans.map(([lo]) => lo)), Math.max(...spans.map(([, hi]) => hi)));
      consider(chosen.map((on) => (on ? together : 0)));
    }
  }
  return best.at;
}

/** Whether number list `a` comes before `b`, comparing from the first entry. */
function lexLess(a, b) {
  const k = a.findIndex((value, i) => value !== b[i]);
  return k >= 0 && a[k] < b[k];
}

/** The pieces of the arrows that run between tiers whose ends don't line up, once arrow ends
    are moved along their sides as rowsLayout moves them (straightenEnds). Pieces, not arrows:
    a corridor (an arrow that skips a tier) moves with the tier it passes, so centring that
    tier can add jogs to an arrow that bends anyway, and they count. */
function bentPieces(plan, x, width, visible) {
  const ports = portsOf(plan, x, width, visible);
  straightenEnds(plan, visible, x, ports, width);
  const at = (point) => (point.dummy ? x[point.dummy] : x[point.node] + ports[point.key].offset);
  let bent = 0;
  for (const edge of visible) {
    const kind = arrowKind(plan, edge);
    if (kind !== "down" && kind !== "up") continue;
    const chain = chainOf(plan, edge);
    for (let k = 0; k + 1 < chain.length; k += 1) if (Math.abs(at(chain[k]) - at(chain[k + 1])) > 0.5) bent += 1;
  }
  return bent;
}

/** Moves an arrow's end along its box side, by up to PORT_SHIFT, when that makes a bent
    arrow run straight: its lower end first, then its upper end. The end keeps its order on
    the side, 2 × LANE_SPACING from the other ends and MIN_JOG from the box's corners. */
function straightenEnds(plan, visible, x, ports, width) {
  const movable = (key, offset) => {
    const { id, side } = ports[key];
    const others = Object.entries(ports).filter(([other, port]) => other !== key && port.id === id && port.side === side);
    const before = others.filter(([, port]) => port.offset < ports[key].offset).map(([, port]) => port.offset);
    const after = others.filter(([, port]) => port.offset > ports[key].offset).map(([, port]) => port.offset);
    return offset >= MIN_JOG && offset <= width - MIN_JOG
      && before.every((o) => offset - o >= 2 * LANE_SPACING) && after.every((o) => o - offset >= 2 * LANE_SPACING);
  };
  for (const edge of visible) {
    const kind = arrowKind(plan, edge);
    if (kind !== "down" && kind !== "up") continue;
    const chain = chainOf(plan, edge);
    const at = (point) => (point.dummy ? x[point.dummy] : x[point.node] + ports[point.key].offset);
    for (let k = 0; k + 1 < chain.length; k += 1) {
      const shift = at(chain[k + 1]) - at(chain[k]);
      if (!shift || Math.abs(shift) > PORT_SHIFT) continue;
      for (const [point, target] of [[chain[k + 1], at(chain[k])], [chain[k], at(chain[k + 1])]]) {
        if (point.dummy || !movable(point.key, target - x[point.node])) continue;
        ports[point.key].offset = target - x[point.node];
        break;
      }
    }
  }
}

/** Crossings in a channel when run `a` sits on a track above run `b`: `b`'s ends that rise
    through `a`, and `a`'s ends that drop through `b`. */
function crossingsAbove(a, b) {
  const within = (run, x) => run.lo + 0.5 < x && x < run.hi - 0.5;
  return b.ends.filter((end) => end.up && within(a, end.x)).length
    + a.ends.filter((end) => !end.up && within(b, end.x)).length;
}

/** Ends that would share a line when run `a` sits on a track above run `b`: `a` drops to the
    tier below and `b` rises to the tier above at (nearly) the same x, so between the two tracks
    their lines run side by side closer than a lane. In the other order they part. This targets
    the spacing check's "closer than a lane" rule only: its other rule, lanes exactly one lane
    apart, concerns lanes, not ends in a channel. */
function overlapsAbove(a, b) {
  const near = (x) => (other) => other.up && Math.abs(other.x - x) < LANE_SPACING - SPACING_SLACK;
  return a.ends.filter((end) => !end.up && b.ends.some(near(end.x))).length;
}

const SPACING_SLACK = 0.5; // px: the spacing check's slack (EPS in line_checks.mjs and .py)

const OVERLAP_COST = 10; // in assignTracks: lines side by side break a line rule; a crossing may not

/** Gives each horizontal run in one channel a track (0 at the top): runs that overlap, or
    come within LANE_SPACING end to end, get different tracks, stacked in the order with the
    fewest crossings, never letting two arrows' ends share a line (overlapsAbove) when an order
    avoids it. Returns the number of tracks. */
function assignTracks(runs) {
  const near = (a, b) => a.lo < b.hi + LANE_SPACING && b.lo < a.hi + LANE_SPACING;
  const sorted = runs.slice().sort((a, b) => (a.lo - b.lo) || (a.hi - b.hi) || (a.edge.index - b.edge.index));
  const seen = new Set();
  let count = 0;
  for (const first of sorted) {
    if (seen.has(first)) continue;
    const group = [first];
    seen.add(first);
    for (let i = 0; i < group.length; i += 1) {
      for (const run of sorted) {
        if (!seen.has(run) && near(group[i], run)) {
          seen.add(run);
          group.push(run);
        }
      }
    }
    group.sort((a, b) => sorted.indexOf(a) - sorted.indexOf(b));
    const cost = (order) => order.reduce((sum, a, i) => sum + order.slice(i + 1).reduce((s, b) => s + crossingsAbove(a, b) + OVERLAP_COST * overlapsAbove(a, b), 0), 0);
    let stack;
    if (group.length <= 7) {
      stack = reorders(group).reduce((best, order) => (cost(order) < cost(best) ? order : best));
    } else {
      stack = [];
      for (const run of group) {
        const options = stack.map((_, k) => [...stack.slice(0, k), run, ...stack.slice(k)]).concat([[...stack, run]]);
        stack = options.reduce((best, order) => (cost(order) < cost(best) ? order : best));
      }
    }
    stack.forEach((run, i) => {
      run.track = Math.max(-1, ...stack.slice(0, i).filter((other) => near(other, run)).map((other) => other.track)) + 1;
      count = Math.max(count, run.track + 1);
    });
  }
  return count;
}

/** Whether `box` overlaps any of `others`. */
const clashes = (box, others) => others.some((other) => box.x < other.x + other.width && other.x < box.x + box.width
  && box.y < other.y + other.height && other.y < box.y + box.height);

/** Distance between a box and a straight line from `a` to `b`. */
function rectLineDistance(box, [a, b]) {
  const dx = Math.max(0, box.x - Math.max(a[0], b[0]), Math.min(a[0], b[0]) - (box.x + box.width));
  const dy = Math.max(0, box.y - Math.max(a[1], b[1]), Math.min(a[1], b[1]) - (box.y + box.height));
  return Math.hypot(dx, dy);
}

/** Where a `width` px label goes on the arrow through `points`: centred on its longest
    straight piece, or slid along it (then along the next longest), keeping 8 px from its
    corners, clear of every box in `blocked` and more than LABEL_GAP from every line in `lines`.
    A spot that also stays off every line in `soft` (band edges) is taken first. Null when
    no spot is clear. */
function labelSpot(points, width, blocked, lines, soft = []) {
  return spotOn(points, width, blocked, lines.concat(soft)) || spotOn(points, width, blocked, lines);
}

function spotOn(points, width, blocked, lines) {
  const height = EDGE_LABEL.height;
  const pieces = points.slice(1)
    .map((point, i) => ({ a: points[i], b: point, i }))
    .sort((p, q) => (Math.abs(q.b[0] - q.a[0]) + Math.abs(q.b[1] - q.a[1])) - (Math.abs(p.b[0] - p.a[0]) + Math.abs(p.b[1] - p.a[1])));
  for (const { a, b, i } of pieces) {
    const vertical = a[0] === b[0];
    const axis = vertical ? 1 : 0;
    const along = vertical ? height : width;
    const [aCorner, bCorner] = [i > 0, i + 2 < points.length];
    const aLow = a[axis] <= b[axis];
    const lo = Math.min(a[axis], b[axis]) + ((aLow ? aCorner : bCorner) ? 8 : 0);
    const hi = Math.max(a[axis], b[axis]) - ((aLow ? bCorner : aCorner) ? 8 : 0);
    const room = hi - lo - along;
    if (room < 0) continue;
    const middle = (lo + hi) / 2;
    for (let step = 0; step <= room / 2; step += 2) {
      for (const centre of step ? [middle + step, middle - step] : [middle]) {
        const spot = vertical
          ? { x: a[0] - width / 2, y: centre - height / 2, width, height }
          : { x: centre - width / 2, y: a[1] - height / 2, width, height };
        if (!clashes(spot, blocked) && lines.every((line) => rectLineDistance(spot, line) >= LABEL_GAP + 1)) return spot;
      }
    }
  }
  return null;
}

/** A label centred on the longest straight piece of `points`, whatever it covers: the last
    resort when labelSpot finds no clear spot. */
function centredLabel(points, width) {
  const pieces = points.slice(1).map((point, i) => [points[i], point]);
  const [a, b] = pieces.reduce((best, piece) => {
    const length = ([p, q]) => Math.abs(q[0] - p[0]) + Math.abs(q[1] - p[1]);
    return length(piece) > length(best) ? piece : best;
  });
  return { x: (a[0] + b[0]) / 2 - width / 2, y: (a[1] + b[1]) / 2 - EDGE_LABEL.height / 2, width, height: EDGE_LABEL.height };
}

/** The wide layout of `screen` at `level`, from its plan (see the section comment). */
function rowsLayout(plan, screen, level) {
  const width = BOX_WIDTH.wide[level];
  const visible = plan.edges;
  const x = placeTiers(plan, width, visible);
  const ports = portsOf(plan, x, width, visible);
  straightenEnds(plan, visible, x, ports, width);
  const portX = (key) => x[ports[key].id] + ports[key].offset;

  /* The horizontal runs in each channel (the channel under each tier), and their tracks. */
  const chains = {};
  const runs = plan.tiers.map(() => []);
  const passes = plan.tiers.map(() => 0);
  for (const edge of visible) {
    const kind = arrowKind(plan, edge);
    if (kind === "lane") {
      const [a, b] = [portX(`${edge.index}:from`), portX(`${edge.index}:to`)];
      runs[plan.tierOf[edge.from]].push({ edge, step: 0, lo: Math.min(a, b), hi: Math.max(a, b), ends: [{ x: a, up: true }, { x: b, up: true }] });
    } else if (kind !== "row") {
      const xs = chainOf(plan, edge).map((point) => (point.dummy ? x[point.dummy] : portX(point.key)));
      chains[edge.index] = xs;
      const top = Math.min(plan.tierOf[edge.from], plan.tierOf[edge.to]);
      xs.slice(1).forEach((to, k) => {
        if (to === xs[k]) passes[top + k] += 1;
        else runs[top + k].push({ edge, step: k, lo: Math.min(xs[k], to), hi: Math.max(xs[k], to), ends: [{ x: xs[k], up: true }, { x: to, up: false }] });
      });
    }
  }
  const tracks = runs.map((list) => assignTracks(list));

  const byId = Object.fromEntries(screen.nodes.map((node) => [node.id, node]));
  const heights = plan.tiers.map((items) => Math.max(...items.filter((item) => !item.dummy)
    .flatMap((item) => plan.bands[item.band].ids).map((id) => boxHeight(byId[id], width, level))));
  const context = { width, visible, x, portX, chains, runs, passes, tracks, heights };
  /* A label with no clear spot makes the channels its arrow crosses one lane taller. */
  const grow = plan.tiers.map(() => 0);
  let drawn = drawRows(plan, context, grow);
  for (let round = 0; round < 6 && drawn.stuck.length; round += 1) {
    for (const index of drawn.stuck) for (const channel of drawn.channels[index]) grow[channel] += LANE_SPACING;
    drawn = drawRows(plan, context, grow);
  }
  return drawn.view;
}

/** Positions top to bottom, routes and labels, with each channel `grow` px taller than its
    tracks need. `stuck` lists the arrows whose label found no clear spot. */
function drawRows(plan, { width, visible, x, portX, chains, runs, passes, tracks, heights }, grow) {
  const last = plan.tiers.length - 1;
  const tiers = [];
  let y = MARGIN;
  plan.tiers.forEach((items, t) => {
    const head = Math.max(...items.filter((item) => !item.dummy).map((item) => bandTop(plan.bands[item.band].group)));
    const tier = { top: y, boxTop: y + head };
    tier.boxBottom = tier.boxTop + heights[t];
    tier.bottom = tier.boxBottom + GROUP_PAD.bottom;
    y = tier.bottom;
    if (t < last || runs[t].length) {
      const used = runs[t].length || passes[t];
      const height = Math.max(used ? CHANNEL.used : CHANNEL.empty, tracks[t] ? 2 * TRACK_PAD + (tracks[t] - 1) * LANE_SPACING : 0) + grow[t];
      tier.firstTrack = y + Math.round((height - Math.max(0, tracks[t] - 1) * LANE_SPACING) / 2);
      y += height;
    }
    tiers.push(tier);
  });

  const nodes = {};
  const groups = {};
  plan.tiers.forEach((items, t) => {
    for (const item of items) {
      if (item.dummy) continue;
      const band = plan.bands[item.band];
      const order = plan.orders[item.band];
      for (const id of order) nodes[id] = { x: x[id], y: tiers[t].boxTop, width, height: heights[t] };
      const [left, right] = bandEdges(plan, item.band, x, width);
      groups[band.group.id] = { x: left, y: tiers[t].top, width: right - left, height: tiers[t].bottom - tiers[t].top };
    }
  });

  const trackY = (t, run) => tiers[t].firstTrack + run.track * LANE_SPACING;
  const routes = {};
  const channels = {};
  for (const edge of visible) {
    const kind = arrowKind(plan, edge);
    const t = plan.tierOf[edge.from];
    if (kind === "row") {
      const [a, b] = [nodes[edge.from], nodes[edge.to]];
      const middle = a.y + a.height / 2;
      routes[edge.index] = a.x < b.x ? [[a.x + a.width, middle], [b.x, middle]] : [[a.x, middle], [b.x + b.width, middle]];
      channels[edge.index] = [];
    } else if (kind === "lane") {
      const run = runs[t].find((r) => r.edge === edge);
      const [a, b] = [portX(`${edge.index}:from`), portX(`${edge.index}:to`)];
      const at = trackY(t, run);
      routes[edge.index] = [[a, tiers[t].boxBottom], [a, at], [b, at], [b, tiers[t].boxBottom]];
      channels[edge.index] = [t];
    } else {
      const xs = chains[edge.index];
      const top = Math.min(t, plan.tierOf[edge.to]);
      const bottom = Math.max(t, plan.tierOf[edge.to]);
      const points = [[xs[0], tiers[top].boxBottom]];
      xs.slice(1).forEach((to, k) => {
        if (to === xs[k]) return;
        const at = trackY(top + k, runs[top + k].find((r) => r.edge === edge && r.step === k));
        points.push([xs[k], at], [to, at]);
      });
      points.push([xs[xs.length - 1], tiers[bottom].boxTop]);
      routes[edge.index] = kind === "up" ? points.reverse() : points;
      channels[edge.index] = Array.from({ length: bottom - top }, (_, k) => top + k);
    }
  }

  /* Labels: the straight ones between neighbours first, then the rest in map order. */
  const blocked = Object.values(nodes).concat(plan.bands.map((band) => bandLabelRect(band.group, groups[band.group.id])));
  const lines = Object.entries(routes).flatMap(([index, points]) => points.slice(1).map((point, i) => ({ index: Number(index), line: [points[i], point] })));
  const edgesOfBands = Object.values(groups).flatMap((band) => {
    const [left, right, top, bottom] = [band.x, band.x + band.width, band.y, band.y + band.height];
    return [[[left, top], [right, top]], [[left, bottom], [right, bottom]], [[left, top], [left, bottom]], [[right, top], [right, bottom]]];
  });
  const labels = {};
  const stuck = [];
  const queue = visible.slice().sort((p, q) => (Number(arrowKind(plan, q) === "row") - Number(arrowKind(plan, p) === "row")) || (p.index - q.index));
  for (const edge of queue) {
    const labelWidth = edgeLabelWidth(edge.label);
    const others = lines.filter((line) => line.index !== edge.index).map(({ line }) => line);
    let spot = labelSpot(routes[edge.index], labelWidth, blocked, others, edgesOfBands);
    if (!spot) {
      stuck.push(edge.index);
      spot = centredLabel(routes[edge.index], labelWidth);
    }
    labels[edge.index] = spot;
    blocked.push({ x: spot.x - 4, y: spot.y - 4, width: spot.width + 8, height: spot.height + 8 });
  }

  /* Shift everything right of the margin, then size the layout to hold it all. */
  const shapes = [...Object.values(groups), ...Object.values(labels)];
  const left = Math.min(...shapes.map((shape) => shape.x), ...Object.values(routes).flat().map((point) => point[0]));
  const dx = MARGIN - left;
  for (const shape of [...Object.values(nodes), ...shapes]) shape.x += dx;
  for (const points of Object.values(routes)) for (const point of points) point[0] += dx;
  const right = Math.max(...shapes.map((shape) => shape.x + shape.width), ...Object.values(routes).flat().map((point) => point[0]));
  const bottom = Math.max(y, ...Object.values(labels).map((label) => label.y + label.height));
  const edges = plan.screen.edges.map((_, index) => (routes[index]
    ? { index, points: routes[index], label: labels[index] }
    : { index, hidden: true }));
  return {
    view: { width: Math.ceil(right + MARGIN), height: Math.ceil(bottom + MARGIN), groups, nodes, edges },
    stuck,
    channels,
  };
}

/* --- Narrow: stacked groups ---------------------------------------------- */

/** Groups in reading order (top to bottom, then left to right, in `wide`), each with its
    node ids in the same order and its tier (the top of its band in `wide`). Bands side by
    side in one tier read in the order of the arrows between them, so an arrow from one to
    the other points down on a phone; left to right where no arrow decides. */
function readingOrder(screen, wide) {
  const byPosition = (a, b) => (a.y - b.y) || (a.x - b.x);
  const groupOf = Object.fromEntries(screen.nodes.map((node) => [node.id, node.group]));
  const hidden = hiddenEdges(screen);
  const feeds = new Set(screen.edges.flatMap((edge, index) => (
    hidden.has(index) || groupOf[edge.from] === groupOf[edge.to] ? [] : [`${groupOf[edge.from]} ${groupOf[edge.to]}`])));
  const placed = screen.groups
    .filter((group) => wide.groups[group.id])
    .sort((a, b) => byPosition(wide.groups[a.id], wide.groups[b.id]));
  const ordered = [];
  while (placed.length) {
    const tier = placed.filter((group) => wide.groups[group.id].y === wide.groups[placed[0].id].y);
    const fed = (group) => tier.some((other) => other !== group && feeds.has(`${other.id} ${group.id}`)
      && !feeds.has(`${group.id} ${other.id}`));
    const next = tier.find((group) => !fed(group)) || tier[0];
    ordered.push(next);
    placed.splice(placed.indexOf(next), 1);
  }
  return ordered.map((group) => ({
    id: group.id,
    tier: wide.groups[group.id].y,
    nodes: screen.nodes
      .filter((node) => node.group === group.id)
      .sort((a, b) => byPosition(wide.nodes[a.id], wide.nodes[b.id]))
      .map((node) => node.id),
  }));
}

/* --- Narrow: one column ---------------------------------------------------
   Groups stack top to bottom, one column of boxes each. An arrow to the box directly below
   runs straight down the middle of the column; any other takes a side lane, on the right of
   the column or, when that keeps two lanes from crossing, on the left. Lanes nest: on each
   side the shortest runs nearest the boxes. Boxes keep TIGHT_GAP between them unless a label
   needs the room (a straight arrow's label, or a lane label with no clear spot elsewhere).
   The column order follows the arrows: few lanes, no crossings, and long runs of straight
   arrows (a chain of boxes, each feeding the next). */

const TIGHT_GAP = 16; // px between boxes in a column with no label between them
const ROW_STEP = EDGE_LABEL.height + 4; // px a gap grows for each extra row of labels
const CHAIN_WEIGHT = 0.02; // what a run of straight arrows (its length squared) takes off a column's cost
const LEFT_LANE_COST = 0.05; // what a lane on the left costs, so lanes go right unless that crosses
const SIDE_SEARCH_LIMIT = 12; // most lanes whose sides are tried every way

/** An arrow's reach in the column: [upper, lower] place of its boxes. */
const reachOf = (edge, position) => [Math.min(position[edge.from], position[edge.to]), Math.max(position[edge.from], position[edge.to])];

/** Whether two lanes on one side cross: their reaches overlap, neither holding the other. */
const reachesCross = ([a, b], [c, d]) => (a < c && c < b && b < d) || (c < a && a < d && d < b);

/** A side, "right" or "left", for each reach in `reaches` (in order), and the crossings that
    leaves: none when the lanes can be split so (each side's crossing pairs two-coloured),
    with the larger part of each tangle on the right; otherwise the fewest crossings found. */
function laneSides(reaches) {
  const n = reaches.length;
  const conflicts = reaches.map((r, i) => reaches.flatMap((s, j) => (i !== j && reachesCross(r, s) ? [j] : [])));
  const side = new Array(n).fill(null);
  let bipartite = true;
  for (let start = 0; start < n && bipartite; start += 1) {
    if (side[start] !== null) continue;
    const part = [start];
    side[start] = 0;
    for (let k = 0; k < part.length && bipartite; k += 1) {
      for (const j of conflicts[part[k]]) {
        if (side[j] === null) {
          side[j] = 1 - side[part[k]];
          part.push(j);
        } else if (side[j] === side[part[k]]) bipartite = false;
      }
    }
    const ones = part.filter((i) => side[i] === 1).length;
    if (ones * 2 > part.length) for (const i of part) side[i] = 1 - side[i];
  }
  const crossingsOf = (sides) => {
    let count = 0;
    for (let i = 0; i < n; i += 1) for (const j of conflicts[i]) if (j > i && sides[i] === sides[j]) count += 1;
    return count;
  };
  let best = bipartite ? side : null;
  if (!best) {
    if (n <= SIDE_SEARCH_LIMIT) {
      let bestCost = Infinity;
      for (let mask = 0; mask < 2 ** n; mask += 1) {
        const sides = reaches.map((_, i) => (mask >> i) & 1);
        const cost = crossingsOf(sides) + LEFT_LANE_COST * sides.filter(Boolean).length;
        if (cost < bestCost) [bestCost, best] = [cost, sides];
      }
    } else {
      best = [];
      reaches.forEach((_, i) => {
        const clash = (s) => conflicts[i].filter((j) => j < i && best[j] === s).length;
        best.push(clash(1) < clash(0) ? 1 : 0);
      });
    }
  }
  return { sides: best.map((s) => (s ? "left" : "right")), crossings: crossingsOf(best) };
}

/** Places k in the column where a drawn arrow runs straight from box k to box k + 1 (the box
    directly below). */
function straightPlaces(screen, column) {
  const position = Object.fromEntries(column.map((id, k) => [id, k]));
  const hidden = hiddenEdges(screen);
  return new Set(screen.edges.flatMap((edge, index) => (!hidden.has(index) && position[edge.to] === position[edge.from] + 1 ? [position[edge.from]] : [])));
}

/** Runs of straight arrows down the column, each run's length squared, summed: higher when
    boxes follow their chain of arrows. */
function chainScore(straight) {
  let score = 0;
  let run = 0;
  const last = Math.max(-1, ...straight);
  for (let k = 0; k <= last + 1; k += 1) {
    if (straight.has(k)) run += 1;
    else {
      score += run * run;
      run = 0;
    }
  }
  return score;
}

/** How untidy a phone column is, before it is laid out: 1 per crossing of lanes
    (after choosing their sides), 0.5 per lane, LEFT_LANE_COST per lane on the left and 0.25
    per arrow that points up, less CHAIN_WEIGHT times the chain score. */
function columnLevelCost(screen, column) {
  const position = Object.fromEntries(column.map((id, k) => [id, k]));
  const hidden = hiddenEdges(screen);
  const lanes = screen.edges.filter((edge, index) => !hidden.has(index) && position[edge.to] !== position[edge.from] + 1);
  const { sides, crossings } = laneSides(lanes.map((edge) => reachOf(edge, position)));
  const up = lanes.filter((edge) => position[edge.to] < position[edge.from]).length;
  return crossings + lanes.length / 2 + LEFT_LANE_COST * sides.filter((s) => s === "left").length + up / 4
    - CHAIN_WEIGHT * chainScore(straightPlaces(screen, column));
}

/** columnLevelCost of the column `groups` make. */
function columnCost(screen, groups) {
  return columnLevelCost(screen, groups.flatMap((group) => group.nodes));
}

/** How untidy a laid-out phone view is: 1 per crossing, 2 per label that overlaps another
    label or sits nearer another line than its own, 0.5 per side lane, and 0.25 per arrow
    that points up. */
function narrowCost(view) {
  const drawn = view.edges.filter((edge) => !edge.hidden);
  const pieces = drawn.map((edge) => edge.points.slice(1).map((point, i) => [edge.points[i], point]));
  const crosses = ([a, b], [c, d]) => {
    const [h, v] = a[1] === b[1] && c[0] === d[0] ? [[a, b], [c, d]] : c[1] === d[1] && a[0] === b[0] ? [[c, d], [a, b]] : [null, null];
    if (!h) return false;
    const [x1, x2] = [Math.min(h[0][0], h[1][0]), Math.max(h[0][0], h[1][0])];
    const [y1, y2] = [Math.min(v[0][1], v[1][1]), Math.max(v[0][1], v[1][1])];
    return x1 < v[0][0] && v[0][0] < x2 && y1 < h[0][1] && h[0][1] < y2;
  };
  let cost = drawn.filter((edge) => edge.points.length > 2).length / 2
    + drawn.filter((edge) => edge.points[edge.points.length - 1][1] < edge.points[0][1]).length / 4;
  pieces.forEach((lines, i) => {
    for (const others of pieces.slice(i + 1)) for (const a of lines) for (const b of others) cost += Number(crosses(a, b));
    const label = drawn[i].label;
    const own = Math.min(...lines.map((line) => rectLineDistance(label, line)));
    const other = Math.min(Infinity, ...pieces.flatMap((list, j) => (j === i ? [] : list.map((line) => rectLineDistance(label, line)))));
    if (other < Math.max(own + 3, LABEL_GAP) || drawn.some((edge, j) => j !== i && clashes(label, [edge.label]))) cost += 2;
  });
  return cost;
}

/** Every way to order the boxes of all `groups` at once, the current orders first; only the
    groups in `moving` change. Null when there are more than JOINT_LIMIT. */
function jointOrders(groups, moving) {
  let combos = [[]];
  for (const group of groups) {
    const options = moving.has(group.id) ? reorders(group.nodes) : [group.nodes];
    if (combos.length * options.length > JOINT_LIMIT) return null;
    combos = combos.flatMap((combo) => options.map((nodes) => [...combo, nodes]));
  }
  return combos;
}

/** `groups` reordered, boxes within each group and groups within a tier (so the column
    still reads down the tiers, as the flow runs), while that lowers `score` (a function of
    the column); returns the order and its score. Box orders are tried for all the groups
    in `moving` (those with an arrow drawn) at once when there are few enough, else one
    group at a time. */
function improveColumn(groups, score, moving) {
  let current = groups.map((group) => ({ ...group, nodes: group.nodes.slice() }));
  let best = score(current);
  const pick = (options, apply) => {
    let chosen = options[0];
    for (const option of options) {
      apply(option);
      const cost = score(current);
      if (cost < best - 1e-9) {
        best = cost;
        chosen = option;
      }
    }
    apply(chosen);
    return chosen !== options[0];
  };
  for (let round = 0; round < 6; round += 1) {
    let changed = false;
    const joint = jointOrders(current, moving);
    if (joint) {
      changed = pick(joint, (orders) => orders.forEach((nodes, k) => { current[k].nodes = nodes; })) || changed;
    } else {
      for (const group of current) {
        if (moving.has(group.id)) changed = pick(reorders(group.nodes), (nodes) => { group.nodes = nodes; }) || changed;
      }
    }
    const inTiers = reorders(current).filter((list) => list.every((group, k) => k === 0 || list[k - 1].tier <= group.tier));
    changed = pick(inTiers, (list) => { current = list; }) || changed;
    if (!changed) break;
  }
  return { groups: current, cost: best };
}

/** The phone column: the wide reading order (`order`) improved for columnCost, unless the
    reading order itself lays out tidier (narrowCost of the Overview and of Details, less the
    chain score). */
function columnOrder(screen, order) {
  const groupOf = Object.fromEntries(screen.nodes.map((node) => [node.id, node.group]));
  const hidden = hiddenEdges(screen);
  const moving = new Set(screen.edges.flatMap((edge, index) => (hidden.has(index) ? [] : [groupOf[edge.from], groupOf[edge.to]])));
  const improved = improveColumn(order, (groups) => columnCost(screen, groups), moving).groups;
  const tidy = (groups) => {
    const column = groups.flatMap((group) => group.nodes);
    return narrowCost(narrowLayout(screen, groups, "compact")) + narrowCost(narrowLayout(screen, groups, "details"))
      - CHAIN_WEIGHT * chainScore(straightPlaces(screen, column));
  };
  return tidy(improved) < tidy(order) - 1e-9 ? improved : order;
}

/** `order` with the boxes of each band that draws no arrow at `level` put in the wide view's
    order at that level: with no arrow to straighten, a band reads the same on a phone as on a
    wide screen (a spanning band at the Overview, for one). */
function quietBandsInWideOrder(screen, order, wide, level) {
  const hidden = hiddenEdges(screen);
  const groupOf = Object.fromEntries(screen.nodes.map((node) => [node.id, node.group]));
  const busy = new Set(screen.edges.flatMap((edge, index) => (
    hidden.has(index) ? [] : [groupOf[edge.from], groupOf[edge.to]])));
  const wideOrder = Object.fromEntries(readingOrder(screen, wide).map((group) => [group.id, group.nodes]));
  return order.map((group) => (busy.has(group.id) || !wideOrder[group.id] ? group : { ...group, nodes: wideOrder[group.id] }));
}

/** Boxes and bands stacked in one column: `width` px boxes, `left` px from the canvas's left
    edge, each at least `minHeights[id]` tall. `rows` maps a place in the column (that of the
    upper box of a gap) to the rows of labels its gap holds: two boxes in one band are
    TIGHT_GAP apart with no row, STACK.nodeGap with one and ROW_STEP more for each further
    row; two bands are STACK.groupGap apart, plus ROW_STEP for each row past the first.
    Returns positions and the gaps that hold labels, each with its rows' centres. */
function stackBoxes(screen, order, level, width, left, rows, minHeights) {
  const byId = Object.fromEntries(screen.nodes.map((node) => [node.id, node]));
  const groupById = Object.fromEntries(screen.groups.map((group) => [group.id, group]));
  const groups = {};
  const nodes = {};
  const gaps = [];
  let y = 0;
  let place = 0;
  order.forEach((group, groupIndex) => {
    const top = y;
    y += bandTop(groupById[group.id]);
    group.nodes.forEach((id, index) => {
      if (index > 0) {
        const count = rows.get(place - 1) || 0;
        const gap = count ? STACK.nodeGap + (count - 1) * ROW_STEP : TIGHT_GAP;
        if (count) gaps.push(gapRows(y, gap, count, place - 1));
        y += gap;
      }
      nodes[id] = { x: left + GROUP_PAD.side, y, width, height: Math.max(boxHeight(byId[id], width, level), minHeights[id] || 0) };
      y += nodes[id].height;
      place += 1;
    });
    y += GROUP_PAD.bottom;
    groups[group.id] = { x: left, y: top, width: width + 2 * GROUP_PAD.side, height: y - top };
    if (groupIndex < order.length - 1) {
      const count = Math.max(1, rows.get(place - 1) || 0);
      const gap = STACK.groupGap + (count - 1) * ROW_STEP;
      gaps.push(gapRows(y, gap, count, place - 1));
      y += gap;
    }
  });
  return { groups, nodes, gaps, height: y };
}

/** A gap from `top`, `height` px tall, holding `count` rows of labels centred in it. */
function gapRows(top, height, count, place) {
  const first = top + (height - count * EDGE_LABEL.height - (count - 1) * (ROW_STEP - EDGE_LABEL.height)) / 2 + EDGE_LABEL.height / 2;
  return { top, bottom: top + height, place, centres: Array.from({ length: count }, (_, k) => first + k * ROW_STEP) };
}

/** Width the lanes on one side take: TRACK_PAD to the first, LANE_SPACING to each next. */
const lanesWidth = (count) => (count ? TRACK_PAD + (count - 1) * LANE_SPACING : 0);
const SIDE_MARGIN = 4; // px outside the outermost lane

/** The narrow box width that leaves room for `left` and `right` side lanes on a phone, and
    for `spare` more lanes (reveal routes'). */
function narrowBoxWidth(level, left, right, spare = 0) {
  const room = NARROW_ROOM - 2 * GROUP_PAD.side - lanesWidth(right) - (left ? lanesWidth(left) + SIDE_MARGIN : 0)
    - spare * LANE_SPACING;
  return Math.min(BOX_WIDTH.narrow[level], room);
}

/** A lane number for each arrow in `items` (index → number, 0 nearest the boxes): the
    shortest arrows nearest the boxes, and arrows whose boxes are at least one box apart
    sharing a lane. `position` is each box's place in the column. */
function narrowLanes(items, position) {
  const length = ({ edge }) => reachOf(edge, position)[1] - reachOf(edge, position)[0];
  const taken = [];
  const lanes = new Map();
  for (const item of items.slice().sort((a, b) => (length(a) - length(b)) || (a.index - b.index))) {
    const [lo, hi] = reachOf(item.edge, position);
    let k = 0;
    while (taken[k] && taken[k].some(([a, b]) => lo <= b + 1 && a <= hi + 1)) k += 1;
    (taken[k] = taken[k] || []).push([lo, hi]);
    lanes.set(item.index, k);
  }
  return { lanes, count: taken.length };
}

/** The phone layout of `screen` at `level`, boxes in the column order `order`; with `wide`,
    the same column at wide screens' box width, the wide views' fallback. `spare`: lanes of
    room kept for reveal routes, by narrower boxes (see phoneWithReveals). */
function narrowLayout(screen, order, level, wide = false, spare = 0) {
  const column = order.flatMap((group) => group.nodes);
  const position = Object.fromEntries(column.map((id, index) => [id, index]));
  const hidden = hiddenEdges(screen);
  const laneItems = screen.edges
    .map((edge, index) => ({ edge, index }))
    .filter(({ edge, index }) => !hidden.has(index) && position[edge.to] !== position[edge.from] + 1);
  const { sides } = laneSides(laneItems.map(({ edge }) => reachOf(edge, position)));
  const sideOf = new Map(laneItems.map(({ index }, k) => [index, sides[k]]));
  const right = narrowLanes(laneItems.filter(({ index }) => sideOf.get(index) === "right"), position);
  const leftLanes = narrowLanes(laneItems.filter(({ index }) => sideOf.get(index) === "left"), position);
  const boxWidth = wide ? BOX_WIDTH.wide[level] : narrowBoxWidth(level, leftLanes.count, right.count, spare);
  const bandLeft = leftLanes.count ? lanesWidth(leftLanes.count) + SIDE_MARGIN : 0;
  /* A box with lane ends on one side is tall enough to space them a lane apart. */
  const ends = {};
  for (const { edge, index } of laneItems) {
    for (const id of [edge.from, edge.to]) ends[`${id}:${sideOf.get(index)}`] = (ends[`${id}:${sideOf.get(index)}`] || 0) + 1;
  }
  const minHeights = {};
  for (const [key, count] of Object.entries(ends)) {
    const id = key.slice(0, key.lastIndexOf(":"));
    minHeights[id] = Math.max(minHeights[id] || 0, (count + 1) * LANE_SPACING);
  }
  /* Every gap a straight arrow runs through holds a row for its label; a lane label with no
     clear spot opens the gap along its lane nearest its middle, or adds a row to it, and one
     that shares a row with another label opens a closed gap along its lane if there is one. */
  const rows = new Map([...straightPlaces(screen, column)].map((k) => [k, 1]));
  const groupAt = order.flatMap((group) => group.nodes.map(() => group.id));
  const plan = { position, hidden, laneItems, sideOf, right, leftLanes, boxWidth, bandLeft, rows, minHeights };
  for (let pass = 0; pass <= 2 * laneItems.length; pass += 1) {
    const view = drawColumn(screen, order, level, plan);
    if (!view.unplaced.length) return view.layout;
    let grew = false;
    for (const { spans, crowded } of view.unplaced) {
      const along = [];
      for (const { top, bottom } of spans) {
        const middle = (top + bottom) / 2;
        for (let k = 0; k < column.length - 1; k += 1) {
          const upper = view.layout.nodes[column[k]];
          const lower = view.layout.nodes[column[k + 1]];
          const closed = !rows.get(k) && groupAt[k] === groupAt[k + 1];
          const room = crowded ? closed : (rows.get(k) || 0) < 3;
          if (upper.y + upper.height >= top - 1 && lower.y <= bottom + 1 && room) {
            along.push({ k, closed, distance: Math.abs((upper.y + upper.height + lower.y) / 2 - middle) });
          }
        }
      }
      along.sort((a, b) => (Number(b.closed) - Number(a.closed)) || (a.distance - b.distance));
      if (along.length) {
        const { k } = along[0];
        rows.set(k, (rows.get(k) || (groupAt[k] === groupAt[k + 1] ? 0 : 1)) + 1); // a gap between bands has a row already
        grew = true;
      }
    }
    if (!grew) return view.layout;
  }
  return drawColumn(screen, order, level, plan).layout;
}

/** Positions, routes and labels of one phone view (see narrowLayout); `unplaced` lists the
    lane labels (their lane's top and bottom) with no clear spot, each given its fallback, or
    `crowded` in a row with another label. */
function drawColumn(screen, order, level, plan) {
  const { position, hidden, laneItems, sideOf, right: rightLanes, leftLanes, boxWidth, bandLeft, rows, minHeights } = plan;
  const stack = stackBoxes(screen, order, level, boxWidth, bandLeft, rows, minHeights);
  const { nodes, gaps } = stack;
  const groupById = Object.fromEntries(screen.groups.map((group) => [group.id, group]));
  const bandRight = bandLeft + boxWidth + 2 * GROUP_PAD.side;
  const boxLeft = bandLeft + GROUP_PAD.side;
  const boxRight = boxLeft + boxWidth;
  const laneX = (index) => (sideOf.get(index) === "right"
    ? bandRight + TRACK_PAD + rightLanes.lanes.get(index) * LANE_SPACING
    : bandLeft - TRACK_PAD - leftLanes.lanes.get(index) * LANE_SPACING);

  /* Each lane end gets its own point on its side of the box, spread evenly: lanes going up
     above lanes going down, and the outer lanes in the middle, so no end crosses a lane of
     the same box on that side. */
  const ports = {};
  for (const { edge, index } of laneItems) {
    const lane = (sideOf.get(index) === "right" ? rightLanes : leftLanes).lanes.get(index);
    for (const [id, other, end] of [[edge.from, edge.to, "from"], [edge.to, edge.from, "to"]]) {
      const key = `${id}:${sideOf.get(index)}`;
      (ports[key] = ports[key] || []).push({ key: `${index}:${end}`, up: position[other] < position[id], lane, index });
    }
  }
  for (const list of Object.values(ports)) {
    list.sort((a, b) => (Number(b.up) - Number(a.up)) || (a.up ? a.lane - b.lane : b.lane - a.lane) || (a.index - b.index));
  }
  const portY = (id, index, end) => {
    const box = nodes[id];
    const list = ports[`${id}:${sideOf.get(index)}`];
    return box.y + (box.height * (list.findIndex((port) => port.key === `${index}:${end}`) + 1)) / (list.length + 1);
  };

  /* Routes first, so every label can keep clear of every line. */
  const routes = new Map();
  screen.edges.forEach((edge, index) => {
    if (hidden.has(index)) return;
    if (sideOf.has(index)) {
      const x = laneX(index);
      const side = sideOf.get(index) === "right" ? boxRight : boxLeft;
      const startY = portY(edge.from, index, "from");
      const endY = portY(edge.to, index, "to");
      routes.set(index, { index, points: [[side, startY], [x, startY], [x, endY], [side, endY]] });
    } else {
      const from = nodes[edge.from];
      const x = from.x + from.width / 2;
      routes.set(index, { index, points: [[x, from.y + from.height], [x, nodes[edge.to].y]] });
    }
  });
  const segmentsOf = (index) => {
    const points = routes.get(index).points;
    return points.slice(1).map((point, i) => [points[i], point]);
  };
  const otherLines = (index) => [...routes.keys()].filter((other) => other !== index).flatMap(segmentsOf);
  const boxes = Object.values(nodes);
  const heads = order.map((group) => {
    const band = stack.groups[group.id];
    return { x: band.x, y: band.y, width: band.width, height: bandTop(groupById[group.id]) - 6 };
  });
  const placed = [];
  const clearOf = (rect, own, lines) => !clashes({ x: rect.x - 2, y: rect.y - 2, width: rect.width + 4, height: rect.height + 4 }, [...boxes, ...heads])
    && rect.x >= 0 && placed.every((other) => rect.y + rect.height + 2 <= other.y || other.y + other.height + 2 <= rect.y
      || rect.x + rect.width + ROW_CLEAR <= other.x || other.x + other.width + ROW_CLEAR <= rect.x)
    && lines.every((line) => rectLineDistance(rect, line) >= Math.max(own + 3, LABEL_GAP) + 1);
  const sharesRow = (rect) => placed.some((other) => rect.y < other.y + other.height && other.y < rect.y + rect.height);

  /* A straight arrow's label sits on its line, in the first row of the gap between its boxes. */
  for (const [index, route] of routes) {
    if (sideOf.has(index)) continue;
    const width = edgeLabelWidth(screen.edges[index].label);
    const [[x]] = route.points;
    const gap = gaps.find((item) => item.place === position[screen.edges[index].from]);
    const label = { x: x - width / 2, y: gap.centres[0] - EDGE_LABEL.height / 2, width, height: EDGE_LABEL.height };
    route.label = label;
    placed.push(label);
  }

  /* A lane's label sits just beside its own line, on the side nearer the boxes, where it is
     clear of every box, band label and other line, and best in a row of its own: tried in
     the gaps along the lane and beside each box it passes, nearest the lane's middle first;
     then the same on two lines, when the label is too wide for one anywhere, also just
     above and below each row of a gap. */
  const laneOrder = laneItems.slice().sort((a, b) => {
    const span = (item) => Math.abs(routes.get(item.index).points[2][1] - routes.get(item.index).points[1][1]);
    return span(a) - span(b) || a.index - b.index;
  });
  /* The best spot for a lane's label among the labels placed so far: {label, top, bottom,
     found}; when nothing is clear, `found` is false and the label sits mid-lane. */
  const spotFor = ({ edge, index }) => {
    const route = routes.get(index);
    const x = route.points[1][0];
    const onRight = sideOf.get(index) === "right";
    const top = Math.min(route.points[1][1], route.points[2][1]);
    const bottom = Math.max(route.points[1][1], route.points[2][1]);
    const middle = (top + bottom) / 2;
    const lines = otherLines(index);
    const shapes = [{ width: edgeLabelWidth(edge.label), height: EDGE_LABEL.height }];
    const wrapped = wrappedLabelWidth(edge.label);
    if (wrapped) shapes.push({ width: wrapped, height: EDGE_LABEL.wrapHeight, lines: 2 });
    const spot = (shape, y) => ({
      x: onRight ? x - LANE_LABEL_GAP - shape.width : x + LANE_LABEL_GAP, y: y - shape.height / 2,
      width: shape.width, height: shape.height, align: onRight ? "end" : "start", ...(shape.lines ? { lines: shape.lines } : {}),
    });
    for (const shape of shapes) {
      /* A two-line label is taller than a row of labels, so it also tries just above and
         just below each row, where it can share a gap with a straight arrow's label. */
      const offset = EDGE_LABEL.height / 2 + (ROW_STEP - EDGE_LABEL.height) + shape.height / 2;
      const nextToRows = (gap) => (shape.lines ? gap.centres.flatMap((c) => [c - offset, c + offset]) : []);
      const centres = [
        ...gaps.flatMap((gap) => [...gap.centres, (gap.top + gap.bottom) / 2, ...nextToRows(gap)]),
        ...boxes.map((box) => box.y + box.height / 2),
        middle,
      ].filter((y) => y - shape.height / 2 >= top && y + shape.height / 2 <= bottom);
      const options = centres
        .map((y) => spot(shape, y))
        .filter((rect) => clearOf(rect, LANE_LABEL_GAP, lines))
        .sort((a, b) => (Number(sharesRow(a)) - Number(sharesRow(b))) || (Math.abs(a.y + a.height / 2 - middle) - Math.abs(b.y + b.height / 2 - middle)));
      if (options.length) return { label: options[0], top, bottom, found: true };
    }
    return { label: spot(shapes[0], middle), top, bottom, found: false };
  };
  const lanePlaced = new Map();
  for (const item of laneOrder) {
    const result = spotFor(item);
    lanePlaced.set(item.index, result);
    placed.push(result.label);
  }
  /* A label that shares a row moves to a spot of its own along its lane, when it has one. */
  for (let round = 0; round < 3; round += 1) {
    let moved = false;
    for (const item of laneOrder) {
      const current = lanePlaced.get(item.index);
      placed.splice(placed.indexOf(current.label), 1);
      const again = current.found && sharesRow(current.label) ? spotFor(item) : null;
      const better = again && again.found && !sharesRow(again.label);
      lanePlaced.set(item.index, better ? again : current);
      placed.push(better ? again.label : current.label);
      moved = moved || Boolean(better);
    }
    if (!moved) break;
  }
  const unplaced = [];
  for (const item of laneOrder) {
    const { label, top, bottom, found } = lanePlaced.get(item.index);
    routes.get(item.index).label = label;
    const others = placed.filter((other) => other !== label && label.y < other.y + other.height && other.y < label.y + label.height);
    if (!found) unplaced.push({ spans: [{ top, bottom }], crowded: false });
    else if (others.length) {
      const spans = [...lanePlaced.values()].filter((entry) => others.includes(entry.label)).map(({ top: t, bottom: b }) => ({ top: t, bottom: b }));
      unplaced.push({ spans: [{ top, bottom }, ...spans], crowded: true });
    }
  }

  const edges = screen.edges.map((edge, index) => routes.get(index) || { index, hidden: true });
  let width = bandRight;
  for (const route of routes.values()) {
    for (const [x] of route.points) width = Math.max(width, x);
    width = Math.max(width, route.label.x + route.label.width);
  }
  return {
    layout: { width: Math.ceil(width + 4), height: Math.ceil(stack.height + 4), groups: stack.groups, nodes, edges },
    unplaced,
  };
}

/* --- Screens --------------------------------------------------------------- */

/** Every screen of the map, keyed "_root" or by the id of the node that owns the sub-map. */
/* --- One screen -------------------------------------------------------------- */

/** The arrows of `view` that end higher up than they start: flow reads top to bottom, so each
    one costs a layout as much as a crossing within its limit. */
function upArrows(view) {
  return view.edges.filter((edge) => edge.points && edge.points.length >= 2
    && edge.points[edge.points.length - 1][1] < edge.points[0][1] - 1).length;
}

/** How far a set of views of `screen` is from the line rules (line_checks.mjs's viewScore,
    summed), with each arrow that points up added to `raw`, and each line count over its limit
    in a hover view (a box's own arrows, shown at full strength) added to `over`. Reveal routes
    come later (see "Reveal routes"), so a spanning group's hover views are empty here. */
function scoreOf(screen, views) {
  const total = { over: 0, raw: 0, bands: 0, bends: 0, balance: 0 };
  for (const view of views) {
    const one = viewScore(view);
    total.over += one.over + hoverViews(screen, view).reduce((sum, hover) => sum + viewScore(hover.view).over, 0);
    total.raw += one.raw + upArrows(view);
    total.bands += one.bands;
    total.bends += one.bends;
    total.balance += one.balance;
  }
  return total;
}

/** How many drawn arrows inside a row of `plan` point left. */
function leftArrows(plan) {
  return plan.inside.reduce((sum, edges, b) => sum + edges.filter((edge) => edge.from !== edge.to
    && plan.orders[b].indexOf(edge.to) < plan.orders[b].indexOf(edge.from)).length, 0);
}

/** Whether score `a` beats `b`: fewer line counts past their limits, then fewer in all, then
    fewer band crossings, then fewer bends; balance decides only between scores that tie on
    those, so a row leaves the centre only where that keeps an arrow straighter. */
const better = (a, b) => lexLess([a.over, a.raw, a.bands, a.bends, a.balance], [b.over, b.raw, b.bands, b.bends, b.balance]);

/** The screen's groups as a column before any wide layout: spanning groups first, then map
    order, each group its own tier. */
function mapOrder(screen) {
  const groups = screen.groups.filter((group) => screen.nodes.some((node) => node.group === group.id));
  return [...groups.filter(spansAll), ...groups.filter((group) => !spansAll(group))].map((group, tier) => ({
    id: group.id, tier, nodes: screen.nodes.filter((node) => node.group === group.id).map((node) => node.id),
  }));
}

/** The best of `best` (or null) and the first SEARCH_BUDGET wide candidates of `base`, drawn
    at every level with their phone views (from `phone`) and scored. Each arrow inside a row
    that points left adds one to `raw` in every wide view. When `best` is given (the second
    search, on a base built with `leftward`), candidates whose row arrows all point right are
    skipped: the first search drew those. */
function searchRows(screen, base, phone, best) {
  const leftward = best !== null;
  let tried = 0;
  for (const candidate of wideCandidates(base)) {
    if (tried >= SEARCH_BUDGET) break;
    const plan = candidatePlan(base, candidate);
    if (!plan) continue;
    const left = leftArrows(plan);
    if (leftward && !left) continue;
    tried += 1;
    const wide = Object.fromEntries(LEVELS.map((level) => [level, rowsLayout(plan, screen, level)]));
    const narrow = phone(readingOrder(screen, wide.compact), wide);
    const score = scoreOf(screen, [...Object.values(wide), ...Object.values(narrow.views)]);
    score.raw += left * LEVELS.length;
    if (!best || better(score, best.score)) best = { wide, narrow, score, column: false };
    if (score.raw === 0 && score.balance === 0) break;
  }
  return best;
}

/** Every view of one screen, before reveal routes: {wide, narrow, column, score}. Wide views
    come from the search (see "Search"), run again with rows whose arrows may point left when
    its best breaks a line rule; when the best still breaks one, or with
    `fallback`, from the column fallback, if that breaks fewer: the phone column drawn at wide
    box width, or the phone views themselves when that breaks fewer still. Balance never
    calls the fallback: it only ranks layouts that tie on the line rules. The phone views
    follow the wide reading order (columnOrder). `column` is true when the wide views are the
    column fallback. */
function layoutScreen(screen, fallback) {
  const phones = new Map();
  const phone = (order0, wide) => {
    const key = JSON.stringify(order0.map((group) => [group.id, group.nodes]));
    if (!phones.has(key)) {
      const order = columnOrder(screen, order0);
      const orders = Object.fromEntries(LEVELS.map((level) => [level, wide ? quietBandsInWideOrder(screen, order, wide[level], level) : order]));
      const views = Object.fromEntries(LEVELS.map((level) => [level, narrowLayout(screen, orders[level], level)]));
      phones.set(key, { order, orders, views });
    }
    return phones.get(key);
  };
  let best = null;
  if (!fallback) {
    best = searchRows(screen, screenBase(screen), phone, null);
    /* No candidate whose rows follow the flow keeps the line rules: try rows with arrows that
       point left (see "Search"). */
    if (best && best.score.over > 0) best = searchRows(screen, screenBase(screen, true), phone, best);
  }
  if (!best || best.score.over > 0) {
    const narrow = best ? best.narrow : phone(mapOrder(screen), null);
    const phoneScore = scoreOf(screen, Object.values(narrow.views));
    /* The column at wide box width, or else the phone views themselves: those are checked
       anyway, so the fallback never breaks a rule the phone views keep. */
    for (const wide of [Object.fromEntries(LEVELS.map((level) => [level, narrowLayout(screen, narrow.order, level, true)])), narrow.views]) {
      const own = scoreOf(screen, Object.values(wide));
      const score = Object.fromEntries(Object.keys(own).map((key) => [key, own[key] + phoneScore[key]]));
      if (!best || score.over < best.score.over) best = { wide, narrow, score, column: true };
    }
  }
  return best;
}

const SPARE_LANES = 3; // most lanes of room a phone view's boxes give up for its reveal routes

/** A phone view with its reveal routes. When they can't keep the line rules (rule 2 of
    "Reveal routes") in the room a phone has, the view is drawn again with boxes one lane
    narrower, up to SPARE_LANES times, while its own arrows keep the line rules as well. */
function phoneWithReveals(screen, narrow, level) {
  let best = withReveals(screen, narrow.views[level], true, PHONE_WIDTH);
  const own = viewScore(narrow.views[level]).over;
  for (let spare = 1; best.broken && spare <= SPARE_LANES; spare += 1) {
    const view = narrowLayout(screen, narrow.orders[level], level, false, spare);
    if (viewScore(view).over > own) continue;
    const trial = withReveals(screen, view, true, PHONE_WIDTH);
    if (trial.broken < best.broken) best = trial;
  }
  return best.view;
}

/** layout.json's content for `map`, and a note for each screen whose wide views use the column
    fallback; with `fallback`, every screen's wide views do. */
export function layoutMap(map, { fallback = false } = {}) {
  const screens = {};
  const notes = [];
  for (const [id, screen] of Object.entries(screensOf(map))) {
    const best = layoutScreen(screen, fallback);
    screens[id] = {
      wide: Object.fromEntries(LEVELS.map((level) => [level, withReveals(screen, best.wide[level], best.column,
        best.wide[level].width + 2 * lanesWidth(OUTSIDE_LANES)).view])),
      narrow: Object.fromEntries(LEVELS.map((level) => [level, phoneWithReveals(screen, best.narrow, level)])),
    };
    if (best.column && !fallback) notes.push(`${id === ROOT ? "top screen" : `sub-map ${id}`}: wide views use the column fallback, which meets the line rules better`);
  }
  return { layout: { screens }, notes };
}

function main(argv) {
  const fallback = argv[0] === "--fallback";
  const paths = fallback ? argv.slice(1) : argv;
  if (paths.length !== 2) {
    console.error("usage: node layout.mjs [--fallback] <map.json> <layout.json>");
    return 2;
  }
  const [mapPath, outPath] = paths;
  let map;
  try {
    map = JSON.parse(readFileSync(mapPath, "utf8"));
  } catch (err) {
    console.error(`layout: can't read ${mapPath}: ${err.message}`);
    return 2;
  }
  let result;
  try {
    result = layoutMap(map, { fallback });
  } catch (err) {
    console.error(`layout: can't lay out ${mapPath}: ${err.message || err}`);
    return 2;
  }
  writeFileSync(outPath, JSON.stringify(result.layout, null, 1) + "\n");
  for (const note of result.notes) console.error(`layout: ${note}`);
  const count = Object.keys(result.layout.screens).length;
  console.error(`layout: ${count} screen(s), wide and narrow${fallback ? " (column fallback)" : ""} → ${outPath}`);
  return 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  process.exitCode = main(process.argv.slice(2));
}
