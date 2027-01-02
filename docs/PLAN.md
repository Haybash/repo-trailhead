# repo-trailhead: MVP build plan

**Purpose:** build the first repo-trailhead tool, a skill that reads a repository and produces a one-screen visual map of how its parts fit together, with deeper levels a reader opens on demand.

**TL;DR:** Scripts collect plain facts about the repo. The agent running the skill groups those facts into a small map file, where every box cites the files behind it. Checks then verify the map file. A layout step places the boxes and routes the arrows (D18, with ELK.js as its fallback), and a renderer pours everything into a pre-designed HTML template. The result is one self-contained page with no ELK code inside it. The first real test is a private repo of the owner's.

| Field | Value |
|---|---|
| Status | Approved for build, 2026-12-15 |
| Owner | Aneez Bashorun |
| Builders | Claude Code or GitHub Copilot agent mode |
| Hub task | TASK-15 in project `repo-trailhead` (reference it in commits) |
| First test repo | a private repo of the owner's |

How to use this plan: work through the milestones in order. Each one lists what to build, where it goes and how to tell it is done. Don't start a milestone until the previous one's "Done when" checks pass. Anything this plan leaves open is listed under [Open questions](#open-questions). Ask about those rather than guessing.

## Problem

AI tools now produce documentation in bulk. A newcomer to a repo then faces many markdown files that link to each other with no overview. They have to read several of them before they understand how the parts connect. The goal is to replace that first hour of reading with one calm visual map. The map should still lead into the real docs for anyone who wants depth.

## Who it is for

The reader is someone new to the repo who wants its shape before its details. They may or may not know how to program. Reviewers aren't a target audience for the MVP. This choice drives naming: boxes are named by purpose, like "Weekly dashboard", not by folder, like `scripts/`. The folder appears as small text under the label.

## Goals and non-goals

Goals for the MVP:

- One skill, `repo-atlas`, that any agent able to run shell commands can use. That includes Claude Code and GitHub Copilot.
- A single self-contained HTML page per repo that works offline and has three depth levels.
- A map grounded in facts, where every box points to real files and a check rejects any box that doesn't.
- The same polished look on every run, whatever the repo.
- A repo structure ready for more tools, starting with the quiz.

Not in the MVP:

- Keeping the map in sync with the code. The MVP produces a snapshot that records the commit it was made from. `trailhead check` and `render` warn, naming the boxes whose files changed since that commit; only a skill rerun updates the map.
- Confluence and PDF exports.
- Layout types other than "layered".
- Readers dragging boxes and the map re-arranging itself live.
- Any tool other than the map. Those go on the roadmap only.

## Decisions already made

These were settled in the design discussion on 2026-12-15. Don't reopen them without new information.

| # | Decision | Why |
|---|---|---|
| D1 | The project lives in its own repo, `repo-trailhead`, not in the lenses repo. | Lenses change how the agent answers. This produces files. |
| D2 | Work happens in three stages: scripts collect facts, the agent groups them into a map file, then scripts draw it. | The hard part is choosing the boxes. A pretty map built on weak grouping is just more noise. |
| D3 | Each screen has at most 9 boxes. Small repos use fewer, and the map is never padded. Large repos nest: a box can open its own sub-map with its own limit of 9. | Complexity goes into depth, not width, so the first screen stays calm. |
| D4 | The template fixes the look: colours, type, icon style, card shape, side panel and depth switch. The layout is computed per repo. | Think of a slide theme: every deck looks alike, but every slide differs. |
| D5 | The layout runs at generation time (`layout.mjs`, D18), and only the computed positions go into the page. | No layout library in the page: ELK's browser bundle, the first plan, is 1.6 MB, while the target for the page itself is well under 0.1 MB. |
| D6 | The generator saves two layouts, wide and narrow, and the page picks one by screen width. | A single fixed layout would be cramped on phones. |
| D7 | The look comes from the impeccable skill, used once to design the template, plus Lucide icons. | The look stays consistent, and the skill works without impeccable installed. Impeccable doesn't place boxes, which is why D5 exists. |
| D8 | Side-card text is quoted from the repo's existing docs, with a link. A one-line written summary is used only when no doc covers the box. | Writing fresh text brings back the overload the tool exists to remove. |
| D9 | Sub-maps live in the same HTML page, not in separate pages. | Links between levels can't break. |
| D10 | The map shows structure, never values. There are no account numbers, balances, tokens or personal details, even when the repo holds them. | The page may be shared more widely than the repo. |
| D11 | The real logic lives in plain scripts, and the SKILL.md only tells the agent which scripts to run and how to judge the grouping. | Copilot and Claude can then use the same skill. |
| D12 | The repo adopts only the core of AI Guidance Toolkit 2.8.0 for now. | Essentials first. More rules can come later. |
| D13 | Building starts directly from this plan, with no PRD. Bugs are fixed as they turn up during real use. | Speed to a working MVP. |
| D14 | The skill is the single entry point. Saying "map this repo" makes the agent run the whole process, from scan to finished page. A small `trailhead` command runs the scripted steps (`scan`, `check`, `render`) without AI, and the skill calls that same command for those steps. Grouping is the only step that needs AI. | A person can edit `map.json` by hand and rebuild the page without an AI session. Later automated checks, such as the staleness check, can use it. There is one code path, not two. |
| D15 | The skill is named `repo-atlas`, and its page goes into the mapped repo's `docs/repo-atlas/`. The repo keeps its name, `repo-trailhead`, and so do the `trailhead` command and the `.trailhead/` working folder. | Decided by the owner during M6 (2026-12-15): the skill's name says what it makes, a map of the repo. Renaming the repo, the command or the working folder would gain nothing. |
| D16 | On wide screens each group is one row of boxes, and the groups stack top to bottom (D18 says how the rows are placed and the arrows routed). The top screen's Overview must fit a 1280 x 800 screen without scrolling, and `tools/screenshots.py` checks that. | Decided during M6 (2026-12-15). The private repo's map's longest chain of arrows has 6 steps: top to bottom it was 1042 px tall, and left to right 2304 px wide. ELK can't give groups their own direction while it routes arrows between them, so those arrows are routed from ports under and over the boxes. |
| D17 | A box can stand for something outside the repo (`"outside": true`): a data source, a host or a platform the repo's parts depend on or deliver to. It is drawn dashed and marked "outside this repo", and its sources are the repo docs that describe it. Outside boxes don't count toward D3's 9; a screen holds at most 3 of them. | Decided by the owner during M6 (2026-12-15). The private repo's map left out its data source and its destinations (a site host and a video platform), so the main path had no start or end. |
| D18 | On wide screens `layout.mjs` orders, places and routes the rows itself. Rows sit in tiers that follow the arrows; boxes in each row, and rows in each tier, take the order with the fewest crossings; boxes slide sideways so most arrows run straight down. An arrow leaves the bottom of its box and enters the top of the other, with at most 2 bends; arrows between neighbours in a row run straight across at mid-height; horizontal pieces run on tracks 14 px apart in the gap between tiers. The order is searched, not guessed: layerings, row orders and tier orders are ranked by a quick cost and the best are drawn at every level and both widths and scored by the line checks together (a fixed budget of candidates, so one map.json always gives one layout); an arrow that points up counts against a candidate like a crossing, and among candidates that tie on the line checks the one with fewer band crossings wins, then the one with fewer bends, then the balanced one: the drawing is no wider than its widest row, and each row is centred unless that bends an arrow more (round 8, 2026-12-16: the round-7 private repo's map put two rows under its right half, sticking out past the widest row). Balance is measured and reported, never fatal. Arrows are routed by three rules in order (round 9, 2026-12-16, after the owner found the private repo's map's revealed arrows running through boxes): never through or within 8 px of a box an arrow doesn't connect to (a line rule, limit 0); the line rules; and around bands an arrow doesn't feed, through a gap between boxes when going around would break one of the first two (scored and reported, never fatal). Every hover view (a box's arrows as the page shows them while it is hovered or open) is checked like a view. A spanning group's arrows, drawn only on demand, get their routes after the layout, by the same rules; on a phone, when its lanes are too few for them, the boxes narrow by up to three lanes. In a row, flow runs left to right: a box with only arrows out starts its row, one with only arrows in ends it, and arrows inside the row point right whenever some order allows it and the line rules can still be met (owner, 2026-12-17, TASK-20: this repo's own map has a loop through two rows, and with both rows pointing right one arrow crossed three others, so its wide views fell back to the column; the search now tries rows that point left, each such arrow counted like an up arrow, before the fallback). When the best still breaks a line rule, or a row is too wide for the page, the wide views use the phone column drawn at wide box width, or the phone layout itself, whichever breaks fewer, if that beats the rows; since the phone views are checked anyway, the fallback never breaks a rule they keep. ELK is no longer used. Phones keep one column, ordered within tiers to cut crossings, with lanes 14 px apart; bands side by side in one tier come in the order of their arrows. | Decided during M6 (2026-12-16), after the owner found the private repo's map's lines disorganised: needless bends, uneven gaps, arrows leaving boxes at random points, detours round bands. The cause was ELK routing groups packed as fixed blocks. ELK's documented options can't keep each group as one row while it lays out the whole graph; tried with elkjs 0.12.2: partitioning (`elk.partitioning`) spreads a connected group over several layers, `crossingMinimization.inLayerPredOf` doesn't keep two boxes in one layer, and with `hierarchyHandling: INCLUDE_CHILDREN` a group's own direction is ignored. On the private repo's top screen, wide, with all 11 arrows drawn, this took crossings from 5 to 1, arrows over 2 bends from 6 to 0 and spacing problems from 13 to 0. The search and the column fallback were decided by the owner in round 6 (2026-12-16): the skill's own map of the private repo got a row order with its data source at the end of its row, and the ELK fallback scored 25 line-check failures on the busy fixture, so it was no fallback. |
| D19 | A group whose boxes apply to most of the repo (rules, guides, tests) is marked `"spans": "all"` in `map.json` (format version 3). Its band sits on top, marked "Applies to everything below", and no level draws its arrows (D22); each box's card lists every arrow to and from it. While a box is hovered, focused or open in the card, its own arrows stay at full strength and the others fade. | Decided by the owner during M6 (2026-12-16): on the private repo's top screen, the rules' and tests' arrows crossed the main path without saying much. Without them its wide Overview draws 7 arrows instead of 11, with no crossings and no bends. |
| D20 | The line rules (docs/DESIGN.md, "Line rules") hold on every screen of every map: the top screen and each sub-map, wide and narrow, at every level. `trailhead render` measures each one against the limits in `line_checks.py` and draws nothing while one fails; the agent may then change only `map.json`'s content, once, before trying the fallback layout and finally drawing with a warning. The limits are the same for every repo and every view, the top Overview included: crossings may be one per 4 arrows a view draws, every other measure is 0 (owner, 2026-12-16, round 6), each with its reason beside it, and a layout change must pass every fixture shape. Phones get lanes on both sides of the column, boxes ordered along their chains of arrows, and tight gaps where no arrow runs; on wide screens a corridor may pass through a band between two boxes when that leaves fewer arrows with more than 2 bends. | Decided by the owner during M6 (2026-12-16). The top Overview passed its checks, but only it was measured, and only in development: the private repo's map's phone Details had 2 labels nearer another arrow, and its 1280 Details ran an arrow's lane over another arrow's label. A check that runs only on the developer's fixtures doesn't protect another repo's map. |
| D21 | `map.json`, `map.html` and `map.svg` are outputs. Nobody edits them by hand, neither people nor build sessions. When a map is wrong or missing something, fix the cause and regenerate: a skill or tool problem is fixed in this repo (SKILL.md, the scanner, the checks, the template); a fact the mapped repo's docs don't state is reported to its owner with a suggested doc change, never patched into the map. `trailhead render` and `trailhead upgrade` re-draw or upgrade a map without changing its content (render stamps the date and, from format version 5, `repo.drawn_by`, the repo-trailhead commit that drew it, also shown in the footer); a content change comes only from a skill run. Every map.json carries a "don't edit, rerun the skill" `note` (format version 4) and the page footer says the same. This replaces D14's reason that a person can edit `map.json` by hand. | Decided by the owner during M6 (2026-12-16): the round-3 and round-4 private repo's maps had a hand edit (an outside box added), so they showed what a person wrote, not what the skill produces. Only a map the skill makes on its own shows whether the skill works. |
| D22 | A spanning group's arrows are drawn at no level: Overview, Details and Sources leave them out. They appear, with their labels, while one of the group's boxes is hovered, focused or open in the card, and each box's card lists them. The line checks measure only the arrows a view draws. | Decided by the owner during M6 (2026-12-16, round 6). The skill's own map of the private repo drew the rules' and tests' arrows at Details, where they crossed the main path (5 crossings on the top screen) though they say little more than "applies to everything". |
| D23 | Every file link in the page is a path from the page's own folder to the file (`../../CLAUDE.md` from `docs/repo-atlas/`), even when the repo is on GitHub. `trailhead render` works the links out from the folder it writes to, checks that each one reaches its file inside the repo from there, and writes nothing if one doesn't; it notes when that folder is outside the repo. A page is rendered where it will live, never rendered elsewhere and copied. This replaces M4's GitHub blob links. | Decided by the owner during M6 (2026-12-16, round 8). The round-7 private repo's page was rendered in a scratch folder and copied into the repo, so all 39 links read `../<repo>/CLAUDE.md`. Paths work in a clone, offline and at whatever commit is checked out; blob links pinned the page to GitHub. |
| D24 | On GitHub Pages, a file link outside `docs/` goes to the file on GitHub at the map's commit (`/blob/` for a file, `/tree/` for a folder). The page holds both links; its script picks the GitHub one only when served from `*.github.io`. Everywhere else D23's paths stay. Applies to the atlas and the quiz. A repo not on GitHub, or a map with no commit, keeps paths only. With JavaScript off, the outline's links stay paths. A repo served from Pages needs an empty `docs/.nojekyll`, so Pages serves `docs/` as it is: by default it runs Jekyll, which turns `.md` files into `.html` (breaking links to them) and skips names starting with `_` or `.`. The map's commit must be pushed to GitHub before the page goes live, or its GitHub links are 404s. A custom Pages domain doesn't match `*.github.io`, so it keeps paths, and links outside `docs/` break there. | Decided by the owner before QM6 (2026-12-17). Pages serves only `docs/`, so paths to other files break there. Serving the whole repo was rejected: it publishes every file as a site. GitHub links everywhere was rejected: they fail offline and for private repos. |
| D25 | Pages works on GitHub and GitLab, gitlab.com or self-hosted. The scanner records the origin's forge (`facts.json` version 2, `repo.forge`); a self-hosted GitLab is named with `trailhead scan --gitlab-host`. GitLab file links use `/-/blob/` and `/-/tree/`. The page uses the forge links for files outside `docs/` whenever it is served from a web address, not only from `*.github.io`, so custom and self-hosted Pages domains work; opened as a file or from this machine's own server (`localhost`, `*.localhost`, `127.x.x.x`, `0.0.0.0`, `[::1]`), it keeps D23's paths; a LAN address counts as a web address. `trailhead pages` writes only Pages setup files, after showing a diff and getting a yes (asked in a terminal, or `--yes`; `--check` writes nothing): on GitHub `docs/.nojekyll`; on GitLab `.gitlab/trailhead-pages.yml` plus one `include:` line in `.gitlab-ci.yml`; on both an optional `docs/index.html` redirect. It prints the map's likely Pages address (GitHub `<owner>.github.io/<repo>`, gitlab.com `<group>.gitlab.io/<path>`, unknown for self-hosted), and the skill offers to point the README picture's link at it, after a yes. It never parses or rewrites the repo's CI YAML, never changes repo settings, and stops on a clash (an existing `pages` job or Pages workflow, a Jekyll site in `docs/`, tracked `public/`, a map outside `docs/`, a symlink leading out of the repo). The skill offers the step and writes only after the user's yes. This extends D24. | Decided by the owner (2026-12-18, TASK-21). GitLab Pages had no forge links, so links outside `docs/` broke there. A separate CI file with one `include:` line keeps the change small and easy to remove; the standard library has no YAML parser, so editing the user's CI file in place isn't safe. GitHub Pages is turned on in settings, not by a file, so that step stays with the owner. |
| D26 | `trailhead readme` writes links to the map and the quiz at the top of a mapped repo's README: two bold lines ("See how this repo's parts fit together: open the repo map", "Test what you know about this repo: take the quiz") above the map picture, between `<!-- trailhead:start -->` and `<!-- trailhead:end -->` markers. The quiz line appears only when `docs/repo-quiz/quiz.html` exists. The links go to the Pages site when one is named with `--site` or already used by the README's map link, else they are paths; the picture is always a path. Like `trailhead pages`, it shows a diff and writes only after a yes, and it changes nothing outside the markers (or the one map picture line it replaces). The skills offer it last, after the quiz and Pages. | Decided by the owner (2026-12-18, TASK-25). Bold lines, not headings: it is the owner's README. Markers let a later run add the quiz line or a Pages address without guessing. A script, not agent edits, so placement and links are the same every time (D11). |
| D27 | repo-trailhead has a version, in the `VERSION` file (matched by `.claude-plugin/plugin.json`), with the changes a mapped repo would notice in `CHANGELOG.md`. `trailhead render` stamps `repo.drawn_by` as `v<version> (<commit>)`; a stamp with a commit alone is from version 0.1.0. This is no format change: `drawn_by` stays an optional string, and both forms are valid. `trailhead refresh` brings a map and its quiz up to the current version in one command (scan, upgrade if older, render, quiz re-draw) without changing their content (D21), prints the changelog lines since the version that drew the map, and ends with a verdict: up to date, or what needs a skill run (boxes whose files changed, top-level parts no box covers, a quiz built from another map) or `trailhead readme`. A re-draw notes top-level parts no box covers instead of failing on them; `check` still fails. The repo-atlas skill's update mode runs `refresh` first and rewrites only what the verdict names. | Decided by the owner (2026-12-18, TASK-25). A commit hash alone doesn't say whether a map is old or what it lacks. Upgrading is mostly scripted, so it needs a command, not a new skill; the agent is needed only where the repo itself changed. |
| D28 | The repo-atlas skill offers, as its last step (after the README links in D26), to add a rule to the mapped repo's own agent instructions: update the map after a folder change, or say in the handoff that it is still to do. It shows the file, the place and the text, and writes only after a yes. It is a skill step, not a command, because where the rule belongs differs per repo and takes judgment. | Decided by the owner (2027-01-02). The rule belongs to the tool that makes the map: a repo can use AI Guidance Toolkit without a map, so the toolkit's rules don't carry it. |

