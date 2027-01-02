# repo-trailhead: rules for agents

## Required on every task

A link never proves that a file loaded. Open it. Read adjoining files, callers and the documents that refer to the change.

Before every task, you must read `.agent-rules/core.md` in full.
Do this before planning, investigation, edits or review, even for a question or a one-line change.
Resolve all paths from the repository root. Read consecutive ranges if a view is cut short.
Open every matching topic below too. Stop and report any missing or unreadable required file.

Guardrails from [the core](.agent-rules/core.md) apply immediately. Stay within approved scope. Never weaken tests to make a run pass. Keep secrets private. Verify command effects and get the required authorization before destructive actions.

## Clients and scope

Shared by Claude Code and GitHub Copilot. Owner: Aneez. The build plan and
its settled decisions, D1 onward, are in [docs/PLAN.md](docs/PLAN.md); don't reopen a decision without new information.
To find a directory, see the [repository index](docs/REPO_INDEX.md).
Use native discovery of the root `AGENTS.md`. At startup in a subfolder,
check that the root file is present in context. Open it explicitly if unsure.
Before feature work or any edit, you must read [the plan](docs/PLAN.md), including for documentation and tests.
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
- **Browser verification** — You must read `.agent-rules/browser.md` before planning, changing or reviewing browser behavior, UI templates, layout, rendering, the renderer, screenshots, line checks or end-to-end tests.
- **Repository layout** — You must read `.agent-rules/layout.md` before proposing or reviewing a layout, placing files or changing directories.
- **Features** — You must read `.agent-rules/features.md` before planning, designing, implementing, retiring or reviewing features, options or parallel workflows, before choosing files.
- **Navigation** — Before locating components, choosing project tools or commands, or changing the checkout structure, you must read `.agent-rules/navigation.md`.

## Checkout safeguards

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
  repository index, orientation and visual map current when paths change
  ([steps](.agent-rules/layout.md#current-paths)).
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
- Every template, layout or renderer change requires the [screenshot and line checks](.agent-rules/browser.md#mandatory-visual-checks).
- **No hand edits to generated maps (D21).** `map.json`, `map.html` and `map.svg` are outputs;
  nobody edits them by hand, people or build sessions. Fix the cause and regenerate: a skill or
  tool problem in this repo (SKILL.md, scanner, checks, template); a fact the mapped repo's docs
  don't state goes to its owner as a suggested doc change, never into the map. `trailhead
  render` and `trailhead upgrade` may re-draw or upgrade a map; content changes only by a skill
  run.
