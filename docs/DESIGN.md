---
name: repo-atlas
description: One calm, self-contained map page per repository, the same look for every repo.
colors:
  slate-ink: "oklch(25% 0.035 250)"
  slate-ink-soft: "oklch(40% 0.025 250)"
  slate-ink-muted: "oklch(50% 0.02 250)"
  paper: "oklch(98.6% 0.004 250)"
  card-white: "oklch(99.6% 0.002 250)"
  hairline: "oklch(89% 0.012 250)"
  trail-line: "oklch(52% 0.035 250)"
  trail-line-soft: "oklch(64% 0.025 250)"
  link-blue: "oklch(43% 0.11 248)"
  focus-blue: "oklch(55% 0.16 248)"
  tone-sky: "oklch(96.8% 0.018 235)"
  tone-lavender: "oklch(96.8% 0.018 292)"
  tone-sand: "oklch(96.8% 0.018 78)"
  tone-mint: "oklch(96.8% 0.018 165)"
  tone-clay: "oklch(96.8% 0.018 28)"
  tone-slate: "oklch(96.8% 0.008 255)"
typography:
  headline:
    fontFamily: "system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.015em"
  title:
    fontFamily: "system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 600
    lineHeight: 1.25
  body:
    fontFamily: "system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "system-ui, sans-serif"
    fontSize: "0.6875rem"
    fontWeight: 700
    letterSpacing: "0.09em"
  path:
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: "0.6875rem"
    fontWeight: 400
    lineHeight: 1.3
rounded:
  sm: "6px"
  md: "10px"
  lg: "14px"
  pill: "999px"
spacing:
  2xs: "4px"
  xs: "8px"
  sm: "12px"
  md: "16px"
  lg: "24px"
  xl: "32px"
  2xl: "48px"
components:
  map-box:
    backgroundColor: "{colors.card-white}"
    textColor: "{colors.slate-ink}"
    rounded: "{rounded.md}"
    padding: "10px 12px"
  group-band:
    backgroundColor: "{colors.tone-sky}"
    rounded: "{rounded.lg}"
  depth-switch-selected:
    backgroundColor: "{colors.slate-ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.pill}"
    padding: "6px 14px"
  open-map-button:
    backgroundColor: "{colors.slate-ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.md}"
    padding: "10px 14px"
  side-card:
    backgroundColor: "{colors.card-white}"
    rounded: "{rounded.lg}"
    padding: "24px"
---

# Design System: repo-atlas

The template lives in `skills/repo-atlas/template/` (`map.html`, `map.css`, `map.js`). The
tokens above are the light-mode values in `map.css`; dark mode redefines the same roles there.
Product context is in [PRODUCT.md](PRODUCT.md).

## 1. Overview

**Creative North Star: "The Trailhead Board"**

The sign at the start of a hiking trail: one board that shows every route, coloured by area,
with a few clear arrows and the names you'll meet on the way. You read it in seconds and then
walk. The page works the same way. A newcomer sees the repo's parts and how they connect, then
clicks into the part they care about and follows a link into the real files.

Calm comes from restraint: a pale paper ground, slate ink, six soft group tones and one link
blue. Boxes are quiet white cards with a small tinted icon tile; group bands are tinted fields
with a small uppercase label. Arrows are thin slate lines with short verb labels. Nothing glows,
pulses or moves except the side card sliding in.

The system rejects walls of text, dense enterprise diagrams, neon "AI" styling, dashboard chrome
and toy styling (PRODUCT.md, anti-references).

**Key Characteristics:**
- One screen, at most 9 boxes, grouped in soft tinted bands.
- Three depth levels by one switch; every box opens a side card.
- System fonts, monospace only for paths.
- Light and dark from the system setting, or picked with the colour switch; offline, no
  external requests.
- Positions are computed per repo when the page is made; the look never changes.

## 2. Colors

A restrained slate palette with six low-chroma group tones, all in OKLCH.

### Primary
- **Slate Ink** (`oklch(25% 0.035 250)`): headings, box labels, the selected depth option and
  the "Open its map" button. The same ink the owner's reference map uses for its titles.

### Secondary
- **Link Blue** (`oklch(43% 0.11 248)`): every link to a file or doc, always underlined.
  **Focus Blue** (`oklch(55% 0.16 248)`) draws focus rings only.

### Tertiary
- **The six group tones** (Sky 235, Lavender 292, Sand 78, Mint 165, Clay 28, Slate 255): each
  group's band, box border, icon tile and label ink take one hue at fixed lightness and chroma:
  band `96.8% / 0.018`, band border `89% / 0.035`, box border `85% / 0.04`, strong box border
  (hover, outside boxes) `67% / 0.07`, icon tile `94% / 0.03`, label ink `41% / 0.085`. Slate
  runs at half chroma as the "other" tone.

