/* repo-atlas page: draws the current screen from precomputed positions and handles the
   depth switch, colour switch, zoom bar, side card, breadcrumb, arrow focus and URL hash
   (#[screen/]level[/box]).
   No libraries. All repo text is set with textContent, never parsed as HTML. */
(function () {
  "use strict";

  /* Colour switch: "system" follows prefers-color-scheme; "light" and "dark" set data-theme on
     <html>, which map.css reads. The choice is kept in localStorage when the browser allows it
     (some refuse it for file:// pages); without it the page follows the system. A small script
     in map.html's <head> applies a saved choice before the first paint; this sets the switch
     to match and handles changes. */
  var THEME_KEY = "trailhead-theme";
  var THEMES = ["system", "light", "dark"];

  function savedTheme() {
    try {
      var value = window.localStorage.getItem(THEME_KEY);
      return THEMES.indexOf(value) >= 0 ? value : "system";
    } catch (err) {
      return "system";
    }
  }

  function setTheme(theme, save) {
    if (theme === "system") delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = theme;
    document.querySelector('#theme-switch input[value="' + theme + '"]').checked = true;
    if (!save) return;
    try {
      if (theme === "system") window.localStorage.removeItem(THEME_KEY);
      else window.localStorage.setItem(THEME_KEY, theme);
    } catch (err) {
      /* Not kept: the choice lasts until the page closes. */
    }
  }

  setTheme(savedTheme(), false);
  document.getElementById("theme-switch").addEventListener("change", function (event) {
    setTheme(event.target.value, true);
  });

  var DATA = JSON.parse(document.getElementById("trailhead-data").textContent);
  var LEVELS = ["overview", "details", "sources"];
  var ROOT = "_root";
  var NARROW = window.matchMedia("(max-width: 640px)");
  var SVG_NS = "http://www.w3.org/2000/svg";
  var MAX_BOX_SOURCES = 3;
  var MIN_FIT = 0.8;
  /* Zoom bar steps. Fit never goes below MIN_READABLE (the map scrolls instead) nor above
     MAX_FIT, so text stays readable either way. */
  var ZOOM_STEPS = [0.5, 0.67, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2];
  var MIN_READABLE = 0.5;
  var MAX_FIT = 1.5;
  var FIT_MARGIN = 16;
  var SHEET_GAP = 16;
  var CUT_FADE = 32;  /* map.css's fade at a cut edge of the map */
  var GROUP_LABEL_INSET = 10;
  var GROUP_NOTE_TOP = 25; // under the band label; layout.mjs leaves BAND_NOTE.height for it
  var SPANS_NOTE = "Applies to everything below";

  var nodes = {};
  var screenOf = {};
  var hasOutside = false;
  var state = { screen: ROOT, level: "overview", card: null };
  /* How the map is sized: "auto" (fitScale's gentle shrink, the default), "fit" (the whole
     map in the window) or "fixed" (a zoom bar step, in scale). Kept across screens, not in
     the URL. */
  var view = { mode: "auto", scale: 1 };

  var el = {
    stage: document.getElementById("stage"),
    scroller: document.querySelector(".map-scroll"),
    canvas: document.getElementById("map-canvas"),
    crumbs: document.getElementById("crumbs"),
    title: document.getElementById("screen-title"),
    depth: document.getElementById("depth-switch"),
    card: document.getElementById("card"),
    cardIcon: document.getElementById("card-icon"),
    cardTitle: document.getElementById("card-title"),
    cardFolder: document.getElementById("card-folder"),
    cardPurpose: document.getElementById("card-purpose"),
    cardQuote: document.getElementById("card-quote"),
    cardQuoteText: document.getElementById("card-quote-text"),
    cardQuoteLink: document.getElementById("card-quote-link"),
    cardOpen: document.getElementById("card-open"),
    cardSources: document.getElementById("card-sources"),
    cardConnections: document.getElementById("card-connections"),
    cardConnectionsList: document.getElementById("card-connections-list"),
    cardClose: document.getElementById("card-close"),
    zoomOut: document.getElementById("zoom-out"),
    zoomIn: document.getElementById("zoom-in"),
    zoomFit: document.getElementById("zoom-fit"),
    zoomReset: document.getElementById("zoom-reset"),
    zoomLevel: document.getElementById("zoom-level")
  };

  function indexScreen(screen, screenId) {
    screen.nodes.forEach(function (node) {
      nodes[node.id] = node;
      screenOf[node.id] = screenId;
      if (node.outside) hasOutside = true;
      if (node.children && node.children.nodes && node.children.nodes.length) {
        indexScreen(node.children, node.id);
      }
    });
  }
  indexScreen(DATA.map, ROOT);
  document.getElementById("key-outside").hidden = !hasOutside;

  function screenData(id) {
    return id === ROOT ? DATA.map : nodes[id].children;
  }

  function hasSubmap(node) {
    return Boolean(node.children && node.children.nodes && node.children.nodes.length);
  }

  function groupTone(screen, groupId) {
    for (var i = 0; i < screen.groups.length; i++) {
      if (screen.groups[i].id === groupId) return screen.groups[i].tone;
    }
    return 6;
  }

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function icon(name) {
    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "icon");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("viewBox", "0 0 24 24");
    var use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return svg;
  }

  /* A path that breaks only after "/", "_", "." or "-" (CSS breaks inside a piece only when
     the piece is longer than a line); layout.mjs's pathLines counts lines the same way. */
  function pathText(element, path) {
    String(path).match(/[^/_.-]*[/_.-]?/g).filter(Boolean).forEach(function (piece, k) {
      if (k > 0) element.appendChild(document.createElement("wbr"));
      element.appendChild(document.createTextNode(piece));
    });
    return element;
  }

  /* Pages (GitHub or GitLab, any domain) serves only docs/, so a page served from a web
     address links files outside it to the forge; opened as a file or from this machine's own
     server (localhost, *.localhost, 127.x.x.x, 0.0.0.0, [::1]), in a clone, it keeps relative
     paths (D24, D25). A LAN address counts as a web address. */
  var ON_PAGES = location.protocol !== "file:" &&
    !/^(localhost|.+\.localhost|127(\.\d{1,3}){3}|0\.0\.0\.0|\[::1\])$/.test(location.hostname);

  function linkFor(path) {
    if (ON_PAGES && DATA.pages && DATA.pages[path]) return DATA.pages[path];
    return (DATA.links && DATA.links[path]) || path;
  }

  function sourceLink(path) {
    var a = pathText(make("a"), path);
    a.href = linkFor(path);
    return a;
  }

  /* --- URL hash --------------------------------------------------------- */

  function parseHash() {
    var parts = decodeURIComponent(location.hash.replace(/^#/, "")).split("/").filter(Boolean);
    var next = { screen: ROOT, level: "overview", card: null };
    if (parts.length && LEVELS.indexOf(parts[0]) === -1 && nodes[parts[0]] && hasSubmap(nodes[parts[0]])) {
      next.screen = parts.shift();
    }
    if (parts.length && LEVELS.indexOf(parts[0]) !== -1) next.level = parts.shift();
    if (parts.length && nodes[parts[0]] && screenOf[parts[0]] === next.screen) next.card = parts[0];
    return next;
  }

  function hashFor(s) {
    var parts = [];
    if (s.screen !== ROOT) parts.push(s.screen);
    parts.push(s.level);
    if (s.card) parts.push(s.card);
    return "#" + parts.join("/");
  }

  function go(next, push) {
    var hash = hashFor(next);
    if (push) {
      location.hash = hash;
    } else {
      history.replaceState(null, "", hash);
      apply(next);
    }
  }

  /* --- Drawing ------------------------------------------------------------- */

  function currentLayout() {
    var screens = DATA.layout.screens[state.screen];
    var width = NARROW.matches ? "narrow" : "wide";
    var size = state.level === "overview" ? "compact" : state.level;
    return screens[width][size];
  }

  function drawMap() {
    var screen = screenData(state.screen);
    var layout = currentLayout();
    var canvas = el.canvas;
    canvas.textContent = "";
    canvas.style.width = layout.width + "px";
    canvas.style.height = layout.height + "px";
    canvas.dataset.level = state.level;

    screen.groups.forEach(function (group) {
      var box = layout.groups[group.id];
      if (!box) return;
      var band = make("div", "group tone-" + group.tone);
      place(band, box);
      canvas.appendChild(band);
    });

    canvas.appendChild(drawEdges(screen, layout));

    /* Band labels go above the arrows, so a line passing a band's corner runs behind its
       label instead of through it. A spanning group's band notes that it applies to the
       rest; its arrows show only on demand (focusArrows). */
    screen.groups.forEach(function (group) {
      var box = layout.groups[group.id];
      if (!box) return;
      var label = make("span", "group-label tone-" + group.tone, group.label);
      label.style.left = box.x + GROUP_LABEL_INSET + "px";
      label.style.top = box.y + 9 + "px";
      label.style.maxWidth = box.width - 2 * GROUP_LABEL_INSET + "px";
      canvas.appendChild(label);
      if (group.spans === "all") {
        var note = make("span", "group-note tone-" + group.tone, SPANS_NOTE);
        note.style.left = box.x + GROUP_LABEL_INSET + "px";
        note.style.top = box.y + GROUP_NOTE_TOP + "px";
        note.style.maxWidth = box.width - 2 * GROUP_LABEL_INSET + "px";
        canvas.appendChild(note);
      }
    });

    var ordered = screen.nodes.slice().sort(function (a, b) {
      var pa = layout.nodes[a.id], pb = layout.nodes[b.id];
      return (pa.y - pb.y) || (pa.x - pb.x);
    });
    ordered.forEach(function (node) {
      canvas.appendChild(drawNode(node, layout.nodes[node.id], groupTone(screen, node.group)));
    });
    focusArrows(state.card);
  }

  /* Keeps the arrows to and from box `id` at full strength and fades the others, while the
     box is hovered, focused or open in the card. A box in a spanning group also shows its
     own arrows, which are otherwise not drawn (their "reveal" routes). No id, or a box with
     no arrow here, shows every arrow as usual. */
  function focusArrows(id) {
    var near = 0;
    el.canvas.querySelectorAll(".edge, .edge-label").forEach(function (item) {
      var reveal = item.getAttribute("data-reveal");
      var mine = Boolean(id) && (reveal !== null
        ? reveal.split(" ").indexOf(id) >= 0
        : item.getAttribute("data-from") === id || item.getAttribute("data-to") === id);
      item.classList.toggle("is-near", mine);
      if (mine) near += 1;
    });
    el.canvas.classList.toggle("is-focusing", near > 0);
  }

  function place(element, box) {
    element.style.left = box.x + "px";
    element.style.top = box.y + "px";
    element.style.width = box.width + "px";
    element.style.height = box.height + "px";
  }

  function drawEdges(screen, layout) {
    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "edges");
    svg.setAttribute("width", layout.width);
    svg.setAttribute("height", layout.height);
    svg.setAttribute("aria-hidden", "true");
    svg.appendChild(arrowDefs());
    var labels = document.createDocumentFragment();

    var spanning = {};
    screen.groups.forEach(function (group) { if (group.spans === "all") spanning[group.id] = true; });
    var groupOf = {};
    screen.nodes.forEach(function (node) { groupOf[node.id] = node.group; });

    layout.edges.forEach(function (route) {
      var edge = screen.edges[route.index];
      if (!edge) return;
      /* A hidden arrow belongs to a spanning group: drawn with its label only while one of that
         group's boxes is hovered, focused or open, and listed in the card. */
      var points = route.hidden ? route.reveal : route.points;
      if (!points || points.length < 2) return;
      var path = document.createElementNS(SVG_NS, "path");
      path.setAttribute("class", "edge edge-" + edge.kind + (route.hidden ? " edge-reveal" : ""));
      if (route.hidden) {
        path.setAttribute("data-reveal", [edge.from, edge.to].filter(function (end) {
          return spanning[groupOf[end]];
        }).join(" "));
      }
      path.setAttribute("d", roundedPath(points, 8));
      path.setAttribute("marker-end", edge.kind === "flow" ? "url(#arrow)" : "url(#arrow-soft)");
      path.setAttribute("data-from", edge.from);
      path.setAttribute("data-to", edge.to);
      svg.appendChild(path);
      if (route.label && edge.label) {
        var label = make("div", "edge-label" + (route.hidden ? " edge-label-reveal" : ""));
        if (route.hidden) label.setAttribute("data-reveal", path.getAttribute("data-reveal"));
        label.setAttribute("data-from", edge.from);
        label.setAttribute("data-to", edge.to);
        place(label, route.label);
        if (route.label.align === "end") label.classList.add("edge-label-end");
        if (route.label.align === "start") label.classList.add("edge-label-start");
        if (route.label.lines === 2) label.classList.add("edge-label-wrap");
        label.appendChild(make("span", null, edge.label));
        labels.appendChild(label);
      }
    });
    var wrap = document.createDocumentFragment();
    wrap.appendChild(svg);
    wrap.appendChild(labels);
    return wrap;
  }

  function arrowDefs() {
    var defs = document.createElementNS(SVG_NS, "defs");
    [["arrow", "arrow-head"], ["arrow-soft", "arrow-head-soft"]].forEach(function (pair) {
      var marker = document.createElementNS(SVG_NS, "marker");
      marker.setAttribute("id", pair[0]);
      marker.setAttribute("viewBox", "0 0 10 10");
      marker.setAttribute("refX", "9");
      marker.setAttribute("refY", "5");
      marker.setAttribute("markerWidth", "7");
      marker.setAttribute("markerHeight", "7");
      marker.setAttribute("markerUnits", "userSpaceOnUse");
      marker.setAttribute("orient", "auto");
      var head = document.createElementNS(SVG_NS, "path");
      head.setAttribute("d", "M0 0 L10 5 L0 10 z");
      head.setAttribute("class", pair[1]);
      marker.appendChild(head);
      defs.appendChild(marker);
    });
    return defs;
  }

  function roundedPath(points, radius) {
    var d = "M" + points[0][0] + " " + points[0][1];
    for (var i = 1; i < points.length - 1; i++) {
      var prev = points[i - 1], cur = points[i], next = points[i + 1];
      var inLen = Math.hypot(cur[0] - prev[0], cur[1] - prev[1]);
      var outLen = Math.hypot(next[0] - cur[0], next[1] - cur[1]);
      var r = Math.min(radius, inLen / 2, outLen / 2);
      var ax = cur[0] - (cur[0] - prev[0]) / inLen * r;
      var ay = cur[1] - (cur[1] - prev[1]) / inLen * r;
      var bx = cur[0] + (next[0] - cur[0]) / outLen * r;
      var by = cur[1] + (next[1] - cur[1]) / outLen * r;
      d += " L" + ax + " " + ay + " Q" + cur[0] + " " + cur[1] + " " + bx + " " + by;
    }
    var last = points[points.length - 1];
    return d + " L" + last[0] + " " + last[1];
  }

  function drawNode(node, box, tone) {
    var card = make("div", "node tone-" + tone + (node.outside ? " node-outside" : ""));
    card.dataset.id = node.id;
    if (state.card === node.id) card.classList.add("is-open");
    place(card, box);

    var hit = make("button", "node-hit");
    hit.type = "button";
    hit.setAttribute("aria-controls", "card");
    hit.setAttribute("aria-expanded", String(state.card === node.id));
    var badge = make("span", "node-icon");
    badge.appendChild(icon(node.icon));
    hit.appendChild(badge);
    var text = make("span", "node-text");
    text.appendChild(make("span", "node-label", node.label));
    if (node.outside) text.appendChild(make("span", "node-folder node-where", "outside this repo"));
    else if (node.folder) text.appendChild(pathText(make("span", "node-folder"), node.folder));
    hit.appendChild(text);
    if (hasSubmap(node)) {
      var sub = make("span", "node-sub");
      sub.title = "Has its own map";
      sub.appendChild(icon("layers"));
      hit.appendChild(make("span", "visually-hidden", ", has its own map"));
      card.appendChild(sub);
    }
    hit.addEventListener("click", function () { openCard(node.id); });
    hit.addEventListener("focus", function () { focusArrows(node.id); });
    hit.addEventListener("blur", function () { focusArrows(state.card); });
    card.addEventListener("mouseenter", function () { focusArrows(node.id); });
    card.addEventListener("mouseleave", function () { focusArrows(state.card); });
    card.appendChild(hit);

    card.appendChild(make("p", "node-purpose", node.purpose));
    if (node.quote) card.appendChild(make("p", "node-quote", node.quote.text));

    var list = make("ul", "node-sources");
    node.sources.slice(0, MAX_BOX_SOURCES).forEach(function (path) {
      var li = make("li");
      li.appendChild(sourceLink(path));
      list.appendChild(li);
    });
    if (node.sources.length > MAX_BOX_SOURCES) {
      list.appendChild(make("li", "more", "+" + (node.sources.length - MAX_BOX_SOURCES) + " more"));
    }
    card.appendChild(list);
    return card;
  }

  function drawCrumbs() {
    var trail = [];
    for (var id = state.screen; id !== ROOT; id = screenOf[id]) trail.unshift(id);
    trail.unshift(ROOT);
    el.crumbs.textContent = "";
    el.crumbs.parentElement.hidden = trail.length === 1;
    trail.forEach(function (id, index) {
      var li = make("li");
      var name = id === ROOT ? DATA.map.repo.name : nodes[id].label;
      if (index === trail.length - 1) {
        var here = make("span", null, name);
        here.setAttribute("aria-current", "location");
        li.appendChild(here);
      } else {
        var a = make("a", null, name);
        a.href = hashFor({ screen: id, level: state.level, card: null });
        li.appendChild(a);
      }
      el.crumbs.appendChild(li);
    });
    el.title.textContent = state.screen === ROOT
      ? "Map of " + DATA.map.repo.name
      : "Map of " + nodes[state.screen].label;
  }

  /* --- Side card ----------------------------------------------------------- */

  function fillCard(node) {
    var screen = screenData(screenOf[node.id]);
    el.card.className = "card tone-" + groupTone(screen, node.group);
    el.cardIcon.textContent = "";
    el.cardIcon.appendChild(icon(node.icon));
    el.cardTitle.textContent = node.label;
    el.cardFolder.textContent = "";
    if (node.outside) el.cardFolder.textContent = "Outside this repo";
    else if (node.folder) pathText(el.cardFolder, node.folder);
    el.cardFolder.hidden = !node.outside && !node.folder;
    el.cardFolder.classList.toggle("is-where", Boolean(node.outside));
    el.cardPurpose.textContent = node.purpose;

    el.cardQuote.hidden = !node.quote;
    if (node.quote) {
      el.cardQuoteText.textContent = node.quote.text;
      el.cardQuoteLink.textContent = node.quote.source.split("#")[0];
      el.cardQuoteLink.href = linkFor(node.quote.source);
    }

    el.cardOpen.hidden = !hasSubmap(node);
    if (hasSubmap(node)) {
      el.cardOpen.href = hashFor({ screen: node.id, level: state.level, card: null });
    }

    fillConnections(node, screen);

    el.cardSources.textContent = "";
    node.sources.forEach(function (path) {
      var li = make("li");
      li.appendChild(sourceLink(path));
      el.cardSources.appendChild(li);
    });
  }

  /* Every arrow to and from `node`, a spanning group's included (drawn only on demand): arrows in
     first, then arrows out, each in map order. A name opens that box's card. */
  function fillConnections(node, screen) {
    var rows = [];
    screen.edges.forEach(function (edge) {
      if (edge.to === node.id && edge.from !== node.id) rows.push({ way: "From", other: edge.from, edge: edge });
    });
    screen.edges.forEach(function (edge) {
      if (edge.from === node.id) rows.push({ way: "To", other: edge.to, edge: edge });
    });
    el.cardConnectionsList.textContent = "";
    rows.forEach(function (row) {
      var li = make("li");
      li.appendChild(make("span", "card-arrow-way", row.way));
      var text = make("span", "card-arrow-text");
      var a = make("a", null, nodes[row.other].label);
      a.href = hashFor({ screen: state.screen, level: state.level, card: row.other });
      a.addEventListener("click", function (event) {
        event.preventDefault();
        openCard(row.other);
      });
      text.appendChild(a);
      text.appendChild(make("span", "card-arrow-label",
        row.edge.label + (row.edge.kind === "optional" ? " (only sometimes)" : "")));
      li.appendChild(text);
      el.cardConnectionsList.appendChild(li);
    });
    el.cardConnections.hidden = rows.length === 0;
  }

  function openCard(id) {
    go({ screen: state.screen, level: state.level, card: id }, false);
    el.cardTitle.focus({ preventScroll: true });
  }

  function closeCard() {
    if (!state.card) return;
    var id = state.card;
    go({ screen: state.screen, level: state.level, card: null }, false);
    var target = el.canvas.querySelector('[data-id="' + id + '"] .node-hit');
    if (target) target.focus();
  }

  /* The scales at which the map just fits the scroll area's width and the window below the
     scroll area's top: [byWidth, byHeight]. */
  function room() {
    var layout = currentLayout();
    var top = el.scroller.getBoundingClientRect().top + window.scrollY;
    return [el.scroller.clientWidth / layout.width,
      (window.innerHeight - top - FIT_MARGIN) / layout.height];
  }

  /* The auto view, on wide screens: shrink the map a little (never below MIN_FIT) so more of
     it fits the width left for it, beside the card when one is open. When that would also fit
     the whole map above the bottom of the window, shrink to that, so the screen needs no
     scrolling. When the map doesn't fit beside a full-width card, the card takes its
     narrowest column (fitMap). A map still too wide scrolls inside its own column (never under
     the card), faded at the edges it is cut at (markCut); revealBox then scrolls the selected
     box into view. */
  function fitScale() {
    var fits = room();
    var scale = Math.min(1, fits[0]);
    if (Math.min(fits[0], fits[1]) >= MIN_FIT) scale = Math.min(scale, fits[1]);
    return Math.max(MIN_FIT, scale);
  }

  /* The fit view: the whole map in the room, kept between MIN_READABLE and MAX_FIT; a map
     that needs less than MIN_READABLE scrolls instead. */
  function wholeScale() {
    var fits = room();
    return Math.min(MAX_FIT, Math.max(MIN_READABLE, Math.min(fits[0], fits[1])));
  }

  /* The scale for the current view mode. Auto keeps phones at full size. */
  function viewScale() {
    if (view.mode === "fit") return wholeScale();
    if (view.mode === "fixed") return view.scale;
    return NARROW.matches ? 1 : fitScale();
  }

  /* Sizes the map for the current view mode with CSS zoom, which scales boxes, arrows, labels
     and click targets together, and updates the zoom bar. Runs on every draw and resize. */
  function fitMap() {
    el.canvas.style.zoom = "";
    el.stage.classList.remove("has-narrow-card");
    var scale = viewScale();
    if (!NARROW.matches && state.card && scale * currentLayout().width > el.scroller.clientWidth + 1) {
      el.stage.classList.add("has-narrow-card");
      scale = viewScale();
    }
    if (scale !== 1) el.canvas.style.zoom = String(scale);
    showZoom(scale);
    markCut();
  }

  /* The zoom bar shows the scale in use; a step it can't go past is disabled. */
  function showZoom(scale) {
    var level = Math.round(scale * 100) + "%";
    if (el.zoomLevel.textContent !== level) el.zoomLevel.textContent = level;  /* live region: speak changes only */
    el.zoomOut.disabled = scale <= ZOOM_STEPS[0] + 0.001;
    el.zoomIn.disabled = scale >= ZOOM_STEPS[ZOOM_STEPS.length - 1] - 0.001;
    el.zoomFit.setAttribute("aria-pressed", String(view.mode === "fit"));
    el.zoomReset.disabled = view.mode === "auto";
  }

  /* The next zoom step above (way 1) or below (way -1) the scale in use. */
  function nextStep(way) {
    var scale = parseFloat(el.canvas.style.zoom) || 1;
    var steps = way > 0 ? ZOOM_STEPS : ZOOM_STEPS.slice().reverse();
    for (var i = 0; i < steps.length; i++) {
      if (way * (steps[i] - scale) > 0.001) return steps[i];
    }
    return steps[steps.length - 1];
  }

  /* Changes the view mode, keeping the visible part's horizontal middle in place. */
  function setView(next) {
    var s = el.scroller;
    var middle = s.scrollWidth > 0 ? (s.scrollLeft + s.clientWidth / 2) / s.scrollWidth : 0.5;
    view = next;
    fitMap();
    s.scrollLeft = Math.max(0, middle * s.scrollWidth - s.clientWidth / 2);
    markCut();
  }

  /* Marks the sides where the map runs past its scroll area, which map.css fades out. */
  function markCut() {
    var s = el.scroller;
    s.classList.toggle("is-cut-left", s.scrollLeft > 1);
    s.classList.toggle("is-cut-right", s.scrollLeft + s.clientWidth < s.scrollWidth - 1);
  }

  /* On phones the card is a bottom sheet: scroll the page so the selected box sits just
     above it, or with its top in view when the box is taller than the space left. The
     sheet's offsetHeight ignores its slide-in transform, so it is right mid-animation. */
  function revealBoxAboveSheet(id) {
    var box = el.canvas.querySelector('[data-id="' + id + '"]').getBoundingClientRect();
    var sheetTop = window.innerHeight - el.card.offsetHeight;
    var shift = box.bottom - (sheetTop - SHEET_GAP);
    if (box.top - shift < SHEET_GAP) shift = box.top - SHEET_GAP;
    window.scrollBy(0, shift);
  }

  function revealBox(id) {
    if (NARROW.matches) {
      revealBoxAboveSheet(id);
      return;
    }
    var screen = screenData(state.screen);
    var ids = [id];
    screen.edges.forEach(function (edge) {
      if (edge.from === id) ids.push(edge.to);
      if (edge.to === id) ids.push(edge.from);
    });
    var viewRect = el.scroller.getBoundingClientRect();
    var offset = el.scroller.scrollLeft - viewRect.left;
    var spans = ids.map(function (each) {
      var rect = el.canvas.querySelector('[data-id="' + each + '"]').getBoundingClientRect();
      return [rect.left + offset, rect.right + offset];
    });
    /* Scroll as little as needed to show them all, clear of the fades at cut edges; when
       they don't all fit, the open box alone. */
    var width = el.scroller.clientWidth;
    var clear = CUT_FADE + SHEET_GAP;
    var left = Math.min.apply(null, spans.map(function (s) { return s[0]; }));
    var right = Math.max.apply(null, spans.map(function (s) { return s[1]; }));
    if (right - left > width - 2 * clear) {
      left = spans[0][0];
      right = spans[0][1];
    }
    var scroll = Math.min(Math.max(el.scroller.scrollLeft, right + clear - width), left - clear);
    el.scroller.scrollLeft = Math.max(0, scroll);
  }

  /* --- State ------------------------------------------------------------- */

  function apply(next) {
    var screenChanged = next.screen !== state.screen;
    state = next;
    el.depth.querySelector('input[value="' + state.level + '"]').checked = true;
    drawCrumbs();
    drawMap();
    el.stage.classList.toggle("has-card", Boolean(state.card));
    el.card.hidden = !state.card;
    if (state.card) fillCard(nodes[state.card]);
    fitMap();
    if (state.card) {
      revealBox(state.card);
      markCut();
    }
    if (screenChanged) el.canvas.focus({ preventScroll: true });
  }

  el.depth.addEventListener("change", function (event) {
    go({ screen: state.screen, level: event.target.value, card: state.card }, false);
  });
  el.cardClose.addEventListener("click", closeCard);
  el.zoomIn.addEventListener("click", function () { setView({ mode: "fixed", scale: nextStep(1) }); });
  el.zoomOut.addEventListener("click", function () { setView({ mode: "fixed", scale: nextStep(-1) }); });
  el.zoomFit.addEventListener("click", function () { setView({ mode: "fit", scale: 1 }); });
  el.zoomReset.addEventListener("click", function () { setView({ mode: "auto", scale: 1 }); });
  el.cardOpen.addEventListener("click", function (event) {
    event.preventDefault();
    go({ screen: state.card, level: state.level, card: null }, true);
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && state.card) {
      event.preventDefault();
      closeCard();
    }
  });
  window.addEventListener("hashchange", function () { apply(parseHash()); });
  NARROW.addEventListener("change", function () { drawMap(); fitMap(); });
  window.addEventListener("resize", fitMap);
  el.scroller.addEventListener("scroll", markCut, { passive: true });

  apply(parseHash());
})();
