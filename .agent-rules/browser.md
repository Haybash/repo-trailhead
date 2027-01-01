# Browser checks

## Visual checks

Treat the generated static atlas and quiz pages as browser interfaces.
Use [the existing browser checks](../tools/browser_checks.py) for affected
flows when the local environment and permissions allow. Report any skips.

Use assertions for behavior. Keep Playwright external.

## Mandatory visual checks

- **Screenshots after look changes.** Any change to the template, layout or renderer ends with
  `python3 tools/screenshots.py <map.html> --out <scratch folder>`: 1280 x 800 and 390 px, light
  and dark, Details with no card, a card open, each box hovered and every sub-map open, at
  every depth. Review every screenshot, fix the problems it reports, and keep the files out of
  the repo. If it prints "skipped", say so in the handoff. This is a developer check only:
  Playwright stays out of `package.json` and the skill.
- **Line rules.** Any change to the layout, template or renderer must pass the line checks on
  every fixture and tools/screenshots.py. The report includes before/after screenshots and the
  numbers table. No per-repo tuning. Run `python3 tools/fixture_maps.py <scratch folder>
  --shots`; the rules and limits are in docs/DESIGN.md, "Line rules".

## Browser behavior

### R20 — Proportionate browser end-to-end verification

Applies only where the project serves a browser UI, a local environment starts
cheaply with what the repository already defines (such as a dev-server
command, Compose file or dev container), and the agent has a permitted browser
tool. When a change affects user-visible behavior, check the affected flows in
a headless browser with the project's existing UI testing tool; if it has
none, propose one under R02 and R08. Reuse one running environment per task,
and prefer assertions on page state to screenshots; take screenshots only when
a visual check needs them, and keep them out of commits. If the environment
would be slow, costly, or need external services or secrets, do not start it:
report the check as not run (R11).

Where the project keeps end-to-end tests, add or update a few for the critical
journeys the change affects, alongside unit and integration tests, following
R09. Prefer structural snapshots to pixel baselines; add pixel baselines only
where the project already uses them or with approval. Stored snapshots follow
R10, and cleanup follows R12.
