# Roadmap

Future tools and features, listed only. None of these are built in the MVP, which is the
`repo-atlas` skill ([docs/PLAN.md](docs/PLAN.md)).

| Tool or feature | Idea | Reuses |
|---|---|---|
| repo-quiz | A quiz page that teaches a repo's structure, built from its atlas. Planned in [docs/QUIZ-PLAN.md](docs/QUIZ-PLAN.md). | scanner, `map.json`, `map.svg` |
| Independent reviewer | Runs after `check_map.py` passes and before rendering. A script sends `facts.json` and `map.json` to a different model family through the Codex command line, and gets back a list of problems. It checks for missing parts, edges the facts don't support, and names a newcomer wouldn't recognise. One variant reads only the map, answers questions about the repo, then checks those answers against the facts. If Codex isn't available, a fresh Claude subagent does the review instead, and the result is labelled as weaker. The agent makes one round of fixes, and anything still disputed goes to the owner. Before building it, the owner must approve sending file paths and doc headings to OpenAI. Decide after M6 whether the private repo's map's grouping needs it. | `facts.json`, `map.json`, quiz machinery |
| Reading path | A suggested order for reading the repo's docs, starting from the map. | `map.json`, doc link graph |
| Glossary | Repo-specific terms with where each is defined. | scanner |
| More layout types | Pipeline and hub-and-spoke, added when a real repo doesn't fit "layered". | layout step |
| Exports | Confluence and PDF. | renderer |
| Pages link | The skill already offers a `map.svg` picture in the target repo's README. For a public repo, the picture could also link to the full `map.html` on GitHub Pages, served from the default branch's `/docs` folder at `https://<owner>.github.io/<repo>/repo-atlas/map.html`. Pages is turned on only by the repo owner, never by the skill. Private repos keep the picture only, since a Pages site is public by default. Links to files outside `/docs` go to GitHub when the page is served from Pages (D24). | renderer, `map.svg` |
| Redraw all maps | One command that re-draws every map it is given (one `trailhead refresh` per repo today), for after a template or layout change. Content still changes only by a skill run (D21). | `trailhead`, renderer |
| Browser end-to-end check | Grow the developer script `tools/browser_checks.py` into a full Playwright suite for rendered pages (toolkit rule R20). Today it asserts that `tools/screenshots.py` finds no problem on two fixture pages and tests the colour switch. Next: keyboard use (arrow keys, Escape, focus), the URL hash, every fixture, and a quicker run. It stays a developer tool: generated maps never run Playwright. | renderer, `tools/screenshots.py` |

## Housekeeping

- **Close this repo's map's doc gaps.** `check` notes 6 boxes no doc covers (command, checks,
  layout, line-checks, renderer, template). Link their files from the [orientation](.agent-rules/navigation.md#orientation)
  instead of naming them in backticks, then rerun `/repo-atlas` here.
- **One home for the roadmap.** `docs/PLAN.md` keeps a copy of this file's table; replace it
  with a link here.

## Known issues

- **A map where everything joins everything can't pass.** The "tangle" fixture shape (7 boxes,
  every pair joined) needs at least 9 crossings in a phone column, over the limit of 5 for its
  21 arrows. `render` refuses it; the fix is content: group the parts, or move detail into a
  sub-map.
- **Many phone lanes squeeze the boxes.** Each side lane takes 14 px from a phone box's width,
  with no floor: the tangle shape's 10 lanes leave boxes about 50 px wide. Real maps have
  far fewer lanes; such a map fails its line checks anyway.
- **Hover arrows can still hug the inside edge of a band** when the spanning row can't be
  spaced out. The layout widens the gaps in a spanning row whose outer box ends within 18 px
  of a band edge below it, so its hover-only arrows (reveal routes) can run down outside the
  band. When that would make the row wider than the widest row allowed, or the row has one
  box, the arrow may still cross the band just inside its edge, which rule 3 allows (scored,
  reported, never fatal). Scoring reveal routes in the layout search would catch the rest, but
  when tried on the private test repo it made layout about 10 times slower (2 s to 19 s) and the test suite 49 s
  to 227 s, and added bends.
- **The column's side lanes can crowd their labels.** When a map's wide views are forced into
  the column (`--fallback-layout`), four or more lanes on one side of it leave no room for
  their labels between them: the "loop-back" fixture shape gets a label nearer another arrow
  than its own (listed in `tests/fixture_repos.py`, `FALLBACK_LINE_PROBLEMS`), and this repo's
  own map gets 12 line-check problems. Its own layout keeps the rules, since rows that point
  left beat the column (D18). Fix: place lane labels by the room each lane has, or spread
  lanes over both sides, then remove the entry.
- **Box heights are estimates.** Text height is estimated from character widths set
  generously for fallback fonts, so some boxes keep about one spare line.
