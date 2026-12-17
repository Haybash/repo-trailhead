---
register: product
---

# Product: repo-atlas pages

Context for the impeccable design skill. It covers the page `trailhead render` produces, not
this repo's README or docs.

## Product purpose

repo-atlas turns a repository into one self-contained web page: a calm visual map of how the
repo's parts fit together. Every box links to the real files and docs behind it. The page
replaces the first hour a newcomer spends reading markdown files that link to each other with no
overview. It's a starting point that leads into the real docs, not a replacement for them.

The template is designed once and reused for every repo, like a slide theme: every page looks
alike, while each repo's layout differs (computed at generation time).

## Users

- **Primary:** someone new to a repository who wants its shape before its details. They may be
  a developer joining a team, a reviewer from another team, or someone who doesn't program at
  all (a manager, a writer, a curious friend).
- **Scene:** a person opens a link from a README or a chat message, on a laptop in daylight or
  on a phone between other things, with a few minutes of attention and no prior context. They
  scan the first screen in seconds, then click one or two boxes that look relevant.
- **Not the audience for this version:** reviewers checking the map's accuracy, or people who
  already know the repo well.

## What the page must do

- Show the whole repo on one screen: at most 9 boxes, in a few coloured group bands, with
  labelled arrows between them.
- Three depth levels set by one switch: **Overview** (icon and label), **Details** (a one-line
  purpose and a short quote from the repo's docs), **Sources** (the real files as links).
- Clicking a box opens a side card with its details and links. A box with its own sub-map shows
  "Open map"; a breadcrumb shows where the reader is ("Repo › Video kit").
- Work offline, with no external requests, from one HTML file.
- Show the whole top-level Overview on a 1280 x 800 screen without scrolling; read well at 390 px wide; work with a keyboard; respect reduced motion and the
  system's light or dark mode, with a switch to pick light or dark instead.

## Brand and tone

- **Calm, professional, friendly.** A good field guide or a well-made transit map: confident,
  quiet, easy to read at a glance, never shouting.
- **Plain words.** Labels name what a part is for ("Weekly dashboard"), with the folder as small
  text underneath.
- **The content is the hero.** The map's boxes and arrows carry the page; chrome stays out of
  the way.

## Visual direction

The owner's reference (`docs/reference/ai-workflow-map.pdf`, local only) sets the direction,
not a spec to copy:

- soft, low-chroma group colours as tinted bands (light blue, lavender, warm sand, mint, grey);
- small line icons, one per box;
- labelled arrows, thin and quiet; dashed for optional paths;
- underlined links that look like links;
- generous white space; a clear title with a one-line subtitle;
- a short reading key at the foot ("arrows = … · dashed = optional").

## Anti-references

- **Walls of text.** If a box needs a paragraph, it belongs in the side card, or in the repo's
  own docs.
- **Dense enterprise diagrams:** UML, architecture posters with forty boxes and crossing lines,
  tiny type, legends longer than the diagram.
- **Neon "AI" styling:** dark gradients, glow, purple-to-blue, glassmorphism, sparkles.
- **Dashboard chrome:** KPI tiles, hero metrics, sidebars full of navigation.
- **Toy styling:** hand-drawn wobble, comic fonts, heavy drop shadows.

## Principles

1. **Shape first, detail on demand.** The first screen answers "what are the parts and how do
   they connect?" and nothing else.
2. **Every claim is checkable.** Text on the page is quoted from the repo with a link, or is a
   one-line purpose. Sources are always one click away.
3. **Structure, never values.** The page shows what parts are, never what they hold.
4. **Same look everywhere.** Six group tones, one card shape, one icon style, whatever the repo.
5. **Light enough to email.** The page itself (before map data) stays under 100 KB.
