/* line_checks.mjs: the line measures and limits of line_checks.py, for layout.mjs's search,
   which scores each layout it tries by them. line_checks.py stays the check that `trailhead
   render` runs; this copy must count exactly the same (tests/test_render.py compares
   the two on every shape fixture), so change both together.

   Usage: node line_checks.mjs <layout.json>
   prints {"<screen> <width> <level>": {measure: count, ...}, ...} as JSON, for that test. */

import { readFileSync, realpathSync } from "node:fs";
import { pathToFileURL } from "node:url";

const LANE_SPACING = 14;
const MIN_JOG = 16;
const MAX_BENDS = 2;
const LABEL_SLACK = 4;
const LABEL_CLEAR = 3;
const LABEL_GAP = 8;
const EPS = 0.5;

/** The limit of each measure for a view that draws `arrows` arrows (line_checks.py's LIMITS). */
export const LIMITS = {
  crossings: (arrows) => Math.floor(arrows / 4),
  over_two_bends: () => 0,
  short_jogs: () => 0,
  spacing: () => 0,
  labels_off_line: () => 0,
  labels_near_other: () => 0,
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
  const found = { arrows: edges.length, crossings: 0, over_two_bends: 0, short_jogs: 0, spacing: 0, labels_off_line: 0, labels_near_other: 0 };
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
  return found;
}

/** How far one view is from the line rules: `over`, the counts past their limits, summed, and
    `raw`, every count summed (crossings within their limit included). */
export function viewScore(view) {
  const found = measure(view);
  let over = 0;
  let raw = 0;
  for (const [key, limit] of Object.entries(LIMITS)) {
    over += Math.max(0, found[key] - limit(found.arrows));
    raw += found[key];
  }
  return { over, raw };
}

function main(argv) {
  if (argv.length !== 1) {
    console.error("usage: node line_checks.mjs <layout.json>");
    return 2;
  }
  const layout = JSON.parse(readFileSync(argv[0], "utf8"));
  const out = {};
  for (const [screen, widths] of Object.entries(layout.screens)) {
    for (const [width, levels] of Object.entries(widths)) {
      for (const [level, view] of Object.entries(levels)) out[`${screen} ${width} ${level}`] = measure(view);
    }
  }
  process.stdout.write(JSON.stringify(out) + "\n");
  return 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  process.exitCode = main(process.argv.slice(2));
}
