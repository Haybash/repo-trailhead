/* line_checks.mjs: the line measures and limits of line_checks.py, for layout.mjs's search,
   which scores each layout it tries by them. line_checks.py stays the check that `trailhead
   render` runs; this copy must count exactly the same (tests/test_render.py compares
   the two on every shape fixture), so change both together.

   Usage: node line_checks.mjs <layout.json> [<map.json>]
   prints {"<screen> <width> <level>": {measure: count, ...}, ...} as JSON, for that test, and
   with the map, "<screen> <width> <level> <box>" for each hover view too. */

import { readFileSync, realpathSync } from "node:fs";
import { pathToFileURL } from "node:url";

const LANE_SPACING = 14;
const MIN_JOG = 16;
const MAX_BENDS = 2;
const LABEL_SLACK = 4;
const LABEL_CLEAR = 3;
const LABEL_GAP = 8;
const EPS = 0.5;
const CENTRE_TOLERANCE = 48;
const BOX_CLEAR = 8;

/** The limit of each measure for a view that draws `arrows` arrows (line_checks.py's LIMITS). */
export const LIMITS = {
  crossings: (arrows) => Math.floor(arrows / 4),
  over_two_bends: () => 0,
  short_jogs: () => 0,
  spacing: () => 0,
  labels_off_line: () => 0,
  labels_near_other: () => 0,
  box_overlaps: () => 0,
};

/** The limit of band crossings (line_checks.py's BANDS): scored below the line rules. */
export const BAND_LIMITS = {
  band_crossings: () => 0,
};

/** The limits of the balance measures (line_checks.py's rows_past_widest and rows_off_centre):
    kept apart, since the search weighs them only between layouts the line rules tie on. */
export const BALANCE_LIMITS = {
  rows_past_widest: () => 0,
  rows_off_centre: () => 0,
};

/** `points` without repeats and without points in the middle of a straight run. */
function tidy(points) {
  const out = [];
  for (const raw of points) {
    const point = [Number(raw[0]), Number(raw[1])];
    const last = out[out.length - 1];
    if (last && Math.abs(last[0] - point[0]) <= EPS && Math.abs(last[1] - point[1]) <= EPS) continue;
    if (out.length >= 2) {
      const [[ax, ay], [bx, by]] = [out[out.length - 2], last];
      const sameX = Math.abs(ax - bx) <= EPS && Math.abs(bx - point[0]) <= EPS;
      const sameY = Math.abs(ay - by) <= EPS && Math.abs(by - point[1]) <= EPS;
      const onward = (bx - ax) * (point[0] - bx) + (by - ay) * (point[1] - by) > 0;
      if ((sameX || sameY) && onward) {
        out[out.length - 1] = point;
        continue;
      }
    }
    out.push(point);
  }
  return out;
}

/** The straight pieces of arrow `edge` through `points`, ends sorted. */
function segments(edge, points) {
  const clean = tidy(points);
  const pieces = [];
  for (let k = 0; k + 1 < clean.length; k += 1) {
    const [[ax, ay], [bx, by]] = [clean[k], clean[k + 1]];
    const piece = { edge, x1: Math.min(ax, bx), y1: Math.min(ay, by), x2: Math.max(ax, bx), y2: Math.max(ay, by), interior: k > 0 && k < clean.length - 2 };
    piece.horizontal = Math.abs(piece.y1 - piece.y2) <= EPS;
    piece.vertical = Math.abs(piece.x1 - piece.x2) <= EPS;
    piece.length = Math.hypot(piece.x2 - piece.x1, piece.y2 - piece.y1);
    pieces.push(piece);
  }
  return pieces;
}

function crosses(a, b) {
  let h;
  let v;
  if (a.horizontal && b.vertical) [h, v] = [a, b];
  else if (a.vertical && b.horizontal) [h, v] = [b, a];
  else return false;
  return h.x1 + EPS < v.x1 && v.x1 < h.x2 - EPS && v.y1 + EPS < h.y1 && h.y1 < v.y2 - EPS;
}