## How it works

```
target repo ──► 1. scan.py ──► facts.json          (scripts: certain, no judgment)
                                  │
                                  ▼
                 2. agent follows SKILL.md ──► map.json   (judgment: grouping, labels, edges)
                                  │
                                  ▼
                 3. check_map.py ──► pass / list of problems  (loop back to step 2 until it passes)
                                  │
                                  ▼
                 4. layout.mjs ──► layout.json  (wide + narrow positions, every level)
                                  │
                                  ▼
                 5. render.py + template ──► map.html (+ map.svg of level 1)
```

The output goes into the target repo under `docs/repo-atlas/`. That folder holds `map.html` and `map.json`, which the quiz will reuse later, plus an optional `map.svg` that a README can embed. The files `facts.json` and `layout.json` are intermediate and go in `.trailhead/`, which should be git-ignored in the target repo.

### The three depth levels

| Level | Name on the switch | What the reader sees |
|---|---|---|
| 1 | Overview | The map: boxes with icon and label, group bands and labelled arrows. This view is always visible. |
| 2 | Details | Clicking a box opens a side card with a one-line purpose, a short quote from the owning doc and a link to the doc. A box with a sub-map shows "Open map". |
| 3 | Sources | The card lists the real files and docs behind the box as links. |

A switch at the top (Overview / Details / Sources) sets how much every box shows at once. Clicking a single box always opens its card. A breadcrumb shows where the reader is in the sub-maps, for example "Repo › Video kit". The URL hash keeps the state, so a link like `map.html#video-kit/details` opens that view directly.