### Neutral
- **Paper** (`oklch(98.6% 0.004 250)`): the page ground and edge-label chips.
- **Card White** (`oklch(99.6% 0.002 250)`): boxes and the side card.
- **Ink Soft / Ink Muted** (`40%` / `50%`): purposes and quotes / folders, captions, the key.
- **Hairline** (`oklch(89% 0.012 250)`): dividers and the depth switch outline.
- **Trail Line / Trail Line Soft** (`52%` / `64%`): solid "flow" arrows / "uses" and dashed
  "optional" arrows.

Dark mode keeps every hue and swaps lightness: paper `17.5%`, cards `22%`, bands `21.5%`, box
border `38%`, strong box border `56%`, label ink `84%`. Shadows are dropped; depth comes from
surface lightness.

### Named Rules
**The Tone-By-Group Rule.** A box takes its colour only from its group. No box, arrow or label
gets a colour of its own.

**The One Blue Rule.** Blue means "you can open this". Never use it for decoration.

## 3. Typography

**Body Font:** the system UI stack (`system-ui, -apple-system, Segoe UI, Roboto, …`)
**Label/Mono Font:** `ui-monospace, SFMono-Regular, Menlo, Consolas`, for paths only

**Character:** native and quiet; it loads instantly and looks at home on every platform. Mono
marks anything that is a real path, so readers learn that monospace means "this exists in the
repo".

### Hierarchy
- **Headline** (700, 1.75rem, 1.15): the repo name. 1.5rem on phones.
- **Title** (600, 0.9375rem, 1.25): box labels. Card titles use 1.25rem.
- **Body** (400, 1rem, 1.5): the card's purpose line and the page subtitle (0.9375rem).
- **Small** (400, 0.8125rem, 1.4): purposes and quotes inside boxes. Nothing in a box is cut:
  labels, folders, purposes, quotes and source paths wrap, and the box grows to hold them. Only
  quotes are limited, by the check's quote rule.
- **Label** (700, 0.6875rem, 0.09em, uppercase): group names, "Repo map", "Sources".
- **Path** (mono, 0.6875rem): the folder under a box label and every source link.

### Named Rules
**The Mono-Means-Real Rule.** Monospace appears only on text that names a real file or folder.

## 4. Elevation

Mostly flat. Boxes carry a barely visible two-layer shadow
(`0 1px 2px oklch(25% 0.03 250 / 0.06), 0 2px 8px oklch(25% 0.03 250 / 0.05)`) so they read as
cards on the tinted bands. Only the side card is lifted
(`0 4px 12px … / 0.08, 0 16px 40px … / 0.10`). Dark mode uses no shadows: a hairline ring and
lighter surfaces instead.

### Named Rules
**The One Lift Rule.** Only the side card floats. If a second thing looks lifted, it is wrong.

## 5. Components

### Map box
- **Shape:** gently rounded (10px), 1px border in the group tone, white fill.
- **Content:** a 32px tinted icon tile with an 18px Lucide line icon (1.75 stroke), the label,
  and the folder in mono underneath. A long path breaks only after `/`, `_`, `.` or `-`, never
  inside a word (a piece longer than the line starts a line of its own). Details adds the whole purpose and the whole italic quote,
  never cut short (quotes are at most 160 characters); Sources adds up to three path links and "+N more".
- **Sizes:** one width per level: compact (Overview), details, sources. Boxes side by side in
  a row share a height, set by the tallest of them; a box alone in its row takes its own
  height. Short boxes keep a little air, never a big gap; text never spills out of a box.
- **States:** hover strengthens the border; the open box gets a 2px ring in its group's label ink;
  keyboard focus draws the focus-blue ring around the whole box. A box with a sub-map shows a
  small "layers" badge in its top-right corner.
- **Outside box:** something outside the repo (a data source, a host, a platform). Same shape
  and content, but a dashed strong border, no fill and no shadow, so it sits on the band's tint; in
  place of the folder it says "outside this repo" in italic. The footer key gains a dashed
  swatch, "outside this repo", when the map has one.

### Group band
- A tinted field (14px radius) with a 1px border one step darker and an uppercase label at top
  left. The label sits on a chip of the band's own tint, above the arrows, so a line passing
  the corner runs behind it. Bands never nest.
