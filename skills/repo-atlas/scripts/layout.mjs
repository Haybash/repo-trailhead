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

   Wide ("bands"): each group is one row of boxes; ELK stacks the groups top to bottom and
   routes the arrows between them (see bandsLayout). A screen with a group too wide for one
   row falls back to one ELK graph, top to bottom, with groups as compound nodes. Narrow
   (328 px or less with up to five side lanes, to fit a 360 px phone): the groups stacked top
   to bottom, one column of boxes each, in the wide layout's reading order. ELK's own wrapping
   can't fold a graph with groups, so it isn't used.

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
   fonts, so estimates lean tall rather than short. Nothing in a box is cut: labels, folders,
   purposes, quotes and source paths wrap, and the box is sized to hold all of it. */
const BOX = { padY: 10, padX: 12, border: 1, gap: 6, icon: 32, iconGap: 10, badge: 18 };
const LABEL = { charWidth: 8.6, lineHeight: 18.75 };
const FOLDER = { charWidth: 6.8, lineHeight: 14.3, top: 2 }; // 11 px mono
const SMALL = { charWidth: 7.1, lineHeight: 18.2 };
const SOURCES = { charWidth: 7.0, lineHeight: 15.6, gap: 3, max: 3 }; // 11.5 px mono
const EDGE_LABEL = { charWidth: 6.8, padX: 16, height: 18 };
const GROUP_PAD = { top: 34, side: 16, bottom: 16 };
const BAND_LABEL_CHAR = 8.4; // 11 px bold capitals with 0.09em letter spacing

/* Narrow stacking: 272 px bands plus up to five side lanes fit the 328 px a 360 px phone
   leaves after the page's 16 px side padding; with more lanes the boxes get narrower. */
const STACK = { nodeGap: 36, groupGap: 28, laneStart: 12, laneStep: 10 };
const NARROW_ROOM = 328 - 4; // the layout adds 4 px to its width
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