const lineOf = (s) => (s.horizontal ? ["h", s.y1, s.x1, s.x2] : ["v", s.x1, s.y1, s.y2]);

function spacingProblems(pieces) {
  const straight = pieces.filter((piece) => piece.horizontal || piece.vertical);
  const lines = straight.map(lineOf);
  let found = 0;
  for (let i = 0; i < straight.length; i += 1) {
    const [sideA, atA, loA, hiA] = lines[i];
    for (let j = i + 1; j < straight.length; j += 1) {
      const [sideB, atB, loB, hiB] = lines[j];
      if (sideA !== sideB || straight[i].edge === straight[j].edge) continue;
      const lo = Math.max(loA, loB);
      const hi = Math.min(hiA, hiB);
      const gap = Math.abs(atA - atB);
      if (hi - lo <= EPS || gap >= 2 * LANE_SPACING - EPS) continue;
      const between = lines.some((c, k) => k !== i && k !== j && c[0] === sideA
        && Math.min(atA, atB) + EPS < c[1] && c[1] < Math.max(atA, atB) - EPS
        && Math.min(hi, c[3]) - Math.max(lo, c[2]) > EPS);
      if (between) continue;
      if (gap < LANE_SPACING - EPS || (straight[i].interior && straight[j].interior && gap > LANE_SPACING + EPS)) found += 1;
    }
  }
  return found;
}

function rectDistance(rect, piece) {
  const dx = Math.max(0, rect.x - piece.x2, piece.x1 - (rect.x + rect.width));
  const dy = Math.max(0, rect.y - piece.y2, piece.y1 - (rect.y + rect.height));
  return Math.hypot(dx, dy);
}

/** The arrows a view draws: those with a route of two points or more. */
const drawnEdges = (view) => (view.edges || []).filter((edge) => (edge.points || []).length >= 2);

/** What line_checks.py's `measure` counts on one view (one screen at one width and level). */
export function measure(view) {
  const edges = drawnEdges(view);
  const pieces = new Map(edges.map((edge) => [edge.index, segments(edge.index, edge.points)]));
  const found = { arrows: edges.length, crossings: 0, over_two_bends: 0, short_jogs: 0, spacing: 0, labels_off_line: 0, labels_near_other: 0, box_overlaps: 0, band_crossings: 0, rows_past_widest: 0, rows_off_centre: 0 };
  for (const edge of edges) {
    if (Math.max(0, tidy(edge.points).length - 2) > MAX_BENDS) found.over_two_bends += 1;
    const own = pieces.get(edge.index);
    if (own.length > 1) found.short_jogs += own.filter((piece) => piece.length < MIN_JOG - EPS).length;
  }
  const indexes = [...pieces.keys()];
  for (let i = 0; i < indexes.length; i += 1) {
    for (let j = i + 1; j < indexes.length; j += 1) {
      for (const s of pieces.get(indexes[i])) for (const t of pieces.get(indexes[j])) if (crosses(s, t)) found.crossings += 1;
    }
  }
  found.spacing = spacingProblems([...pieces.values()].flat());
  for (const edge of edges) {
    if (!edge.label) continue;
    const own = Math.min(...pieces.get(edge.index).map((piece) => rectDistance(edge.label, piece)));
    const others = [];
    for (const [index, mine] of pieces) if (index !== edge.index) for (const piece of mine) others.push(rectDistance(edge.label, piece));
    if (own > LABEL_SLACK) found.labels_off_line += 1;
    if (others.length && Math.min(...others) < Math.max(own + LABEL_CLEAR, LABEL_GAP)) found.labels_near_other += 1;
  }
  const nodes = Object.entries(view.nodes || {});
  const bands = Object.values(view.groups || {});
  for (const edge of edges) {
    const own = pieces.get(edge.index);
    const ends = endsOf(edge.points, nodes);
    found.box_overlaps += nodes.filter(([id, box]) => !ends.has(id)
      && Math.min(...own.map((piece) => rectDistance(box, piece))) < BOX_CLEAR - EPS).length;
    const fed = bands.filter((band) => [...ends].some((id) => inside(centreOf(view.nodes[id]), band)));
    found.band_crossings += bands.filter((band) => !fed.includes(band) && own.some((piece) => through(piece, band))).length;
  }
  [found.rows_past_widest, found.rows_off_centre] = balance(view, edges);
  return found;
}

