# Developing repo-trailhead

For people and agents changing repo-trailhead itself. The rules are in [AGENTS.md](../AGENTS.md),
and the plan and its settled decisions in [PLAN.md](PLAN.md). Using the tools is in
[USAGE.md](USAGE.md).

## Tests and checks

Run the tests from the repo root:

```sh
python3 -m unittest discover -s tests
```

After a change to the page template, layout or renderer, take browser screenshots of a rendered
map and look at them. This needs Playwright, installed for your user (not a repo dependency):

```sh
python3 -m pip install --user playwright && python3 -m playwright install chromium
python3 tools/screenshots.py path/to/map.html --out <scratch folder>
```

The screenshot script also runs the line checks on every screen and level and in every hover
view (the arrows a hovered box shows), and prints the top screen's Overview measures. It checks
how the map sits beside an open card at 1280 px, hovers each box in turn with one screenshot per
box in `hover/`, and puts them all on a contact sheet (`hover-sheet.png`).

To measure a layout without a browser (add `--map` for the hover views and the scored measures):

```sh
python3 tools/layout_metrics.py path/to/.trailhead/layout.json [--map path/to/map.json]
```

To render every fixture map (the sample repos' maps and the made-up shapes in
`tests/fixtures/shapes/`), print each view's measures (with its hover views' totals) and
screenshot each page:

```sh
python3 tools/fixture_maps.py <scratch folder> --shots [--extra path/to/map.html]
```

The line checks themselves live in `skills/repo-atlas/scripts/line_checks.py`, with every limit
and its reason in one table; `trailhead render` runs them on every map.

## Releasing a version

The version lives in the `VERSION` file at the repo root; `trailhead render` stamps it into
every map's `repo.drawn_by` and footer, and `trailhead refresh` compares it with the version
that drew a map. When a change is one a mapped repo would notice (a page feature, a link
change, a format version):

1. Raise the number in `VERSION`, and the same number as `version` in
   `.claude-plugin/plugin.json` (a test checks they match).
2. Add a `## X.Y.Z (date)` section at the top of [CHANGELOG.md](../CHANGELOG.md), with one line
   per change, written for the owner of a mapped repo. `refresh` prints these lines.
3. Commit, then tag the commit `vX.Y.Z`.

## Agent guidance

`AGENTS.md` holds the core rules from AI Guidance Toolkit 2.9.0, adapted to this repo. Claude Code
loads it through `CLAUDE.md`, which contains only `@AGENTS.md`; Copilot reads `AGENTS.md`
directly. `ai-guidance.lock.json` holds the machine-readable adoption record (release, CHECKSUMS
digest, and per rule its revision, disposition, layer, owners and section digests). This ledger
holds only the approvals, reasons and limits. The toolkit lives outside this repo; nothing from it
is copied here.

**Runs**

- **2026-12-15, release 2.8.0 (tag `v2.8.0` at `a1228a1`, CHECKSUMS `a715a963…`), TASK-15.**
  Apply mode, scoped by the rule dispositions in [PLAN.md](PLAN.md) M0, which Aneez approved for build
  on 2026-12-15. Outcome: R01–R19 adapted, R20 pending.
- **2026-12-18, release 2.9.0 (tag `v2.9.0` at `80df3fe`, CHECKSUMS `38e37ed3…`), no hub task.**
  Reconciliation in apply mode, approved by Aneez on 2026-12-18. Only R15 changed (revision 2
  to 3: the README as entrance). Three-way review: the source added one paragraph; the local
  text had no edits that clash with it. Outcome: R15 adapted at revision 3 as one bullet in
  "Docs and agent files"; this repo's README, already split in TASK-25, meets it. Every other
  rule keeps its revision.

**Decisions**

1. One root `AGENTS.md` holds the core layer, with a `CLAUDE.md` adapter (plan M0). The repo is
   small and mostly Python, so Python, test, docs and agent-file rules sit in `AGENTS.md` as
   short sections instead of file-scoped rule files.
2. The layout is early: there is no code yet. Its layout proposal is the repo structure in
   docs/PLAN.md, approved with the plan, so no separate proposal was written.
3. Follow-up proposals go to the Projects Hub, project `repo-trailhead`.
4. This ledger lives in docs/DEVELOPMENT.md, out of always-on context.

**Local variations**

- **R01, R02, R10, R11, R12, R17, R18:** core, in "Working rules"; wording adapted, meaning kept.
  R10's golden files are the stored `expected_*.json` files in `tests/`.
- **R03, R04, R08, R09, R13, R14:** one-line reminders in "Working rules", with the parts that
  matter most here in "Python and tests".
- **R05, R06, R07, R19:** a compact "Python and tests" section. R06 names this repo's real
  boundary, the target repo (tracked files only, never run its code). R19: scripts print to
  stderr; no logging framework.
- **R08:** standard library only for Python, stronger than the toolkit. Approved Node packages:
  lucide-static 1.92.0 (ISC), checked against the npm registry on 2026-12-15 and pinned in
  `package-lock.json`. elkjs was removed on 2026-12-16, when the layout stopped using it (D18).
- **R15, R16:** a short "Docs and agent files" section; R15's README rule is one bullet there.
- Local rules outside the toolkit's numbering: structure, never values (D10); tracked files only;
  no layout code in generated pages (D5).

**Pending**

- **R20 (browser end-to-end checks):** the output is a browser page, so this applies eventually.
  For the MVP, Python tests check the generated HTML's structure, and the developer script
  `tools/screenshots.py` takes browser screenshots after any change to the template, layout or
  renderer (rule in `AGENTS.md`). Playwright for it (Python package 1.66.0 and its Chromium) is
  installed for the user, outside this repo, with Aneez's approval on 2026-12-15; it is not a
  repo dependency, and the script prints "skipped" without it. The developer script
  `tools/browser_checks.py` is the first step of a Playwright suite, and prints "skipped" without
  Playwright; what it covers and what
  comes next are in [ROADMAP.md](../ROADMAP.md).

**Limits**

- Checked 2026-12-15 in a fresh headless Claude Code 2.1.337 session with no tools: it quoted a
  bullet from `AGENTS.md` verbatim and named its section, so the `@AGENTS.md` import loads.
- Copilot loading `AGENTS.md` was not checked in this run; M5 tests a real Copilot session.