/** Lines a path takes at `width` px: the page breaks a path anywhere, so count characters. */
function pathLines(path, charWidth, width) {
  const perLine = Math.max(1, Math.floor(width / charWidth));
  return Math.max(1, Math.ceil(String(path).length / perLine));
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

/** The fallback wide layout: one ELK graph, top to bottom, groups as compound nodes. */
async function layeredLayout(elk, screen, level) {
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

/* --- Wide: bands ------------------------------------------------------------
   Each group is one row of boxes, left to right in the order its own arrows run. ELK then
   stacks the groups top to bottom as fixed blocks and routes the arrows between groups, from
   a port under the source box to a port over the target box. An arrow inside a group joins
   neighbours straight across; any other runs in a lane under the row. This keeps a long chain
   of arrows from making the map either very tall or very wide. */

const BAND = { boxGap: 40, labelPad: 16, lanePad: 18, laneStep: 24 };
/* The widest row the page can still shrink (never below map.js's MIN_FIT, 0.8) into the
   1216 px a 1280 px screen leaves for the map. Wider, and the screen uses the fallback. */
const MAX_BAND_WIDTH = Math.floor(1216 / 0.8);
const OUTER_OPTIONS = {
  "elk.algorithm": "layered",
  "elk.direction": "DOWN",
  "elk.edgeRouting": "ORTHOGONAL",
  "elk.json.edgeCoords": "ROOT",
  "elk.edgeLabels.placement": "CENTER",
  "elk.layered.considerModelOrder.strategy": "NODES_AND_EDGES",
  /* Groups side by side in one layer sit packed and centred. The default placement shifts
     them apart to straighten arrows, which made a 1300 px wide layer 1800 px wide. */
  "elk.layered.nodePlacement.strategy": "SIMPLE",
  "elk.layered.spacing.nodeNodeBetweenLayers": "40",
  "elk.layered.spacing.edgeNodeBetweenLayers": "16",
  "elk.spacing.nodeNode": "32",
  "elk.spacing.edgeNode": "16",
  "elk.spacing.edgeEdge": "12",
  "elk.spacing.edgeLabel": "4",
  "elk.padding": "[top=4,left=4,bottom=4,right=4]",
};

/** `ids` (in map order) sorted so that arrows inside the group run left to right where they
    can; ties keep map order. */
function rowOrder(ids, inside) {
  const incoming = Object.fromEntries(ids.map((id) => [id, 0]));
  for (const { edge } of inside) if (edge.from !== edge.to) incoming[edge.to] += 1;
  const order = [];
  const left = new Set(ids);
  while (left.size) {
    const ready = ids.filter((id) => left.has(id) && incoming[id] === 0);
    const next = ready.length ? ready[0] : ids.find((id) => left.has(id));
    order.push(next);
    left.delete(next);
    for (const { edge } of inside) if (edge.from === next && left.has(edge.to)) incoming[edge.to] -= 1;
  }
  return order;
}

/** One group laid out as a row, in its own coordinates. Ports are where arrows leave and
    enter boxes, keyed "<edge index>:from" or "<edge index>:to". */
function bandOf(screen, group, sizes) {
  const ids = screen.nodes.filter((node) => node.group === group.id).map((node) => node.id);
  const members = new Set(ids);
  const indexed = screen.edges.map((edge, index) => ({ edge, index }));
  const inside = indexed.filter(({ edge }) => members.has(edge.from) && members.has(edge.to));
  const order = rowOrder(ids, inside);
  const place = Object.fromEntries(order.map((id, k) => [id, k]));
  const straight = new Map();
  const laned = [];
  for (const item of inside) {
    const from = place[item.edge.from];
    if (place[item.edge.to] === from + 1 && !straight.has(from)) straight.set(from, item);
    else laned.push(item);
  }

  const height = Math.max(...ids.map((id) => sizes[id].height));
  const nodes = {};
  let x = GROUP_PAD.side;
  order.forEach((id, k) => {
    if (k > 0) {
      const link = straight.get(k - 1);
      x += link ? Math.max(BAND.boxGap, edgeLabelWidth(link.edge.label) + 2 * BAND.labelPad) : BAND.boxGap;
    }
    nodes[id] = { x, y: GROUP_PAD.top, width: sizes[id].width, height };
    x += sizes[id].width;
  });
  const rowBottom = GROUP_PAD.top + height;

  /* Ports: under a box for arrows leaving it and lanes; over it for arrows from other groups.
     Spread evenly; lane ends lean toward the box at the lane's other end. */
  const under = {};
  const over = {};
  const add = (table, id, key, lean) => (table[id] = table[id] || []).push({ key, lean });
  for (const { edge, index } of laned) {
    add(under, edge.from, `${index}:from`, place[edge.to] - place[edge.from]);
    add(under, edge.to, `${index}:to`, place[edge.from] - place[edge.to]);
  }
  for (const { edge, index } of indexed) {
    if (members.has(edge.from) && !members.has(edge.to)) add(under, edge.from, `${index}:from`, 0);
    if (members.has(edge.to) && !members.has(edge.from)) add(over, edge.to, `${index}:to`, 0);
  }
  const ports = {};
  for (const [table, y, side] of [[under, rowBottom, "SOUTH"], [over, GROUP_PAD.top, "NORTH"]]) {
    for (const [id, list] of Object.entries(table)) {
      list.sort((a, b) => a.lean - b.lean);
      list.forEach(({ key }, k) => {
        ports[key] = { x: nodes[id].x + (nodes[id].width * (k + 1)) / (list.length + 1), y, side };
      });
    }
  }

  /* Lanes under the row, the shortest nearest it. */
  const span = ({ edge }) => Math.abs(place[edge.to] - place[edge.from]);
  laned.sort((a, b) => (span(a) - span(b)) || (a.index - b.index));
  const routes = {};
  laned.forEach(({ index }, k) => {
    const y = rowBottom + BAND.lanePad + k * BAND.laneStep;
    const [a, b] = [ports[`${index}:from`], ports[`${index}:to`]];
    routes[index] = [[a.x, rowBottom], [a.x, y], [b.x, y], [b.x, rowBottom]];
  });
  for (const [k, { index, edge }] of straight) {
    const [a, b] = [nodes[order[k]], nodes[order[k + 1]]];
    const y = a.y + height / 2;
    routes[index] = [[a.x + a.width, y], [b.x, y]];
  }
  const lanesBottom = laned.length ? rowBottom + BAND.lanePad + (laned.length - 1) * BAND.laneStep + EDGE_LABEL.height / 2 : rowBottom;
  return { group, nodes, ports, routes, straight: [...straight.values()], laned,
    width: x + GROUP_PAD.side, height: lanesBottom + GROUP_PAD.bottom };
}

const shift = (box, dx, dy) => ({ ...box, x: box.x + dx, y: box.y + dy });
const portKey = (key) => `port:${key}`;

/** Points of an orthogonal route with repeated and straight-through points removed. */
function tidy(points) {
  const out = [];
  for (const point of points) {
    const last = out[out.length - 1];
    if (last && last[0] === point[0] && last[1] === point[1]) continue;
    const before = out[out.length - 2];
    if (before && last && ((before[0] === last[0] && last[0] === point[0]) || (before[1] === last[1] && last[1] === point[1]))) out.pop();
    out.push(point);
  }
  return out;
}

async function bandsLayout(elk, screen, sizes) {
  const bands = screen.groups
    .filter((group) => screen.nodes.some((node) => node.group === group.id))
    .map((group) => bandOf(screen, group, sizes));
  const bandOfNode = {};
  for (const band of bands) for (const id of Object.keys(band.nodes)) bandOfNode[id] = band;
  const crossing = screen.edges
    .map((edge, index) => ({ edge, index }))
    .filter(({ edge }) => bandOfNode[edge.from] !== bandOfNode[edge.to]);

  const graph = {
    id: "root",
    layoutOptions: OUTER_OPTIONS,
    children: bands.map((band) => ({
      id: groupKey(band.group.id),
      width: band.width,
      height: band.height,
      layoutOptions: { "elk.portConstraints": "FIXED_POS" },
      ports: Object.entries(band.ports)
        .filter(([key]) => crossing.some(({ index }) => key.startsWith(`${index}:`)))
        .map(([key, port]) => ({ id: portKey(key), x: port.x, y: port.y, width: 0, height: 0,
          layoutOptions: { "elk.port.side": port.side } })),
    })),
    edges: crossing.map(({ edge, index }) => ({
      id: `edge:${index}`,
      sources: [portKey(`${index}:from`)],
      targets: [portKey(`${index}:to`)],
      labels: [{ text: edge.label, width: edgeLabelWidth(edge.label), height: EDGE_LABEL.height }],
    })),
  };
  const result = await elk.layout(graph);

  const groups = {};
  const nodes = {};
  const offsets = {};
  for (const child of result.children) {
    const band = bands.find((b) => groupKey(b.group.id) === child.id);
    offsets[band.group.id] = [child.x, child.y];
    groups[band.group.id] = { x: child.x, y: child.y, width: band.width, height: band.height };
    for (const [id, box] of Object.entries(band.nodes)) nodes[id] = shift(box, child.x, child.y);
  }
  const routes = {};
  for (const band of bands) {
    const [dx, dy] = offsets[band.group.id];
    for (const [index, points] of Object.entries(band.routes)) routes[index] = points.map(([x, y]) => [x + dx, y + dy]);
  }
  for (const edge of result.edges) {
    const index = Number(edge.id.slice("edge:".length));
    const spec = screen.edges[index];
    const points = [];
    for (const section of edge.sections || []) {
      for (const point of [section.startPoint, ...(section.bendPoints || []), section.endPoint]) points.push([point.x, point.y]);
    }
    const from = nodes[spec.from];
    const to = nodes[spec.to];
    routes[index] = tidy([[points[0][0], from.y + from.height], ...points, [points[points.length - 1][0], to.y]]);
  }

  /* Labels: inside a group first (their spots are set by the row), then ELK's, moved onto
     their lines clear of boxes, band labels, other labels and other lines. */
  const taken = Object.values(nodes).concat(screen.groups
    .filter((group) => groups[group.id])
    .map((group) => ({ x: groups[group.id].x + 10, y: groups[group.id].y + 9,
      width: group.label.length * BAND_LABEL_CHAR + 8, height: 16 })));
  const labels = {};
  const allLines = (index) => Object.entries(routes).filter(([i]) => Number(i) !== index).flatMap(([, points]) => lineBoxes(points));
  for (const band of bands) {
    for (const { edge, index } of band.straight) {
      const [[x1, y], [x2]] = routes[index];
      const width = edgeLabelWidth(edge.label);
      labels[index] = { x: (x1 + x2) / 2 - width / 2, y: y - EDGE_LABEL.height / 2, width, height: EDGE_LABEL.height };
      taken.push(labels[index]);
    }
  }
  for (const band of bands) {
    for (const { edge, index } of band.laned) {
      const points = routes[index];
      const width = edgeLabelWidth(edge.label);
      const start = { x: (points[1][0] + points[2][0]) / 2 - width / 2, y: points[1][1] - EDGE_LABEL.height / 2, width, height: EDGE_LABEL.height };
      labels[index] = placeLabel(start, points, taken, allLines(index));
      taken.push(labels[index]);
    }
  }
  for (const edge of result.edges) {
    const index = Number(edge.id.slice("edge:".length));
    labels[index] = placeLabel(rect(edge.labels[0]), routes[index], taken, allLines(index));
    taken.push(labels[index]);
  }

  const edges = screen.edges.map((_, index) => ({ index, points: routes[index], label: labels[index] }));
  return { width: result.width, height: result.height, groups, nodes, edges };
}

/** Whether every group of `screen` fits one row at `level`'s box width. */
function bandsFit(screen, level) {
  const width = BOX_WIDTH.wide[level];
  const sizes = Object.fromEntries(screen.nodes.map((node) => [node.id, { width, height: 1 }]));
  return screen.groups
    .filter((group) => screen.nodes.some((node) => node.group === group.id))
    .every((group) => bandOf(screen, group, sizes).width <= MAX_BAND_WIDTH);
}

/** The wide layout of `screen` at `level`: bands, or the fallback when `bands` is false.
    Boxes side by side share the tallest one's height; that can move boxes, so it repeats
    until no row changes (at most three times). */
async function wideLayout(elk, screen, level, bands) {
  if (!bands) return layeredLayout(elk, screen, level);
  const width = BOX_WIDTH.wide[level];
  const sizes = {};
  for (const node of screen.nodes) sizes[node.id] = { width, height: boxHeight(node, width, level) };
  let layout = await bandsLayout(elk, screen, sizes);
  for (let round = 0; round < 3; round += 1) {
    let changed = false;
    for (const row of rowsOf(layout.nodes)) {
      const tallest = Math.max(...row.map((id) => layout.nodes[id].height));
      for (const id of row) {
        if (sizes[id].height !== tallest) {
          sizes[id].height = tallest;
          changed = true;
        }
      }
    }
    if (!changed) break;
    layout = await bandsLayout(elk, screen, sizes);
  }
  return layout;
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

/** Boxes and bands stacked in one column, `width` px boxes. */
function stackBoxes(screen, order, level, width) {
  const byId = Object.fromEntries(screen.nodes.map((node) => [node.id, node]));
  const groups = {};
  const nodes = {};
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
      y += nodes[id].height + STACK.nodeGap;
    });
    y += GROUP_PAD.bottom - STACK.nodeGap;
    groups[group.id] = { x: 0, y: top, width: width + 2 * GROUP_PAD.side, height: y - top };
    if (groupIndex < order.length - 1) {
      gaps.push({ top: y, bottom: y + STACK.groupGap });
      y += STACK.groupGap;
    }
  });
  return { groups, nodes, gaps, height: y };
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

/** The narrow box width that leaves room for `lanes` side lanes on a phone. */
function narrowBoxWidth(level, lanes) {
  const lanesWidth = lanes ? STACK.laneStart + (lanes - 1) * STACK.laneStep : 0;
  return Math.min(BOX_WIDTH.narrow[level], NARROW_ROOM - 2 * GROUP_PAD.side - lanesWidth);
}

function narrowLayout(screen, order, level) {
  const column = order.flatMap((group) => group.nodes);
  const position = Object.fromEntries(column.map((id, index) => [id, index]));
  /* Edges to the box directly below go straight down; the rest take a lane to the right. */
  const laneEdges = screen.edges
    .map((edge, index) => ({ edge, index }))
    .filter(({ edge }) => position[edge.to] !== position[edge.from] + 1);
  const boxWidth = narrowBoxWidth(level, laneEdges.length);
  const stack = stackBoxes(screen, order, level, boxWidth);
  const { nodes, gaps } = stack;
  const bandRight = boxWidth + 2 * GROUP_PAD.side;
  const boxRight = GROUP_PAD.side + boxWidth;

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
    const bands = LEVELS.every((level) => bandsFit(screen, level));
    for (const level of LEVELS) wide[level] = await wideLayout(elk, screen, level, bands);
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