## Repo structure

This is the layout as planned. The [repository index](REPO_INDEX.md) lists today's folders. The roadmap is [docs/ROADMAP.md](ROADMAP.md).

```
repo-trailhead/
├── AGENTS.md                  development rules for agents (core of AI Guidance Toolkit), shared by Claude and Copilot
├── CLAUDE.md                  one line: @AGENTS.md
├── README.md                  what this is, install, use, roadmap link
├── ROADMAP.md                 future tools, listed only
├── ai-guidance.lock.json      toolkit adoption record
├── install.sh                 links skills into ~/.claude/skills and ~/.copilot/skills (pattern: lenses/copilot.sh)
├── trailhead                  command for the scripted steps: trailhead scan | check | render <repo> (Python, stdlib only)
├── package.json               Node dependency: lucide-static, pinned with package-lock.json
├── .claude-plugin/            plugin.json + marketplace.json (pattern: lenses)
├── shared/                    used by every tool, present and future
│   ├── scan/scan.py           facts collector → facts.json
│   └── schema/
│       ├── facts.schema.md    the facts.json format
│       └── map.schema.md      the map.json format (the quiz reads this too)
├── skills/
│   └── repo-atlas/
│       ├── SKILL.md           agent instructions: run, group, check, render
│       ├── scripts/
│       │   ├── check_map.py   validates map.json against facts.json
│       │   ├── layout.mjs     searched rows layout (column fallback) → layout.json
│       │   ├── line_checks.py measures every screen's arrows against the line limits (D20)
│       │   ├── line_checks.mjs the same measures, for the layout's search
│       │   └── render.py      map.json + layout.json + template → map.html, map.svg
│       └── template/
│           ├── map.html       page shell with placeholders
│           ├── map.css        the designed look
│           └── map.js         depth switch, zoom bar, cards, breadcrumb, hash routing (no libraries)
├── docs/
│   ├── PLAN.md                this file
│   ├── reference/             ai-workflow-map.pdf, the visual direction for M3 (git-ignored, local only)
│   ├── PRODUCT.md             impeccable context: audience, tone, anti-references
│   └── DESIGN.md              impeccable context: colours, type, components (written in M3)
├── tools/
│   ├── browser_checks.py      developer script: browser checks of fixture map pages (Playwright, installed outside the repo)
│   ├── screenshots.py         developer script: browser screenshots of a map page (Playwright, installed outside the repo)
│   ├── layout_metrics.py      developer script: prints a layout.json's line measures and problems
│   └── fixture_maps.py        developer script: renders, measures and screenshots every fixture map
└── tests/
    ├── fixtures/              2–3 tiny sample repos: code-only, docs-only, mixed; shapes/: made-up maps of other shapes
    └── test_*.py              stdlib unittest
```

