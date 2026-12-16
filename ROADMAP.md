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

- **Phones: a lane label can sit over a shorter lane.** On phones, an arrow to a box further
  down takes a side lane, and its label sits just left of that lane. When a shorter lane runs
  beside it for its whole length, every spot for the label crosses that shorter line. Seen on
  the IBKR map's top screen at Details ("checks", "sets alert rules"), where the spanning
  groups' arrows are drawn; the Overview leaves those arrows out.
- **Box heights are estimates.** Text height is estimated from character widths set
  generously for fallback fonts, so some boxes keep about one spare line.
