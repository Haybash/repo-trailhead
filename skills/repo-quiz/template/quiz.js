/* repo-quiz page: level pick, a random set of questions with shuffled options, the answer
   with its box highlighted on the map picture, and an end summary of the misses.
   No libraries. Nothing is kept: the session lives in memory, so a reload starts over (Q9).
   All repo text is set with textContent, never parsed as HTML. */
(function () {
  "use strict";

  /* Colour switch, as on the atlas page (map.js): the same saved key, so both pages agree. */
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

  var DATA = JSON.parse(document.getElementById("quiz-data").textContent);
  /* Pages (GitHub or GitLab, any domain) serves only docs/, so a page served from a web
     address links files outside it to the forge; opened as a file or from this machine's own
     server (localhost, *.localhost, 127.x.x.x, 0.0.0.0, [::1]), in a clone, it keeps relative
     paths (D24, D25). A LAN address counts as a web address. */
  var ON_PAGES = location.protocol !== "file:" &&
    !/^(localhost|.+\.localhost|127(\.\d{1,3}){3}|0\.0\.0\.0|\[::1\])$/.test(location.hostname);
  var NARROW = window.matchMedia("(max-width: 640px)");
  var ZOOM_PAD = 0.45;   /* at narrow widths, show this much of a box's width on each side of it */
  var ZOOM_PAD_Y = 0.6;  /* and this much of its height above and below it */
  var MARK_GAP = 5;      /* px between a box and its highlight ring, in picture units */
  var TICK = '<svg class="option-mark" aria-hidden="true" viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';
  var CROSS = '<svg class="option-mark" aria-hidden="true" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  var BLANK = '<svg class="option-mark" aria-hidden="true" viewBox="0 0 24 24"></svg>';

  var $ = function (id) { return document.getElementById(id); };
  var session = null;

  $("atlas-link").href = ON_PAGES ? DATA.atlas : DATA.atlas.split("?")[0];
  $("map-light").src = DATA.images.light;
  $("map-dark").src = DATA.images.dark;

  function shuffled(list) {
    var copy = list.slice();
    for (var i = copy.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1));
      var swap = copy[i]; copy[i] = copy[j]; copy[j] = swap;
    }
    return copy;
  }

  function show(id) {
    ["start", "ask", "summary"].forEach(function (panel) { $(panel).hidden = panel !== id; });
  }

  function start(level) {
    var pool = DATA.questions.filter(function (q) { return q.level === level; });
    var picked = shuffled(pool).slice(0, DATA.session);
    session = {
      level: level,
      items: picked.map(function (q) {
        return { q: q, order: shuffled(q.options.map(function (_, i) { return i; })), pick: null };
      }),
      index: 0
    };
    showQuestion();
  }

  function score() {
    return session.items.filter(function (item) { return item.pick === item.q.answer; }).length;
  }

  function showQuestion() {
    var item = session.items[session.index];
    var total = session.items.length;
    show("ask");
    $("ask-count").textContent = "Question " + (session.index + 1) + " of " + total;
    $("ask-score").textContent = session.index ? score() + " right so far" : "";
    $("ask-prompt").textContent = item.q.prompt;
    var list = $("ask-options");
    list.textContent = "";
    item.order.forEach(function (original) {
      var li = document.createElement("li");
      var button = document.createElement("button");
      button.type = "button";
      button.className = "option" + (item.q.path_options ? " is-path" : "");
      button.dataset.option = String(original);
      button.innerHTML = BLANK;
      var text = document.createElement("span");
      text.textContent = item.q.options[original];
      button.appendChild(text);
      button.addEventListener("click", function () { answer(original); });
      li.appendChild(button);
      list.appendChild(li);
    });
    $("answer").hidden = true;
    $("ask-prompt").focus();
  }

  function answer(original) {
    var item = session.items[session.index];
    if (item.pick !== null) return;  /* only the first pick counts (Q8) */
    item.pick = original;
    var right = original === item.q.answer;
    Array.prototype.forEach.call($("ask-options").querySelectorAll(".option"), function (button) {
      var option = Number(button.dataset.option);
      button.disabled = true;
      if (option === item.q.answer) {
        button.classList.add("is-right");
        button.firstChild.outerHTML = TICK;
      } else if (option === original) {
        button.classList.add("is-wrong");
        button.firstChild.outerHTML = CROSS;
      } else {
        button.classList.add("is-other");
      }
    });
    var verdict = $("answer-verdict");
    verdict.className = "verdict " + (right ? "is-right" : "is-wrong");
    verdict.textContent = right ? "Right." : "Not quite. The answer is " + item.q.options[item.q.answer] + ".";
    $("answer-explain").textContent = item.q.explain;
    $("answer-caption").textContent = item.q.inside
      ? "The " + item.q.box + " box sits inside " + item.q.inside + ", highlighted on the map."
      : "The " + item.q.box + " box, highlighted on the map.";
    fillSources($("answer-sources"), item.q.sources);
    var last = session.index === session.items.length - 1;
    $("answer-next").textContent = last ? "See your score" : "Next question";
    $("answer").hidden = false;
    placeMap();
  }

  function fillSources(list, sources) {
    list.textContent = "";
    sources.forEach(function (source) {
      var li = document.createElement("li");
      var link = document.createElement("a");
      link.href = (ON_PAGES && source.pages) || source.url;
      link.textContent = source.path;
      li.appendChild(link);
      list.appendChild(li);
    });
  }

  /* Fit the picture to the frame. Wide: the whole map, box ringed. Narrow: zoom to the box and
     a little of its neighbours, so its label stays readable. */
  function placeMap() {
    if ($("answer").hidden) return;
    var item = session.items[session.index];
    var box = DATA.boxes[item.q.highlight];
    var frame = $("answer-frame");
    var inner = $("answer-inner");
    var room = frame.clientWidth;
    var region = { x: 0, y: 0, width: DATA.width, height: DATA.height };
    if (NARROW.matches) {
      var padX = box.width * ZOOM_PAD;
      var padY = box.height * ZOOM_PAD_Y;
      region.x = Math.max(0, box.x - padX);
      region.y = Math.max(0, box.y - padY);
      region.width = Math.min(DATA.width, box.x + box.width + padX) - region.x;
      region.height = Math.min(DATA.height, box.y + box.height + padY) - region.y;
    }
    var scale = Math.min(1, room / region.width);
    inner.style.width = DATA.width + "px";
    inner.style.transform = "translate(" + (-region.x * scale) + "px," + (-region.y * scale) + "px) scale(" + scale + ")";
    frame.style.height = Math.ceil(region.height * scale) + "px";
    var mark = $("answer-mark");
    mark.style.left = (box.x - MARK_GAP) + "px";
    mark.style.top = (box.y - MARK_GAP) + "px";
    mark.style.width = (box.width + 2 * MARK_GAP) + "px";
    mark.style.height = (box.height + 2 * MARK_GAP) + "px";
  }

  function next() {
    if (session.index < session.items.length - 1) {
      session.index += 1;
      showQuestion();
    } else {
      showSummary();
    }
  }

  function showSummary() {
    var total = session.items.length;
    var right = score();
    show("summary");
    $("summary-title").textContent = "You got " + right + " of " + total + " right";
    var misses = session.items.filter(function (item) { return item.pick !== item.q.answer; });
    $("summary-note").textContent = misses.length
      ? "Here are the ones you missed, with where to read more."
      : "No misses. Try another set, or a harder level.";
    var list = $("summary-misses");
    list.textContent = "";
    misses.forEach(function (item) {
      var li = document.createElement("li");
      var prompt = document.createElement("p");
      prompt.className = "miss-prompt";
      prompt.textContent = item.q.prompt;
      var answerText = document.createElement("p");
      answerText.className = "miss-answer";
      answerText.textContent = "Answer: " + item.q.options[item.q.answer] + ". " + item.q.explain;
      var sources = document.createElement("ul");
      fillSources(sources, item.q.sources);
      li.appendChild(prompt);
      li.appendChild(answerText);
      li.appendChild(sources);
      list.appendChild(li);
    });
    $("summary-title").focus();
  }

  $("start-form").addEventListener("submit", function (event) {
    event.preventDefault();
    var chosen = document.querySelector('input[name="level"]:checked');
    start(chosen ? chosen.value : "newcomer");
  });
  $("answer-next").addEventListener("click", next);
  $("summary-again").addEventListener("click", function () { start(session.level); });
  $("summary-levels").addEventListener("click", function () { show("start"); });
  window.addEventListener("resize", placeMap);
})();