- **Spanning band:** a group marked `"spans": "all"` (rules, guides, tests: parts that apply to
  most of the repo) sits on top, with "Applies to everything below" in regular 0.6875rem on a
  second line under its label. No level draws its arrows. While one of its boxes is hovered,
  focused or open in the card, that box's arrows appear with their labels (and the usual fade
  on the others); each box's card lists them all. A revealed label sits on its arrow, or just
  beside it on phones, clear of every box and of the labels already drawn.
  On wide screens, when the spanning row's outer box would end within 18px of the edge of a
  band below it (just inside or just past), the gaps between its boxes widen until it ends
  18px past that edge, so its revealed arrows can run down outside the band rather than just
  inside it. The row stops spreading before it grows wider than the widest row allowed, so
  then the arrow may still run just inside the band.

### Arrows
- Thin (1.5px) right-angled routes with 8px rounded bends and a small filled head. Flow arrows
  use Trail Line; "uses" arrows Trail Line Soft; optional arrows are dashed (5 4). Labels are
  0.75rem text on a paper chip, sitting on the line.
- **Wide screens:** each group is one row of boxes, and rows sit in tiers top to bottom,
  spanning bands first, each below the rows its arrows come from; rows with no arrows between
  them share a tier. Boxes are
  ordered for the fewest crossings, each near the boxes it connects to, and slid sideways so
  most arrows run straight down. An arrow between neighbours in a row runs straight across at
  mid-height. Any other arrow leaves the bottom of its box and enters the top of the other,
  with at most 2 bends; ends sharing a side are spread evenly along it and ordered so they
  don't cross. Horizontal pieces run on tracks 14px apart in the gap between tiers, and the gap
  grows to fit its tracks. An arrow that skips a tier runs down a corridor beside the rows in
  between. The map shrinks to fit the screen (never below 80%), so the top screen's Overview
  fits 1280 x 800 without scrolling.
  When every gap in a row carries a row arrow, the corridor runs beside the row; when two
  neighbouring boxes have no arrow between them, it may pass through the band between them
  (a gate), if that leaves fewer arrows with more than 2 bends.
- **Labels** sit centred on the longest straight piece of their own arrow, or slide along it,
  at least 8px from every other line, and clear of band edges where they can.
- **Focus:** while a box is hovered, keyboard-focused or open in the card, its own arrows and
  their labels stay at full strength and every other arrow fades to 18% opacity, over 160ms
  (at once under reduced motion).
- **Phones:** boxes stack in one column, group by group, tiers in the wide order; bands side
  by side in one tier come in the order of the arrows between them, so those arrows point
  down, and left to right where no arrow decides. Within a
  group, boxes follow their chain of arrows, so an arrow goes to the box just below when it
  can, and runs straight down. A band that draws no arrows (a spanning band, for one) keeps
  the wide view's order. Any other arrow takes a lane beside the column, on the right or
  the left, whichever side keeps it from crossing the others; lanes on one side nest 14px apart,
  shortest nearest the boxes. A box is at least tall enough to space its lane ends 14px apart.
  A lane's label sits just beside its line (3px off it), in a gap between boxes; a long one
  wraps to two lines, and can sit just above or below a straight arrow's label in its gap.
  Gaps open only for labels: two boxes with no label between them sit 16px apart, and a gap
  grows by a row when its labels need one. With many lanes, the boxes get narrower.

### Line rules
Every screen of every map follows these, on wide screens and phones, at every level (D18, D20),
and so does every hover view: for each box, the arrows the page shows at full strength while
the box is hovered, focused or open in the card (its own arrows; for a box in a spanning group,
the reveal routes of its arrows), measured on their own with the limits for that many arrows.
`trailhead render` measures them all and draws nothing while one fails; the limits, with their
reasons, are in `skills/repo-atlas/scripts/line_checks.py`, the same for every repo.

Arrows are routed by these rules, in this order:

1. **Never through a box.** An arrow never passes through a box it doesn't connect to, nor
   within 8px of one, so it never runs along a box's edge. A line rule with limit 0, in every
   view and hover view.
2. **The line rules below**, unchanged.
3. **Stay out of bands you don't feed.** An arrow goes around a band that holds neither of its
   boxes, through empty space, and may enter its box from the side or the bottom when that is
   cleaner. If it must cross a band (going around would break rule 1 or 2, for example by
   taking more than 2 bends), it goes through a gap between boxes. Band crossings are scored:
   the layout search ranks them right below the line rules, and `tools/fixture_maps.py` and
   `tools/layout_metrics.py` report them, but they never stop a map from being drawn.

- **The pattern (D18).** Each group is one row. Rows sit in tiers, top to bottom, in the order
  the arrows run. An arrow between neighbours in a row runs straight across at mid-height. Any
  other arrow takes at most 2 bends: out of the bottom of its box, across the channel between
  tiers on a track, into the top of the other box. An arrow that skips a tier runs down a
  corridor beside the rows between, or through a gate between two boxes. Phones stack one
  column with side lanes.