The quiz will sit in `skills/repo-quiz/` and reuse `shared/scan/` and `map.json`; its plan is [QUIZ-PLAN.md](QUIZ-PLAN.md).

Language split: Python 3 with only the standard library for the scanner, checks, renderer and tests, matching the private test repo. A small Node script does the layout, a choice made when ELK, a JavaScript library, was its engine; it now uses no package. The skill needs Python 3.10+ and Node 18+ on the machine running it. Checked by reading the code (2026-12-15): it uses nothing newer than Python 3.10 or Node 18, and `install.sh` checks both. Only Python 3.11 and Node 26 have been run.

## Milestones

### M0: Repo setup and AI Guidance Toolkit core

Do this first, before any feature code.

1. Run the AI Guidance Toolkit bootstrap from the release tag `v2.8.0` of `~/Documents/repos/AI Guidance Toolkit` (never from a branch), in apply mode. Limit its scope to the dispositions below.
2. Deliver the rules through one root `AGENTS.md` holding the core layer, plus a `CLAUDE.md` adapter containing only `@AGENTS.md`. Copilot reads `AGENTS.md` directly. The repo is small and mostly Python, so put compact Python and test essentials in `AGENTS.md` instead of separate file-scoped rule files. The bootstrap allows this for small Python projects.
3. Record tracked adoption: `ai-guidance.lock.json` at the root and a short ledger section, following the toolkit's `versioning.md`. The private test repo is a working example.
4. Add an orientation block to `AGENTS.md` of a few lines naming `shared/`, `skills/`, `tests/` and the test command.
5. Extend the existing `.gitignore`, which already ignores `docs/reference/`, with `node_modules/`, `.trailhead/` and `__pycache__/`. Add a short `README.md` covering what it is, how to install it and how to use it, and a `ROADMAP.md` copied from [Roadmap](#roadmap) below.

Rule dispositions for the bootstrap:

| Rules | Disposition | Where |
|---|---|---|
| R01, R02, R10, R11, R12, R17, R18 | Retain, core | `AGENTS.md` |
| R03, R04, R08, R09, R13, R14 | One-line reminders, core | `AGENTS.md` |
| R05, R06, R07, R19 | Adapt as a compact Python section | `AGENTS.md` |
| R15, R16 | Adapt as a short note on docs and agent files | `AGENTS.md` |
| R20 (browser end-to-end) | Needs decision, deferred | The output is a browser page, so this applies eventually. For the MVP, Python tests check the generated HTML's structure, and M3 and M4 add browser screenshots with the developer script `tools/screenshots.py`. The developer script `tools/browser_checks.py` is the first step of a Playwright suite, and prints "skipped" without Playwright; the full suite stays on the roadmap. |

Repo-specific rule to add to the core: generated maps show structure, never values (D10), and the scanner reads only git-tracked files.

Dependencies: elkjs and lucide-static were approved in the design discussion; elkjs was removed again on 2026-12-16 (D18). Under R08 and R13, record them in `package.json` with exact pinned versions and commit `package-lock.json`. The versions checked on 2026-12-15 were elkjs 0.12.2 (EPL-2.0 OR GPL-3.0-or-later) and lucide-static 1.92.0 (ISC).

**Done when:** `AGENTS.md`, `CLAUDE.md`, lock file, `.gitignore`, `README.md` and `ROADMAP.md` exist. A fresh Claude Code session in the repo can quote a rule from `AGENTS.md`. `npm ci` installs the two pinned packages.

### M1: Fact scanner

Build `shared/scan/scan.py`. It takes a repo path and writes `facts.json`. It never calls the model and never guesses. Also create the `trailhead` command with its first subcommand, `trailhead scan <repo>`. Later milestones add `check` and `render` to it (D14).

What it collects:

- **Files:** from `git ls-files` only, so ignored files such as secrets and data never get read. Record path, size, extension and a language guessed from the extension.
- **Folders:** top-level and second-level folders with file counts, and whether each has a README.
- **Docs:** for each markdown file, its title, headings to level 3, the first sentence under the title, and every link to another file in the repo. The link graph matters most for docs-heavy repos.
- **Code links:** Python imports parsed with `ast`, plus JS/TS `import` and `require` lines matched with a regex. Keep only links between files inside the repo.
- **Entry points:** Python files with `if __name__ == "__main__"`, `package.json` `bin` and `scripts`, Makefile targets, and files under `.github/workflows/`.
- **Repo info:** name, current commit, the remote URL when it's on GitHub (for the footer's link to the commit), and the top README's first paragraph.

