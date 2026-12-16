#!/usr/bin/env node
/* layout.mjs: compute where every box, group band, arrow and arrow label sits, for every
   screen of a map.json (sub-maps included), at two widths and three depth levels.

   Usage: node layout.mjs <map.json> <layout.json>

   Output (layout.json):
     {"screens": {"_root" | <node id with a sub-map>: {"wide" | "narrow": {
        "compact" | "details" | "sources": {
          "width", "height",
          "groups": {<group id>: {x, y, width, height}},
          "nodes":  {<node id>: {x, y, width, height}},
          "edges":  [{"index", "points": [[x, y], ...], "label": {x, y, width, height, align?}}]}}}}}
   "compact" is the Overview level. Edge "index" is the edge's position in its screen's list.
   A label's text is centred in its box, or pushed to the right edge when align is "end".

   Wide: ELK's layered algorithm, top to bottom, groups as compound nodes. Narrow (328 px or
   less with up to five side lanes, to fit a 360 px phone): the groups stacked top to bottom, one column of boxes each, in the wide layout's
   reading order. ELK's own wrapping can't fold a graph with groups, so it isn't used.

   Box heights follow rows: boxes side by side in one row share the tallest one's height, and
   a box alone in its row (every box on narrow) keeps its own. Heights come from estimated text
   lines, so the numbers below mirror map.css; change both together.

   Exit codes: 0 written, 2 can't run (bad input or ELK failure), with the reason on stderr. */

import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import ELK from "elkjs/lib/elk.bundled.js";

const ROOT = "_root";
const LEVELS = ["compact", "details", "sources"];
const BOX_WIDTH = {
  wide: { compact: 216, details: 248, sources: 248 },
  narrow: { compact: 240, details: 240, sources: 240 },
};

/* From map.css (.node and its parts). Character widths are generous averages for system
   sans fonts, so estimates lean tall rather than short; line clamps cap them. */
const BOX = { padY: 10, padX: 12, border: 1, gap: 6, icon: 32, iconGap: 10, badge: 18 };
const LABEL = { charWidth: 8.6, lineHeight: 18.75, maxLines: 2 };
const FOLDER_HEIGHT = 2 + 14.3;
const SMALL = { charWidth: 7.1, lineHeight: 18.2, maxLines: 2 };
const SOURCES = { lineHeight: 15.6, gap: 3, max: 3 };
const EDGE_LABEL = { charWidth: 6.8, padX: 16, height: 18 };
const GROUP_PAD = { top: 34, side: 16, bottom: 16 };
const BAND_LABEL_CHAR = 8.4; // 11 px bold capitals with 0.09em letter spacing

/* Narrow stacking: 272 px bands plus up to five side lanes fit the 328 px a 360 px phone
   leaves after the page's 16 px side padding. */
const STACK = { nodeGap: 36, groupGap: 28, laneStart: 12, laneStep: 10 };
const LANE_LABEL_GAP = 3;
const ROW_CLEAR = 16; // px between two labels in one row (over two characters), so they read as two

const ELK_OPTIONS = {
  "elk.algorithm": "layered",
  "elk.direction": "DOWN",
  "elk.hierarchyHandling": "INCLUDE_CHILDREN",
  "elk.edgeRouting": "ORTHOGONAL",
  "elk.json.shapeCoords": "ROOT",
  "elk.json.edgeCoords": "ROOT",
  "elk.edgeLabels.placement": "CENTER",
  "elk.layered.considerModelOrder.strategy": "NODES_AND_EDGES",
  "elk.layered.spacing.nodeNodeBetweenLayers": "48",
  "elk.layered.spacing.edgeNodeBetweenLayers": "20",
  "elk.spacing.nodeNode": "40",
  "elk.spacing.edgeNode": "20",
  "elk.spacing.edgeEdge": "14",
  "elk.spacing.edgeLabel": "4",
  "elk.padding": "[top=4,left=4,bottom=4,right=4]",
};
const GROUP_OPTIONS = {
  "elk.padding": `[top=${GROUP_PAD.top},left=${GROUP_PAD.side},bottom=${GROUP_PAD.bottom},right=${GROUP_PAD.side}]`,
};

/* --- Text estimates ------------------------------------------------------- */

/** Lines `text` takes at `width` px, wrapping at spaces and inside long words, capped. */
export function lineCount(text, charWidth, width, maxLines) {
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
  return Math.min(lines, maxLines);
}