const centreOf = (box) => [box.x + box.width / 2, box.y + box.height / 2];

function onBorder([x, y], box) {
  const [left, top, right, bottom] = [box.x, box.y, box.x + box.width, box.y + box.height];
  const within = left - EPS <= x && x <= right + EPS && top - EPS <= y && y <= bottom + EPS;
  return within && Math.min(Math.abs(x - left), Math.abs(x - right), Math.abs(y - top), Math.abs(y - bottom)) <= EPS;
}

/** The ids of the boxes (`nodes`: [id, box] pairs) an arrow through `points` connects: those
    its first or last point sits on the border of (line_checks.py's ends_of). */
export function endsOf(points, nodes) {
  const ends = [points[0], points[points.length - 1]].map((p) => [Number(p[0]), Number(p[1])]);
  return new Set(nodes.filter(([, box]) => ends.some((end) => onBorder(end, box))).map(([id]) => id));
}

/** Whether a straight piece runs inside a band, not just along or up to its border. */
const through = (piece, band) => piece.x1 < band.x + band.width - EPS && piece.x2 > band.x + EPS
  && piece.y1 < band.y + band.height - EPS && piece.y2 > band.y + EPS;

/** For each box of `screen`, the indexes of the arrows the page shows at full strength while
    it is hovered (line_checks.py's focus_sets, map.js's focusArrows). */
export function focusSets(screen) {
  const spanning = new Set(screen.groups.filter((group) => group.spans === "all").map((group) => group.id));
  const groupOf = Object.fromEntries(screen.nodes.map((node) => [node.id, node.group]));
  const sets = Object.fromEntries(screen.nodes.map((node) => [node.id, []]));
  screen.edges.forEach((edge, index) => {
    const ends = [...new Set([edge.from, edge.to])];
    const shownBy = ends.filter((end) => spanning.has(groupOf[end]));
    for (const end of shownBy.length ? shownBy : ends) (sets[end] ||= []).push(index);
  });
  return sets;
}

/** `view` with only the arrows in `indexes`, each on the route the page draws for it
    (line_checks.py's hover_view). */
export function hoverView(view, indexes) {
  const wanted = new Set(indexes);
  const edges = view.edges.filter((edge) => wanted.has(edge.index)).map((edge) => (
    { index: edge.index, points: (edge.hidden ? edge.reveal : edge.points) || [], label: edge.label }));
  return { ...view, edges };
}

/** Every hover view of `view`, a view of `screen`: one per box with arrows. */
export function hoverViews(screen, view) {
  return Object.entries(focusSets(screen)).filter(([, indexes]) => indexes.length)
    .map(([box, indexes]) => ({ box, view: hoverView(view, indexes) }));
}

const inside = (point, rect) => rect.x - EPS <= point[0] && point[0] <= rect.x + rect.width + EPS
  && rect.y - EPS <= point[1] && point[1] <= rect.y + rect.height + EPS;

/** The view's bands in rows, top to bottom: bands whose heights overlap share a row. */
function rowsOf(view) {
  const rows = [];
  const bands = Object.values(view.groups || {}).sort((a, b) => (a.y - b.y) || (a.x - b.x));
  for (const band of bands) {
    const row = rows.find((r) => r.some((o) => band.y < o.y + o.height - EPS && o.y < band.y + band.height - EPS));
    if (row) row.push(band);
    else rows.push([band]);
  }
  return rows;
}