Limits: skip files over 1 MB and binary files. Read at most the first 200 lines of a code file. Collect no values from config or data files, only their paths.

Write `shared/schema/facts.schema.md` to describe the format.

**Done when:** running the scanner on each fixture produces the expected `facts.json`, which the tests compare against stored files. Running it on the private test repo finishes in under 10 seconds and never lists a config file that is git-ignored there.

### M2: Map file format, grouping rules and checks

This is the heart of the tool. Spend the most care here.

**`shared/schema/map.schema.md`** defines `map.json`:

```json
{
  "schema_version": 1,
  "repo": {"name": "", "purpose": "one line", "commit": "", "generated_on": "YYYY-MM-DD"},
  "layout_type": "layered",
  "groups": [{"id": "", "label": "", "tone": 1}],
  "nodes": [{
    "id": "", "label": "max 8 words", "folder": "small text, optional",
    "icon": "lucide icon name", "group": "group id",
    "purpose": "one line",
    "quote": {"text": "max 2 sentences from a repo doc", "source": "path#heading"},
    "sources": ["repo-relative paths"],
    "children": {"groups": [], "nodes": [], "edges": []}
  }],
  "edges": [{"from": "", "to": "", "label": "max 4 words", "kind": "flow | uses | optional"}],
  "skipped": [{"path": "", "reason": ""}]
}
```

