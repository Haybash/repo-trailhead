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
| Browser end-to-end check | A Playwright test suite for rendered pages (toolkit rule R20), growing `tools/screenshots.py` into repeatable tests. It stays a developer tool: generated maps never run Playwright. | renderer, `tools/screenshots.py` |

## Known issues

- **A busy top screen can't always reach 0 crossings.** With many arrows and no spanning group,
  keeping each group as one row can leave one crossing on the top Overview (the "busy" fixture
  shape; ELK's fallback draws it too). `render` then refuses the layout, and the fix is content:
  mark rules and tests `"spans": "all"`, or move detail into a sub-map.
- **A spanning arrow can run beside a band.** At Details, an arrow from a spanning band to a row
  two tiers down runs down a corridor. When every gap in the row between carries an arrow, the
  corridor runs just outside that row's band (IBKR's "checks" arrow beside "Refresh the
  numbers"), since passing through would cost more bends.
- **Box heights are estimates.** Text height is estimated from character widths set
  generously for fallback fonts, so some boxes keep about one spare line.
