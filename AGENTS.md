# repo-trailhead: rules for agents

## Required on every task

Before every task, you must read `.agent-rules/core.md` in full.
Do this before planning, investigation, edits or review, even for a question or a one-line change.
Resolve all paths from the repository root. Read consecutive ranges if a view is cut short.
Open every matching topic below too. Stop and report any missing or unreadable required file.

Guardrails from [the core](.agent-rules/core.md) apply immediately. Stay within approved scope. Never weaken tests to make a run pass. Keep secrets private. Verify command effects and get the required authorization before destructive actions.

## Clients and scope

Shared by Claude Code and GitHub Copilot. Owner: Aneez. The build plan and
its settled decisions, D1 onward, are in [docs/PLAN.md](docs/PLAN.md); read it before feature
work and don't reopen a decision without new information.
Use native discovery of the root `AGENTS.md`. At startup in a subfolder,
check that the root file is present in context. Open it explicitly if unsure.
Before every edit, you must read [the plan](docs/PLAN.md), including for documentation and tests.
The plan's D12, guidance entries in its directory tree and M0 decisions
about rule delivery, record paths and dispositions describe the original
setup. Follow this file and `.agent-rules/` for the current rules.
For Copilot CLI, use the [ordered read prompt](docs/DEVELOPMENT.md#agent-guidance) before work. Check the tool log before accepting changes.

Tested modes are headless Claude Code (`claude -p`) and explicitly prompted
Copilot CLI (`copilot -p`). Verify other modes before relying on discovery.

## File-specific guidance

Before work, open every matching file in full, even for a one-line change.
Resolve paths from the repository root. Stop and report a missing required file.

- **Code and contracts** — You must read `.agent-rules/python.md` before designing, editing or reviewing Python, scripts, CLI entry points, public contracts or data formats.
- **Dependencies** — You must read `.agent-rules/dependencies.md` before choosing or acquiring tools or dependencies, deciding runtime support or changing or reviewing packaging, manifests, installation or CI.
- **Testing** — You must read `.agent-rules/testing.md` before planning tests, changing or reviewing behavior, refactoring, or editing or reviewing tests, fixtures or expected outputs.
- **Documentation** — You must read `.agent-rules/documentation.md` before writing or reviewing documentation, including READMEs, user guides, reference documents and skill Markdown.
- **Guidance maintenance** — You must read `.agent-rules/ai-guidance/maintenance.md` before writing or reviewing agent instructions, skills, project memory, client files or anything under `.agent-rules/`.
- **Browser verification** — You must read `.agent-rules/browser.md` before planning, changing or reviewing browser behavior, UI templates, layout, rendering or end-to-end tests.
- **Repository layout** — You must read `.agent-rules/layout.md` before proposing or reviewing a layout, placing files or changing directories.
- **Features** — You must read `.agent-rules/features.md` before planning, designing, implementing, retiring or reviewing features, options or parallel workflows, before choosing files.

## Orientation

- `shared/`: code every tool uses. `shared/scan/scan.py` collects facts about a target repo;
  `shared/schema/` holds the `facts.json`, `map.json` and `quiz.json` formats.
- `skills/repo-atlas/`: the map skill. `SKILL.md` (agent steps), `scripts/` (check, layout,
  line checks, render, `pages_setup.py` for `trailhead pages`, `readme_block.py` for `trailhead
  readme`) and `template/` (the page look).
  `scripts/line_checks.py` holds the line rules' measures and limits, which `trailhead render`
  runs on every map.
- `skills/repo-quiz/`: the quiz skill (plan: [docs/QUIZ-PLAN.md](docs/QUIZ-PLAN.md)). `SKILL.md`
  (agent steps). `scripts/check_quiz.py` checks a `quiz.json` bank; its format is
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

## Checkout safeguards

- A link never proves that a file loaded. Open it. Read adjoining files,
  callers and the documents that refer to the change.
- Limit supporting edits under R02 to the agreed task, its tests and affected
  documentation. Other files, renames and tools require a proposal and explicit
  approval. Never create Projects Hub tasks without approval.
- Get approval before adding tools or dependencies or acquiring external
  skills or packages. Verify the real name, source and licence first.
- No secrets, tokens, account numbers or personal data in commits, examples,
  fixtures or material sent to an external service.
- Humans review and own correctness. No AI disclosure or licence header
  policy applies. Commit or push only when asked. Cite the Hub task in commits.
- Update docs and code comments with the behavior they describe. Keep the
  orientation current when paths change.
- Offer follow-ups to the
  Projects Hub under `repo-trailhead`.
- Run `python3 -m unittest discover -s tests` before and after changes. Use
  deterministic unittest cases and temporary folders. Assert failure outcomes.
  No `# noqa` or `# type: ignore` just to pass checks.
- For stored `expected_*.json`, require a deliberate behavior change in
  addition to R10's evidence and diff review. If only the expectation seems
  wrong, report it and stop before updating the file.
- Python uses only the standard library, including in tests. No new Python
  dependencies. Never execute target repository code. Treat it as untrusted.
  Keep scratch maps, `.trailhead/` and `node_modules/` out of commits.
- Keep `trailhead` commands, flags, `facts.json` and `map.json` stable.
  Format changes bump `schema_version` and update the schema doc together.
  A stale docstring is a defect.

## Rules for this repo

- **Structure, never values.** A generated map shows structure only: no account numbers,
  balances, amounts, tokens, emails or personal details, even when the target repo holds them
  (D10). `check_map.py` enforces the patterns it can.
- **Tracked files only.** The scanner reads only files `git ls-files` lists in the target repo,
  so ignored secrets and data are never read.
- **No layout code in the page.** The layout runs at generation time only; generated pages hold
  computed positions (D5).
- **Screenshots after look changes.** Any change to the template, layout or renderer ends with
  `python3 tools/screenshots.py <map.html> --out <scratch folder>`: 1280 x 800 and 390 px, light
  and dark, Details with no card, a card open, each box hovered and every sub-map open, at
  every depth. Review every screenshot, fix the problems it reports, and keep the files out of
  the repo. If it prints "skipped", say so in the handoff. This is a developer check only:
  Playwright stays out of `package.json` and the skill.
- **No hand edits to generated maps (D21).** `map.json`, `map.html` and `map.svg` are outputs;
  nobody edits them by hand, people or build sessions. Fix the cause and regenerate: a skill or
  tool problem in this repo (SKILL.md, scanner, checks, template); a fact the mapped repo's docs
  don't state goes to its owner as a suggested doc change, never into the map. `trailhead
  render` and `trailhead upgrade` may re-draw or upgrade a map; content changes only by a skill
  run.
- **Line rules.** Any change to the layout, template or renderer must pass the line checks on
  every fixture and tools/screenshots.py. The report includes before/after screenshots and the
  numbers table. No per-repo tuning. Run `python3 tools/fixture_maps.py <scratch folder>
  --shots`; the rules and limits are in docs/DESIGN.md, "Line rules".