/** Estimated height of `node`'s box at `level` when the box is `width` px wide. */
export function boxHeight(node, width, level) {
  const inner = width - 2 * BOX.padX - 2 * BOX.border;
  const labelWidth = inner - BOX.icon - BOX.iconGap - (node.children ? BOX.badge : 0);
  const head = lineCount(node.label, LABEL.charWidth, labelWidth, LABEL.maxLines) * LABEL.lineHeight
    + (node.folder ? FOLDER_HEIGHT : 0) + 1;
  let height = 2 * BOX.padY + 2 * BOX.border + Math.max(BOX.icon, head);
  if (level === "details") {
    height += BOX.gap + lineCount(node.purpose, SMALL.charWidth, inner, SMALL.maxLines) * SMALL.lineHeight;
    if (node.quote) {
      const quote = `“${node.quote.text}”`;
      height += BOX.gap + lineCount(quote, SMALL.charWidth, inner, SMALL.maxLines) * SMALL.lineHeight;
    }
  } else if (level === "sources") {
    const count = node.sources.length;
    const shown = Math.min(SOURCES.max, count) + (count > SOURCES.max ? 1 : 0);
    height += BOX.gap + shown * SOURCES.lineHeight + (shown - 1) * SOURCES.gap;
  }
  return Math.ceil(height);
}

function edgeLabelWidth(text) {
  return Math.ceil(String(text).length * EDGE_LABEL.charWidth + EDGE_LABEL.padX);
}

/* --- Wide: ELK ------------------------------------------------------------ */

const groupKey = (id) => `group:${id}`;
const nodeKey = (id) => `node:${id}`;

function elkGraph(screen, sizes) {
  return {
    id: "root",
    layoutOptions: ELK_OPTIONS,
    children: screen.groups
      .map((group) => ({
        id: groupKey(group.id),
        layoutOptions: GROUP_OPTIONS,
        children: screen.nodes
          .filter((node) => node.group === group.id)
          .map((node) => ({ id: nodeKey(node.id), width: sizes[node.id].width, height: sizes[node.id].height })),
      }))
      .filter((group) => group.children.length),
    edges: screen.edges.map((edge, index) => ({
      id: `edge:${index}`,
      sources: [nodeKey(edge.from)],
      targets: [nodeKey(edge.to)],
      labels: [{ text: edge.label, width: edgeLabelWidth(edge.label), height: EDGE_LABEL.height }],
    })),
  };
}

const rect = (shape) => ({ x: shape.x, y: shape.y, width: shape.width, height: shape.height });

function readElk(result, screen) {
  const groups = {};
  const nodes = {};
  for (const group of result.children) {
    groups[group.id.slice("group:".length)] = rect(group);
    for (const node of group.children) nodes[node.id.slice("node:".length)] = rect(node);
  }
  /* Labels must stay clear of boxes, band labels and each other. */
  const taken = Object.values(nodes).concat(screen.groups
    .filter((group) => groups[group.id])
    .map((group) => ({ x: groups[group.id].x + 10, y: groups[group.id].y + 9,
      width: group.label.length * BAND_LABEL_CHAR + 8, height: 16 })));
  const routes = result.edges.map((edge) => {
    const points = [];
    for (const section of edge.sections || []) {
      for (const point of [section.startPoint, ...(section.bendPoints || []), section.endPoint]) {
        const last = points[points.length - 1];
        if (!last || last[0] !== point.x || last[1] !== point.y) points.push([point.x, point.y]);
      }
    }
    return points;
  });
  const edges = result.edges.map((edge, i) => {
    /* A chip on its own line must not sit on another arrow's line either. */
    const otherLines = routes.filter((_, j) => j !== i).flatMap(lineBoxes);
    const label = placeLabel(rect(edge.labels[0]), routes[i], taken, otherLines);
    taken.push(label);
    return { index: Number(edge.id.slice("edge:".length)), points: routes[i], label };
  });
  return { width: result.width, height: result.height, groups, nodes, edges };
}

/** Thin boxes around each segment of a route, for clash tests. */
const lineBoxes = (points) => points.slice(1).map((point, i) => {
  const [a, b] = [points[i], point];
  return { x: Math.min(a[0], b[0]) - 1, y: Math.min(a[1], b[1]) - 1,
    width: Math.abs(a[0] - b[0]) + 2, height: Math.abs(a[1] - b[1]) + 2 };
});

const clashes = (box, others) => others.some((other) => box.x < other.x + other.width && other.x < box.x + box.width
  && box.y < other.y + other.height && other.y < box.y + box.height);

/** Where an arrow's label goes. ELK places labels beside their arrow; the page draws them as
    a chip on the line. So: centred on the segment level with ELK's spot, then slid along that
    segment, until it clears everything `taken` and every other arrow's line (`lines`). If
    nothing on the line is clear, ELK's own spot beside the line, which ELK keeps clear. */
