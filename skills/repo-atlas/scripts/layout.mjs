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
          "edges":  [{"index", "points": [[x, y], ...], "label": {x, y, width, height, align?}}
                     or {"index", "hidden": true}]}}}}}
   "compact" is the Overview level. Edge "index" is the edge's position in its screen's list.
   A label's text is centred in its box, or pushed to the right edge when align is "end".
   An edge is "hidden" at the Overview when one of its boxes is in a spanning group
   ("spans": "all", see "Spanning groups"); cards and the deeper levels still show it.

   Wide ("rows and channels", see that section): each group is one row of boxes, rows sit in
   tiers top to bottom as the arrows run (spanning groups on top), and this script orders,
   places and routes them itself. A screen with a row too wide for the page even with its
   arrows in lanes falls back to one ELK graph, top to bottom, with groups as compound nodes.
   Narrow (328 px or less, to fit a 360 px phone): the groups stacked top to bottom in the
   wide layout's tier order, one column of boxes each, reordered within tiers to cut
   crossings; an arrow to anything but the box just below takes a side lane, LANE_SPACING
   apart. ELK's own wrapping can't fold a graph with groups, so it isn't used.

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
/* A spanning group's band takes a first layer of its own, so it sits on top even when the
   Overview leaves out all its arrows. */
const groupOptions = (group) => ({
  "elk.padding": `[top=${bandTop(group)},left=${GROUP_PAD.side},bottom=${GROUP_PAD.bottom},right=${GROUP_PAD.side}]`,
  ...(spansAll(group) ? { "elk.layered.layering.layerConstraint": "FIRST_SEPARATE" } : {}),
});

/* --- Spanning groups -------------------------------------------------------
   A group marked "spans": "all" applies to most of its screen (rules, guides, tests). Its band
   sits on top with a note under its label, and the Overview leaves out its arrows, so the
   main path stays easy to follow. */

const spansAll = (group) => group.spans === "all";

/** px from a band's top to its boxes: room for its label, and for a spanning band's note. */
const bandTop = (group) => GROUP_PAD.top + (spansAll(group) ? BAND_NOTE.height : 0);

/** Indexes of the arrows `screen` doesn't draw at `level`: at the Overview, every arrow to or
    from a box in a spanning group. */
