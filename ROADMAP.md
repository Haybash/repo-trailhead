# Roadmap

Future tools and features, listed only. None of these are built in the MVP, which is the
`repo-atlas` skill ([docs/PLAN.md](docs/PLAN.md)).

| Tool or feature | Idea | Reuses |
|---|---|---|
| trailhead-quiz | Asks the reader questions about the repo's structure, gives multiple-choice options and marks the answers. Every correct answer must be checkable against `facts.json`, so the quiz can't invent wrong "right" answers. | scanner, `map.json` |
| Independent reviewer | Runs after `check_map.py` passes and before rendering. A script sends `facts.json` and `map.json` to a different model family through the Codex command line, and gets back a list of problems. It checks for missing parts, edges the facts don't support, and names a newcomer wouldn't recognise. One variant reads only the map, answers questions about the repo, then checks those answers against the facts. If Codex isn't available, a fresh Claude subagent does the review instead, and the result is labelled as weaker. The agent makes one round of fixes, and anything still disputed goes to the owner. Before building it, the owner must approve sending file paths and doc headings to OpenAI. Decide after M6 whether the IBKR map's grouping needs it. | `facts.json`, `map.json`, quiz machinery |
| Staleness check | Warns when a map points to files that moved or were deleted since its commit. | scanner, `map.json` |
| Reading path | A suggested order for reading the repo's docs, starting from the map. | `map.json`, doc link graph |
| Glossary | Repo-specific terms with where each is defined. | scanner |
| Doc-gap finder | Parts of the map no doc covers. | `map.json` coverage |
| More layout types | Pipeline and hub-and-spoke, added when a real repo doesn't fit "layered". | layout step |
| Exports | Confluence and PDF. | renderer |
| Map of this repo | Run the `repo-atlas` skill on repo-trailhead itself and keep the map in its `docs/repo-atlas/`, so newcomers see how the scanner, checks, layout and template fit together. Re-run the skill when the structure changes. | `repo-atlas` skill |
| README picture and Pages link | The skill's last step adds `map.svg` to the target repo's README as a picture. For a public repo it can also link the picture to the full `map.html` on GitHub Pages, served from the default branch's `/docs` folder at `https://<owner>.github.io/<repo>/repo-atlas/map.html`. Pages is turned on only by the repo owner, never by the skill. Private repos get the picture only, since a Pages site is public by default. Open point: the map's links to files are relative (D23), and Pages serves only `/docs`, so links to files outside it would break there. | renderer, `map.svg` |
| Light/dark switch | A control in the page header to pick light, dark or the system setting, remembered between visits. Today the page follows the system setting only (`prefers-color-scheme`). Needs a screenshot review in both modes, like any template change. | template |
| Browser end-to-end check | A Playwright test suite for rendered pages (toolkit rule R20), growing `tools/screenshots.py` into repeatable tests. It stays a developer tool: generated maps never run Playwright. | renderer, `tools/screenshots.py` |

## Known issues

- **A map where everything joins everything can't pass.** The "tangle" fixture shape (7 boxes,
  every pair joined) needs at least 9 crossings in a phone column, over the limit of 5 for its
  21 arrows. `render` refuses it; the fix is content: group the parts, or move detail into a
  sub-map.
- **Many phone lanes squeeze the boxes.** Each side lane takes 14 px from a phone box's width,
  with no floor: the tangle shape's 10 lanes leave boxes about 50 px wide. Real maps have
  far fewer lanes; such a map fails its line checks anyway.
- **Hover arrows can hug the inside edge of a band.** When a spanning band's outer box ends
  only a few px past the band below it, the box's hover-only arrows (reveal routes) can't run
  down the outside: they would pass within 8 px of a box or 10 px of a box corner, and going
  around from the box's side takes a third bend. So the arrow crosses the band just inside its
  edge, which rule 3 allows (scored, reported, never fatal). Example: the IBKR map's Overview,
  with "Regression and golden tests" hovered. The layout search can't avoid it, because it
  scores candidates before reveal routes exist. Options:
  - Space out the spanning row: when its outer box ends less than about 18 px past a band
    below, widen the gaps between its boxes until it clears, unless the row would then be too
    wide. This makes the top band wider.
  - Score reveal routes in the search: draw each candidate's reveal routes and count their
    band crossings. Tried on IBKR: it removed the video sub-map's crossings but not the one
    above (none of the top screen's 10 candidates avoided it), made layout about 10 times
    slower (2 s to 19 s) and the test suite 49 s to 227 s, and added bends.
- **Box heights are estimates.** Text height is estimated from character widths set
  generously for fallback fonts, so some boxes keep about one spare line.