export function placeLabel(label, points, taken, lines = []) {
  const cx = label.x + label.width / 2;
  const cy = label.y + label.height / 2;
  const segments = points.slice(1).map((point, i) => [points[i], point]);
  const candidates = [];
  const vertical = segments.find(([a, b]) => a[0] === b[0] && Math.min(a[1], b[1]) <= cy && cy <= Math.max(a[1], b[1]));
  const horizontal = segments.find(([a, b]) => a[1] === b[1] && Math.min(a[0], b[0]) <= cx && cx <= Math.max(a[0], b[0]));
  if (vertical) {
    const [low, high] = [Math.min(vertical[0][1], vertical[1][1]), Math.max(vertical[0][1], vertical[1][1])];
    for (const y of slides(cy, label.height, low, high)) candidates.push({ ...label, x: vertical[0][0] - label.width / 2, y: y - label.height / 2 });
  } else if (horizontal) {
    const [low, high] = [Math.min(horizontal[0][0], horizontal[1][0]), Math.max(horizontal[0][0], horizontal[1][0])];
    for (const x of slides(cx, label.width, low, high)) candidates.push({ ...label, x: x - label.width / 2, y: horizontal[0][1] - label.height / 2 });
  }
  return candidates.find((candidate) => !clashes(candidate, taken) && !clashes(candidate, lines)) || label;
}

/** Centre positions along a segment from `low` to `high`, nearest `start` first, a label's
    size plus 4 px apart, keeping a label of that size inside the segment. */
function slides(start, size, low, high) {
  const step = size + 4;
  const found = [];
  for (let k = 0; k <= 8; k += 1) {
    for (const centre of k === 0 ? [start] : [start + k * step, start - k * step]) {
      if (centre - size / 2 >= low && centre + size / 2 <= high) found.push(centre);
    }
  }
  return found;
}

/** Sets of node ids whose boxes overlap vertically: the rows of a top-to-bottom layout. */
export function rowsOf(nodes) {
  const ids = Object.keys(nodes).sort((a, b) => nodes[a].y - nodes[b].y);
  const rows = [];
  for (const id of ids) {
    const box = nodes[id];
    const row = rows.find((r) => r.some((other) => box.y < nodes[other].y + nodes[other].height && nodes[other].y < box.y + box.height));
    if (row) row.push(id);
    else rows.push([id]);
  }
  return rows;
}

async function wideLayout(elk, screen, level) {
  const width = BOX_WIDTH.wide[level];
  const sizes = {};
  for (const node of screen.nodes) sizes[node.id] = { width, height: boxHeight(node, width, level) };
  const first = readElk(await elk.layout(elkGraph(screen, sizes)), screen);
  for (const row of rowsOf(first.nodes)) {
    const tallest = Math.max(...row.map((id) => sizes[id].height));
    for (const id of row) sizes[id].height = tallest;
  }
  return readElk(await elk.layout(elkGraph(screen, sizes)), screen);
}

/* --- Narrow: stacked groups ---------------------------------------------- */

/** Groups in reading order (top to bottom, then left to right, in `wide`), each with its
    node ids in the same order. */
function readingOrder(screen, wide) {
  const byPosition = (a, b) => (a.y - b.y) || (a.x - b.x);
  return screen.groups
    .filter((group) => wide.groups[group.id])
    .sort((a, b) => byPosition(wide.groups[a.id], wide.groups[b.id]))
    .map((group) => ({
      id: group.id,
      nodes: screen.nodes
        .filter((node) => node.group === group.id)
        .sort((a, b) => byPosition(wide.nodes[a.id], wide.nodes[b.id]))
        .map((node) => node.id),
    }));
}

function stackBoxes(screen, order, level) {
  const width = BOX_WIDTH.narrow[level];
  const byId = Object.fromEntries(screen.nodes.map((node) => [node.id, node]));
  const groups = {};
  const nodes = {};
  const column = [];
  const gaps = [];
  let y = 0;
  order.forEach((group, groupIndex) => {
    const top = y;
    y += GROUP_PAD.top;
    group.nodes.forEach((id, index) => {
      if (index > 0) {
        gaps.push({ top: y - STACK.nodeGap, bottom: y });
      }
      nodes[id] = { x: GROUP_PAD.side, y, width, height: boxHeight(byId[id], width, level) };
      column.push(id);
      y += nodes[id].height + STACK.nodeGap;
    });
    y += GROUP_PAD.bottom - STACK.nodeGap;
    groups[group.id] = { x: 0, y: top, width: width + 2 * GROUP_PAD.side, height: y - top };
    if (groupIndex < order.length - 1) {
      gaps.push({ top: y, bottom: y + STACK.groupGap });
      y += STACK.groupGap;
    }
  });
  return { groups, nodes, column, gaps, height: y };
}