function hiddenEdges(screen, level) {
  if (level !== "compact") return new Set();
  const spanning = new Set(screen.groups.filter(spansAll).map((group) => group.id));
  const groupOf = Object.fromEntries(screen.nodes.map((node) => [node.id, node.group]));
  return new Set(screen.edges.flatMap((edge, index) => (
    spanning.has(groupOf[edge.from]) || spanning.has(groupOf[edge.to]) ? [index] : [])));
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

/* --- Wide: ELK fallback ---------------------------------------------------
   For a screen with a row too wide for the page even with its arrows in lanes: one ELK
   graph, top to bottom, with groups as compound nodes. */

const groupKey = (id) => `group:${id}`;
const nodeKey = (id) => `node:${id}`;

/** The ELK graph of `screen`, without the arrows in `hidden`. */
function elkGraph(screen, sizes, hidden) {
  return {
    id: "root",
    layoutOptions: ELK_OPTIONS,
    children: screen.groups
      .map((group) => ({
        id: groupKey(group.id),
        layoutOptions: groupOptions(group),
        children: screen.nodes
          .filter((node) => node.group === group.id)
          .map((node) => ({ id: nodeKey(node.id), width: sizes[node.id].width, height: sizes[node.id].height })),
      }))
      .filter((group) => group.children.length),
    edges: screen.edges.flatMap((edge, index) => (hidden.has(index) ? [] : [{
      id: `edge:${index}`,
      sources: [nodeKey(edge.from)],
      targets: [nodeKey(edge.to)],
      labels: [{ text: edge.label, width: edgeLabelWidth(edge.label), height: EDGE_LABEL.height }],
    }])),
  };
}

const rect = (shape) => ({ x: shape.x, y: shape.y, width: shape.width, height: shape.height });

function readElk(result, screen, hidden) {
  const groups = {};
  const nodes = {};
  for (const group of result.children) {
    groups[group.id.slice("group:".length)] = rect(group);
    for (const node of group.children) nodes[node.id.slice("node:".length)] = rect(node);
  }
  /* Labels must stay clear of boxes, band labels and each other. */
  const taken = Object.values(nodes).concat(screen.groups
    .filter((group) => groups[group.id])
    .map((group) => bandLabelRect(group, groups[group.id])));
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
  for (const index of hidden) edges.push({ index, hidden: true });
  edges.sort((a, b) => a.index - b.index);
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

/** The fallback wide layout of `screen` at `level`. */
async function layeredLayout(elk, screen, level) {
  const width = BOX_WIDTH.wide[level];
  const sizes = {};
  for (const node of screen.nodes) sizes[node.id] = { width, height: boxHeight(node, width, level) };
  const hidden = hiddenEdges(screen, level);
  const first = readElk(await elk.layout(elkGraph(screen, sizes, hidden)), screen, hidden);
  for (const row of rowsOf(first.nodes)) {
    const tallest = Math.max(...row.map((id) => sizes[id].height));
    for (const id of row) sizes[id].height = tallest;
  }
  return readElk(await elk.layout(elkGraph(screen, sizes, hidden)), screen, hidden);
}

/* --- Wide: rows and channels ----------------------------------------------
   Each group is one row of boxes (a band). Bands sit in tiers, top to bottom: a band sits
   below the bands its arrows come from, and bands with no arrows between them share a tier
   when they fit side by side. ELK can't keep a group in one row while it lays out and routes
   the whole graph (PLAN D18), so this code lays the rows out itself, in four steps:
   1. Order (orderTiers): the boxes in each row, and the bands and corridors in each tier,
      take the order with the fewest crossings, each box near the boxes it connects to.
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
const LABEL_CLEAR = 4; // px from a label to every line but its own
const MIN_JOG = 16; // px: the shortest piece between two corners, twice map.js's 8 px radius
const PORT_SHIFT = 32; // px an arrow end may move from its evenly spaced spot to run straight
const MARGIN = 4; // px around the layout
/* The widest row the page can still shrink (never below map.js's MIN_FIT, 0.8) into the
   1216 px a 1280 px screen leaves for the map. A wider row moves its arrows to lanes, and
   a screen with a row still too wide uses the ELK fallback. */
const MAX_ROW_WIDTH = Math.floor(1216 / 0.8);
const PACK_PULL = { row: 0.3, tier: 0.15 }; // how hard neighbours pull together; an arrow pulls 1
const HIDDEN_WEIGHT = 0.25; // what an arrow only the deeper levels draw counts in orderCost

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
    can; ties keep map order. orderTiers starts from this order. */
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
      plan.orders[item.band].forEach((id, k) => {
        if (k > 0) cursor += rowGap(plan.straight[item.band].get(k - 1));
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
    which should sit under the arrow's upper end). An arrow the Overview leaves out (a
    spanning group's) counts HIDDEN_WEIGHT of that, in a crossing too: only the deeper
    levels draw it. */
function orderCost(plan) {
  const x = packedCentres(plan);
  const at = (point) => x[point.dummy || point.node];
  const pieces = plan.tiers.map(() => []);
  const tiers = plan.tiers.length;
  let cost = 0;
  for (const edge of plan.edges) {
    const weight = plan.overviewHidden.has(edge.index) ? HIDDEN_WEIGHT : 1;
    const kind = arrowKind(plan, edge);
    if (kind === "row") cost += x[edge.to] < x[edge.from] ? weight * (0.25 + 0.05 * (tiers - plan.tierOf[edge.from])) : 0;
    else if (kind === "lane") cost += weight * (2 + Math.abs(x[edge.to] - x[edge.from]) / 2000);
    else {
      const chain = chainOf(plan, edge);
      const top = plan.tierOf[chain[0].node];
      for (let k = 0; k + 1 < chain.length; k += 1) {
        pieces[top + k].push([at(chain[k]), at(chain[k + 1]), Boolean(chain[k + 1].dummy), weight]);
      }
    }
  }
  for (const list of pieces) {
    list.forEach(([a1, b1, corridor, w1], i) => {
      cost += (w1 * Math.abs(a1 - b1)) / (corridor ? 200 : 2000);
      for (const [a2, b2, , w2] of list.slice(i + 1)) if ((a1 - a2) * (b1 - b2) < 0) cost += Math.min(w1, w2);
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

/** Orders the boxes of each row and the items of each tier, tier by tier, down then up,
    keeping a change only when it lowers orderCost, until nothing improves. Then tries the
    whole layout mirrored, which no single-tier change can reach, and improves that too. */
function orderTiers(plan) {
  improveOrder(plan);
  const kept = { tiers: plan.tiers, orders: plan.orders, cost: orderCost(plan) };
  plan.tiers = plan.tiers.map((items) => items.slice().reverse());
  plan.orders = plan.orders.map((order) => order.slice().reverse());
  plan.bands.forEach((_, b) => refreshStraight(plan, b));
  improveOrder(plan);
  if (orderCost(plan) < kept.cost - 1e-9) return;
  plan.tiers = kept.tiers;
  plan.orders = kept.orders;
  plan.bands.forEach((_, b) => refreshStraight(plan, b));
}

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
        changed = pick(reorders(plan.orders[item.band]), (order) => {
          plan.orders[item.band] = order;
          refreshStraight(plan, item.band);
        }) || changed;
      }
      changed = pick(reorders(plan.tiers[t]), (items) => { plan.tiers[t] = items; }) || changed;
    }
    if (!changed) break;
  }
}

/** How a screen's rows are arranged at every level: bands, tiers, orders and corridors.
    Spanning bands take the top tiers, and the other bands are layered below them by their
    own arrows. Widths are judged at the Overview's box width, the level that must fit one
    screen; the deeper levels' wider boxes may make the map wider. Null when a row can't fit
    MAX_ROW_WIDTH even with its arrows moved to lanes: the screen then uses the ELK
    fallback. */
function planScreen(screen) {
  const bands = screen.groups
    .map((group) => ({ group, ids: screen.nodes.filter((node) => node.group === group.id).map((node) => node.id) }))
    .filter((band) => band.ids.length);
  const bandOf = {};
  bands.forEach((band, b) => { for (const id of band.ids) bandOf[id] = b; });
  const edges = screen.edges.map((edge, index) => ({ ...edge, index }));
  const plan = { bands, bandOf, edges, lanes: new Set(), straight: [], straightSet: new Set() };
  plan.inside = bands.map((_, b) => edges.filter((edge) => bandOf[edge.from] === b && bandOf[edge.to] === b));
  plan.orders = bands.map((band, b) => rowOrder(band.ids, plan.inside[b]));
  bands.forEach((_, b) => refreshStraight(plan, b));
  const overview = BOX_WIDTH.wide.compact;
  const widths = bands.map((_, b) => rowWidth(plan, b, overview));
  const spanning = bands.map((band) => spansAll(band.group));
  const flow = edges.filter((edge) => !spanning[bandOf[edge.from]] && !spanning[bandOf[edge.to]]);
  const layers = bandLayers(flow, bandOf, bands.length, widths).map((layer, b) => (spanning[b] ? 0 : layer + 1));
  plan.tiers = tiersOf(layers, widths).map((tier) => tier.map((b) => ({ band: b })));
  plan.overviewHidden = hiddenEdges(screen, "compact");
  plan.tierOf = {};
  plan.tiers.forEach((items, t) => { for (const { band } of items) for (const id of bands[band].ids) plan.tierOf[id] = t; });
  plan.dummies = {};
  for (const edge of edges) {
    const [a, b] = [plan.tierOf[edge.from], plan.tierOf[edge.to]].sort((p, q) => p - q);
    plan.dummies[edge.index] = [];
    for (let t = a + 1; t < b; t += 1) {
      const key = `corridor:${edge.index}:${t}`;
      plan.dummies[edge.index].push(key);
      plan.tiers[t].push({ dummy: key, edge: edge.index });
    }
  }
  orderTiers(plan);
  for (let b = 0; b < bands.length; b += 1) {
    while (rowWidth(plan, b, overview) > MAX_ROW_WIDTH) {
      const pairs = [...plan.straight[b].values()];
      if (!pairs.length) return null;
      const longest = pairs.reduce((p, q) => (edgeLabelWidth(q.label) > edgeLabelWidth(p.label) ? q : p));
      plan.lanes.add(longest.index);
      refreshStraight(plan, b);
    }
  }
  return plan;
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
    const content = order.length * width + order.slice(1).reduce((sum, _, k) => sum + gapAfter(item.band, k), 0);
    const extra = Math.max(0, Math.ceil(bandHeadWidth(plan.bands[item.band].group) + 20 - content - 2 * GROUP_PAD.side));
    order.forEach((id, k) => {
      const gap = k < order.length - 1 ? gapAfter(item.band, k) : GROUP_PAD.side + extra + after;
      slots.push({ key: id, node: id, band: item.band, width, gap });
    });
  });
  slots.lead = kept.length && !kept[0].dummy ? GROUP_PAD.side : 0;
  return slots;
}

/** Where each arrow end meets its box: "<index>:from" or "<index>:to" → {id, side, offset}
    (px from the box's left edge). The ends on one side of a box are spread evenly along it,
    ordered by where their arrows head so they don't cross. A lane's ends are ordered the
    other way round, so the longer of two lanes runs outside the shorter. */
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
      add(edge.from, "bottom", `${edge.index}:from`, 2 * centre(edge.from) - centre(edge.to), edge.index);
      add(edge.to, "bottom", `${edge.index}:to`, 2 * centre(edge.to) - centre(edge.from), edge.index);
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
    above its lower end: its corridors follow the upper end (weight 10, so the bands beside
    them make room), the upper end leans toward them (weight 2), and the lower end is free. */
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
      add(q.dummy || q.node, at(p) - offset(q), long ? 10 : 1);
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

/** x of every box's left edge and every corridor, at `width` px boxes: tiers packed and
    centred, then settled tier by tier, down and up, until nothing moves. Settling keeps
    every tier inside a frame as wide as the widest tier or MAX_ROW_WIDTH, whichever is
    wider, so lining arrows up never makes the map too wide for one screen. */
function placeTiers(plan, width, visible) {
  const shown = new Set(visible.map((edge) => edge.index));
  const tiers = plan.tiers.map((items) => slotsOf(plan, items, width, shown));
  const spans = tiers.map((slots) => slots.lead + slots.reduce((sum, slot) => sum + slot.width + slot.gap, 0));
  const widest = Math.max(...spans);
  const frame = Math.max(widest, MAX_ROW_WIDTH - 2 * MARGIN);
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
  return x;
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

/** Gives each horizontal run in one channel a track (0 at the top): runs that overlap, or
    come within LANE_SPACING end to end, get different tracks, stacked in the order with the
    fewest crossings. Returns the number of tracks. */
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
    const cost = (order) => order.reduce((sum, a, i) => sum + order.slice(i + 1).reduce((s, b) => s + crossingsAbove(a, b), 0), 0);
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

/** Distance between a box and a straight line from `a` to `b`. */
function rectLineDistance(box, [a, b]) {
  const dx = Math.max(0, box.x - Math.max(a[0], b[0]), Math.min(a[0], b[0]) - (box.x + box.width));
  const dy = Math.max(0, box.y - Math.max(a[1], b[1]), Math.min(a[1], b[1]) - (box.y + box.height));
  return Math.hypot(dx, dy);
}

/** Where a `width` px label goes on the arrow through `points`: centred on its longest
    straight piece, or slid along it (then along the next longest), keeping 8 px from its
    corners, clear of every box in `blocked` and LABEL_CLEAR from every line in `lines`.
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
        if (!clashes(spot, blocked) && lines.every((line) => rectLineDistance(spot, line) >= LABEL_CLEAR)) return spot;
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
  const hidden = hiddenEdges(screen, level);
  const visible = plan.edges.filter((edge) => !hidden.has(edge.index));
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
      const left = x[order[0]] - GROUP_PAD.side;
      const right = Math.max(x[order[order.length - 1]] + width + GROUP_PAD.side, left + bandHeadWidth(band.group) + 20);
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
  const edges = plan.edges.map((edge) => (routes[edge.index]
    ? { index: edge.index, points: routes[edge.index], label: labels[edge.index] }
    : { index: edge.index, hidden: true }));
  return {
    view: { width: Math.ceil(right + MARGIN), height: Math.ceil(bottom + MARGIN), groups, nodes, edges },
    stuck,
    channels,
  };
}

/* --- Narrow: stacked groups ---------------------------------------------- */

/** Groups in reading order (top to bottom, then left to right, in `wide`), each with its
    node ids in the same order and its tier (the top of its band in `wide`). */
function readingOrder(screen, wide) {
  const byPosition = (a, b) => (a.y - b.y) || (a.x - b.x);
  return screen.groups
    .filter((group) => wide.groups[group.id])
    .sort((a, b) => byPosition(wide.groups[a.id], wide.groups[b.id]))
    .map((group) => ({
      id: group.id,
      tier: wide.groups[group.id].y,
      nodes: screen.nodes
        .filter((node) => node.group === group.id)
        .sort((a, b) => byPosition(wide.nodes[a.id], wide.nodes[b.id]))
        .map((node) => node.id),
    }));
}

/** How untidy a phone layout is: 1 per crossing, 2 per label that overlaps another label
    or sits nearer another line than its own, 0.5 per side lane, and 0.25 per arrow that
    points up. */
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
    if (other < own + LABEL_CLEAR || drawn.some((edge, j) => j !== i && clashes(label, [edge.label]))) cost += 2;
  });
  return cost;
}