- **Flow in a row.** Arrows inside a row point right. A box with only arrows out (a data
  source) starts its row; a box with only arrows in (a host, a platform) ends it. Only when no
  layout with every row pointing right keeps the line rules may a row point left (its sources
  still first, its sinks last); each arrow that points left then counts against a layout like
  a crossing. A lane under a row leaves and enters its boxes on the side facing its other end,
  so it passes under none of their other arrows.
- **Search, then fallback.** The layout tries the layerings and orders itself and keeps the
  one that best meets these rules at every level and both widths together. Flow reads top to
  bottom: an arrow that points up counts against a layout like a crossing, so a band sits above
  the bands it feeds unless two bands feed each other. If even that breaks a rule, the search
  runs again with rows that may point left (see "Flow in a row"). If that breaks a rule too,
  the wide views use the phone column at wide box width when it breaks fewer, or the
  phone layout itself when that breaks fewer still (it is checked anyway, so the fallback never
  breaks a rule the phone keeps): clean lines, though a tall map may no longer fit one screen.
- **Balance.** The drawing is no wider than its widest row: no row sticks out past it. Each
  row sits under the middle of the widest, within 48px, unless keeping it off the middle keeps
  an arrow straighter. Among layouts that tie on the line rules, the one with fewer band
  crossings wins, then the one with fewer bends, and only then the more balanced one, so
  centring never costs a crossing, a label or a bend.
  Balance is measured on every view and reported (`tools/fixture_maps.py`,
  `tools/layout_metrics.py`), but it never stops a map from being drawn.
- **Reveal routes.** A spanning group's arrows are drawn only on demand, so each is routed
  after the layout is chosen, against the boxes, the bands and the drawn arrows (faded while it
  shows): by the rules above, and then keeping a lane from every drawn arrow alongside, passing
  under as few labels as possible, with fewer bends and shorter. On a phone such a route may
  take a lane outside the drawn ones, on either side, up to the phone's 328px; when that is not
  enough room for a box's arrows to keep the rules, the phone view's boxes narrow by one lane at
  a time (at most three).
- **Limits.** The same on every view and hover view: the top screen and each sub-map, wide and
  phone, at every level. A view counts the arrows it draws; a hover view, the arrows it shows.

| Measure | Limit | Why |
|---|---|---|
| Crossings | 1 per 4 arrows the view draws, rounded down | A few crossings are fine; disordered lines are not. The owner accepts a few on the top Overview too. |
| Arrows with more than 2 bends | 0 | Out of one row, across a channel, into the next. |
| Short jogs (a piece under 16px next to a corner) | 0 | Room for the 8px rounded corners at both ends. |
| Lines side by side closer than 14px, or lanes not exactly 14px apart | 0 | One lane apart, never closer. |
| Labels off their own arrow | 0 | A label names the arrow it sits on. |
| Labels nearer another arrow (under 8px, or not 3px further from it than from their own) | 0 | No line runs along a label's edge. |
| Arrows through or within 8px of a box they don't connect to | 0 | Rule 1: never through or along a box. |
| Band crossings (scored, reported) | none wanted | Rule 3: around bands an arrow doesn't feed, unless that breaks a line rule. |

- **Exception 1: phone lane labels.** A label of a vertical side lane sits 3px beside the lane,
  not on it, because level text can't sit on a vertical line without hiding it. It counts as
  on its arrow (within 4px).
- **Exception 2: arrow ends.** Ends sharing a box side are spread evenly, but one may move up
  to 32px from its even spot so its arrow runs straight. Even spacing of ends isn't measured;
  the 14px minimum between lines still holds.
- **No per-repo tuning.** No limit or layout setting belongs to one repo. A change to the
  layout, template or renderer passes the line checks on every fixture, the made-up shapes in
  `tests/fixtures/shapes/` included, and `tools/screenshots.py`. A change that helps one map
  and hurts another fixture is the wrong change.
- **When a map still fails.** The fix is content, never positions, and only where the content
  is wrong: regroup a shared helper with the rules and checks, move detail into a sub-map, mark
  a group of rules, guides or tests `"spans": "all"`. A real arrow is never dropped to pass. If
  the content is right, `--draw-anyway` draws it with a warning (SKILL.md).

### Depth switch
- A pill segmented control (Overview / Details / Sources) built from real radio inputs, so arrow
  keys work. The selected option is Slate Ink with paper text. Full width and 44px tall on
  phones, beside the colour switch.