/** The unused gap (between boxes or bands) inside [from, to] nearest `middle`, for a
    straight arrow's label. Null when no gap is free. */
function pickGap(gaps, used, from, to, middle) {
  const distance = (gap) => Math.abs((gap.top + gap.bottom) / 2 - middle);
  const free = gaps
    .filter((gap) => gap.top >= from - 1 && gap.bottom <= to + 1 && !used.has(gap))
    .sort((a, b) => distance(a) - distance(b));
  return free[0] || null;
}

function narrowLayout(screen, order, level) {
  const stack = stackBoxes(screen, order, level);
  const { nodes, column, gaps } = stack;
  const position = Object.fromEntries(column.map((id, index) => [id, index]));
  const bandRight = BOX_WIDTH.narrow[level] + 2 * GROUP_PAD.side;
  const boxRight = GROUP_PAD.side + BOX_WIDTH.narrow[level];

  /* Edges to the box directly below go straight down; the rest take a lane to the right. */
  const laneEdges = screen.edges
    .map((edge, index) => ({ edge, index }))
    .filter(({ edge }) => position[edge.to] !== position[edge.from] + 1);
  /* Each lane end gets its own point on the box's right side, spread evenly. */
  const ports = {};
  for (const { edge, index } of laneEdges) {
    (ports[edge.from] = ports[edge.from] || []).push(`${index}:from`);
    (ports[edge.to] = ports[edge.to] || []).push(`${index}:to`);
  }
  const portY = (id, index, end) => {
    const box = nodes[id];
    const list = ports[id];
    return box.y + (box.height * (list.indexOf(`${index}:${end}`) + 1)) / (list.length + 1);
  };

  const usedStraight = new Set();
  const usedLane = new Set();
  let right = bandRight;

  /* Lanes nest: the shortest span runs nearest the boxes, the longest furthest out. */
  const spans = new Map(laneEdges.map(({ edge, index }) => {
    const ends = [portY(edge.from, index, "from"), portY(edge.to, index, "to")];
    return [index, { top: Math.min(...ends), bottom: Math.max(...ends) }];
  }));
  const length = (index) => spans.get(index).bottom - spans.get(index).top;
  const nested = laneEdges.map(({ index }) => index).sort((a, b) => (length(a) - length(b)) || (a - b));
  const lanes = new Map(nested.map((index, k) => [index, bandRight + STACK.laneStart + k * STACK.laneStep]));
  for (const [index, x] of lanes) spans.get(index).x = x;
  const maxLane = nested.length ? bandRight + STACK.laneStart + (nested.length - 1) * STACK.laneStep : bandRight;

  /* A lane's label sits just left of its own line, where only shorter lanes could run. */
  const laneLabelX = (index, labelWidth) => Math.max(0, lanes.get(index) - LANE_LABEL_GAP - labelWidth);

  /* The labels already in each gap's row, with the x of the line each belongs to. */
  const rows = new Map();
  const remember = (gap, label, line, straight) => {
    if (!gap) return;
    if (!rows.has(gap)) rows.set(gap, []);
    rows.get(gap).push({ label, line, straight });
  };

  const straightRoute = (edge, index) => {
    const from = nodes[edge.from];
    const to = nodes[edge.to];
    const labelWidth = edgeLabelWidth(edge.label);
    const x = from.x + from.width / 2;
    const gap = pickGap(gaps, usedStraight, from.y + from.height, to.y, (from.y + from.height + to.y) / 2);
    if (gap) usedStraight.add(gap);
    const middle = gap ? (gap.top + gap.bottom) / 2 : (from.y + from.height + to.y) / 2;
    const label = { x: x - labelWidth / 2, y: middle - EDGE_LABEL.height / 2, width: labelWidth, height: EDGE_LABEL.height };
    remember(gap, label, x, true);
    return { index, points: [[x, from.y + from.height], [x, to.y]], label };
  };

  /* How well a lane label at [x, x + width] fits a gap's row: 0 the row is empty, 1 it keeps
     ROW_CLEAR from every label there, 2 it does once the straight labels there move beside
     their lines, 3 it doesn't fit. */
  const rowFit = (gap, x, width) => {
    const others = rows.get(gap) || [];
    if (!others.length) return 0;
    const clear = (left, right) => right + ROW_CLEAR <= x || x + width + ROW_CLEAR <= left;
    if (others.every(({ label }) => clear(label.x, label.x + label.width))) return 1;
    const aside = ({ label, line, straight }) => straight && line - LANE_LABEL_GAP - label.width >= 0
      && clear(line - LANE_LABEL_GAP - label.width, line - LANE_LABEL_GAP);
    return others.every(aside) ? 2 : 3;
  };

  const laneRoute = (edge, index) => {
    const labelWidth = edgeLabelWidth(edge.label);
    const lane = lanes.get(index);
    const startY = portY(edge.from, index, "from");
    const endY = portY(edge.to, index, "to");
    const top = Math.min(startY, endY);
    const bottom = Math.max(startY, endY);
    const labelX = laneLabelX(index, labelWidth);
    const crossings = (gap) => [...spans].filter(([other, span]) => other !== index
      && span.x >= labelX && span.x <= labelX + labelWidth
      && span.top < gap.bottom && span.bottom > gap.top).length;
    const distance = (gap) => Math.abs((gap.top + gap.bottom) / 2 - (top + bottom) / 2);
    /* Never on another label if avoidable; then fewest lines under it, then its own row,
       then nearest the middle of the lane. */
    const options = gaps
      .filter((gap) => gap.top >= top - 1 && gap.bottom <= bottom + 1 && !usedLane.has(gap))
      .map((gap) => ({ gap, fit: rowFit(gap, labelX, labelWidth) }))
      .sort((a, b) => (Number(a.fit === 3) - Number(b.fit === 3)) || (crossings(a.gap) - crossings(b.gap))
        || (a.fit - b.fit) || (distance(a.gap) - distance(b.gap)));
    const best = options[0];
    if (best && best.fit === 2) {
      for (const other of rows.get(best.gap)) {
        other.label.x = other.line - LANE_LABEL_GAP - other.label.width;
        other.label.align = "end";
      }
    }
    const gap = best ? best.gap : null;
    if (gap) usedLane.add(gap);
    const middle = gap ? (gap.top + gap.bottom) / 2 : (top + bottom) / 2;
    const label = { x: labelX, y: middle - EDGE_LABEL.height / 2, width: labelWidth, height: EDGE_LABEL.height, align: "end" };
    remember(gap, label, lane, false);
    right = Math.max(right, lane, labelX + labelWidth);
    return { index, points: [[boxRight, startY], [lane, startY], [lane, endY], [boxRight, endY]], label };
  };

  /* Straight labels first, so each lane label knows which rows are already taken. */
  const routes = new Map();
  screen.edges.forEach((edge, index) => { if (!lanes.has(index)) routes.set(index, straightRoute(edge, index)); });
  screen.edges.forEach((edge, index) => { if (lanes.has(index)) routes.set(index, laneRoute(edge, index)); });
  const edges = screen.edges.map((edge, index) => routes.get(index));
  right = Math.max(right, maxLane);
  return { width: Math.ceil(right + 4), height: Math.ceil(stack.height + 4), groups: stack.groups, nodes, edges };
}

