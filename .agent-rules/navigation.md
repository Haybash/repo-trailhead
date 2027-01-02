# Finding checkout files

## Orientation

The [repository index](../docs/REPO_INDEX.md) lists what each folder holds. This page covers
single files, commands and how the parts connect.

- **Shared code.** Every tool uses it. `shared/scan/scan.py` collects facts about a target repo;
  `shared/schema/` has one file each for the `facts.json`, `map.json` and `quiz.json` formats.
- **Map skill.** `skills/repo-atlas/SKILL.md` has the agent steps. Its `scripts/` check, lay out
  and render the map, with `pages_setup.py` for `trailhead pages` and `readme_block.py` for
  `trailhead readme`. Its `template/` sets the page look.
  `scripts/line_checks.py` holds the line rules' measures and limits, which `trailhead render`
  runs on every map.
- **Quiz skill.** `skills/repo-quiz/SKILL.md` has the agent steps (plan:
  [docs/QUIZ-PLAN.md](../docs/QUIZ-PLAN.md)). `scripts/check_quiz.py` checks a `quiz.json` bank; its format is
  `shared/schema/quiz.schema.md`. `scripts/render_quiz.py` and `template/` make `quiz.html`,
  which loads the atlas's `map.css` and shows its `map.svg`.
- `trailhead`: the command for the scripted steps (`scan`, `check`, `render`, `upgrade`,
  `refresh`, `readme`, `pages`, and `quiz check` / `quiz render`), with no AI. `VERSION` holds
  the version it stamps into maps; `CHANGELOG.md` says what each version changed for them.
- Docs: `README.md` (what it is, quick start, what it writes, a table of the docs),
  `docs/USAGE.md` (install, map, quiz, keep current, commands, README links, Pages) and
  `docs/DEVELOPMENT.md` (tests, checks, releasing, a link to the guidance ledger).
- `tests/`: stdlib `unittest`, with sample repos in `tests/fixtures/` and made-up map shapes in
  `tests/fixtures/shapes/`. Run all tests with
  `python3 -m unittest discover -s tests` from the repo root.
- Node is used for the layout (`layout.mjs`, which scores its candidates with
  `line_checks.mjs`, a copy of `line_checks.py`'s measures). `npm ci` installs the pinned icons.
- `install.sh`: links the skills into `~/.claude/skills` and `~/.copilot/skills` and runs `npm ci`;
  `--check` reports without changing anything. `.claude-plugin/` holds the plugin manifests.
- `tools/screenshots.py`: developer script that screenshots a rendered map page, each box
  hovered in turn (with a contact sheet) and the card open. It needs Playwright, installed for
  your user outside the repo; without it, it prints "skipped".
- `tools/layout_metrics.py`: developer script that prints a `layout.json`'s line measures
  (crossings, bends, short jogs, spacing, label spots, box overlaps, band crossings) and
  problems, using `line_checks.py`; with `--map`, its hover views too. `screenshots.py` runs the
  same checks.
- `tools/browser_checks.py`: developer script that renders a few fixture maps, opens them in
  Chromium and fails on any problem `screenshots.py` reports, a broken colour switch or zoom
  bar, a quiz session that doesn't ask exactly 10 questions, or quiz and map links that don't
  switch to the forge (GitHub or GitLab, self-hosted included) when served from a web address,
  or that switch when opened as a file or from localhost. It needs Playwright too, and prints
  "skipped" without it.
- `tools/fixture_maps.py`: developer script that renders every fixture map, prints each view's
  measures and its hover views' totals and, with `--shots`, screenshots each page.