### Colour switch
- The same pill control beside the depth switch, with three icon options: system (a screen),
  light (a sun) and dark (a moon), each named for screen readers. System follows
  `prefers-color-scheme`; light or dark overrides it (`data-theme` on `<html>`, read by
  `map.css`), applied by a small script in the page's head before the first paint, so a saved
  dark choice never flashes light. The choice is kept in the browser's local storage, so it lasts between visits;
  where the browser refuses storage, it lasts until the page closes. The standalone `map.svg`
  picture follows the system setting only.

### Zoom bar
- A small pill toolbar in the header, right-aligned under the depth and colour switches (its own
  full-width row on phones), so it never covers a box or takes height from the map: zoom out
  (−), the size in use as a percentage, zoom in (+), Fit and Reset. Each is a real button with a
  name for screen readers; 44px tall on phones and touch screens. The size is view-only CSS
  `zoom` on the drawn map (D5), so boxes, arrows, labels and click targets scale together, and
  browser zoom still works.
- **Steps:** 50%, 67%, 80%, 90%, 100%, 110%, 125%, 150%, 175%, 200%. A button that can't go
  further is disabled. Zooming keeps the horizontal middle of the visible part of the map in place.
- **Fit** shows the whole map in the width beside the card and the window below the bar,
  between 50% and 150%; a map that would need less than 50% stays at 50% and scrolls. It
  is shown pressed, and refits on every resize and screen change. On phones it ignores the card's
  bottom sheet, so part of the fitted map can sit under an open sheet.
- **Reset** goes back to the usual size: the shrink-to-fit described under the side card on wide
  screens, 100% on phones. The chosen size stays across screens until reset; it is not kept in
  the URL or between visits.

### Side card
- **Wide screens:** a column 320 to 380px wide beside the map, below the header, so the depth
  switch stays in view. The map moves aside into the remaining width and never runs under the
  card: it shrinks to fit (never below 80%, as everywhere on wide screens). A map that still
  doesn't fit gets the card's narrowest column (320px), scrolls in its own column with a 32px
  fade at each cut edge, and scrolls so the open box and the boxes it connects to are visible,
  the open box itself clear of the fades. The card
  stays in view while the page scrolls, with a 14px radius and the One Lift shadow. It slides
  in from 16px right over 220ms (`cubic-bezier(0.25, 1, 0.5, 1)`), no motion under reduced
  motion.
- **Phones:** a bottom sheet, max 78% of the screen tall, sliding up 24px. The page scrolls so
  the open box sits just above the sheet.
- **Content:** icon tile, title and folder; the purpose line; the quote in a tinted box of the
  group's tone with "From <doc link>"; an "Open its map" button for boxes with sub-maps;
  "Connections", every arrow to and from the box (arrows in, then out), each a muted "From" or
  "To", the other box's name as a link that opens its card, and the arrow's label under it,
  including a spanning group's arrows, which the map draws only on demand; the full list of
  source links. Non-modal: Escape or
  × closes it and focus returns to the box.

### Breadcrumb and footer
- The breadcrumb appears only inside a sub-map ("repo › Part"). The footer holds the reading key
  (solid arrow, dashed arrow, underlined link), the snapshot line (commit and date) and, on a
  line of its own, "Drawn by repo-atlas v0.2.0 (<commit>). Don't edit this page or its map.json by
  hand: rerun the skill.", naming the repo-trailhead version and commit that drew it (a map drawn
  before version 0.2.0 shows "at <commit>").

## 6. Do's and Don'ts

### Do:
- **Do** keep every screen to at most 9 boxes, and let sub-maps carry the rest.
- **Do** take every colour from the tokens; a box's colour comes from its group's tone (1 to 6).
- **Do** underline every link and keep link blue for links only.
- **Do** keep text on the map short: labels of at most 8 words, arrow labels of at most 4.
- **Do** keep the page under 100 KB before map data, with system fonts and inline SVG icons.

### Don't:
- **Don't** add walls of text: a paragraph belongs in the side card or the repo's own docs.
- **Don't** drift toward dense enterprise diagrams: UML, architecture posters with forty boxes and
  crossing lines, tiny type, legends longer than the diagram.
- **Don't** use neon "AI" styling: dark gradients, glow, purple-to-blue, glassmorphism, sparkles.
- **Don't** add dashboard chrome: KPI tiles, hero metrics, sidebars full of navigation.
- **Don't** use toy styling: hand-drawn wobble, comic fonts, heavy drop shadows.
- **Don't** use a coloured side stripe (`border-left` over 1px) on boxes, quotes or cards.
- **Don't** animate anything except the side card arriving. Hover and focus only change a
  colour or fade arrows, over 160ms.