/** How untidy a phone column is before it is laid out: 1 per pair of side lanes that cross
    (their spans overlap without one holding the other) and 0.5 per arrow that needs a lane
    (any arrow the Overview draws but one to the box directly below). */
function columnCost(screen, groups) {
  const position = {};
  groups.flatMap((group) => group.nodes).forEach((id, k) => { position[id] = k; });
  const hidden = hiddenEdges(screen, "compact");
  const spans = screen.edges
    .filter((edge, index) => !hidden.has(index) && position[edge.to] !== position[edge.from] + 1)
    .map((edge) => [Math.min(position[edge.from], position[edge.to]), Math.max(position[edge.from], position[edge.to])]);
  let cost = spans.length / 2;
  spans.forEach(([a, b], i) => {
    for (const [c, d] of spans.slice(i + 1)) if ((a < c && c < b && b < d) || (c < a && a < d && d < b)) cost += 1;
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

/** The phone column: the order with the lowest narrowCost of the Overview's layout, improved
    from two starts, the wide reading order (`order`) and that order improved for columnCost.
    A tie keeps the reading order. */
function columnOrder(screen, order) {
  const tidy = (groups) => narrowCost(narrowLayout(screen, groups, "compact"));
  const hidden = hiddenEdges(screen, "compact");
  const groupOf = Object.fromEntries(screen.nodes.map((node) => [node.id, node.group]));
  const moving = new Set(screen.edges.flatMap((edge, index) => (hidden.has(index) ? [] : [groupOf[edge.from], groupOf[edge.to]])));
  const fromReading = improveColumn(order, tidy, moving);
  const fromLanes = improveColumn(improveColumn(order, (groups) => columnCost(screen, groups), moving).groups, tidy, moving);
  return fromLanes.cost < fromReading.cost ? fromLanes.groups : fromReading.groups;
}

/** Boxes and bands stacked in one column, `width` px boxes. */
function stackBoxes(screen, order, level, width) {
  const byId = Object.fromEntries(screen.nodes.map((node) => [node.id, node]));
  const groupById = Object.fromEntries(screen.groups.map((group) => [group.id, group]));
  const groups = {};
  const nodes = {};
  const gaps = [];
  let y = 0;
  order.forEach((group, groupIndex) => {
    const top = y;
    y += bandTop(groupById[group.id]);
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
  const lanesWidth = lanes ? TRACK_PAD + (lanes - 1) * LANE_SPACING : 0;
  return Math.min(BOX_WIDTH.narrow[level], NARROW_ROOM - 2 * GROUP_PAD.side - lanesWidth);
}

/** A side lane for each arrow in `laneEdges` (index → lane number, 0 nearest the boxes): the
    shortest arrows nearest the boxes, and arrows whose boxes are at least one box apart
    sharing a lane. `position` is each box's place in the column. */
function narrowLanes(laneEdges, position) {
  const reach = ({ edge }) => [Math.min(position[edge.from], position[edge.to]), Math.max(position[edge.from], position[edge.to])];
  const length = (item) => reach(item)[1] - reach(item)[0];
  const taken = [];
  const lanes = new Map();
  for (const item of laneEdges.slice().sort((a, b) => (length(a) - length(b)) || (a.index - b.index))) {
    const [lo, hi] = reach(item);
    let k = 0;
    while (taken[k] && taken[k].some(([a, b]) => lo <= b + 1 && a <= hi + 1)) k += 1;
    (taken[k] = taken[k] || []).push([lo, hi]);
    lanes.set(item.index, k);
  }
  return { lanes, count: taken.length };
}

function narrowLayout(screen, order, level) {
  const column = order.flatMap((group) => group.nodes);
  const position = Object.fromEntries(column.map((id, index) => [id, index]));
  const hidden = hiddenEdges(screen, level);
  /* Edges to the box directly below go straight down; the rest take a lane to the right. */
  const laneEdges = screen.edges
    .map((edge, index) => ({ edge, index }))
    .filter(({ edge, index }) => !hidden.has(index) && position[edge.to] !== position[edge.from] + 1);
  const { lanes: laneOf, count: laneCount } = narrowLanes(laneEdges, position);
  const boxWidth = narrowBoxWidth(level, laneCount);
  const stack = stackBoxes(screen, order, level, boxWidth);
  const { nodes, gaps } = stack;
  const bandRight = boxWidth + 2 * GROUP_PAD.side;
  const boxRight = GROUP_PAD.side + boxWidth;

  /* Each lane end gets its own point on the box's right side, spread evenly: lanes going
     up above lanes going down, and the outer lanes in the middle, so no end crosses a lane
     of the same box. */
  const ports = {};
  for (const { edge, index } of laneEdges) {
    for (const [id, other, end] of [[edge.from, edge.to, "from"], [edge.to, edge.from, "to"]]) {
      (ports[id] = ports[id] || []).push({ key: `${index}:${end}`, up: position[other] < position[id], lane: laneOf.get(index), index });
    }
  }
  for (const list of Object.values(ports)) {
    list.sort((a, b) => (Number(b.up) - Number(a.up)) || (a.up ? a.lane - b.lane : b.lane - a.lane) || (a.index - b.index));
  }
  const portY = (id, index, end) => {
    const box = nodes[id];
    const list = ports[id];
    return box.y + (box.height * (list.findIndex((port) => port.key === `${index}:${end}`) + 1)) / (list.length + 1);
  };

  const usedStraight = new Set();
  const usedLane = new Set();
  let right = bandRight;

  /* Lanes nest: the shortest span runs nearest the boxes, the longest furthest out. */
  const spans = new Map(laneEdges.map(({ edge, index }) => {
    const ends = [portY(edge.from, index, "from"), portY(edge.to, index, "to")];
    return [index, { top: Math.min(...ends), bottom: Math.max(...ends) }];
  }));
  const lanes = new Map([...laneOf].map(([index, k]) => [index, bandRight + TRACK_PAD + k * LANE_SPACING]));
  for (const [index, x] of lanes) spans.get(index).x = x;
  const maxLane = laneCount ? bandRight + TRACK_PAD + (laneCount - 1) * LANE_SPACING : bandRight;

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
  screen.edges.forEach((edge, index) => { if (!hidden.has(index) && !lanes.has(index)) routes.set(index, straightRoute(edge, index)); });
  screen.edges.forEach((edge, index) => { if (lanes.has(index)) routes.set(index, laneRoute(edge, index)); });
  const edges = screen.edges.map((edge, index) => routes.get(index) || { index, hidden: true });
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
    const plan = planScreen(screen);
    for (const level of LEVELS) wide[level] = plan ? rowsLayout(plan, screen, level) : await layeredLayout(elk, screen, level);
    const order = columnOrder(screen, readingOrder(screen, wide.compact));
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