/* --- Screens --------------------------------------------------------------- */

/** Every screen of the map, keyed "_root" or by the id of the node that owns the sub-map. */
export function screensOf(map) {
  const screens = { [ROOT]: map };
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

/** layout.json's content for `map`. */
export async function layoutMap(map) {
  const elk = new ELK();
  const screens = {};
  for (const [id, screen] of Object.entries(screensOf(map))) {
    const wide = {};
    for (const level of LEVELS) wide[level] = await wideLayout(elk, screen, level);
    const order = readingOrder(screen, wide.compact);
    const narrow = {};
    for (const level of LEVELS) narrow[level] = narrowLayout(screen, order, level);
    screens[id] = { wide, narrow };
  }
  return { screens };
}

async function main(argv) {
  if (argv.length !== 2) {
    console.error("usage: node layout.mjs <map.json> <layout.json>");
    return 2;
  }
  const [mapPath, outPath] = argv;
  let map;
  try {
    map = JSON.parse(readFileSync(mapPath, "utf8"));
  } catch (err) {
    console.error(`layout: can't read ${mapPath}: ${err.message}`);
    return 2;
  }
  let layout;
  try {
    layout = await layoutMap(map);
  } catch (err) {
    console.error(`layout: ELK could not lay out ${mapPath}: ${err.message || err}`);
    return 2;
  }
  writeFileSync(outPath, JSON.stringify(layout, null, 1) + "\n");
  const count = Object.keys(layout.screens).length;
  console.error(`layout: ${count} screen(s), wide and narrow → ${outPath}`);
  return 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  process.exitCode = await main(process.argv.slice(2));
}