`quote` and `children` are optional. A `children` sub-map has the same shape and the same limits. `tone` is a whole number from 1 to 6 and picks one of the template's six group colours.

**`skills/repo-atlas/SKILL.md`** tells the agent how to run the steps and how to group:

1. Run `trailhead scan`, then read `facts.json` and the top README before anything else.
2. Find the repo's purpose in one line, using the README's own words where possible.
3. Choose top-level boxes by what each part is for, from the reader's side. Merge folders that serve one purpose. Split a folder only when it does two unrelated jobs.
4. Use at most 9 boxes per screen. When more parts matter, nest them under a parent box. Never add a box just to fill space.
5. Name boxes in plain words, with the folder as small text. Pick a Lucide icon that fits the purpose.
6. Draw an edge only when the facts show a link: an import, a doc link, a script that reads or writes another part's files, or the README saying so. Label it with a verb phrase like "builds", "feeds" or "documents".
7. Quote side-card text from the doc that owns the part (D8). Never write values (D10).
8. Put every top-level folder and top-level doc in some box's `sources` or in `skipped`, with a reason.
9. Run `trailhead check` and fix everything it reports. Repeat until it passes.
10. Run `trailhead render`, which runs layout and then render, then report the output paths.

The SKILL.md frontmatter must work for both Claude Code and Copilot. Use the shared Agent Skills format: `name` and `description`, with the description naming the task. For example: "Use when asked to map, visualise or give an overview of a repository's structure."