/** [rows past the widest row, rows off centre] of one view (line_checks.py's `balance`). */
function balance(view, edges) {
  const rows = rowsOf(view);
  if (!rows.length) return [0, 0];
  const spans = rows.map((row) => [Math.min(...row.map((b) => b.x)), Math.max(...row.map((b) => b.x + b.width))]);
  const [lo, hi] = spans.reduce((best, span) => (span[1] - span[0] > best[1] - best[0] ? span : best));
  const past = spans.filter(([a, b]) => a < lo - EPS || b > hi + EPS).length;
  const nodes = Object.entries(view.nodes || {});
  const rowOf = {};
  for (const [id, box] of nodes) {
    const centre = [box.x + box.width / 2, box.y + box.height / 2];
    const k = rows.findIndex((row) => row.some((band) => inside(centre, band)));
    rowOf[id] = k >= 0 ? k : null;
  }
  const rowAt = (point) => {
    const hit = nodes.find(([, box]) => inside(point, box));
    return hit ? rowOf[hit[0]] : null;
  };
  const holds = [];
  for (const edge of edges) {
    const ends = tidy(edge.points);
    if (ends.length === 2 && Math.abs(ends[0][0] - ends[1][0]) <= EPS) {
      const [a, b] = [rowAt(ends[0]), rowAt(ends[1])];
      if (a !== null && b !== null && a !== b) holds.push([a, b]);
    }
  }
  const middle = (lo + hi) / 2;
  const centred = new Set(spans.map(([a, b], k) => (Math.abs((a + b) / 2 - middle) <= CENTRE_TOLERANCE ? k : -1)).filter((k) => k >= 0));
  let grew = true;
  while (grew) {
    grew = false;
    for (const [a, b] of holds) {
      for (const [row, other] of [[a, b], [b, a]]) {
        if (centred.has(other) && !centred.has(row)) {
          centred.add(row);
          grew = true;
        }
      }
    }
  }
  return [past, rows.length - centred.size];
}

/** How far one view is from the line rules: `over`, the counts past their limits, summed, and
    `raw`, every count summed (crossings within their limit included); `bands`, its band
    crossings; `bends`, the corners of every drawn arrow; and `balance`, the balance counts
    summed (each is over its limit when not 0). The layout ranks them in that order, so going
    around a band never breaks a line rule and balance never costs a bend. */
export function viewScore(view) {
  const found = measure(view);
  let over = 0;
  let raw = 0;
  for (const [key, limit] of Object.entries(LIMITS)) {
    over += Math.max(0, found[key] - limit(found.arrows));
    raw += found[key];
  }
  const bends = drawnEdges(view).reduce((sum, edge) => sum + Math.max(0, tidy(edge.points).length - 2), 0);
  const balance = Object.keys(BALANCE_LIMITS).reduce((sum, key) => sum + found[key], 0);
  return { over, raw, bands: found.band_crossings, bends, balance };
}

/** Every screen of a map by its layout id: "_root", then each box with a sub-map (line_checks.py's
    screens_of). */
export function screensOf(map) {
  const screens = { _root: map };
  const walk = (screen) => {
    for (const node of screen.nodes) {
      if (node.children && node.children.nodes && node.children.nodes.length) {
        screens[node.id] = node.children;
        walk(node.children);
      }
    }
  };
  walk(map);
  return screens;
}

function main(argv) {
  if (argv.length !== 1 && argv.length !== 2) {
    console.error("usage: node line_checks.mjs <layout.json> [<map.json>]");
    return 2;
  }
  const layout = JSON.parse(readFileSync(argv[0], "utf8"));
  const screens = argv[1] ? screensOf(JSON.parse(readFileSync(argv[1], "utf8"))) : {};
  const out = {};
  for (const [screen, widths] of Object.entries(layout.screens)) {
    for (const [width, levels] of Object.entries(widths)) {
      for (const [level, view] of Object.entries(levels)) {
        out[`${screen} ${width} ${level}`] = measure(view);
        if (screens[screen]) for (const hover of hoverViews(screens[screen], view)) out[`${screen} ${width} ${level} ${hover.box}`] = measure(hover.view);
      }
    }
  }
  process.stdout.write(JSON.stringify(out) + "\n");
  return 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  process.exitCode = main(process.argv.slice(2));
}