**`check_map.py`** fails, with a clear message for each problem, when:

- a path in `sources` or `quote.source` isn't a tracked file or folder in `facts.json`
- a node has no `sources`
- any screen has more than 9 nodes, or a label is over 8 words
- an edge points to a missing node, or a node is in a missing group
- an icon name isn't in lucide-static
- a top-level folder or doc is in neither `sources` nor `skipped`
- any text field written for readers (labels, purposes, quotes, edge labels) matches a value pattern: email address, currency amount, a run of 6 or more digits, or something shaped like a token. `repo.commit` and paths are not scanned. A per-repo allow list in `.trailhead/allow.txt` handles false positives.

**Done when:** check tests pass, with one fixture map that passes and one broken map per failure type. Running the skill end to end through step 9 on the mixed fixture gives a map that passes.

### M3: The look, designed once

1. Write `docs/PRODUCT.md` for impeccable. Cover the audience (newcomer who wants the shape first), tone (calm, professional, friendly) and anti-references (walls of text, dense enterprise diagrams, neon "AI" styling). The reference [docs/reference/ai-workflow-map.pdf](reference/ai-workflow-map.pdf) sets the direction: soft group colours, small line icons, labelled arrows, underlined links and generous white space. It's a direction, not a spec to copy. The file is git-ignored, so it exists only on the owner's machine. Keep the `docs/reference/` line when M0 extends `.gitignore`.
2. Run impeccable (`shape`, then `craft`) on a static mock page that uses a hand-written fixture map with fixed positions. Impeccable reads `docs/PRODUCT.md` and `docs/DESIGN.md` when the repo root has none.
3. Save the result as `template/map.html`, `map.css` and `map.js`, then run impeccable's `document` step to write `docs/DESIGN.md`.

Requirements for the template:

- Six soft group tones that work in light and dark mode, following `prefers-color-scheme`.
- Readable at 1280 px and at 390 px wide.
- Keyboard use: tab moves through boxes, Enter opens a card, Escape closes it. Visible focus rings.
- No external requests: fonts are system fonts or inlined, and icons are inline SVG.
- Motion is limited to the card sliding in, and turned off under `prefers-reduced-motion`.
- Page weight under 100 KB before map data.

**Done when:** the mock opens offline in a browser, passes impeccable's `audit` with no high-severity issues, and the owner approves the look. Before asking for approval, take browser screenshots of the mock with `tools/screenshots.py` (Python Playwright with its Chromium, installed for the user, outside this repo): 1280 px and 390 px wide, light and dark mode, each with a card open and with a sub-map open. The same run records console errors, page errors, any network request, box text that doesn't fit its box, and an open card that covers the level switch or the selected box. Save the screenshots to a scratch folder, never to the repo, and give the owner their paths to review with the mock.

### M4: Layout and renderer

**`layout.mjs`** reads `map.json` and runs ELK's layered algorithm once per screen, including every sub-map, twice each:

- wide: direction `DOWN`, so the flow runs top to bottom like the reference image and fits a screen about 1200 px wide
- narrow: about 360 px wide. Direction `DOWN` won't do here, because boxes in the same layer sit side by side. The first thing to try is direction `RIGHT`, which stacks each layer's boxes in a column. Then turn on graph wrapping (`org.eclipse.elk.layered.wrapping.strategy`, which is `OFF` by default, set to `MULTI_EDGE`) and use a tall aspect ratio, so the left-to-right chain folds downward. Confirm this on the fixtures. If it looks poor, fall back to stacking the groups top to bottom, one column per group. Result on the fixtures (2026-12-15): wrapping does nothing once groups are compound nodes (the mixed fixture came out 1086 px wide), so the narrow layout uses the fallback.

Groups become ELK compound nodes, so each group's boxes sit together inside a band. Box heights follow rows: boxes side by side in one row share a height, set by the tallest of them once its text is estimated, and a box alone in its row (as on phones, where boxes stack) takes its own height. Short boxes then never leave big gaps. The M3 mock used a simpler rule (the tallest box on the screen), which left gaps on phones. The script writes box positions, sizes, group bands and edge routes to `layout.json`. During M6 the wide layout moved to `layout.mjs`'s own rows-and-channels code, with ELK as its fallback (D16, D18).

**`render.py`** puts `map.json`, `layout.json` and the needed Lucide SVGs into the template and writes one `map.html`. It also writes `map.svg`, the wide level-1 view as a static image for READMEs. Links are paths from the page's own folder to the files (D23), plus GitHub links used on Pages (D24). Add `trailhead render <repo>`, which runs `layout.mjs` and then `render.py`.

**Done when:** rendering each fixture gives a page that opens offline. All three levels, the breadcrumb and the hash links work. The page has no `elk` code in it, and the size limit from M3 holds. Tests check the HTML structure: every node rendered, every link target present. Browser screenshots, taken with `tools/screenshots.py` as in M3 (scratch folder, not committed, no problems reported), cover:

- a rendered fixture page at 1280 px and 390 px, light and dark, each with a card open and with a sub-map open;
- every fixture's rendered map at both widths.

Judge the narrow layout from the 390 px screenshots, not from the layout numbers alone: no clipped edge labels, no boxes or arrows running off the screen, and an order that reads top to bottom. If it looks poor, apply the fallback above (groups stacked top to bottom). The screenshots are a developer check, never part of the skill or of a generated page. A full Playwright test suite (toolkit rule R20) stays on the [roadmap](#roadmap).

### M5: Install for Claude Code and Copilot

1. `install.sh` links `skills/repo-atlas` into `~/.claude/skills/` and `~/.copilot/skills/`, runs `npm ci` once, and has a `--check` mode. Copy the approach of `~/.claude/lenses/copilot.sh`.
2. Add `.claude-plugin/plugin.json` and `marketplace.json`, following the lenses repo.
3. README sections: install; run ("map this repo" in Claude Code or Copilot, the main way); where the output goes; how to embed `map.svg` and link `map.html` from a README; and "Rebuild without AI" (`trailhead check`, `render` and `upgrade` re-check, re-draw or upgrade a map without changing its content; D21).

**Done when:** in a fresh Claude Code session and in a fresh VS Code Copilot agent session, asking "map this repo" in a fixture repo runs the skill to a finished page. The Copilot session is a required real test, not an assumption. Confirm that VS Code's Copilot agent loads skills from `~/.copilot/skills`, which the lenses installer relies on. If it doesn't, fall back to installing into the target repo's `.github/skills/`. Result (2026-12-15): both sessions finished a page that passes `trailhead check`. VS Code's Copilot agent loaded the skill from `~/.copilot/skills`, so the fallback isn't needed.

### M6: First real run on the private test repo

1. Run the skill on the private test repo. Write output to a scratch folder first, not into that repo. The owner decides when it goes in. Ask, then make it a separate change in that repo.
2. Compare the map with the private repo's hand-written project map. Does every major part appear? Are the groupings ones a newcomer would recognise? Is anything there that the hand-written map calls archived or superseded?
3. Confirm no values leaked. Search the page for account IDs, amounts and names, and look at what the private repo's own privacy rules treat as personal.
4. Write down each problem found, fix it in the tool, and rerun until the owner is happy.

**Done when:** the owner signs off the private repo's map, and each problem found has either been fixed or logged as a known issue in `ROADMAP.md`.

## Roadmap

Listed only. None of these are built in the MVP.

| Tool or feature | Idea | Reuses |
|---|---|---|
| trailhead-quiz | Asks the reader questions about the repo's structure, gives multiple-choice options and marks the answers. Every correct answer must be checkable against `facts.json`, so the quiz can't invent wrong "right" answers. | scanner, `map.json` |
| Independent reviewer | Runs after `check_map.py` passes and before rendering. A script sends `facts.json` and `map.json` to a different model family through the Codex command line, and gets back a list of problems. It checks for missing parts, edges the facts don't support, and names a newcomer wouldn't recognise. One variant reads only the map, answers questions about the repo, then checks those answers against the facts. If Codex isn't available, a fresh Claude subagent does the review instead, and the result is labelled as weaker. The agent makes one round of fixes, and anything still disputed goes to the owner. Before building it, the owner must approve sending file paths and doc headings to OpenAI. Decide after M6 whether the private repo's map's grouping needs it. | `facts.json`, `map.json`, quiz machinery |
| Reading path | A suggested order for reading the repo's docs, starting from the map. | `map.json`, doc link graph |
| Glossary | Repo-specific terms with where each is defined. | scanner |
| More layout types | Pipeline and hub-and-spoke, added when a real repo doesn't fit "layered". | layout step |
| Exports | Confluence and PDF. | renderer |
| Browser end-to-end check | Grow `tools/browser_checks.py` into a full Playwright suite for rendered pages (toolkit rule R20); details in [ROADMAP.md](ROADMAP.md). It stays a developer tool: generated maps never run Playwright. | renderer, `tools/screenshots.py` |

## Risks

| Risk | What to watch | Mitigation |
|---|---|---|
| Poor grouping | Boxes that mirror folders, or groupings a newcomer wouldn't recognise | The grouping rules in SKILL.md, the comparison with the private repo's hand-written map, and owner review |
| Values leaking into the page | Account numbers or amounts in quotes or labels | Scanner reads tracked files only, value patterns in `check_map.py`, and the manual check in M6 |
| Layout looks cramped | Long labels or many edges | 8-word label limit, 9-box limit, and the narrow layout |
| Copilot loads skills differently | Skill not found, or scripts run from the wrong folder | The SKILL.md resolves script paths relative to itself, and M5 tests a real Copilot session |
| ELK licence | EPL-2.0 conditions | ELK is no longer used (D18); no layout library ships inside generated pages |

## Open questions

- When the private repo's generated map goes into its `docs/repo-atlas/`. The owner approves the timing during M6.